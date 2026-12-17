# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""在席・行き先ボード"""
import datetime
import json

from bottle import request, abort

from ..web import app, render, current_user, json_response, fget, query_int
from ..models import User
from .. import presence as P


def presence_rows():
    """[[uid, status, note, until, 更新時刻(HH:MM or M/D)]] のコンパクト形式"""
    today = datetime.date.today()
    rows = []
    for u in User.select(User.id, User.p_status, User.p_note, User.p_until, User.p_updated).where(User.is_active == True).tuples():
        upd = u[4]
        s = ''
        if upd:
            s = upd.strftime('%H:%M') if upd.date() == today else '{}/{}'.format(upd.month, upd.day)
        rows.append([u[0], u[1], u[2], u[3], s])
    return rows


@app.get('/presence')
def board():
    u = current_user()
    dept = query_int('dept') or (u.prefs or {}).get('home_dept') or u.department_id or 0
    return render('presence.html', title='在席・行き先', data={
        'rows': presence_rows(), 'statuses': list(P.STATUSES.items()), 'dept': int(dept or 0),
        'canEdit': u.is_admin})


@app.get('/api/presence')
def api_presence_all():
    return json_response({'ok': True, 'rows': presence_rows()})


@app.post('/api/presence')
def api_presence_set():
    me = current_user()
    target = me
    uid = request.forms.get('uid')
    if uid and uid.isdigit() and int(uid) != me.id:
        if not me.is_admin:
            abort(403)
        target = User.get_or_none(User.id == int(uid))
        if not target:
            abort(404)
    status = request.forms.get('status')
    if status:
        if status not in P.STATUSES:
            return json_response({'ok': False, 'error': '不正な状態です'}, 400)
        target.p_status = status
        if status in ('in', 'off'):
            target.p_note = ''
            target.p_until = ''
    if request.forms.get('note') is not None:
        target.p_note = fget('note')[:60]
    if request.forms.get('until') is not None:
        target.p_until = fget('until')[:20]
    target.p_updated = datetime.datetime.now()
    target.save()
    return json_response({'ok': True, 'status': target.p_status, 'label': P.label(target.p_status),
                          'note': target.p_note, 'until': target.p_until, 'uid': target.id})
