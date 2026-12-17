# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""システム管理: 職員・部署・役職・グループ・施設・申請書・監査ログ・CSV入出力"""
import csv
import datetime
import io
import os
import secrets

from bottle import request, redirect, abort, response
from peewee import fn, JOIN

from .. import config
from ..web import (csv_writer, clean_email, app, render, current_user, flash, fget, flist, qget, query_int, Pager, audit, require_admin,
                   bump_directory, parse_date, json_response)
from ..models import (db, User, Department, Position, Group, GroupMember, Facility, WfTemplate, WfRequest, AuditLog,
                      Notice, Message, Event, Document, Survey, ChatPost)
from ..security import hash_password
from ..directory import parse_tokens, expand_targets


@app.get('/admin')
def admin_home():
    require_admin()
    stats = {
        'users': User.select().where(User.is_active == True).count(),
        'inactive': User.select().where(User.is_active == False).count(),
        'depts': Department.select().where(Department.is_active == True).count(),
        'groups': Group.select().where(Group.owner.is_null()).count(),
        'notices': Notice.select().count(), 'messages': Message.select().count(), 'events': Event.select().count(),
        'docs': Document.select().count(), 'wf': WfRequest.select().count(), 'chat': ChatPost.select().count(),
    }
    since = datetime.datetime.now() - datetime.timedelta(days=7)
    active7 = User.select().where(User.last_login >= since).count()
    no_manager = list(Department.select().where((Department.is_active == True) & Department.manager.is_null()))
    locked = list(User.select().where(User.locked_until > datetime.datetime.now()))
    try:
        db_size = os.path.getsize(config.DB_PATH)
    except OSError:
        db_size = 0
    recent = list(AuditLog.select(AuditLog, User).join(User, JOIN.LEFT_OUTER).order_by(AuditLog.id.desc()).limit(12))
    from .. import demo
    return render('admin/home.html', title='システム管理', stats=stats, active7=active7, no_manager=no_manager,
                  locked=locked, db_size=db_size, recent=recent,
                  next_reset=datetime.datetime.fromtimestamp(demo.next_reset_at()) if config.DEMO_MODE and demo.next_reset_at() else None)


@app.post('/admin/demo-reset')
def admin_demo_reset():
    require_admin()
    if not config.DEMO_MODE:
        abort(404)
    from .. import demo
    from ..models import db as _db
    _db.close()
    ok = demo.maybe_reset(force=True)
    redirect('/login' if ok else '/admin')


# ================================================================ 職員
@app.get('/admin/users')
def admin_users():
    require_admin()
    status = qget('status') or 'active'
    q = (User.select(User, Department, Position).join(Department, JOIN.LEFT_OUTER, on=(User.department == Department.id))
         .switch(User).join(Position, JOIN.LEFT_OUTER, on=(User.position == Position.id)))
    if status == 'active':
        q = q.where(User.is_active == True)
    elif status == 'inactive':
        q = q.where(User.is_active == False)
    elif status == 'admin':
        q = q.where(User.role == 'admin')
    users = list(q.order_by(Department.sort.asc(nulls='LAST'), Position.rank.asc(nulls='LAST'), User.kana))
    return render('admin/users.html', title='職員管理', users=users, status=status, now=datetime.datetime.now())


def _user_form(u=None, **kw):
    depts = list(Department.select().order_by(Department.sort, Department.id))
    positions = list(Position.select().order_by(Position.rank, Position.id))
    return render('admin/user_form.html', title='職員の編集' if u else '職員の登録', u=u, depts=depts, positions=positions, **kw)


@app.get('/admin/users/new')
def admin_user_new():
    require_admin()
    return _user_form()


@app.get('/admin/users/<uid:int>')
def admin_user_edit(uid):
    require_admin()
    u = User.get_or_none(User.id == uid)
    if not u:
        abort(404)
    return _user_form(u)


def _temp_password():
    alphabet = 'abcdefghjkmnpqrstuvwxyz23456789'
    return ''.join(secrets.choice(alphabet) for _ in range(10))


