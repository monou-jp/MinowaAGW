# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""Minowa AGW アプリケーションパッケージ"""

_app = None


def create_app():
    """Bottleアプリを生成（初回のみ）。index.py(CGI) と wsgi.py(常駐) の両方から呼ばれる"""
    global _app
    if _app is not None:
        return _app
    import logging
    import os
    from . import config
    from .models import init_db, db, create_tables

    os.makedirs(config.DATA_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
        filename=os.path.join(config.DATA_DIR, 'app.log'),
    )

    if config.DEMO_MODE:
        from . import demo
        demo.maybe_reset()

    db_existed = os.path.exists(config.DB_PATH)
    init_db()
    db.connect(reuse_if_open=True)
    # スキーマ作成はバージョンが変わったときだけ（CGIで毎回走らせない）
    marker = os.path.join(config.DATA_DIR, '.schema_version')
    try:
        with open(marker) as f:
            ok = f.read().strip() == config.APP_VERSION and db_existed
    except IOError:
        ok = False
    if not ok:
        create_tables()
        from .bootstrap import ensure_initial_data
        ensure_initial_data()
        with open(marker, 'w') as f:
            f.write(config.APP_VERSION)
    db.close()

    from .web import app, jinja
    from . import presence
    from . import constants
    jinja.globals.update(presence_label=presence.label, presence_statuses=list(presence.STATUSES.items()),
                         EVENT_CATEGORIES=constants.EVENT_CATEGORIES, NOTICE_CATEGORIES=constants.NOTICE_CATEGORIES)

    # ルート登録（import 時にデコレータで登録される）
    from .routes import (core, auth, home, schedule, facility, presence as presence_routes,  # noqa: F401
                         message, notice, chat, workflow, docs, survey, directory, admin)
    _app = app
    return app
