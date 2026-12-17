# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""スケジュール（個人・部署/グループ週間・月間）と施設予約の登録"""
import calendar
import datetime
import uuid

from bottle import request, redirect, abort

from ..web import (app, render, current_user, flash, fget, flist, query_int, qget, parse_date, parse_dt,
                   notify, audit, json_response, safe_next)
from ..models import db, Event, EventAttendee, User, Facility, Department, Group, GroupMember
from ..directory import parse_tokens, expand_targets, dept_descendants
from ..holidays import holiday_name
from ..constants import EVENT_CATEGORIES

MAX_GROUP_ROWS = 300


def _week_start(d):
    return d - datetime.timedelta(days=d.weekday())   # 月曜始まり


def _range_events(user_ids, start, end):
    """user_ids の参加予定を {user_id: [Event...]} で返す（1クエリ）"""
    q = (Event.select(Event, EventAttendee.user.alias('att_uid'))
         .join(EventAttendee)
         .where(EventAttendee.user.in_(list(user_ids)) & (Event.start < end) & (Event.end > start))
         .order_by(Event.all_day.desc(), Event.start))
    out = {}
    for e in q.objects():
        out.setdefault(e.att_uid, []).append(e)
    return out


def _by_day(events, days):
    m = {d: [] for d in days}
    for e in events:
        d = e.start.date()
        last = (e.end - datetime.timedelta(seconds=1)).date() if e.end > e.start else d
        cur = max(d, days[0])
        while cur <= last and cur <= days[-1]:
            m[cur].append(e)
            cur += datetime.timedelta(days=1)
    return m


def _can_edit(e, u):
    return u.is_admin or e.owner_id == u.id


def _visible(e, u, attendee_ids=None):
    if not e.is_private or e.owner_id == u.id or u.is_admin:
        return True
    if attendee_ids is None:
        attendee_ids = set(a.user_id for a in EventAttendee.select(EventAttendee.user).where(EventAttendee.event == e.id))
    return u.id in attendee_ids


@app.get('/schedule')
def schedule_index():
    u = current_user()
    view = qget('view') or (u.prefs or {}).get('schedule_view', 'week')
    if view not in ('week', 'month', 'group', 'day'):
        view = 'week'
    base = parse_date(qget('date')) or datetime.date.today()
    today = datetime.date.today()
    ctx = dict(title='スケジュール', view=view, base=base, today=today, holiday_name=holiday_name)

    if view == 'month':
        first = base.replace(day=1)
        start = _week_start(first)
        last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        end = last + datetime.timedelta(days=6 - last.weekday())
        days = [start + datetime.timedelta(days=i) for i in range((end - start).days + 1)]
        ev = _range_events([u.id], datetime.datetime.combine(start, datetime.time()),
                           datetime.datetime.combine(end + datetime.timedelta(days=1), datetime.time()))
        ctx.update(days=days, month=first, by_day=_by_day(ev.get(u.id, []), days),
                   prev=(first - datetime.timedelta(days=1)).replace(day=1),
                   next=(last + datetime.timedelta(days=1)))
        return render('schedule/month.html', **ctx)

    start = _week_start(base) if view != 'day' else base
    ndays = 1 if view == 'day' else 7
    days = [start + datetime.timedelta(days=i) for i in range(ndays)]
    t0 = datetime.datetime.combine(start, datetime.time())
    t1 = t0 + datetime.timedelta(days=ndays)
    ctx.update(days=days, prev=start - datetime.timedelta(days=ndays), next=start + datetime.timedelta(days=ndays))

    if view in ('week', 'day'):
        ev = _range_events([u.id], t0, t1)
        ctx.update(by_day=_by_day(ev.get(u.id, []), days))
        return render('schedule/week.html', **ctx)

    # ---- group view: 部署・グループ・個別指定の職員を行に並べる
    dept_id = query_int('dept')
    group_id = query_int('g')
    uids = [int(x) for x in qget('u').split(',') if x.isdigit()]
    label = ''
    q = User.select().where(User.is_active == True)
    if uids:
        users = list(q.where(User.id.in_(uids)))
        label = '個別指定（{}名）'.format(len(users))
    elif group_id:
        g = Group.get_or_none((Group.id == group_id) & (Group.owner.is_null() | (Group.owner == u.id)))
        users = list(q.join(GroupMember, on=(GroupMember.user == User.id)).where(GroupMember.group == group_id)) if g else []
        label = g.name if g else ''
    else:
        if not dept_id:
            dept_id = int((u.prefs or {}).get('home_dept') or 0) or u.department_id
        d = Department.get_or_none(Department.id == dept_id) if dept_id else None
        if d:
            users = list(q.where(User.department.in_(dept_descendants(d.id))))
            label = d.name
        else:
            users = [u]
    from ..models import Position
    pos_rank = {p.id: p.rank for p in Position.select()}
    dsort = {d.id: d.sort for d in Department.select(Department.id, Department.sort)}
    users.sort(key=lambda x: (x.id != u.id, dsort.get(x.department_id, 0), x.department_id or 0,
                              pos_rank.get(x.position_id, 99), x.kana))
    truncated = len(users) > MAX_GROUP_ROWS
    users = users[:MAX_GROUP_ROWS]
    ev = _range_events([x.id for x in users], t0, t1)
    rows = [(x, _by_day(ev.get(x.id, []), days)) for x in users]
    depts = list(Department.select().where(Department.is_active == True).order_by(Department.sort, Department.id))
    groups = list(Group.select().where(Group.owner.is_null() | (Group.owner == u.id)).order_by(Group.owner.is_null(False), Group.name))
    ctx.update(rows=rows, depts=depts, groups=groups, dept_id=dept_id, group_id=group_id, uids=uids,
               uid_tokens=['u:{}'.format(i) for i in uids],
               label=label, truncated=truncated)
    return render('schedule/group.html', **ctx)


