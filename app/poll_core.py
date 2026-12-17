# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
バッジ件数の集計（標準ライブラリ sqlite3 のみ）。
CGI環境では poll.py からこのモジュールだけを読み込み、Bottle/Peewee/Jinja2 を起動せずに応答する。
"""

SQL = {
    'msg': "SELECT COUNT(*) FROM message_recipient WHERE user_id=? AND read_at IS NULL AND deleted=0",
    'notice': "SELECT COUNT(*) FROM notice_recipient WHERE user_id=? AND read_at IS NULL",
    'confirm': ("SELECT COUNT(*) FROM notice_recipient nr JOIN notice n ON n.id=nr.notice_id "
                "WHERE nr.user_id=? AND nr.confirmed_at IS NULL AND n.require_confirm=1"),
    'chat': ("SELECT COUNT(*) FROM chat_member cm JOIN chat_room r ON r.id=cm.room_id "
             "WHERE cm.user_id=? AND r.last_post_id>cm.last_read_id"),
    'wf': "SELECT COUNT(*) FROM wf_step WHERE approver_id=? AND status='pending'",
    'survey': ("SELECT COUNT(*) FROM survey_recipient sr JOIN survey s ON s.id=sr.survey_id "
               "WHERE sr.user_id=? AND sr.responded_at IS NULL AND s.status='open'"),
    'notif': "SELECT COUNT(*) FROM notification WHERE user_id=? AND read_at IS NULL",
}


def counts(conn, uid):
    out = {}
    for k, sql in SQL.items():
        out[k] = conn.execute(sql, (uid,)).fetchone()[0]
    return out


def latest_notification(conn, uid):
    row = conn.execute("SELECT id, title, url FROM notification WHERE user_id=? AND read_at IS NULL "
                       "ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    return {'id': row[0], 'title': row[1], 'url': row[2]} if row else None


def dir_version(conn):
    row = conn.execute("SELECT value FROM setting WHERE key='dir_version'").fetchone()
    return row[0] if row else '1'


def poll_payload(conn, uid):
    return {'ok': True, 'counts': counts(conn, uid), 'latest': latest_notification(conn, uid),
            'dv': dir_version(conn)}
