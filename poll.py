#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
バッジ件数の軽量エンドポイント（CGI専用）

共用サーバのCGIでは1リクエストごとにPythonが起動するため、
Bottle・Peewee・Jinja2 を読み込まず標準ライブラリだけで応答する。
.htaccess で /api/poll をこのファイルに振り分けている。
"""
import json
import os
import sqlite3
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from app import config, security          # noqa: E402  （app/__init__ は重い import をしない）
from app.poll_core import poll_payload    # noqa: E402


def out(status, data):
    body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    sys.stdout.write('Status: {}\r\nContent-Type: application/json; charset=utf-8\r\n'
                     'Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n'
                     'Content-Length: {}\r\n\r\n'.format(status, len(body)))
    sys.stdout.flush()
    sys.stdout.buffer.write(body)


def main():
    if config.DEMO_MODE:
        from app import demo
        demo.maybe_reset()
    raw = security.parse_cookie_header(os.environ.get('HTTP_COOKIE', ''))
    data = security.unsign(raw, config.SECRET_KEY, max_age=config.SESSION_HOURS * 3600)
    if not data or not data.get('u'):
        return out('401 Unauthorized', {'ok': False, 'error': 'ログインが必要です。'})
    conn = sqlite3.connect(config.DB_PATH, timeout=5)
    try:
        row = conn.execute('SELECT is_active, session_version FROM user WHERE id=?', (data['u'],)).fetchone()
        if not row or not row[0] or row[1] != data.get('v'):
            return out('401 Unauthorized', {'ok': False, 'error': 'ログインが必要です。'})
        out('200 OK', poll_payload(conn, data['u']))
    finally:
        conn.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # pragma: no cover
        out('500 Internal Server Error', {'ok': False, 'error': 'server error'})