# ---------------------------------------------------------------- 表示
@app.get('/schedule/event/<eid:int>')
def event_view(eid):
    u = current_user()
    e = Event.get_or_none(Event.id == eid)
    if not e:
        abort(404, '予定が見つかりません（削除された可能性があります）。')
    atts = list(User.select().join(EventAttendee).where(EventAttendee.event == e.id).order_by(User.kana))
    if not _visible(e, u, set(a.id for a in atts)):
        abort(403, 'この予定は非公開です。')
    series_count = Event.select().where(Event.series_id == e.series_id).count() if e.series_id else 0
    end_day = (e.end - datetime.timedelta(seconds=1)).date() if e.end > e.start else e.start.date()
    return render('schedule/view.html', title=e.title, e=e, attendees=atts, end_day=end_day, can_edit=_can_edit(e, u),
                  is_attendee=any(a.id == u.id for a in atts), series_count=series_count)


# ---------------------------------------------------------------- 登録・編集
def _form_ctx(e=None, tokens=None, **kw):
    facilities = list(Facility.select().where(Facility.is_active == True).order_by(Facility.category, Facility.sort, Facility.id))
    return dict(e=e, tokens=tokens or [], facilities=facilities, **kw)


@app.get('/schedule/new')
def event_new():
    u = current_user()
    d = parse_date(qget('date')) or datetime.date.today()
    st = qget('start') or '09:00'
    try:
        h, mi = [int(x) for x in st.split(':')]
        en = '{:02d}:{:02d}'.format(min(23, h + 1), mi)
    except ValueError:
        st, en = '09:00', '10:00'
    if qget('end'):
        en = qget('end')
    tokens = ['u:{}'.format(u.id)]
    for t in parse_tokens([qget('u')]) if qget('u') else []:
        if t not in tokens:
            tokens.append(t)
    defaults = dict(title='', category=qget('cat') or 'meeting', d1=d.isoformat(), t1=st, d2=d.isoformat(), t2=en,
                    all_day=qget('allday') == '1', location='', description='', facility_id=query_int('facility'),
                    is_private=False, repeat='none', until='')
    return render('schedule/form.html', title='予定の登録', **_form_ctx(None, tokens, f=defaults))


@app.get('/schedule/event/<eid:int>/edit')
def event_edit(eid):
    u = current_user()
    e = Event.get_or_none(Event.id == eid)
    if not e or not _can_edit(e, u):
        abort(404)
    tokens = ['u:{}'.format(a.user_id) for a in EventAttendee.select().where(EventAttendee.event == e.id)]
    f = dict(title=e.title, category=e.category, d1=e.start.date().isoformat(), t1=e.start.strftime('%H:%M'),
             d2=(e.end - datetime.timedelta(seconds=1) if e.all_day else e.end).date().isoformat(),
             t2=e.end.strftime('%H:%M'), all_day=e.all_day, location=e.location, description=e.description,
             facility_id=e.facility_id, is_private=e.is_private, repeat='none', until='')
    return render('schedule/form.html', title='予定の編集', **_form_ctx(e, tokens, f=f))


def _facility_conflicts(fid, start, end, exclude_ids=()):
    q = Event.select().where((Event.facility == fid) & (Event.start < end) & (Event.end > start))
    if exclude_ids:
        q = q.where(Event.id.not_in(list(exclude_ids)))
    return list(q)


