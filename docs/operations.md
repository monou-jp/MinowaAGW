# 運用ガイド

導入手順は [install.md](install.md) を参照してください。

- [設定](#設定)
- [管理コマンド](#管理コマンド)
- [バックアップと復元](#バックアップと復元)
- [メール通知（任意）](#メール通知任意)
- [アップデート](#アップデート)
- [セキュリティ](#セキュリティ)
- [AGPL について（改変して運用する場合）](#agpl-について改変して運用する場合)
- [公開デモサイトの作り方](#公開デモサイトの作り方)
- [トラブルシューティング](#トラブルシューティング)

## 設定

設定は **`data/settings.ini`** で行います（ひな形: ルートの `settings.ini.sample`）。
環境変数 `AGW_<設定名を大文字に>`（例: `AGW_SECURE_COOKIE=true`）でも上書きでき、**環境変数が優先**されます。
設定を変えたあとは、アプリを再起動してください（CGI は再起動不要）。

### `[app]`

| 設定名 | 既定値 | 説明 |
|---|---|---|
| `org_name` | サンプル総合病院 | 画面に表示する組織名 |
| `secure_cookie` | false | **HTTPS で運用する場合は true**（Cookie に Secure 属性、HSTS ヘッダを付与） |
| `session_hours` | 12 | 無操作でログアウトするまでの時間 |
| `login_max_failures` | 5 | この回数連続でログインに失敗するとロック |
| `login_lock_minutes` | 15 | ロックする時間（管理者は管理画面から解除できます） |
| `password_min_length` | 8 | パスワードの最小文字数（英字と数字の組み合わせを必須にしています） |
| `upload_max_mb` | 20 | 添付ファイル 1 件の上限（MB） |
| `poll_seconds` | 45（CGI 120） | 未読件数の確認間隔（秒） |
| `chat_poll_seconds` | 4（CGI 10） | チャットの更新間隔（秒） |
| `db_journal_mode` | WAL | SQLite のジャーナルモード。共用サーバ等で WAL が使えない場合は `DELETE` |
| `base_url` | （空） | メール通知に載せる URL（例: `https://agw.example-hospital.local`） |
| `source_url` | GitHub のリポジトリ | ソースコードの公開先（画面にリンク表示）。[AGPL](#agpl-について改変して運用する場合) 参照 |
| `trust_proxy` | false | リバースプロキシの `X-Forwarded-For` を操作ログのIPに使う（プロキシ経由でしか到達できない構成のみ true） |
| `demo_mode` | false | 公開デモ用モード（[後述](#公開デモサイトの作り方)） |
| `demo_reset_minutes` | 60 | デモモードでデータを初期状態に戻す間隔（分） |

上級者向け（環境変数または `settings.ini` の `[app]`）:

| 設定名 | 説明 |
|---|---|
| `AGW_DATA_DIR`（環境変数のみ） | データフォルダの場所（既定: アプリ直下の `data/`。`settings.ini` もここから読みます） |
| `db_path` | SQLite ファイルのパス（既定: `data/agw.db`） |
| `upload_dir` | 添付ファイルの保存先（既定: `data/uploads/`） |
| `secret_key` | セッション署名用の秘密鍵。通常は未設定で、`data/secret.key` に自動生成されます |
| `AGW_INITIAL_ADMIN_PASSWORD`（環境変数のみ） | 初回起動時に作る `admin` のパスワードを指定（未指定ならランダム生成） |
| `HOST` / `PORT`（環境変数のみ、`wsgi.py`） | 待ち受けアドレス（既定 `127.0.0.1`）とポート（既定 `8080`） |

### `[mail]`

| 設定名 | 既定値 | 説明 |
|---|---|---|
| `smtp_host` / `smtp_from` | （空） | 両方を設定するとメール通知が有効になります |
| `smtp_port` | 587 | |
| `smtp_user` / `smtp_password` | （空） | SMTP 認証が必要な場合 |
| `smtp_starttls` | true | STARTTLS を使う |

SMTP パスワードを `settings.ini` に書きたくない場合は、環境変数 `AGW_SMTP_PASSWORD` で渡してください。

### 画面から変える設定

- **個人設定**（右上のユーザーメニュー）: 連絡先、メール通知の受け取り、スケジュールの既定表示、ホームの部署
- **システム管理**: 職員・部署・役職・グループ（委員会）・施設・申請書様式と承認経路・操作ログ

## 管理コマンド

アプリのフォルダで実行します（仮想環境を使っている場合は有効化してから）。

| コマンド | 用途 |
|---|---|
| `python wsgi.py` | 常駐サーバを起動（waitress。未導入なら Bottle の開発用サーバ） |
| `python index.py` | 開発用サーバを起動（自動リロード。本番では使わない） |
| `python scripts/create_admin.py <職員ID>` | 管理者を作成、または既存職員を管理者にしてパスワードを再設定（対話入力） |
| `python scripts/backup.py [保存先] [世代数]` | データベースのバックアップ（稼働中でも安全） |
| `python scripts/send_notifications.py` | 未読通知のメール送信（cron 等で定期実行） |
| `python scripts/seed_demo.py [--force] [--seed]` | **試用・デモ専用**。デモデータを作成（`--force` で既存 DB を削除） |

## バックアップと復元

### バックアップ

```bash
python scripts/backup.py /backup/agw 14     # data/agw.db を /backup/agw に保存し、14 世代を保持
```

SQLite のオンラインバックアップ機能を使うため、稼働中でも整合性のあるコピーが取れます。
cron の例（毎日 2 時）:

```
0 2 * * * cd /opt/minowa-agw && .venv/bin/python scripts/backup.py /backup/agw 14
```

Windows はタスクスケジューラで同じコマンドを登録してください。

**データベース以外も必ずバックアップしてください。**

| 対象 | 内容 |
|---|---|
| `data/uploads/` | 添付ファイル。フォルダごとコピー |
| `data/settings.ini` | 設定 |
| `data/secret.key` | セッション署名鍵（失うと全員がログアウトされるだけで、復元自体はできます） |

バックアップには個人情報（職員情報・メッセージ・申請内容）が含まれます。保管先のアクセス権限を絞り、暗号化してください。

### 復元

1. アプリを停止する（CGI の場合は `.htaccess` で一時的にアクセスを止める）
2. `data/agw.db` を退避し、バックアップの `agw-YYYYmmdd-HHMMSS.db` を `data/agw.db` としてコピー
3. `data/agw.db-wal` と `data/agw.db-shm` が残っていれば削除する
4. `data/uploads/` をバックアップから戻す
5. アプリを起動して、ログインとデータを確認する

## メール通知（任意）

`[mail]` を設定し、cron / タスクスケジューラで 10 分ごとに実行します。
個人設定で「メールでも受け取る」をオンにした職員にだけ、未読通知を 1 通にまとめて送ります（画面の応答は遅くなりません）。

```
*/10 * * * * cd /opt/minowa-agw && .venv/bin/python scripts/send_notifications.py
```

職員のメールアドレスは、本人が個人設定で登録するか、管理者が職員管理・CSV で登録します。
形式が正しくないアドレスは保存されません。

## アップデート

```bash
cd /opt/minowa-agw
python scripts/backup.py /backup/agw 14        # 1. 必ずバックアップ
git pull                                       # 2. 新しいバージョンを取得（ZIP の場合は data/ 以外を上書き）
.venv/bin/pip install -r requirements.txt      # 3. ライブラリを更新
sudo systemctl restart minowa-agw              # 4. 再起動（CGI は不要）
```

- データベースの構造は、バージョンが変わった最初のアクセス時に **自動で更新** されます（テーブル・カラムの追加のみ。
  既存のカラムの削除・型変更は行いません）。
- `data/` の中身（DB・添付・設定）は上書きしないでください。ZIP で更新する場合は `data/` 以外を置き換えます。
- 変更内容は [CHANGELOG.md](../CHANGELOG.md) を確認してください。

## セキュリティ

Minowa AGW は **院内 LAN（閉域網）での利用を前提** にしています。

### 導入時のチェックリスト

- [ ] 初期管理者 `admin` のパスワードを変更した（変更すると `data/initial_admin_password.txt` は自動削除されます。残っていないか確認）
- [ ] **試用用のデモデータ（`seed_demo.py`）を本番の `data/` に入れていない**（パスワード `demo1234` のアカウントが公開されています）
- [ ] HTTPS で運用している場合 `secure_cookie = true`
- [ ] `data/` が Web から取得できないことを確認した
  - WSGI: アプリのポートからは `data/` を配信しない設計ですが、リバースプロキシで `/data/` をアプリ以外に向けていないか確認
  - CGI: `https://（サイト）/data/settings.ini` や `/data/agw.db` が **403** になること
- [ ] `data/` のアクセス権限を、アプリを実行するユーザーのみにした（Linux の場合 `chmod 700 data`）
- [ ] ファイアウォールで、院内ネットワーク以外から到達できないようにした（外部公開する場合は VPN / IP 制限 + HTTPS を併用）
- [ ] バックアップを取り、復元手順を一度試した（バックアップは暗号化して保管）
- [ ] リバースプロキシ配下の場合、`trust_proxy = true` は「プロキシ経由でしか到達できない」ときだけ
- [ ] `wsgi.py` を `HOST=0.0.0.0` で起動する場合は、前段に HTTPS のプロキシを置く（アプリ単体は HTTP のみ）

### 仕様として知っておくこと

- **ログイン失敗のロックはアカウント単位** です。第三者が他人の職員IDで失敗を繰り返してロックさせることができるため、
  外部から到達できる環境では、IP 制限・VPN で攻撃経路を絞ってください。ロックは管理者が解除できます。
- システム管理者（`admin` 権限）は、職員情報・操作ログ・文書・申請（添付を含む）・通達を閲覧できます。
  メッセージ本文は、画面上では送信者と宛先以外（管理者を含む）は閲覧できませんが、サーバやバックアップ（SQLite ファイル）に
  アクセスできる人は読めます。管理者権限・サーバへのアクセス権は最小限の人に付与してください。
- 匿名アンケートは、回答者を画面上では特定できませんが、回答日時と配信先が少人数の場合は推測できてしまうことがあります。
- 操作ログは `data/agw.db` の `audit_log` テーブルに記録されます。管理画面から CSV で出力できます。
  アプリのログ（`data/app.log`）は自動でローテーションされないので、logrotate 等で管理してください。
- 秘密鍵（`data/secret.key`）を入れ替えると、全員がログアウトされます。漏えいが疑われる場合は、
  ファイルを削除（または `secret_key` を変更）して再起動してください。

### 脆弱性を見つけたら

[SECURITY.md](../SECURITY.md) の手順で、公開の Issue ではなく非公開で報告してください。

## AGPL について（改変して運用する場合）

Minowa AGW は AGPL-3.0-or-later で公開されています（[LICENSING.md](../LICENSING.md)）。

- **そのまま使うだけ** なら追加の手続きは不要です。
- **改変して院内などでネットワーク越しに使わせる** 場合は、その利用者に改変後のソースコードを提供する必要があります。
  画面には `source_url` へのリンク（ログイン画面・ユーザーメニュー・管理画面・製品紹介ページ）が出るので、
  **改変後のソースを公開している URL に `source_url` を変更** してください。
- ソースを公開せずに改変版を運用したい場合は、有償の商用ライセンスをご検討ください（[monou.jp](https://monou.jp/)）。

## 公開デモサイトの作り方

試用や紹介用に、誰でもワンクリックでログインできるデモサイトを作れます。
デモモードでは次のように動作します。

- ログイン画面にデモアカウント（看護師・師長・看護部長・事務長・システム管理者・院長）のボタンを表示
- 一定時間ごとにデータを初期状態へ戻し、日付も自動でずらす（いつ見ても「今週の予定」が入った状態）
- ファイル添付・メール送信は無効。デモアカウントのパスワード変更も不可
- 未ログインで `/` にアクセスすると製品紹介ページ（`/info`）を表示

```ini
[app]
demo_mode = true
demo_reset_minutes = 60
secure_cookie = true
; CGI（共用サーバ）の場合は次も
; db_journal_mode = DELETE
; poll_seconds = 120
; chat_poll_seconds = 10
```

```bash
python scripts/seed_demo.py --seed      # data/agw.db と、リセット元の data/demo_seed.db を作成
```

> ⚠️ デモサイトには**実在の個人情報を入れないでください**。インターネットに公開する場合は、
> 本番の院内システムとは別のサーバ・別のドメインで運用してください。

## トラブルシューティング

| 症状 | 確認すること |
|---|---|
| CGI で 500 Internal Server Error | `index.py` / `poll.py` の 1 行目の Python のパス、パーミッション 755、**改行コードが LF** か（CRLF だと失敗します）。Apache のエラーログ、`data/app.log` を確認 |
| CGI で 403 Forbidden | `.htaccess` が有効か（`AllowOverride` が `FileInfo Options` 以上か）。`mod_rewrite` が使えるか |
| 起動直後から表示が崩れる・古い画面が出る | ブラウザのキャッシュを更新（Ctrl+F5）。静的ファイルは `?v=バージョン` 付きで長期キャッシュされます |
| `database is locked` | `db_journal_mode = DELETE` にする（NFS・共用サーバ）。バックアップ中でないか確認 |
| `attempt to write a readonly database` | `data/` とその中のファイルを、アプリの実行ユーザーが書き込めるようにする |
| 「画面の有効期限が切れました」が頻発 | Cookie が保存されていない。HTTPS 運用なのに `secure_cookie = false` / HTTP で `secure_cookie = true`、プロキシが Cookie を落としていないか、`data/secret.key` が毎回変わっていないか（複数サーバ構成では `secret_key` を固定） |
| 添付ファイルがアップロードできない | `upload_max_mb`、リバースプロキシの上限（nginx: `client_max_body_size`）、`data/uploads/` の書き込み権限。デモモードでは添付は無効 |
| 申請しようとすると「承認者が見つかりません」 | 申請者の部署の **責任者** が未設定（システム管理 → 部署管理）。汎用稟議は承認者を申請者が選べます |
| 職員がロックされた | システム管理 → 職員管理 → 該当職員 →「ロック解除」。パスワードを忘れた場合は「パスワードリセット」で仮パスワードを発行 |
| 管理者がログインできない | `python scripts/create_admin.py admin`（対話入力で再設定。ロックも解除されます） |
| 通知メールが届かない | `[mail]` の `smtp_host` と `smtp_from`、`scripts/send_notifications.py` の定期実行、職員が個人設定で「メールでも受け取る」をオンにしているか、メールアドレスが登録されているか |
| 操作ログのIPが常にプロキシのアドレスになる | リバースプロキシ配下なら `trust_proxy = true`（前提条件は上記を参照） |

解決しない場合は、バージョン・動作方式（WSGI / CGI）・エラーログ（個人情報を除く）を添えて
[Issue](https://github.com/monou-jp/MinowaAGW/issues) にお知らせください。