@app.post('/admin/users/save')
def admin_user_save():
    me = require_admin()
    uid = fget('id')
    u = User.get_or_none(User.id == int(uid)) if uid.isdigit() else None
    login_id = fget('login_id')[:40]
    errors = []
    if not login_id or not fget('name'):
        errors.append('職員IDと氏名は必須です。')
    dup = User.get_or_none((User.login_id == login_id) & (User.id != (u.id if u else 0)))
    if dup:
        errors.append('職員ID「{}」は既に使われています（{}）。'.format(login_id, dup.name))
    emp = fget('employee_no')[:20]
    if emp:
        dup = User.get_or_none((User.employee_no == emp) & (User.id != (u.id if u else 0)))
        if dup:
            errors.append('職員番号「{}」は既に使われています（{}）。'.format(emp, dup.name))
    if u and u.id == me.id and (fget('role') != 'admin' or request.forms.get('is_active') != '1'):
        errors.append('自分自身の管理者権限・有効状態は変更できません。')
    if errors:
        return _user_form(u, errors=errors)
    new = u is None
    temp = None
    if new:
        u = User(password_hash='', must_change_password=True)
        temp = fget('password') or _temp_password()
        u.password_hash = hash_password(temp)
    was_active = u.is_active
    u.login_id = login_id
    u.name = fget('name')[:60]
    u.kana = fget('kana')[:80]
    u.employee_no = emp
    u.email = clean_email(fget('email'))
    u.department = int(fget('department') or 0) or None
    u.position = int(fget('position') or 0) or None
    u.job_title = fget('job_title')[:40]
    u.extension = fget('extension')[:20]
    u.phs = fget('phs')[:20]
    u.role = 'admin' if fget('role') == 'admin' else 'user'
    u.is_active = request.forms.get('is_active') == '1'
    if not u.is_active and was_active:
        u.session_version += 1    # 退職・無効化と同時にログアウト
    u.save()
    bump_directory()
    audit('user_create' if new else 'user_update', 'user:{}'.format(u.id), u.name)
    if temp:
        flash('職員「{}」を登録しました。初期パスワード：{}（初回ログイン時に変更を求めます）'.format(u.name, temp))
    else:
        flash('職員「{}」を更新しました。'.format(u.name))
    redirect('/admin/users/{}'.format(u.id))


@app.post('/admin/users/<uid:int>/<action:re:reset|logout|unlock>')
def admin_user_action(uid, action):
    require_admin()
    u = User.get_or_none(User.id == uid)
    if not u:
        abort(404)
    if action == 'reset':
        temp = _temp_password()
        u.password_hash = hash_password(temp)
        u.must_change_password = True
        u.session_version += 1
        u.failed_logins = 0
        u.locked_until = None
        u.save()
        audit('user_password_reset', 'user:{}'.format(uid), u.name)
        flash('{} さんのパスワードをリセットしました。仮パスワード：{}（本人に伝えてください。ログイン後に変更を求めます）'.format(u.name, temp))
    elif action == 'logout':
        u.session_version += 1
        u.save()
        audit('user_force_logout', 'user:{}'.format(uid), u.name)
        flash('{} さんをすべての端末からログアウトさせました。'.format(u.name))
    elif action == 'unlock':
        u.locked_until = None
        u.failed_logins = 0
        u.save()
        flash('{} さんのロックを解除しました。'.format(u.name))
    redirect('/admin/users/{}'.format(uid))


CSV_COLS = ['職員ID', '氏名', 'ふりがな', '職員番号', 'メール', '部署', '役職', '職種', '内線', 'PHS', '権限', '有効', '初期パスワード']


@app.get('/admin/users/export.csv')
def admin_users_csv():
    require_admin()
    buf = io.StringIO()
    w = csv_writer(buf)
    w.writerow(CSV_COLS[:-1])
    for u in User.select().order_by(User.id):
        w.writerow([u.login_id, u.name, u.kana, u.employee_no, u.email, u.department.name if u.department_id else '',
                    u.position.name if u.position_id else '', u.job_title, u.extension, u.phs,
                    '管理者' if u.is_admin else '一般', '1' if u.is_active else '0'])
    response.content_type = 'text/csv; charset=utf-8'
    response.set_header('Content-Disposition', "attachment; filename*=UTF-8''users.csv")
    return '﻿' + buf.getvalue()


@app.get('/admin/users/import')
def admin_users_import_form():
    require_admin()
    return render('admin/import.html', title='職員の一括登録（CSV）', cols=CSV_COLS)