def _occurrences(start, end, repeat, until):
    """繰り返し予定の各回 (start, end) を返す（最大1年・200回）"""
    if repeat == 'none' or not until:
        return [(start, end)]
    dur = end - start
    out = []
    cur = start
    limit = min(until, (start + datetime.timedelta(days=366)).date())
    n = 0
    while cur.date() <= limit and len(out) < 200:
        if repeat == 'weekdays' and cur.weekday() >= 5:
            pass
        else:
            out.append((cur, cur + dur))
        n += 1
        if repeat in ('daily', 'weekdays'):
            cur = start + datetime.timedelta(days=n)
        elif repeat == 'weekly':
            cur = start + datetime.timedelta(weeks=n)
        elif repeat == 'biweekly':
            cur = start + datetime.timedelta(weeks=2 * n)
        elif repeat == 'monthly':
            y, mo = start.year + (start.month - 1 + n) // 12, (start.month - 1 + n) % 12 + 1
            day = min(start.day, calendar.monthrange(y, mo)[1])
            cur = start.replace(year=y, month=mo, day=day)
        else:
            break
    return out


@app.post('/schedule/save')
def event_save():
    u = current_user()
    eid = request.forms.get('id')
    e = None
    if eid and eid.isdigit():
        e = Event.get_or_none(Event.id == int(eid))
        if not e or not _can_edit(e, u):
            abort(404)
    f = dict(title=fget('title')[:120], category=fget('category') if fget('category') in EVENT_CATEGORIES else 'other',
             d1=fget('d1'), t1=fget('t1'), d2=fget('d2') or fget('d1'), t2=fget('t2'),
             all_day=request.forms.get('all_day') == '1', location=fget('location')[:120],
             description=fget('description')[:5000], facility_id=int(fget('facility_id') or 0) or None,
             is_private=request.forms.get('is_private') == '1', repeat=fget('repeat') or 'none', until=fget('until'))
    tokens = parse_tokens(flist('attendees'))
    errors = []
    if not f['title']:
        errors.append('件名を入力してください。')
    if f['all_day']:
        start = parse_dt(f['d1'])
        end_d = parse_date(f['d2'])
        end = datetime.datetime.combine(end_d + datetime.timedelta(days=1), datetime.time()) if end_d else None
    else:
        start = parse_dt(f['d1'], f['t1'])
        end = parse_dt(f['d2'], f['t2'])
    if not start or not end:
        errors.append('日時を正しく入力してください。')
    elif end <= start:
        errors.append('終了日時は開始日時より後にしてください。')
    elif (end - start).days > 31:
        errors.append('1件の予定は31日以内にしてください（長期は繰り返しをご利用ください）。')
    until = parse_date(f['until'])
    if f['repeat'] != 'none' and not e and not until:
        errors.append('繰り返しの終了日を指定してください。')
    attendee_ids = expand_targets(tokens, u.id)
    if not e:
        attendee_ids.add(u.id) if not tokens else None
    if not attendee_ids:
        attendee_ids = {u.id}
    if len(attendee_ids) > 500:
        errors.append('参加者が多すぎます（500名まで）。')

    occ = _occurrences(start, end, f['repeat'] if not e else 'none', until) if not errors else []
    # 施設の重複チェック（重複は登録不可）
    if f['facility_id'] and occ:
        fac = Facility.get_or_none(Facility.id == f['facility_id'])
        for s, en in occ:
            c = _facility_conflicts(f['facility_id'], s, en, [e.id] if e else [])
            if c:
                errors.append('「{}」は {} に「{}」で予約済みです。'.format(
                    fac.name if fac else '施設', '{}/{} {}〜{}'.format(c[0].start.month, c[0].start.day,
                                                                   c[0].start.strftime('%H:%M'), c[0].end.strftime('%H:%M')), c[0].title))
                break
    # 参加者の予定重複は警告のみ（確認後に登録可）
    warnings = []
    if not errors and request.forms.get('force') != '1' and occ and not f['all_day']:
        s, en = occ[0]
        q = (Event.select(Event, User).join(EventAttendee).join(User)
             .where(EventAttendee.user.in_(list(attendee_ids)) & (Event.start < en) & (Event.end > s)
                    & (Event.all_day == False)))
        if e:
            q = q.where(Event.id != e.id)
        names = sorted(set(x.eventattendee.user.name for x in q))
        if names:
            warnings.append('{} さんに同じ時間帯の予定があります。'.format('、'.join(names[:10]) + (' 他{}名'.format(len(names) - 10) if len(names) > 10 else '')))
    if errors or warnings:
        return render('schedule/form.html', title='予定の編集' if e else '予定の登録',
                      errors=errors, warnings=warnings, **_form_ctx(e, tokens, f=f))

    now = datetime.datetime.now()
    with db.atomic():
        if e:
            old_att = set(a.user_id for a in EventAttendee.select(EventAttendee.user).where(EventAttendee.event == e.id))
            e.title, e.category, e.start, e.end, e.all_day = f['title'], f['category'], start, end, f['all_day']
            e.location, e.description, e.facility, e.is_private = f['location'], f['description'], f['facility_id'], f['is_private']
            e.updated_at = now
            e.save()
            EventAttendee.delete().where(EventAttendee.event == e.id).execute()
            EventAttendee.insert_many([{'event': e.id, 'user': i} for i in attendee_ids]).execute()
            new_att = attendee_ids - old_att
            if new_att:
                notify(new_att, 'schedule', '{}さんが予定に追加しました：{}（{}）'.format(u.name, e.title, _when(e)), '/schedule/event/{}'.format(e.id))
            audit('event_update', 'event:{}'.format(e.id), e.title)
            first = e
        else:
            series = uuid.uuid4().hex[:16] if len(occ) > 1 else None
            first = None
            for s, en in occ:
                ev = Event.create(title=f['title'], category=f['category'], start=s, end=en, all_day=f['all_day'],
                                  location=f['location'], description=f['description'], owner=u.id,
                                  facility=f['facility_id'], is_private=f['is_private'], series_id=series,
                                  repeat={'type': f['repeat'], 'until': f['until']} if series else None)
                EventAttendee.insert_many([{'event': ev.id, 'user': i} for i in attendee_ids]).execute()
                first = first or ev
            others = attendee_ids - {u.id}
            if others:
                notify(others, 'schedule', '{}さんが予定に追加しました：{}（{}{}）'.format(
                    u.name, first.title, _when(first), ' ほか{}回'.format(len(occ) - 1) if len(occ) > 1 else ''),
                    '/schedule/event/{}'.format(first.id))
            audit('event_create', 'event:{}'.format(first.id), first.title)
    flash('予定を{}しました{}。'.format('更新' if e else '登録', '（{}件）'.format(len(occ)) if len(occ) > 1 else ''))
    back = fget('_back')
    redirect(safe_next(back, '/schedule/event/{}'.format(first.id)))


