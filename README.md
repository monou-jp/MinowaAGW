# Minowa AGW — 医療機関向けグループウェア

[![CI](https://github.com/monou-jp/MinowaAGW/actions/workflows/ci.yml/badge.svg)](https://github.com/monou-jp/MinowaAGW/actions/workflows/ci.yml)
[![License: AGPL v3+](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](LICENSE)

通達の確認管理・在席ボード・申請承認・文書管理などをまとめた、院内サーバで動く軽量グループウェアです。
小規模クリニックから 250 名規模の病院まで、1 台のサーバ（SQLite）で運用できます。
Python / Bottle / Peewee / Jinja2 だけで動き、**外部 CDN・外部サービスを使いません**（閉域網で動作）。
常駐サーバ（WSGI）でも、レンタルサーバの CGI でも動きます。

<p>
  <img src="static/info/home.jpg" alt="ホーム画面" width="49%">
  <img src="static/info/notice.jpg" alt="通達・回覧" width="49%">
</p>
<p>
  <img src="static/info/presence.jpg" alt="在席・行き先ボード" width="49%">
  <img src="static/info/workflow.jpg" alt="申請・承認" width="49%">
</p>

（画面はすべてデモデータ＝架空の病院・職員です）

## 機能

| 区分 | 機能 |
|---|---|
| ホーム | 今日・明日の予定、要確認の通達、承認待ち、未読メッセージ、回答待ちアンケート |
| スケジュール | 日／週／月表示、**部署・委員会・個別指定の週間予定表**、参加者全員の空き時間検索、繰り返し予定、非公開予定、祝日表示 |
| 施設・備品予約 | タイムライン表示（空き枠クリックで予約）、重複予約の防止、施設ごとの2週間表示 |
| 在席・行き先 | 在席／病棟／会議／外出／休憩／出張／当直／休暇／帰宅、行き先・戻り時刻、部署・状態で絞り込み、管理者の代理更新 |
| 通達・回覧 | 部署・委員会・個人宛て、**確認必須＋部署別確認率＋未確認者への再通知**、CSV出力、コメント、固定表示、重要フラグ |
| メッセージ | スレッド返信・全員返信・転送、送信者側の既読確認、スター、一括既読、検索、添付 |
| チャット | 1対1・グループ、差分ポーリング、編集・削除 |
| 申請・承認 | 休暇／時間外／物品購入／出張研修／**インシデント報告**／汎用稟議、所属長→部門長の自動経路、承認・差戻し・却下・再申請・取下げ、CSV出力、様式と経路の編集画面 |
| 文書管理 | フォルダ階層、閲覧・更新権限（部署／委員会／個人）、版管理、通達での周知 |
| アンケート | 単一／複数選択・5段階・自由記述、匿名回答、締切、部署別回答率、再通知、CSV |
| 職員名簿 | 氏名・ふりがな・職種・内線・PHS・職員番号で検索、部署ツリー、CSV・印刷 |
| 管理 | 職員（CSV一括登録・更新／退職処理／パスワードリセット／強制ログアウト／ロック解除）、部署（責任者＝承認者）、役職、委員会、施設、申請書、操作ログ |

### 大規模組織向けの工夫

- **名簿はブラウザ側で検索**：職員・部署・委員会の一覧を 1 本の JSON（245名で約24KB、圧縮転送時は約8KB）として配信し、
  宛先選択・在席ボード・名簿・検索パレットはすべてブラウザ内で絞り込みます。名簿が変更されない限り再取得は発生しません。
- **表記ゆれを吸収**：カタカナ／ひらがな・全角／半角・空白を正規化。職種は読み（「かんごし」）でも検索可。
- **宛先は部署・委員会単位で指定**：送信時点の所属者に展開。250 名への一斉配信も 1 リクエストで完了。
- **未読件数の確認は 1 タブだけ**：表示中のタブ 1 つだけが問い合わせ、結果を他のタブと共有。
- **CGI でも軽く**：未読件数の確認（`/api/poll`）は標準ライブラリだけの `poll.py` が応答。静的ファイルは Apache が直接返します。
- **画面検索（パレット）**：どの画面でも `/` または `Ctrl+K` で職員・部署・機能を検索して移動。

## クイックスタート（まず手元で試す）

Python 3.9 以上が必要です。

```bash
git clone https://github.com/monou-jp/MinowaAGW.git
cd MinowaAGW
python -m venv .venv
. .venv/bin/activate              # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python scripts/seed_demo.py       # デモデータ（約250名の架空の病院）を作成
python wsgi.py                    # → http://127.0.0.1:8080/
```

ブラウザで <http://127.0.0.1:8080/> を開き、次のデモアカウントでログインします（パスワードはすべて `demo1234`）。

| 職員ID | 役割 |
|---|---|
| `nurse` | 一般職員（看護師） |
| `ward_head` | 師長（承認者） |
| `sysadmin` | システム管理者（管理画面） |

> ⚠️ **デモアカウントは試用専用です。** パスワードが公開されているため、このデータベースを本番に使わないでください。

### 空の状態から始める（本番の第一歩）

`seed_demo.py` を実行せずに `python wsgi.py` を起動すると、初期管理者 `admin` が作成されます。
**パスワードは起動時にランダム生成**され、コンソールと `data/initial_admin_password.txt` に出力されます。
初回ログインでパスワードの変更を求められ、変更するとそのファイルは削除されます。
その後「システム管理」で部署 → 役職 → 職員（CSV 一括登録）の順に登録してください。

詳しい導入手順（Linux / Windows / CGI / リバースプロキシ・HTTPS）は **[docs/install.md](docs/install.md)** を参照してください。

## ドキュメント

| ファイル | 内容 |
|---|---|
| [docs/install.md](docs/install.md) | インストール手順（試用・Linux・Windows・レンタルサーバ CGI・Apache） |
| [docs/operations.md](docs/operations.md) | 設定一覧・バックアップ・アップデート・セキュリティ・公開デモの作り方・トラブルシューティング |
| [CHANGELOG.md](CHANGELOG.md) | 変更履歴 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 開発への参加方法（CLA を含む） |
| [SECURITY.md](SECURITY.md) | 脆弱性の報告方法・セキュリティ設計 |
| [LICENSING.md](LICENSING.md) | ライセンス（AGPL / 商用ライセンス）の説明 |

## セキュリティ

- パスワード：PBKDF2-SHA256（26 万回）、連続失敗でロック、初回／リセット後は変更を強制。固定の既定パスワードなし
- セッション：署名付き HttpOnly Cookie。サーバ側のセッション版数で強制ログアウト・退職者の即時無効化
- 全フォームと API に CSRF トークン、テンプレートは自動エスケープ（XSS 対策）、オープンリダイレクト対策、CSV 数式インジェクション対策
- Content-Security-Policy（外部・インラインスクリプト禁止）、X-Frame-Options、nosniff
- 添付ファイルは権限チェック付きで配信、実行形式・HTML・SVG は登録不可
- 操作ログ（ログイン・失敗・配信・承認・削除など）を記録、CSV 出力

院内 LAN（閉域網）での利用を前提にしています。インターネットに公開する場合は、必ず HTTPS 化し、
VPN や IP 制限を併用してください。脆弱性の報告は [SECURITY.md](SECURITY.md) を参照してください。

## フォルダ構成

```
index.py            CGI用エントリ（python index.py で開発サーバ）
wsgi.py             常駐用エントリ（waitress）
poll.py             CGI用の軽量な未読件数API
app/                アプリ本体（config / models / security / web / directory / routes/*）
templates/          画面テンプレート（Jinja2）
static/             CSS・JS・アイコン（Lucide, ISC License）・製品紹介画像
scripts/            デモデータ作成・バックアップ・メール送信・管理者作成・アイコン生成
data/               DB・添付・設定・秘密鍵（実行時に作成。Git 管理外。Web から直接アクセス不可）
tests/              結合テスト
docs/               ドキュメント
```

## 開発・テスト

```bash
pip install -r requirements-dev.txt
python -m pytest -q          # 認証・CSRF・XSS・権限・各機能のフローなど（一時ディレクトリで実行）
python index.py              # 開発用サーバ（自動リロード）
```

開発への参加方法は [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

## ライセンス

Minowa AGW は **デュアルライセンス** です。

- **オープンソース版**：[GNU Affero General Public License v3.0 以降](LICENSE)（`AGPL-3.0-or-later`）。無償。
  改変したものをネットワーク経由で利用させる場合は、利用者がそのソースコードを入手できるようにする必要があります。
- **商用ライセンス（有償）**：ソースコードの公開を条件としない独自ライセンスも提供しています。
  お問い合わせは [門王（monou.jp）](https://monou.jp/) まで。

詳しくは [LICENSING.md](LICENSING.md) を、同梱している第三者ソフトウェアは [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を参照してください。

Copyright (C) 2026 門王 (monou.jp)

> 本ソフトウェアは無保証です。医療情報を扱う場合は、各施設の情報セキュリティ方針・「医療情報システムの安全管理に関するガイドライン」に
> 照らして、導入前に必ず自施設で評価してください。
