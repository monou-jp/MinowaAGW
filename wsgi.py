# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
常駐（WSGI）用エントリポイント — 院内サーバ向け

  pip install -r requirements.txt
  python wsgi.py                                   # http://127.0.0.1:8080/ （この PC からのみ）
  HOST=0.0.0.0 python wsgi.py                      # 他の PC からもアクセスできるようにする
  waitress-serve --listen=0.0.0.0:8080 --threads=8 wsgi:application

環境変数: HOST（既定 127.0.0.1）/ PORT（既定 8080）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import config, create_app  # noqa: E402

application = create_app()

if __name__ == '__main__':
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '8080'))
    try:
        from waitress import serve
    except ImportError:
        import bottle
        print('Minowa AGW: http://{}:{}/  （waitress 未導入のため開発用サーバで起動）'.format(host, port))
        bottle.run(application, host=host, port=port)
    else:
        print('Minowa AGW: http://{}:{}/'.format(host, port))
        # 添付ファイル（複数）を含むリクエストの上限
        serve(application, host=host, port=port, threads=8,
              max_request_body_size=(config.UPLOAD_MAX_MB * 8 + 5) * 1024 * 1024)
