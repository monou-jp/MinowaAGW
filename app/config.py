# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
アプリケーション設定

優先順位: 環境変数 (AGW_*) > data/settings.ini > 既定値
院内サーバでは data/settings.ini を編集して運用します。
"""
import os
import configparser
import secrets

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get('AGW_DATA_DIR') or os.path.join(BASE_DIR, 'data')
TEMPLATE_DIR = os.path.join(BASE_DIR, 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'static')

APP_NAME = 'Minowa AGW'
APP_VERSION = '3.1.0'
# AGPL 第13条: ネットワーク越しに利用させる場合、利用者がソースコードを入手できるようにする。
# 改変して運用する場合は、改変後のソースの公開先 URL に変更すること（settings.ini の source_url）。
DEFAULT_SOURCE_URL = 'https://github.com/monou-jp/MinowaAGW'

_ini = configparser.ConfigParser()
_ini.read(os.path.join(DATA_DIR, 'settings.ini'), encoding='utf-8')


def _get(key, default=None, section='app'):
    env = os.environ.get('AGW_' + key.upper())
    if env is not None:
        return env
    if _ini.has_option(section, key):
        return _ini.get(section, key)
    return default


def _bool(v):
    return str(v).strip().lower() in ('1', 'true', 'yes', 'on')


# 動作モード -------------------------------------------------------------
# DEMO_MODE: 公開デモ用。データ定期リセット・アップロード/メール無効・デモ用ログイン表示
DEMO_MODE = _bool(_get('demo_mode', 'false'))
DEMO_RESET_MINUTES = int(_get('demo_reset_minutes', '60'))
# CGI動作か（index.py が CGI として起動されたときに True にされる）
IS_CGI = 'GATEWAY_INTERFACE' in os.environ

# 組織 ------------------------------------------------------------------
ORG_NAME = _get('org_name', 'サンプル総合病院')

# DB -------------------------------------------------------------------
DB_PATH = _get('db_path', os.path.join(DATA_DIR, 'agw.db'))
# 共有サーバ(NFS等)で WAL が使えない場合は DELETE に
DB_JOURNAL_MODE = _get('db_journal_mode', 'WAL')

# セキュリティ ----------------------------------------------------------
SECURE_COOKIE = _bool(_get('secure_cookie', 'false'))
SESSION_HOURS = int(_get('session_hours', '12'))          # 無操作でのログアウト時間
LOGIN_MAX_FAILURES = int(_get('login_max_failures', '5'))
LOGIN_LOCK_MINUTES = int(_get('login_lock_minutes', '15'))
PASSWORD_MIN_LENGTH = int(_get('password_min_length', '8'))
# リバースプロキシ配下で X-Forwarded-For を操作ログのIPに使う場合のみ true（直接公開時は偽装されるため false）
TRUST_PROXY = _bool(_get('trust_proxy', 'false'))


def _secret_key():
    k = _get('secret_key')
    if k:
        return k
    path = os.path.join(DATA_DIR, 'secret.key')
    try:
        with open(path, 'r') as f:
            k = f.read().strip()
            if k:
                return k
    except IOError:
        pass
    k = secrets.token_hex(32)
    os.makedirs(DATA_DIR, exist_ok=True)
    old = os.umask(0o077)
    try:
        with open(path, 'w') as f:
            f.write(k)
    finally:
        os.umask(old)
    return k


SECRET_KEY = _secret_key()

# 添付ファイル -----------------------------------------------------------
UPLOAD_DIR = _get('upload_dir', os.path.join(DATA_DIR, 'uploads'))
UPLOAD_MAX_MB = int(_get('upload_max_mb', '20'))
UPLOAD_ENABLED = not DEMO_MODE

# ポーリング間隔(秒)。CGIでは1回ごとにPythonが起動するため長めにする
POLL_SECONDS = int(_get('poll_seconds', '120' if IS_CGI or DEMO_MODE else '45'))
CHAT_POLL_SECONDS = int(_get('chat_poll_seconds', '10' if IS_CGI or DEMO_MODE else '4'))

# メール通知（SMTP未設定なら送信しない） -----------------------------------
SMTP_HOST = _get('smtp_host', '', 'mail')
SMTP_PORT = int(_get('smtp_port', '587', 'mail'))
SMTP_USER = _get('smtp_user', '', 'mail')
SMTP_PASSWORD = _get('smtp_password', '', 'mail')
SMTP_FROM = _get('smtp_from', '', 'mail')
SMTP_STARTTLS = _bool(_get('smtp_starttls', 'true', 'mail'))
MAIL_ENABLED = bool(SMTP_HOST and SMTP_FROM) and not DEMO_MODE
BASE_URL = _get('base_url', '')
SOURCE_URL = _get('source_url', DEFAULT_SOURCE_URL)