def _when(e):
    from ..web import f_date
    if e.all_day:
        return f_date(e.start.date())
    return '{} {}'.format(f_date(e.start.date()), e.start.strftime('%H:%M'))


@app.post('/schedule/event/<eid:int>/delete')
def event_delete(eid):
    u = current_user()
    e = Event.get_or_none(Event.id == eid)
    if not e or not _can_edit(e, u):
        abort(404)
    scope = request.forms.get('scope')
    with db.atomic():
        if scope == 'series' and e.series_id:
            n = Event.delete().where(Event.series_id == e.series_id).execute()
        elif scope == 'following' and e.series_id:
            n = Event.delete().where((Event.series_id == e.series_id) & (Event.start >= e.start)).execute()
        else:
            e.delete_instance()
            n = 1
    audit('event_delete', 'event:{}'.format(eid), '{}（{}件）'.format(e.title, n))
    flash('予定を削除しました（{}件）。'.format(n))
    redirect('/schedule?date={}'.format(e.start.date().isoformat()))


@app.post('/schedule/event/<eid:int>/leave')
def event_leave(eid):
    u = current_user()
    EventAttendee.delete().where((EventAttendee.event == eid) & (EventAttendee.user == u.id)).execute()
    flash('予定の参加者から外れました。')
    redirect('/schedule')


# ---------------------------------------------------------------- 空き時間検索（参加者全員が空いている時間）
@app.post('/api/schedule/free')
def api_free():
    u = current_user()
    tokens = parse_tokens(flist('attendees'))
    ids = list(expand_targets(tokens, u.id) or {u.id})[:200]
    d = parse_date(fget('date')) or datetime.date.today()
    t0 = datetime.datetime.combine(d, datetime.time(8, 0))
    t1 = datetime.datetime.combine(d, datetime.time(20, 0))
    busy = []
    for e in Event.select(Event.start, Event.end).join(EventAttendee).where(
            EventAttendee.user.in_(ids) & (Event.start < t1) & (Event.end > t0) & (Event.all_day == False)):
        busy.append((max(e.start, t0), min(e.end, t1)))
    busy.sort()
    free, cur = [], t0
    for s, en in busy:
        if s > cur and (s - cur).total_seconds() >= 1800:
            free.append([cur.strftime('%H:%M'), s.strftime('%H:%M')])
        cur = max(cur, en)
    if (t1 - cur).total_seconds() >= 1800:
        free.append([cur.strftime('%H:%M'), t1.strftime('%H:%M')])
    return json_response({'ok': True, 'free': free, 'count': len(ids)})