@app.post('/admin/users/import')
def admin_users_import():
    require_admin()
    up = request.files.get('csv')
    if not up:
        flash('CSVファイルを選択してください。', 'danger')
        redirect('/admin/users/import')
    raw = up.file.read(5 * 1024 * 1024)
    for enc in ('utf-8-sig', 'cp932'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            text = None
    if text is None:
        flash('文字コードを判別できません（UTF-8 または Shift_JIS で保存してください）。', 'danger')
        redirect('/admin/users/import')
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        redirect('/admin/users/import')
    head = [h.strip() for h in rows[0]]
    idx = {c: head.index(c) for c in CSV_COLS if c in head}
    if '職員ID' not in idx or '氏名' not in idx:
        flash('1行目に「職員ID」「氏名」の列が必要です。', 'danger')
        redirect('/admin/users/import')
    depts = {}
    for d in Department.select():
        depts[d.name] = d.id
    positions = {p.name: p.id for p in Position.select()}
    dry = request.forms.get('dry') == '1'
    results, created, updated, temps = [], 0, 0, []

    def col(r, c):
        i = idx.get(c)
        return r[i].strip() if i is not None and i < len(r) else None

    with db.atomic() as tx:
        for n, r in enumerate(rows[1:], 2):
            if not any(x.strip() for x in r):
                continue
            lid, name = col(r, '職員ID'), col(r, '氏名')
            if not lid or not name:
                results.append((n, 'error', '職員ID・氏名が空です'))
                continue
            dname, pname = col(r, '部署'), col(r, '役職')
            if dname and dname not in depts:
                results.append((n, 'error', '部署「{}」が見つかりません'.format(dname)))
                continue
            if pname and pname not in positions:
                p = Position.create(name=pname, rank=50)
                positions[pname] = p.id
            u = User.get_or_none(User.login_id == lid)
            is_new = u is None
            if is_new:
                pw = col(r, '初期パスワード') or _temp_password()
                u = User(login_id=lid, password_hash=hash_password(pw, iterations=30000), must_change_password=True)  # 初回ログイン時に本来の強度で再設定
                temps.append((lid, name, pw))
            u.name = name
            for c, attr in (('ふりがな', 'kana'), ('職員番号', 'employee_no'), ('メール', 'email'), ('職種', 'job_title'),
                            ('内線', 'extension'), ('PHS', 'phs')):
                v = col(r, c)
                if v is not None:
                    setattr(u, attr, clean_email(v) if attr == 'email' else v)
            if dname is not None:
                u.department = depts.get(dname) if dname else None
            if pname is not None:
                u.position = positions.get(pname) if pname else None
            if col(r, '権限') is not None:
                u.role = 'admin' if col(r, '権限') in ('管理者', 'admin') else 'user'
            if col(r, '有効') is not None:
                act = col(r, '有効') not in ('0', '無効', 'false', 'FALSE', '退職')
                if u.is_active and not act:
                    u.session_version += 1
                u.is_active = act
            u.save()
            created += 1 if is_new else 0
            updated += 0 if is_new else 1
            results.append((n, 'new' if is_new else 'update', '{} {}'.format(lid, name)))
        if dry:
            tx.rollback()
    if not dry:
        bump_directory()
        audit('user_import', '', '新規{} 更新{}'.format(created, updated))
    return render('admin/import.html', title='職員の一括登録（CSV）', cols=CSV_COLS, results=results, created=created,
                  updated=updated, temps=temps if not dry else [], dry=dry)


# ================================================================ 部署
@app.get('/admin/departments')
def admin_depts():
    require_admin()
    depts = list(Department.select().order_by(Department.sort, Department.id))
    counts = dict(User.select(User.department, fn.COUNT(User.id)).where(User.is_active == True).group_by(User.department).tuples())
    managers = {u.id: u for u in User.select().where(User.id.in_([d.manager_id for d in depts if d.manager_id]))}
    children = {}
    for d in depts:
        children.setdefault(d.parent_id, []).append(d)
    edit = Department.get_or_none(Department.id == query_int('edit')) if query_int('edit') else None
    return render('admin/departments.html', title='部署管理', depts=depts, counts=counts, managers=managers,
                  children=children, edit=edit)


@app.post('/admin/departments/save')
def admin_dept_save():
    require_admin()
    did = fget('id')
    d = Department.get_or_none(Department.id == int(did)) if did.isdigit() else Department()
    name = fget('name')[:60]
    if not name:
        flash('部署名を入力してください。', 'danger')
        redirect('/admin/departments')
    d.name = name
    d.kana = fget('kana')[:80]
    pid = int(fget('parent') or 0) or None
    # 循環参照の防止
    p = Department.get_or_none(Department.id == pid) if pid else None
    seen = set()
    while p and d.id and p.id not in seen:
        seen.add(p.id)
        if p.id == d.id:
            flash('親部署に自分自身や配下の部署は指定できません。', 'danger')
            redirect('/admin/departments?edit={}'.format(d.id))
        p = p.parent
    d.parent = pid
    mg = fget('manager')
    d.manager = int(mg[2:]) if mg.startswith('u:') and mg[2:].isdigit() else None
    d.sort = int(fget('sort')) if fget('sort').lstrip('-').isdigit() else 0
    d.is_active = request.forms.get('is_active') == '1'
    d.save()
    bump_directory()
    audit('dept_save', 'dept:{}'.format(d.id), d.name)
    flash('部署「{}」を保存しました。'.format(d.name))
    redirect('/admin/departments')


@app.post('/admin/departments/<did:int>/delete')
def admin_dept_delete(did):
    require_admin()
    if User.select().where(User.department == did).exists() or Department.select().where(Department.parent == did).exists():
        flash('所属職員または配下の部署があるため削除できません（無効化してください）。', 'danger')
    else:
        Department.delete().where(Department.id == did).execute()
        bump_directory()
        flash('部署を削除しました。')
    redirect('/admin/departments')


# ================================================================ 役職
@app.get('/admin/positions')
def admin_positions():
    require_admin()
    counts = dict(User.select(User.position, fn.COUNT(User.id)).where(User.is_active == True).group_by(User.position).tuples())
    return render('admin/positions.html', title='役職管理', positions=list(Position.select().order_by(Position.rank, Position.id)), counts=counts)


@app.post('/admin/positions/save')
def admin_position_save():
    require_admin()
    from ..web import _u
    names = [_u(x).strip() for x in request.forms.getall('name')]
    ranks = request.forms.getall('rank')
    with db.atomic():
        for i, pid in enumerate(request.forms.getall('id')):
            name = names[i] if i < len(names) else ''
            rank = int(ranks[i]) if i < len(ranks) and ranks[i].lstrip('-').isdigit() else 50
            if pid == 'new':
                if name:
                    Position.get_or_create(name=name, defaults={'rank': rank})
            elif pid.isdigit():
                p = Position.get_or_none(Position.id == int(pid))
                if p and name:
                    p.name, p.rank = name, rank
                    p.save()
    bump_directory()
    flash('役職を保存しました。')
    redirect('/admin/positions')


@app.post('/admin/positions/<pid:int>/delete')
def admin_position_delete(pid):
    require_admin()
    User.update(position=None).where(User.position == pid).execute()
    Position.delete().where(Position.id == pid).execute()
    bump_directory()
    flash('役職を削除しました。')
    redirect('/admin/positions')


# ================================================================ グループ（委員会など）
@app.get('/admin/groups')
def admin_groups():
    require_admin()
    groups = list(Group.select().where(Group.owner.is_null()).order_by(Group.name))
    members = {}
    for gm in GroupMember.select(GroupMember.group, GroupMember.user).join(Group).where(Group.owner.is_null()):
        members.setdefault(gm.group_id, []).append(gm.user_id)
    edit = Group.get_or_none((Group.id == query_int('edit')) & Group.owner.is_null()) if query_int('edit') else None
    edit_tokens = ['u:{}'.format(i) for i in members.get(edit.id, [])] if edit else []
    return render('admin/groups.html', title='グループ・委員会', groups=groups, members=members, edit=edit, edit_tokens=edit_tokens)


@app.post('/admin/groups/save')
def admin_group_save():
    me = require_admin()
    gid = fget('id')
    g = Group.get_or_none((Group.id == int(gid)) & Group.owner.is_null()) if gid.isdigit() else Group(owner=None)
    if not g or not fget('name'):
        flash('グループ名を入力してください。', 'danger')
        redirect('/admin/groups')
    g.name = fget('name')[:60]
    g.description = fget('description')[:300]
    ids = expand_targets(parse_tokens(flist('members')), me.id)
    with db.atomic():
        g.save()
        GroupMember.delete().where(GroupMember.group == g.id).execute()
        if ids:
            GroupMember.insert_many([{'group': g.id, 'user': i} for i in ids]).execute()
    bump_directory()
    audit('group_save', 'group:{}'.format(g.id), '{}（{}名）'.format(g.name, len(ids)))
    flash('グループ「{}」を保存しました（{}名）。'.format(g.name, len(ids)))
    redirect('/admin/groups')


@app.post('/admin/groups/<gid:int>/delete')
def admin_group_delete(gid):
    require_admin()
    Group.delete().where((Group.id == gid) & Group.owner.is_null()).execute()
    bump_directory()
    flash('グループを削除しました。')
    redirect('/admin/groups')


# ================================================================ 施設
@app.get('/admin/facilities')
def admin_facilities():
    require_admin()
    edit = Facility.get_or_none(Facility.id == query_int('edit')) if query_int('edit') else None
    return render('admin/facilities.html', title='施設・備品', items=list(Facility.select().order_by(Facility.category, Facility.sort, Facility.id)), edit=edit)


@app.post('/admin/facilities/save')
def admin_facility_save():
    require_admin()
    fid = fget('id')
    f = Facility.get_or_none(Facility.id == int(fid)) if fid.isdigit() else Facility()
    f.name = fget('name')[:60] or '名称未設定'
    f.category = fget('category')[:30] or '会議室'
    f.location = fget('location')[:60]
    f.capacity = int(fget('capacity')) if fget('capacity').isdigit() else 0
    f.description = fget('description')[:1000]
    f.sort = int(fget('sort')) if fget('sort').lstrip('-').isdigit() else 0
    f.is_active = request.forms.get('is_active') == '1'
    f.save()
    flash('「{}」を保存しました。'.format(f.name))
    redirect('/admin/facilities')


@app.post('/admin/facilities/<fid:int>/delete')
def admin_facility_delete(fid):
    require_admin()
    Facility.delete().where(Facility.id == fid).execute()
    flash('削除しました（過去の予約は予定として残ります）。')
    redirect('/admin/facilities')


# ================================================================ 申請書テンプレート
@app.get('/admin/workflow')
def admin_wf():
    require_admin()
    counts = dict(WfRequest.select(WfRequest.template, fn.COUNT(WfRequest.id)).group_by(WfRequest.template).tuples())
    return render('admin/wf_list.html', title='申請書の設定', templates=list(WfTemplate.select().order_by(WfTemplate.sort, WfTemplate.id)), counts=counts)


@app.get('/admin/workflow/new')
@app.get('/admin/workflow/<tid:int>')
def admin_wf_edit(tid=None):
    require_admin()
    t = WfTemplate.get_or_none(WfTemplate.id == tid) if tid else None
    if tid and not t:
        abort(404)
    return render('admin/wf_form.html', title='申請書の設定', t=t,
                  data={'fields': t.fields if t else [{'key': 'subject', 'label': '件名', 'type': 'text', 'required': True}],
                        'route': t.route if t else [{'type': 'dept_manager', 'label': '所属長'}]})


@app.post('/admin/workflow/save')
def admin_wf_save():
    import json
    require_admin()
    tid = fget('id')
    t = WfTemplate.get_or_none(WfTemplate.id == int(tid)) if tid.isdigit() else WfTemplate()
    try:
        fields = json.loads(request.forms.getunicode('fields_json') or '[]')
        route = json.loads(request.forms.getunicode('route_json') or '[]')
    except ValueError:
        flash('入力内容を読み取れませんでした。', 'danger')
        redirect('/admin/workflow')
    clean_fields, keys = [], set()
    for i, f in enumerate(fields):
        label = str(f.get('label') or '').strip()[:60]
        if not label:
            continue
        key = str(f.get('key') or '').strip() or 'f{}'.format(i + 1)
        while key in keys:
            key += '_'
        keys.add(key)
        typ = f.get('type') if f.get('type') in ('text', 'textarea', 'number', 'date', 'time', 'select', 'radio') else 'text'
        opts = [str(o).strip()[:60] for o in (f.get('options') or []) if str(o).strip()] if typ in ('select', 'radio') else []
        clean_fields.append({'key': key, 'label': label, 'type': typ, 'required': bool(f.get('required')), 'options': opts,
                             'in_title': bool(f.get('in_title'))})
    clean_route = []
    for s in route:
        typ = s.get('type') if s.get('type') in ('dept_manager', 'parent_manager', 'user', 'choose') else None
        if not typ:
            continue
        step = {'type': typ, 'label': str(s.get('label') or '').strip()[:40]}
        if typ == 'user':
            uid = str(s.get('user_id') or '')
            if not uid.isdigit():
                continue
            step['user_id'] = int(uid)
        if typ == 'choose' and s.get('optional'):
            step['optional'] = True
        clean_route.append(step)
    t.name = fget('name')[:60] or '名称未設定'
    t.category = fget('category')[:30] or '一般'
    t.description = fget('description')[:500]
    t.is_active = request.forms.get('is_active') == '1'
    t.sort = int(fget('sort')) if fget('sort').lstrip('-').isdigit() else 0
    t.fields = clean_fields
    t.route = clean_route
    t.save()
    audit('wf_template_save', 'wf_template:{}'.format(t.id), t.name)
    flash('申請書「{}」を保存しました。'.format(t.name))
    redirect('/admin/workflow')


# ================================================================ 監査ログ
ACTION_LABELS = {
    'login': 'ログイン', 'logout': 'ログアウト', 'login_failed': 'ログイン失敗', 'login_locked': 'アカウントロック',
    'password_change': 'パスワード変更', 'user_create': '職員登録', 'user_update': '職員更新', 'user_import': '職員CSV取込',
    'user_password_reset': 'パスワードリセット', 'user_force_logout': '強制ログアウト', 'dept_save': '部署保存',
    'group_save': 'グループ保存', 'event_create': '予定登録', 'event_update': '予定更新', 'event_delete': '予定削除',
    'message_send': 'メッセージ送信', 'notice_create': '通達配信', 'notice_update': '通達更新', 'notice_delete': '通達削除',
    'notice_confirm': '通達確認', 'notice_remind': '通達再通知', 'wf_submit': '申請', 'wf_approve': '承認', 'wf_reject': '却下',
    'wf_return': '差戻し', 'wf_withdraw': '取下げ', 'wf_template_save': '申請書設定', 'doc_save': '文書保存',
    'doc_delete': '文書削除', 'doc_folder_save': 'フォルダ設定', 'survey_create': 'アンケート配信', 'survey_delete': 'アンケート削除',
    'chat_delete': 'チャット削除',
}


def _audit_query():
    q = AuditLog.select(AuditLog, User).join(User, JOIN.LEFT_OUTER).order_by(AuditLog.id.desc())
    if qget('action'):
        q = q.where(AuditLog.action == qget('action'))
    if qget('user'):
        q = q.where(User.name.contains(qget('user')) | User.login_id.contains(qget('user')))
    d1, d2 = parse_date(qget('from')), parse_date(qget('to'))
    if d1:
        q = q.where(AuditLog.created_at >= datetime.datetime.combine(d1, datetime.time()))
    if d2:
        q = q.where(AuditLog.created_at < datetime.datetime.combine(d2 + datetime.timedelta(days=1), datetime.time()))
    return q


@app.get('/admin/audit')
def admin_audit():
    require_admin()
    pager = Pager(_audit_query(), 50)
    actions = [a[0] for a in AuditLog.select(AuditLog.action).distinct().order_by(AuditLog.action).tuples()]
    return render('admin/audit.html', title='操作ログ', pager=pager, actions=actions, labels=ACTION_LABELS)


@app.get('/admin/audit.csv')
def admin_audit_csv():
    require_admin()
    buf = io.StringIO()
    w = csv_writer(buf)
    w.writerow(['日時', '職員ID', '氏名', '操作', '対象', '詳細', 'IPアドレス'])
    for a in _audit_query().limit(100000):
        w.writerow([a.created_at.strftime('%Y-%m-%d %H:%M:%S'), a.user.login_id if a.user_id else '', a.user.name if a.user_id else '',
                    ACTION_LABELS.get(a.action, a.action), a.target, a.detail, a.ip])
    response.content_type = 'text/csv; charset=utf-8'
    response.set_header('Content-Disposition', "attachment; filename*=UTF-8''audit_log.csv")
    return '﻿' + buf.getvalue()
