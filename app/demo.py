# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
デモモード: 一定時間ごとに data/demo_seed.db を本番DBへ上書きコピーして初期状態に戻す。
CGIでも動くよう、リクエスト時にファイルの更新時刻だけを見て判定する（数十µs）。
"""
import os
import shutil
import time

from . import config

SEED_PATH = os.path.join(config.DATA_DIR, 'demo_seed.db')
STAMP_PATH = os.path.join(config.DATA_DIR, '.demo_reset')
LOCK_PATH = os.path.join(config.DATA_DIR, '.demo_lock')


def next_reset_at():
    try:
        return os.path.getmtime(STAMP_PATH) + config.DEMO_RESET_MINUTES * 60
    except OSError:
        return 0


def maybe_reset(force=False):
    if not os.path.exists(SEED_PATH):
        return False
    if not force and time.time() < next_reset_at():
        return False
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        # 他プロセスがリセット中。古いロック（60秒超）は破棄
        try:
            if time.time() - os.path.getmtime(LOCK_PATH) > 60:
                os.remove(LOCK_PATH)
        except OSError:
            pass
        return False
    try:
        tmp = config.DB_PATH + '.tmp'
        shutil.copyfile(SEED_PATH, tmp)
        for ext in ('-wal', '-shm'):
            try:
                os.remove(config.DB_PATH + ext)
            except OSError:
                pass
        os.replace(tmp, config.DB_PATH)
        with open(STAMP_PATH, 'w') as f:
            f.write(str(time.time()))
        _shift_dates()
        return True
    finally:
        os.close(fd)
        try:
            os.remove(LOCK_PATH)
        except OSError:
            pass


def _shift_dates():
    """シード作成日からの経過日数だけ日付をずらし、いつ見ても「今週の予定」が入っている状態にする"""
    import sqlite3
    import datetime
    conn = sqlite3.connect(config.DB_PATH)
    try:
        row = conn.execute("SELECT value FROM setting WHERE key='seed_date'").fetchone()
        if not row:
            return
        seed = datetime.datetime.strptime(row[0], '%Y-%m-%d').date()
        days = (datetime.date.today() - seed).days
        if days == 0:
            return
        mod = "'{:+d} days'".format(days)
        stmts = [
            "UPDATE event SET start=datetime(start,{0}), end=datetime(end,{0}), created_at=datetime(created_at,{0}), updated_at=datetime(updated_at,{0})",
            "UPDATE message SET created_at=datetime(created_at,{0})",
            "UPDATE message_recipient SET read_at=datetime(read_at,{0}) WHERE read_at IS NOT NULL",
            "UPDATE notice SET created_at=datetime(created_at,{0}), updated_at=datetime(updated_at,{0}), due_date=date(due_date,{0})",
            "UPDATE notice_recipient SET read_at=datetime(read_at,{0}) WHERE read_at IS NOT NULL",
            "UPDATE notice_recipient SET confirmed_at=datetime(confirmed_at,{0}) WHERE confirmed_at IS NOT NULL",
            "UPDATE notice_comment SET created_at=datetime(created_at,{0})",
            "UPDATE chat_post SET created_at=datetime(created_at,{0})",
            "UPDATE chat_room SET last_post_at=datetime(last_post_at,{0}) WHERE last_post_at IS NOT NULL",
            "UPDATE wf_request SET created_at=datetime(created_at,{0}), updated_at=datetime(updated_at,{0}), finished_at=datetime(finished_at,{0})",
            "UPDATE wf_step SET acted_at=datetime(acted_at,{0}) WHERE acted_at IS NOT NULL",
            "UPDATE document SET updated_at=datetime(updated_at,{0}), created_at=datetime(created_at,{0})",
            "UPDATE doc_version SET uploaded_at=datetime(uploaded_at,{0})",
            "UPDATE survey SET created_at=datetime(created_at,{0}), deadline=date(deadline,{0})",
            "UPDATE survey_recipient SET responded_at=datetime(responded_at,{0}) WHERE responded_at IS NOT NULL",
            "UPDATE survey_response SET created_at=datetime(created_at,{0})",
            "UPDATE notification SET created_at=datetime(created_at,{0})",
            "UPDATE audit_log SET created_at=datetime(created_at,{0})",
            "UPDATE user SET p_updated=datetime(p_updated,{0}) WHERE p_updated IS NOT NULL",
        ]
        for s in stmts:
            conn.execute(s.format(mod))
        conn.execute("UPDATE setting SET value=? WHERE key='seed_date'", (datetime.date.today().isoformat(),))
        conn.commit()
    finally:
        conn.close()
