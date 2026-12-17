# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""施設・備品予約（日別タイムライン／施設ごとの週表示）"""
import datetime

from bottle import abort

from ..web import app, render, current_user, qget, query_int, parse_date
from ..models import Facility, Event, User
from ..holidays import holiday_name

DAY_START, DAY_END = 7, 22


@app.get('/facility')
def facility_index():
    u = current_user()
    day = parse_date(qget('date')) or datetime.date.today()
    cat = qget('cat')
    q = Facility.select().where(Facility.is_active == True)
    cats = [c[0] for c in Facility.select(Facility.category).where(Facility.is_active == True).distinct().order_by(Facility.category).tuples()]
    if cat:
        q = q.where(Facility.category == cat)
    facilities = list(q.order_by(Facility.category, Facility.sort, Facility.id))
    t0 = datetime.datetime.combine(day, datetime.time())
    t1 = t0 + datetime.timedelta(days=1)
    evs = {}
    for e in (Event.select(Event, User).join(User, on=(Event.owner == User.id))
              .where(Event.facility.in_([f.id for f in facilities]) & (Event.start < t1) & (Event.end > t0))
              .order_by(Event.start)):
        evs.setdefault(e.facility_id, []).append(e)
    span = (DAY_END - DAY_START) * 60.0

    def pos(e):
        s = max(e.start, t0 + datetime.timedelta(hours=DAY_START))
        en = min(e.end, t0 + datetime.timedelta(hours=DAY_END))
        left = ((s - t0).total_seconds() / 60 - DAY_START * 60) / span * 100
        width = max(1.5, (en - s).total_seconds() / 60 / span * 100)
        return max(0, left), min(100 - max(0, left), width)

    now = datetime.datetime.now()
    now_pos = None
    if day == now.date() and DAY_START <= now.hour < DAY_END:
        now_pos = ((now.hour - DAY_START) * 60 + now.minute) / span * 100
    return render('facility/index.html', title='施設・備品予約', day=day, facilities=facilities, evs=evs, pos=pos,
                  cats=cats, cat=cat, hours=list(range(DAY_START, DAY_END)), day_start=DAY_START, day_end=DAY_END,
                  now_pos=now_pos, holiday=holiday_name(day), prev=day - datetime.timedelta(days=1),
                  next=day + datetime.timedelta(days=1), today=datetime.date.today())


@app.get('/facility/<fid:int>')
def facility_week(fid):
    f = Facility.get_or_none(Facility.id == fid)
    if not f:
        abort(404)
    base = parse_date(qget('date')) or datetime.date.today()
    start = base - datetime.timedelta(days=base.weekday())
    days = [start + datetime.timedelta(days=i) for i in range(14)]
    t0 = datetime.datetime.combine(start, datetime.time())
    t1 = t0 + datetime.timedelta(days=14)
    by_day = {d: [] for d in days}
    for e in (Event.select(Event, User).join(User, on=(Event.owner == User.id))
              .where((Event.facility == fid) & (Event.start < t1) & (Event.end > t0)).order_by(Event.start)):
        d = max(e.start.date(), start)
        if d in by_day:
            by_day[d].append(e)
    return render('facility/week.html', title=f.name, f=f, days=days, by_day=by_day, base=base,
                  prev=start - datetime.timedelta(days=14), next=start + datetime.timedelta(days=14),
                  today=datetime.date.today(), holiday_name=holiday_name)
