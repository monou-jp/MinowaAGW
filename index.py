#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
CGI用エントリポイント（Xserver・さくら等の共用サーバ向け）

.htaccess により全リクエストがこのファイルに渡されます。
1行目のPythonのパスはサーバに合わせて変更してください（例: #!/usr/bin/python3.9）。
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
for p in (os.path.join(BASE, 'lib'),):   # pip install --target=lib でライブラリを同梱する場合
    if os.path.isdir(p):
        sys.path.insert(0, p)

if __name__ == '__main__' and 'GATEWAY_INTERFACE' not in os.environ:
    # 開発用: python index.py → http://localhost:8080/
    from app import create_app
    import bottle
    bottle.run(create_app(), host='127.0.0.1', port=int(os.environ.get('PORT', '8080')), debug=True, reloader=True)
else:
    import wsgiref.handlers
    from app import create_app
    wsgiref.handlers.CGIHandler().run(create_app())
