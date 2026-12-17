# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""職員名簿・プロフィール"""
import datetime

from bottle import abort

from ..web import app, render, current_user, query_int
from ..models import User, Event, EventAttendee, Group, GroupMember, Department
from .. import presence as P


@app.get('/directory')
def directory():
    return render('directory/index.html', title='職員名簿', dept=query_int('dept') or 0)


@app.get('/directory/<uid:int>')
def profile(uid):
    u = User.get_or_none(User.id == uid)
    if not u:
        abort(404)
    me = current_user()
    t0 = datetime.datetime.combine(datetime.date.today(), datetime.time())
    t1 = t0 + datetime.timedelta(days=7)
    events = list(Event.select().join(EventAttendee)
                  .where((EventAttendee.user == uid) & (Event.start < t1) & (Event.end > t0))
                  .order_by(Event.start).limit(30))
    groups = list(Group.select().join(GroupMember).where((GroupMember.user == uid) & Group.owner.is_null()))
    path = []
    d = u.department
    seen = set()
    while d and d.id not in seen:
        seen.add(d.id)
        path.insert(0, d.name)
        d = d.parent
    return render('directory/profile.html', title=u.name, person=u, events=events, groups=groups,
                  dept_path=' / '.join(path), status_label=P.label(u.p_status), me=me)
