# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
通達・回覧（掲示板）
- 宛先（全職員／部署／グループ／個人）を指定して配信
- 「確認必須」にすると受信者に［確認しました］ボタンが表示され、確認状況を部署別に集計・CSV出力できる
- 未確認者への再通知（督促）
"""
import csv
import datetime
import io

from bottle import request, redirect, abort, response
from peewee import fn, JOIN

from ..web import (csv_writer, app, render, current_user, flash, fget, flist, qget, Pager, audit, notify, parse_date)
from ..models import db, Notice, NoticeRecipient, NoticeComment, User, Department, File
from ..directory import parse_tokens, expand_targets, target_label
from ..constants import NOTICE_CATEGORIES
from .. import files as filestore

TABS = [('inbox', '受信'), ('unread', '未読'), ('confirm', '要確認'), ('mine', '自分が作成')]


def _can_manage(n, u):
    return u.is_admin or n.author_id == u.id


@app.get('/notice')
def notice_index():
    u = current_user()
    tab = qget('tab') or 'inbox'
    cat = qget('cat')
    q = qget('q')
    if tab == 'mine' or (tab == 'all' and u.is_admin):
        query = Notice.select(Notice, User).join(User, on=(Notice.author == User.id))
        if tab == 'mine':
            query = query.where(Notice.author == u.id)
        query = query.order_by(Notice.created_at.desc())
    else:
        query = (Notice.select(Notice, NoticeRecipient, User).join(NoticeRecipient)
                 .switch(Notice).join(User, on=(Notice.author == User.id))
                 .where(NoticeRecipient.user == u.id))
        if tab == 'unread':
            query = query.where(NoticeRecipient.read_at.is_null())
        elif tab == 'confirm':
            query = query.where((Notice.require_confirm == True) & NoticeRecipient.confirmed_at.is_null())
        query = query.order_by(Notice.pinned.desc(), Notice.created_at.desc())
    if cat:
        query = query.where(Notice.category == cat)
    if q:
        query = query.where(Notice.title.contains(q) | Notice.body.contains(q))
    pager = Pager(query, 25)
    # 自分が作成: 確認率
    rates = {}
    if tab in ('mine', 'all') and pager.items:
        ids = [n.id for n in pager.items]
        for row in (NoticeRecipient.select(NoticeRecipient.notice, fn.COUNT(NoticeRecipient.id),
                                           fn.COUNT(NoticeRecipient.read_at), fn.COUNT(NoticeRecipient.confirmed_at))
                    .where(NoticeRecipient.notice.in_(ids)).group_by(NoticeRecipient.notice).tuples()):
            rates[row[0]] = row[1:]
    counts = {
        'unread': NoticeRecipient.select().where((NoticeRecipient.user == u.id) & NoticeRecipient.read_at.is_null()).count(),
        'confirm': (NoticeRecipient.select().join(Notice).where((NoticeRecipient.user == u.id) & (Notice.require_confirm == True)
                                                                 & NoticeRecipient.confirmed_at.is_null()).count()),
    }
    tabs = TABS + ([('all', 'すべて（管理者）')] if u.is_admin else [])
    return render('notice/index.html', title='通達・回覧', tab=tab, tabs=tabs, pager=pager, cat=cat, q=q,
                  rates=rates, counts=counts, today=datetime.date.today())


@app.post('/notice/read-all')
def notice_read_all():
    u = current_user()
    NoticeRecipient.update(read_at=datetime.datetime.now()).where(
        (NoticeRecipient.user == u.id) & NoticeRecipient.read_at.is_null()).execute()
    flash('すべて既読にしました（確認必須の通達は個別に「確認しました」を押してください）。')
    redirect('/notice')


@app.get('/notice/<nid:int>')
def notice_view(nid):
    u = current_user()
    n = Notice.get_or_none(Notice.id == nid)
    if not n:
        abort(404)
    rec = NoticeRecipient.get_or_none((NoticeRecipient.notice == nid) & (NoticeRecipient.user == u.id))
    manage = _can_manage(n, u)
    if not rec and not manage:
        abort(403, 'この通達の宛先に含まれていません。')
    if rec and not rec.read_at:
        rec.read_at = datetime.datetime.now()
        rec.save()
    total = NoticeRecipient.select().where(NoticeRecipient.notice == nid).count()
    nread = NoticeRecipient.select().where((NoticeRecipient.notice == nid) & NoticeRecipient.read_at.is_null(False)).count()
    nconf = NoticeRecipient.select().where((NoticeRecipient.notice == nid) & NoticeRecipient.confirmed_at.is_null(False)).count()
    comments = list(NoticeComment.select(NoticeComment, User).join(User).where(NoticeComment.notice == nid).order_by(NoticeComment.id))
    files = filestore.files_for('notice', nid)
    status = _status(n) if manage else None
    return render('notice/view.html', title=n.title, n=n, rec=rec, manage=manage, total=total, nread=nread,
                  nconf=nconf, comments=comments, files=files, status=status, today=datetime.date.today())


def _status(n):
    """部署別の確認状況と未確認者一覧"""
    rows = list(NoticeRecipient.select(NoticeRecipient, User, Department)
                .join(User).join(Department, JOIN.LEFT_OUTER, on=(User.department == Department.id))
                .where(NoticeRecipient.notice == n.id)
                .order_by(Department.sort, User.kana))
    by_dept = {}
    for r in rows:
        d = r.user.department.name if r.user.department_id else '（所属なし）'
        x = by_dept.setdefault(d, {'name': d, 'total': 0, 'done': 0, 'pending': []})
        x['total'] += 1
        done = r.confirmed_at if n.require_confirm else r.read_at
        if done:
            x['done'] += 1
        else:
            x['pending'].append(r)
    return {'rows': rows, 'depts': sorted(by_dept.values(), key=lambda x: (x['done'] / float(x['total'] or 1), x['name']))}


@app.post('/notice/<nid:int>/confirm')
def notice_confirm(nid):
    u = current_user()
    rec = NoticeRecipient.get_or_none((NoticeRecipient.notice == nid) & (NoticeRecipient.user == u.id))
    if not rec:
        abort(404)
    now = datetime.datetime.now()
    if not rec.confirmed_at:
        rec.confirmed_at = now
        rec.read_at = rec.read_at or now
        rec.save()
        audit('notice_confirm', 'notice:{}'.format(nid))
    flash('「確認しました」を記録しました。')
    nxt = (NoticeRecipient.select(NoticeRecipient.notice).join(Notice)
           .where((NoticeRecipient.user == u.id) & (Notice.require_confirm == True) & NoticeRecipient.confirmed_at.is_null())
           .order_by(Notice.created_at.desc()).first())
    redirect('/notice/{}'.format(nxt.notice_id) if nxt and fget('next') == '1' else '/notice/{}'.format(nid))


@app.post('/notice/<nid:int>/remind')
def notice_remind(nid):
    u = current_user()
    n = Notice.get_or_none(Notice.id == nid)
    if not n or not _can_manage(n, u):
        abort(404)
    cond = NoticeRecipient.confirmed_at.is_null() if n.require_confirm else NoticeRecipient.read_at.is_null()
    ids = [r.user_id for r in NoticeRecipient.select(NoticeRecipient.user).where((NoticeRecipient.notice == nid) & cond)]
    notify(ids, 'notice', '【再通知】{}{}'.format(n.title, '（確認をお願いします）' if n.require_confirm else ''), '/notice/{}'.format(nid))
    audit('notice_remind', 'notice:{}'.format(nid), '{}名'.format(len(ids)))
    flash('未{}の{}名に再通知しました。'.format('確認' if n.require_confirm else '読', len(ids)))
    redirect('/notice/{}#status'.format(nid))


@app.get('/notice/<nid:int>/status.csv')
def notice_csv(nid):
    u = current_user()
    n = Notice.get_or_none(Notice.id == nid)
    if not n or not _can_manage(n, u):
        abort(404)
    st = _status(n)
    buf = io.StringIO()
    w = csv_writer(buf)
    w.writerow(['職員番号', '氏名', '所属', '既読日時', '確認日時'])
    for r in st['rows']:
        w.writerow([r.user.employee_no, r.user.name, r.user.department.name if r.user.department_id else '',
                    r.read_at.strftime('%Y-%m-%d %H:%M') if r.read_at else '',
                    r.confirmed_at.strftime('%Y-%m-%d %H:%M') if r.confirmed_at else ''])
    response.content_type = 'text/csv; charset=utf-8'
    from urllib.parse import quote
    response.set_header('Content-Disposition', "attachment; filename*=UTF-8''{}".format(quote('確認状況_{}.csv'.format(n.title[:30]))))
    return '﻿' + buf.getvalue()


@app.post('/notice/<nid:int>/comment')
def notice_comment(nid):
    u = current_user()
    n = Notice.get_or_none(Notice.id == nid)
    if not n or not n.allow_comments:
        abort(404)
    if not _can_manage(n, u) and not NoticeRecipient.select().where((NoticeRecipient.notice == nid) & (NoticeRecipient.user == u.id)).exists():
        abort(403)
    body = fget('body')[:3000]
    if body:
        NoticeComment.create(notice=nid, user=u.id, body=body)
        if n.author_id != u.id:
            notify([n.author_id], 'notice', '{}さんが「{}」にコメントしました'.format(u.name, n.title), '/notice/{}#comments'.format(nid))
    redirect('/notice/{}#comments'.format(nid))


@app.post('/notice/<nid:int>/comment/<cid:int>/delete')
def notice_comment_delete(nid, cid):
    u = current_user()
    c = NoticeComment.get_or_none((NoticeComment.id == cid) & (NoticeComment.notice == nid))
    if c and (c.user_id == u.id or u.is_admin):
        c.delete_instance()
    redirect('/notice/{}#comments'.format(nid))


# ---------------------------------------------------------------- 作成・編集
def _form(n=None, **kw):
    f = kw.pop('f', None) or (dict(title=n.title, body=n.body, category=n.category, require_confirm=n.require_confirm,
                                   due_date=n.due_date.isoformat() if n.due_date else '', priority=n.priority,
                                   pinned=n.pinned, allow_comments=n.allow_comments) if n else
                              dict(title='', body='', category='お知らせ', require_confirm=False, due_date='',
                                   priority='normal', pinned=False, allow_comments=True))
    tokens = kw.pop('tokens', None)
    if tokens is None:
        tokens = list(n.targets or []) if n else []
    files = filestore.files_for('notice', n.id) if n else []
    return render('notice/form.html', title='通達の編集' if n else '通達の作成', n=n, f=f, tokens=tokens,
                  categories=NOTICE_CATEGORIES, files=files, **kw)


@app.get('/notice/new')
def notice_new():
    did = request.query.get('doc')
    if did and did.isdigit():
        from ..models import Document
        from .docs import can_view_folder
        d = Document.get_or_none(Document.id == int(did))
        if d and can_view_folder(d.folder, current_user()):
            base = request.urlparts.scheme + '://' + request.urlparts.netloc
            f = dict(title='【{}】{}'.format('改訂' if d.version > 1 else '新規', d.title),
                     body='「{}」を{}しました。内容をご確認ください。\n\n{}/docs/{}\n\n{}'.format(
                         d.title, '改訂' if d.version > 1 else '掲載', base, d.id, d.description or ''),
                     category='通達', require_confirm=True, due_date='', priority='normal', pinned=False, allow_comments=True)
            return _form(f=f, tokens=['all'])
    return _form()


@app.get('/notice/<nid:int>/edit')
def notice_edit(nid):
    n = Notice.get_or_none(Notice.id == nid)
    if not n or not _can_manage(n, current_user()):
        abort(404)
    return _form(n)


@app.post('/notice/save')
def notice_save():
    u = current_user()
    nid = fget('id')
    n = None
    if nid.isdigit():
        n = Notice.get_or_none(Notice.id == int(nid))
        if not n or not _can_manage(n, u):
            abort(404)
    f = dict(title=fget('title')[:150], body=(request.forms.getunicode('body') or '').strip()[:30000],
             category=fget('category') if fget('category') in NOTICE_CATEGORIES else 'お知らせ',
             require_confirm=request.forms.get('require_confirm') == '1', due_date=fget('due_date'),
             priority='high' if request.forms.get('priority') == 'high' else 'normal',
             pinned=request.forms.get('pinned') == '1', allow_comments=request.forms.get('allow_comments') == '1')
    tokens = parse_tokens(flist('targets'))
    errors = []
    if not f['title']:
        errors.append('件名を入力してください。')
    if not f['body']:
        errors.append('本文を入力してください。')
    if not tokens:
        errors.append('宛先を選択してください。')
    ids = expand_targets(tokens, u.id)
    if tokens and not ids:
        errors.append('宛先に該当する職員がいません。')
    if errors:
        return _form(n, f=f, tokens=tokens, errors=errors)
    now = datetime.datetime.now()
    reconfirm = request.forms.get('reconfirm') == '1'
    try:
        with db.atomic():
            if n:
                for k, v in f.items():
                    setattr(n, k, v if k != 'due_date' else parse_date(v))
                n.updated_at = now
            else:
                n = Notice(author=u.id, created_at=now, updated_at=now, **{k: (v if k != 'due_date' else parse_date(v)) for k, v in f.items()})
            n.targets = tokens
            n.target_label = target_label(tokens)
            n.recipient_count = len(ids)
            is_new = n.id is None
            n.save()
            existing = set(r.user_id for r in NoticeRecipient.select(NoticeRecipient.user).where(NoticeRecipient.notice == n.id))
            add = ids - existing
            remove = existing - ids
            if remove:
                NoticeRecipient.delete().where((NoticeRecipient.notice == n.id) & NoticeRecipient.user.in_(list(remove))).execute()
            rows = [{'notice': n.id, 'user': i, 'read_at': now if i == u.id else None} for i in add]
            for i in range(0, len(rows), 200):
                NoticeRecipient.insert_many(rows[i:i + 200]).execute()
            if reconfirm and not is_new:
                NoticeRecipient.update(confirmed_at=None, read_at=None).where(
                    (NoticeRecipient.notice == n.id) & (NoticeRecipient.user != u.id)).execute()
            saved = filestore.save_uploads('notice', n.id, u)
            for fid in flist('remove_file'):
                if fid.isdigit():
                    File.delete().where((File.id == int(fid)) & (File.owner_type == 'notice') & (File.owner_id == n.id)).execute()
            n.file_count = File.select().where((File.owner_type == 'notice') & (File.owner_id == n.id)).count()
            n.save()
    except filestore.UploadError as e:
        return _form(n if n and n.id else None, f=f, tokens=tokens, errors=[str(e)])
    # 通知（確認必須・重要のみベル通知。通常の通達はサイドバーの未読数で知らせる）
    targets = (ids if (is_new or reconfirm) else add)
    if targets and (n.require_confirm or n.priority == 'high'):
        notify(targets, 'notice', '{}{}「{}」{}'.format('【重要】' if n.priority == 'high' else '', '【要確認】' if n.require_confirm else '',
                                                      n.title, '（{}/{}まで）'.format(n.due_date.month, n.due_date.day) if n.due_date else ''),
               '/notice/{}'.format(n.id))
    audit('notice_create' if is_new else 'notice_update', 'notice:{}'.format(n.id), '{}（{}名）'.format(n.title, len(ids)))
    flash('通達を{}しました（宛先 {}名）。'.format('配信' if is_new else '更新', len(ids)))
    redirect('/notice/{}'.format(n.id))


@app.post('/notice/<nid:int>/delete')
def notice_delete(nid):
    u = current_user()
    n = Notice.get_or_none(Notice.id == nid)
    if not n or not _can_manage(n, u):
        abort(404)
    filestore.remove_files('notice', nid)
    n.delete_instance(recursive=True)
    audit('notice_delete', 'notice:{}'.format(nid), n.title)
    flash('通達を削除しました。')
    redirect('/notice?tab=mine')
