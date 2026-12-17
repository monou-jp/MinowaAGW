# インストールガイド

Minowa AGW を手元で試す方法から、院内サーバ・レンタルサーバでの運用までを説明します。

- [動作要件](#動作要件)
- [1. まず手元で試す（5 分）](#1-まず手元で試す5-分)
- [2. 院内の Linux サーバで運用する（推奨）](#2-院内の-linux-サーバで運用する推奨)
- [3. 院内の Windows サーバで運用する](#3-院内の-windows-サーバで運用する)
- [4. レンタルサーバ・既存の Apache で CGI として動かす](#4-レンタルサーバ既存の-apache-で-cgi-として動かす)
- [5. 初期設定の流れ](#5-初期設定の流れ)

設定項目の一覧・バックアップ・アップデートは [operations.md](operations.md) を参照してください。

## 動作要件

| 項目 | 内容 |
|---|---|
| Python | 3.9 以上 |
| ライブラリ | bottle / peewee / Jinja2（`requirements.txt`）。常駐運用では waitress も使用 |
| データベース | SQLite（Python 標準。別途のインストール不要） |
| ブラウザ | Chrome / Edge / Safari / Firefox の最新版（Internet Explorer 非対応） |
| 規模の目安 | 同時利用 数十名〜250 名規模の病院で 1 台構成 |

CGI で動かす場合は、CGI（`.htaccess` の `AddHandler` / `mod_rewrite`）が使える Apache と Python 3.9 以上が必要です。

## 1. まず手元で試す（5 分）

```bash
git clone https://github.com/monou-jp/MinowaAGW.git
cd MinowaAGW
python -m venv .venv
. .venv/bin/activate              # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### デモデータで試す

```bash
python scripts/seed_demo.py       # data/agw.db にデモデータ（約250名の架空の病院）を作成
python wsgi.py                    # http://127.0.0.1:8080/ で待ち受け
```

<http://127.0.0.1:8080/> を開き、次のアカウントでログインします。パスワードはすべて `demo1234` です。

| 職員ID | 役割 | 試せること |
|---|---|---|
| `nurse` | 一般職員（看護師） | 通達の確認、予定・施設予約、申請、在席の更新 |
| `ward_head` | 師長（承認者） | 申請の承認、通達の配信と確認状況の確認 |
| `sysadmin` | システム管理者 | 管理画面（職員・部署・申請書・操作ログ） |
| `director` / `nurse_director` / `jimucho` | 院長・看護部長・事務長 | 承認経路（部門長・院長）の確認 |

デモデータを作り直すには `python scripts/seed_demo.py --force` を実行します（既存の `data/agw.db` は削除されます）。

> ⚠️ デモアカウントのパスワードは公開されています。**このデータで本番運用しないでください。**
> 試し終わったら `data/` フォルダを削除すれば、すべて消えます。

ログイン画面にデモアカウントのボタンを並べ、一定時間ごとにデータを初期状態に戻す「デモモード」もあります
（公開デモ用。[operations.md](operations.md#公開デモサイトの作り方) を参照）。

### 空の状態から試す

```bash
python wsgi.py
```

起動時にデータベースを作成し、初期管理者 `admin` を登録します。**パスワードはランダムに生成**され、
コンソールと `data/initial_admin_password.txt` に出力されます（このファイルは所有者のみ読み取り可。
`admin` で初回ログインしてパスワードを変更すると自動的に削除されます）。

パスワードを自分で決めたい場合は、初回起動前に環境変数で指定します。

```bash
AGW_INITIAL_ADMIN_PASSWORD='英数字を組み合わせた8文字以上' python wsgi.py
```

## 2. 院内の Linux サーバで運用する（推奨）

systemd で常駐させ、nginx 等のリバースプロキシで HTTPS 化する構成です。

```bash
sudo useradd --system --home /opt/minowa-agw --shell /usr/sbin/nologin agw
sudo git clone https://github.com/monou-jp/MinowaAGW.git /opt/minowa-agw
cd /opt/minowa-agw
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
sudo cp settings.ini.sample data/settings.ini   # data/ は初回起動時に作られるので、無ければ mkdir data
sudo chown -R agw:agw /opt/minowa-agw/data
sudoedit data/settings.ini                      # 組織名・secure_cookie・base_url など
```

`/etc/systemd/system/minowa-agw.service`:

```ini
[Unit]
Description=Minowa AGW
After=network.target

[Service]
User=agw
WorkingDirectory=/opt/minowa-agw
Environment=HOST=127.0.0.1
Environment=PORT=8080
ExecStart=/opt/minowa-agw/.venv/bin/python wsgi.py
Restart=on-failure
# 書き込みを data/ に限定
ProtectSystem=strict
ReadWritePaths=/opt/minowa-agw/data
PrivateTmp=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now minowa-agw
sudo journalctl -u minowa-agw -n 20      # 初回起動時は初期管理者のパスワードがここにも表示されます
sudo cat /opt/minowa-agw/data/initial_admin_password.txt
```

### HTTPS 化（nginx のリバースプロキシ）

```nginx
server {
    listen 443 ssl;
    server_name agw.example-hospital.local;
    ssl_certificate     /etc/ssl/agw.crt;
    ssl_certificate_key /etc/ssl/agw.key;

    client_max_body_size 200m;        # 添付ファイル（upload_max_mb × 複数ファイル）に合わせる

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

`data/settings.ini` で次を設定してください。

```ini
[app]
secure_cookie = true          ; HTTPS 運用では必須（Cookie に Secure 属性を付ける）
trust_proxy = true            ; nginx が X-Forwarded-For を付けるので、操作ログに本来のクライアントIPを記録
base_url = https://agw.example-hospital.local
```

> `trust_proxy = true` は **必ずリバースプロキシ経由でしか到達できない構成** でのみ有効にしてください。
> アプリに直接届く経路が残っていると、クライアントが `X-Forwarded-For` を偽装して操作ログのIPを書き換えられます。

動作確認: `curl http://127.0.0.1:8080/healthz` が `ok` を返せば起動しています。

## 3. 院内の Windows サーバで運用する

```powershell
git clone https://github.com/monou-jp/MinowaAGW.git C:\MinowaAGW
cd C:\MinowaAGW
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:HOST = '0.0.0.0'           # 他の PC からアクセスさせる場合
.venv\Scripts\python wsgi.py     # http://サーバのIP:8080/
```

初期管理者のパスワードはコンソールと `C:\MinowaAGW\data\initial_admin_password.txt` に出力されます。

常駐させる方法の例:

- **タスクスケジューラ**: 「コンピューターの起動時」に `C:\MinowaAGW\.venv\Scripts\python.exe wsgi.py` を実行
  （作業フォルダを `C:\MinowaAGW`、環境変数 `HOST` は `setx /M HOST 0.0.0.0` で設定）
- **NSSM** などのサービス化ツールで `python.exe wsgi.py` をサービスとして登録

Windows ファイアウォールで、使用するポート（既定 8080）への受信を院内ネットワークからのみ許可してください。
HTTPS 化する場合は IIS（ARR）などのリバースプロキシを前段に置き、2 章と同様に `secure_cookie = true` を設定します。

## 4. レンタルサーバ・既存の Apache で CGI として動かす

共用サーバでも、`.htaccess` が使える Apache であれば動かせます（Xserver・さくら等で動作想定）。
CGI は 1 リクエストごとに Python が起動するため、常駐運用よりは遅くなります。

1. サブドメイン（例: `agw.example.jp`）を作成し、そのドキュメントルート直下に全ファイルを配置します。
   **サブフォルダには設置できません**（URL がルートからの絶対パスのため）。
2. ライブラリを同梱します（サーバ上の SSH、またはローカルで実行してアップロード）。

   ```bash
   pip3 install --target=lib bottle peewee Jinja2
   ```

   `lib/` はアプリが自動的に読み込みます。`.htaccess` により `lib/` への直接アクセスは拒否されます。
3. `index.py` と `poll.py` の 1 行目を、サーバの Python のパスに合わせます（例: `#!/usr/bin/python3.9`）。
   パーミッションは 755 にします。改行コードは LF のままにしてください（CRLF だと 500 エラーになります）。
4. `data/` フォルダを作成し、`data/settings.ini` を用意します。

   ```ini
   [app]
   org_name = ○○病院
   secure_cookie = true
   db_journal_mode = DELETE
   poll_seconds = 120
   chat_poll_seconds = 10
   ```

   共用サーバの多くは SQLite の WAL が使えないため `db_journal_mode = DELETE` にします。
5. ブラウザでアクセスします。初回アクセスで DB と初期管理者が作成され、パスワードは
   `data/initial_admin_password.txt` に保存されます（FTP 等で取得してください。変更後は自動削除されます）。
   ファイルを取得しにくい場合は、SSH で `python3 scripts/create_admin.py admin` を実行して
   パスワードを自分で設定してください（対話入力。次回ログイン時に変更を求められます）。
6. メール通知を使う場合は、サーバの cron で `scripts/send_notifications.py` を定期実行します
   （[operations.md](operations.md#メール通知任意)）。

`.htaccess` により、`data/` `app/` `templates/` `scripts/` `tests/` `docs/` `lib/` と
`*.ini` `*.db` `*.key` `*.log` `*.md` `*.txt` `wsgi.py` などへの直接アクセスは拒否されます。
公開後に `https://（あなたのサイト）/data/agw.db` や `/data/settings.ini` が **403 になること** を必ず確認してください。

### CGI と WSGI（常駐）の違い

| | WSGI（`wsgi.py`） | CGI（`index.py`） |
|---|---|---|
| 速度 | 速い（プロセス常駐） | 1 リクエストごとに Python が起動するため遅い |
| 向いている環境 | 院内サーバ | 共用レンタルサーバ・小規模・デモ公開 |
| 未読件数の確認間隔 | 既定 45 秒 | 既定 120 秒（`poll.py` が軽量に応答） |
| チャットの更新間隔 | 既定 4 秒 | 既定 10 秒 |

## 5. 初期設定の流れ

1. `admin` でログインし、パスワードを変更します。
2. 「システム管理」→ **部署管理**：部署（階層構造）を登録し、各部署の **責任者** を設定します。
   責任者が申請の承認者（所属長）になります。責任者が未設定の部署の職員は、承認者が見つからず申請できません。
3. **役職管理**：役職と並び順（数字が小さいほど上位）を確認・編集します。
4. **職員管理**：職員を 1 名ずつ、または **CSV 一括登録** で登録します。
   CSV の列は `職員ID, 氏名, ふりがな, 職員番号, メール, 部署, 役職, 職種, 内線, PHS, 権限, 有効, 初期パスワード`
   （1 行目に `職員ID` と `氏名` が必要。文字コードは UTF-8 または Shift_JIS）。
   既定で「確認のみ（保存しない）」にチェックが入っているため、まず試験実行で内容を確認し、問題なければチェックを外して取り込みます。
   初期パスワードを省略するとランダムに生成されます（取り込み直後の画面にだけ表示されます）。
   新規職員は初回ログイン時にパスワードの変更を求められます。
5. **グループ・委員会**、**施設・備品**、**申請書の設定**（様式と承認経路）を必要に応じて編集します。
6. 職員に URL と職員ID（または職員番号）、初期パスワードを伝えます。

メール通知・バックアップの設定は [operations.md](operations.md) を参照してください。
