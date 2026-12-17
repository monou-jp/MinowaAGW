# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
認証・セッション・CSRF（標準ライブラリのみで実装。軽量ポーリング用 poll.py からも利用）

セッションは署名付きCookie（HMAC-SHA256）。中身は ユーザーID / セッション版数 / 発行時刻 / CSRF。
サーバ側では毎リクエスト User を1件だけ読み、is_active と session_version を照合するため、
「強制ログアウト」「パスワード変更で他端末を無効化」が可能。
"""
import base64
import hashlib
import hmac
import json
import secrets
import time

PBKDF2_ITERATIONS = 260000
COOKIE_NAME = 'agw_s'


# ---------------------------------------------------------------- パスワード
def hash_password(password, iterations=PBKDF2_ITERATIONS):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('ascii'), iterations)
    return 'pbkdf2_sha256${}${}${}'.format(iterations, salt, dk.hex())


def verify_password(password, stored):
    try:
        algo, iters, salt, digest = stored.split('$')
        if algo != 'pbkdf2_sha256':
            return False
        dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('ascii'), int(iters))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


# ---------------------------------------------------------------- 署名
def _b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode('ascii')


def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def sign(data, key):
    payload = _b64e(json.dumps(data, separators=(',', ':')).encode('utf-8'))
    mac = hmac.new(key.encode('utf-8'), payload.encode('ascii'), hashlib.sha256).digest()
    return payload + '.' + _b64e(mac)


def unsign(token, key, max_age=None):
    if not token or '.' not in token:
        return None
    payload, mac = token.rsplit('.', 1)
    expect = _b64e(hmac.new(key.encode('utf-8'), payload.encode('ascii'), hashlib.sha256).digest())
    if not hmac.compare_digest(expect, mac):
        return None
    try:
        data = json.loads(_b64d(payload).decode('utf-8'))
    except ValueError:
        return None
    if max_age is not None and time.time() - data.get('t', 0) > max_age:
        return None
    return data


def new_session(user_id, session_version):
    return {'u': user_id, 'v': session_version, 't': int(time.time()), 'c': secrets.token_urlsafe(24)}


def parse_cookie_header(header, name=COOKIE_NAME):
    if not header:
        return None
    for part in header.split(';'):
        k, _, v = part.strip().partition('=')
        if k == name:
            return v.strip('"')
    return None
