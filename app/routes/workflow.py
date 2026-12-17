# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
申請・承認ワークフロー
- 申請書テンプレート（項目・承認経路）は管理画面で編集
- 承認経路: 所属長 / 上位部署の長 / 指定ユーザー / 申請者が選択
- 承認・却下・差戻し、差戻し後の再申請、取下げ
"""
import csv
import datetime
import io

from bottle import request, redirect, abort, response

from ..web import (csv_writer, app, render, current_user, flash, fget, qget, Pager, audit, notify, query_int, parse_date)
from ..models import db, WfTemplate, WfRequest, WfStep, User, Department, File
from .. import files as filestore

STATUS = {'pending': '承認待ち', 'approved': '承認済', 'rejected': '却下', 'returned': '差戻し', 'withdrawn': '取下げ'}


def resolve_route(t, applicant, chosen=None):
    """承認経路を具体的な承認者のリストに展開: [(label, user or None, step_def)]"""
    chosen = chosen or {}
    out = []
    dept = applicant.department

    def manager_of(d, skip_self=True):
        seen = set()
        while d and d.id not in seen:
            seen.add(d.id)
            if d.manager_id and (not skip_self or d.manager_id != applicant.id):
                return User.get_or_none((User.id == d.manager_id) & (User.is_active == True)), d
            d = d.parent
        return None, None

    first_mgr_dept = None
    for i, s in enumerate(t.route or []):
        typ = s.get('type')
        label = s.get('label') or ''
        u = None
        if typ == 'dept_manager':
            u, first_mgr_dept = manager_of(dept)
        elif typ == 'parent_manager':
            base = first_mgr_dept or dept
            u, _ = manager_of(base.parent if base else None)
        elif typ == 'user':
            u = User.get_or_none((User.id == s.get('user_id')) & (User.is_active == True))
        elif typ == 'choose':
            uid = chosen.get(i)
            u = User.get_or_none((User.id == uid) & (User.is_active == True)) if uid else None
        out.append((label, u, s))
    return out


def _clean_route(resolved, applicant):
    """承認者なし・本人・連続重複を除いた最終経路"""
    steps = []
    for label, u, s in resolved:
        if not u or u.id == applicant.id:
            continue
        if steps and steps[-1][1].id == u.id:
            continue
        steps.append((label, u))
    return steps


def _short(fdef, v):
    if fdef.get('type') == 'date' and v and len(v) == 10:
        try:
            d = datetime.datetime.strptime(v, '%Y-%m-%d').date()
            return '{}/{}'.format(d.month, d.day)
        except ValueError:
            pass
    return str(v)


def _title(t, data):
    parts = []
    flagged = [f for f in (t.fields or []) if f.get('in_title')]
    if flagged:
        parts = [_short(f, data.get(f['key'])) for f in flagged if data.get(f['key'])]
        return '{}{}'.format(t.name, '（{}）'.format(' / '.join(parts)) if parts else '')[:140]
    for fdef in t.fields or []:
        if fdef.get('type') in ('textarea',):
            continue
        v = data.get(fdef['key'])
        if v:
            parts.append(str(v))
        if len(parts) >= 2:
            break
    return '{}{}'.format(t.name, '（{}）'.format(' / '.join(parts)) if parts else '')[:140]


def _read_fields(t):
    data, errors = {}, []
    for fdef in t.fields or []:
        k = fdef['key']
        v = fget('f_' + k)
        if fdef.get('type') == 'number' and v:
            try:
                float(v.replace(',', ''))
            except ValueError:
                errors.append('「{}」は数値で入力してください。'.format(fdef['label']))
        if fdef.get('type') in ('select', 'radio') and v and v not in fdef.get('options', []):
            errors.append('「{}」の選択肢が不正です。'.format(fdef['label']))
        if fdef.get('required') and not v:
            errors.append('「{}」を入力してください。'.format(fdef['label']))
        data[k] = v[:5000]
    # 開始日・終了日の前後チェック
    if data.get('from') and data.get('to') and data['to'] < data['from']:
        errors.append('終了日は開始日以降にしてください。')
    return data, errors


def _chosen():
    out = {}
    for k in request.forms.keys():
        if k.startswith('approver_'):
            v = request.forms.get(k) or ''
            idx = k[len('approver_'):]
            if idx.isdigit() and v.startswith('u:') and v[2:].isdigit():
                out[int(idx)] = int(v[2:])
    return out


# ---------------------------------------------------------------- 一覧
@app.get('/workflow')
def wf_index():
    u = current_user()
    tab = qget('tab') or 'todo'
    status = qget('status')
    tid = query_int('t')
    if tab == 'todo':
        q = (WfRequest.select(WfRequest, User).join(WfStep).switch(WfRequest).join(User, on=(WfRequest.applicant == User.id))
             .where((WfStep.approver == u.id) & (WfStep.status == 'pending')).order_by(WfRequest.created_at))
    elif tab == 'done':
        q = (WfRequest.select(WfRequest, User).join(WfStep).switch(WfRequest).join(User, on=(WfRequest.applicant == User.id))
             .where((WfStep.approver == u.id) & WfStep.status.in_(['approved', 'rejected', 'returned']))
             .order_by(WfStep.acted_at.desc()).distinct())
    elif tab == 'all' and u.is_admin:
        q = WfRequest.select(WfRequest, User).join(User, on=(WfRequest.applicant == User.id)).order_by(WfRequest.created_at.desc())
    else:
        tab = 'mine'
        q = WfRequest.select(WfRequest, User).join(User, on=(WfRequest.applicant == User.id)).where(WfRequest.applicant == u.id).order_by(WfRequest.updated_at.desc())
    if status in STATUS:
        q = q.where(WfRequest.status == status)
    if tid:
        q = q.where(WfRequest.template == tid)
    pager = Pager(q, 30)
    # 現在の承認者名
    cur = {}
    ids = [r.id for r in pager.items if r.status == 'pending']
    if ids:
        for s in WfStep.select(WfStep, User).join(User).where(WfStep.request.in_(ids) & (WfStep.status == 'pending')):
            cur[s.request_id] = s.approver.name
    templates = list(WfTemplate.select().order_by(WfTemplate.sort))
    tnames = {t.id: t for t in templates}
    counts = {'todo': WfStep.select().where((WfStep.approver == u.id) & (WfStep.status == 'pending')).count()}
    return render('workflow/index.html', title='申請・承認', tab=tab, pager=pager, cur=cur, status=status, tid=tid,
                  templates=templates, tnames=tnames, counts=counts, STATUS=STATUS)


@app.get('/workflow/export.csv')
def wf_export():
    u = current_user()
    if not u.is_admin:
        abort(403)
    tid = query_int('t')
    t = WfTemplate.get_or_none(WfTemplate.id == tid) if tid else None
    q = WfRequest.select(WfRequest, User).join(User, on=(WfRequest.applicant == User.id)).order_by(WfRequest.id)
    if t:
        q = q.where(WfRequest.template == t.id)
    d1, d2 = parse_date(qget('from')), parse_date(qget('to'))
    if d1:
        q = q.where(WfRequest.created_at >= datetime.datetime.combine(d1, datetime.time()))
    if d2:
        q = q.where(WfRequest.created_at < datetime.datetime.combine(d2 + datetime.timedelta(days=1), datetime.time()))
    buf = io.StringIO()
    w = csv_writer(buf)
    fields = t.fields if t else []
    w.writerow(['申請番号', '申請書', '件名', '申請者', '職員番号', '所属', '状態', '申請日時', '完了日時'] + [f['label'] for f in fields])
    for r in q:
        w.writerow([r.id, r.template.name, r.title, r.applicant.name, r.applicant.employee_no,
                    r.applicant.department.name if r.applicant.department_id else '', STATUS.get(r.status, r.status),
                    r.created_at.strftime('%Y-%m-%d %H:%M'), r.finished_at.strftime('%Y-%m-%d %H:%M') if r.finished_at else '']
                   + [(r.data or {}).get(f['key'], '') for f in fields])
    response.content_type = 'text/csv; charset=utf-8'
    from urllib.parse import quote
    response.set_header('Content-Disposition', "attachment; filename*=UTF-8''{}".format(quote('申請一覧_{}.csv'.format(t.name if t else 'all'))))
    return '﻿' + buf.getvalue()


# ---------------------------------------------------------------- 新規申請
@app.get('/workflow/new')
def wf_choose():
    templates = list(WfTemplate.select().where(WfTemplate.is_active == True).order_by(WfTemplate.sort, WfTemplate.id))
    cats = {}
    for t in templates:
        cats.setdefault(t.category, []).append(t)
    return render('workflow/choose.html', title='申請書を選ぶ', cats=cats)


def _form(t, req=None, data=None, chosen=None, errors=None):
    u = current_user()
    applicant = req.applicant if req else u
    resolved = resolve_route(t, applicant, chosen or {})
    return render('workflow/form.html', title=t.name, t=t, req=req, data=data or {}, resolved=resolved,
                  chosen=chosen or {}, errors=errors, steps_preview=_clean_route(resolved, applicant),
                  files=filestore.files_for('wf', req.id) if req else [])


@app.get('/workflow/new/<tid:int>')
def wf_new(tid):
    t = WfTemplate.get_or_none((WfTemplate.id == tid) & (WfTemplate.is_active == True))
    if not t:
        abort(404)
    data = {}
    if qget('copy').isdigit():
        src = WfRequest.get_or_none((WfRequest.id == int(qget('copy'))) & (WfRequest.applicant == current_user().id))
        if src and src.template_id == t.id:
            data = dict(src.data or {})
    return _form(t, data=data)


def _create_steps(req, steps):
    WfStep.delete().where(WfStep.request == req.id).execute()
    for i, (label, approver) in enumerate(steps, 1):
        WfStep.create(request=req.id, step_no=i, label=label, approver=approver.id,
                      status='pending' if i == 1 else 'waiting')


@app.post('/workflow/submit/<tid:int>')
def wf_submit(tid):
    u = current_user()
    t = WfTemplate.get_or_none((WfTemplate.id == tid) & (WfTemplate.is_active == True))
    if not t:
        abort(404)
    rid = fget('request_id')
    req = None
    if rid.isdigit():
        req = WfRequest.get_or_none((WfRequest.id == int(rid)) & (WfRequest.applicant == u.id))
        if not req or req.status not in ('returned', 'withdrawn'):
            abort(404)
    data, errors = _read_fields(t)
    chosen = _chosen()
    resolved = resolve_route(t, u, chosen)
    for i, (label, approver, s) in enumerate(resolved):
        if s.get('type') == 'choose' and not s.get('optional') and not approver:
            errors.append('「{}」を選択してください。'.format(label or '承認者'))
    steps = _clean_route(resolved, u)
    if not steps:
        errors.append('承認者が見つかりません。所属部署の責任者が未設定の可能性があります。管理者にお問い合わせください。')
    if errors:
        return _form(t, req=req, data=data, chosen=chosen, errors=errors)
    now = datetime.datetime.now()
    try:
        with db.atomic():
            if req:
                req.data = data
                req.title = _title(t, data)
                req.status = 'pending'
                req.current_step = 1
                req.updated_at = now
                req.finished_at = None
                req.save()
            else:
                req = WfRequest.create(template=t.id, applicant=u.id, title=_title(t, data), data=data,
                                       created_at=now, updated_at=now)
            _create_steps(req, steps)
            filestore.save_uploads('wf', req.id, u)
            req.file_count = File.select().where((File.owner_type == 'wf') & (File.owner_id == req.id)).count()
            req.save()
    except filestore.UploadError as e:
        return _form(t, req=req if rid else None, data=data, chosen=chosen, errors=[str(e)])
    notify([steps[0][1].id], 'wf', '{}さんから承認依頼：{}'.format(u.name, req.title), '/workflow/{}'.format(req.id))
    audit('wf_submit', 'wf:{}'.format(req.id), req.title)
    flash('申請しました。承認者：{}'.format(' → '.join(s[1].name for s in steps)))
    redirect('/workflow/{}'.format(req.id))


@app.get('/workflow/<rid:int>')
def wf_view(rid):
    u = current_user()
    req = WfRequest.get_or_none(WfRequest.id == rid)
    if not req:
        abort(404)
    steps = list(WfStep.select(WfStep, User).join(User).where(WfStep.request == rid).order_by(WfStep.step_no))
    involved = req.applicant_id == u.id or any(s.approver_id == u.id for s in steps) or u.is_admin
    if not involved:
        abort(403, 'この申請を閲覧する権限がありません。')
    my_step = next((s for s in steps if s.approver_id == u.id and s.status == 'pending'), None)
    return render('workflow/view.html', title=req.title, req=req, steps=steps, my_step=my_step, t=req.template,
                  files=filestore.files_for('wf', rid), STATUS=STATUS)


@app.post('/workflow/<rid:int>/act')
def wf_act(rid):
    u = current_user()
    req = WfRequest.get_or_none(WfRequest.id == rid)
    if not req or req.status != 'pending':
        flash('この申請はすでに処理されています。', 'warning')
        redirect('/workflow/{}'.format(rid))
    step = WfStep.get_or_none((WfStep.request == rid) & (WfStep.approver == u.id) & (WfStep.status == 'pending'))
    if not step:
        abort(403)
    action = fget('action')
    comment = fget('comment')[:2000]
    if action in ('reject', 'return') and not comment:
        flash('却下・差戻しの場合は理由をコメントに入力してください。', 'danger')
        redirect('/workflow/{}'.format(rid))
    now = datetime.datetime.now()
    with db.atomic():
        step.comment = comment
        step.acted_at = now
        req.updated_at = now
        if action == 'approve':
            step.status = 'approved'
            step.save()
            nxt = WfStep.select().where((WfStep.request == rid) & (WfStep.status == 'waiting')).order_by(WfStep.step_no).first()
            if nxt:
                nxt.status = 'pending'
                nxt.save()
                req.current_step = nxt.step_no
                notify([nxt.approver_id], 'wf', '{}さんから承認依頼：{}'.format(req.applicant.name, req.title), '/workflow/{}'.format(rid))
                msg = '承認しました。次の承認者に回付しました。'
            else:
                req.status = 'approved'
                req.finished_at = now
                notify([req.applicant_id], 'wf', '申請が承認されました：{}'.format(req.title), '/workflow/{}'.format(rid))
                msg = '承認しました（最終承認）。'
        elif action in ('reject', 'return'):
            step.status = 'rejected' if action == 'reject' else 'returned'
            step.save()
            WfStep.update(status='skipped').where((WfStep.request == rid) & (WfStep.status == 'waiting')).execute()
            req.status = step.status
            req.finished_at = now if action == 'reject' else None
            notify([req.applicant_id], 'wf', '申請が{}されました：{}'.format('却下' if action == 'reject' else '差戻し', req.title), '/workflow/{}'.format(rid))
            msg = '却下しました。' if action == 'reject' else '差し戻しました。申請者が修正して再申請できます。'
        else:
            abort(400)
        req.save()
    audit('wf_' + action, 'wf:{}'.format(rid), comment)
    flash(msg)
    nxt_todo = (WfStep.select().where((WfStep.approver == u.id) & (WfStep.status == 'pending')).order_by(WfStep.id).first())
    if fget('next') == '1' and nxt_todo:
        redirect('/workflow/{}'.format(nxt_todo.request_id))
    redirect('/workflow/{}'.format(rid))


@app.post('/workflow/<rid:int>/withdraw')
def wf_withdraw(rid):
    u = current_user()
    req = WfRequest.get_or_none((WfRequest.id == rid) & (WfRequest.applicant == u.id))
    if not req or req.status not in ('pending', 'returned'):
        abort(404)
    with db.atomic():
        req.status = 'withdrawn'
        req.updated_at = datetime.datetime.now()
        req.save()
        WfStep.update(status='skipped').where((WfStep.request == rid) & WfStep.status.in_(['pending', 'waiting'])).execute()
    audit('wf_withdraw', 'wf:{}'.format(rid))
    flash('申請を取り下げました。')
    redirect('/workflow/{}'.format(rid))


@app.get('/workflow/<rid:int>/edit')
def wf_edit(rid):
    u = current_user()
    req = WfRequest.get_or_none((WfRequest.id == rid) & (WfRequest.applicant == u.id))
    if not req or req.status not in ('returned', 'withdrawn'):
        abort(404)
    return _form(req.template, req=req, data=req.data)
