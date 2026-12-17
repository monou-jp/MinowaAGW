# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""メッセージ（院内メール）: スレッド・既読確認・スター・検索"""
import datetime

from bottle import request, redirect, abort

from ..web import (app, render, current_user, flash, fget, flist, qget, Pager, audit, json_response, safe_next)
from ..models import db, Message, MessageRecipient, User, File
from ..directory import parse_tokens, expand_targets, target_label
from .. import files as filestore

BOXES = {'inbox': '受信箱', 'unread': '未読', 'starred': 'スター付き', 'sent': '送信済み', 'trash': 'ゴミ箱'}


@app.get('/message')
def message_index():
    u = current_user()
    box = qget('box') or 'inbox'
    if box not in BOXES:
        box = 'inbox'
    q = qget('q')
    if box == 'sent':
        query = (Message.select(Message).where((Message.sender == u.id) & (Message.sender_deleted == False))
                 .order_by(Message.id.desc()))
        if q:
            query = query.where(Message.subject.contains(q) | Message.body.contains(q))
    else:
        query = (Message.select(Message, MessageRecipient, User)
                 .join(MessageRecipient).switch(Message).join(User, on=(Message.sender == User.id))
                 .where(MessageRecipient.user == u.id).order_by(Message.id.desc()))
        if box == 'trash':
            query = query.where(MessageRecipient.deleted == True)
        else:
            query = query.where(MessageRecipient.deleted == False)
        if box == 'unread':
            query = query.where(MessageRecipient.read_at.is_null())
        if box == 'starred':
            query = query.where(MessageRecipient.starred == True)
        if q:
            query = query.where(Message.subject.contains(q) | Message.body.contains(q) | User.name.contains(q) | User.kana.contains(q))
    pager = Pager(query, 30)
    # 送信済み: 宛先数・既読数をまとめて集計
    stats = {}
    if box == 'sent' and pager.items:
        from peewee import fn
        ids = [m.id for m in pager.items]
        for row in (MessageRecipient.select(MessageRecipient.message, fn.COUNT(MessageRecipient.id),
                                            fn.COUNT(MessageRecipient.read_at))
                    .where(MessageRecipient.message.in_(ids)).group_by(MessageRecipient.message).tuples()):
            stats[row[0]] = (row[1], row[2])
    counts = {
        'unread': MessageRecipient.select().where((MessageRecipient.user == u.id) & MessageRecipient.read_at.is_null() & (MessageRecipient.deleted == False)).count(),
    }
    return render('message/index.html', title='メッセージ', box=box, boxes=BOXES, pager=pager, q=q, stats=stats, counts=counts)


@app.post('/message/bulk')
def message_bulk():
    u = current_user()
    ids = [int(x) for x in flist('ids') if x.isdigit()]
    action = fget('action')
    if ids:
        base = MessageRecipient.update
        cond = (MessageRecipient.user == u.id) & MessageRecipient.message.in_(ids)
        if action == 'read':
            base(read_at=datetime.datetime.now()).where(cond & MessageRecipient.read_at.is_null()).execute()
        elif action == 'unread':
            base(read_at=None).where(cond).execute()
        elif action == 'delete':
            base(deleted=True).where(cond).execute()
            Message.update(sender_deleted=True).where((Message.sender == u.id) & Message.id.in_(ids)).execute()
        elif action == 'restore':
            base(deleted=False).where(cond).execute()
        flash('{}件を処理しました。'.format(len(ids)))
    redirect(safe_next(fget('_back'), '/message'))


def _thread_for(m, u):
    root = m.thread_id or m.id
    msgs = list(Message.select(Message, User).join(User, on=(Message.sender == User.id))
                .where((Message.id == root) | (Message.thread_id == root)).order_by(Message.id))
    my = set(r.message_id for r in MessageRecipient.select(MessageRecipient.message)
             .where((MessageRecipient.user == u.id) & MessageRecipient.message.in_([x.id for x in msgs])))
    return [x for x in msgs if x.sender_id == u.id or x.id in my]


@app.get('/message/<mid:int>')
def message_view(mid):
    u = current_user()
    m = Message.get_or_none(Message.id == mid)
    if not m:
        abort(404)
    rec = MessageRecipient.get_or_none((MessageRecipient.message == mid) & (MessageRecipient.user == u.id))
    if not rec and m.sender_id != u.id:
        abort(404)
    thread = _thread_for(m, u)
    now = datetime.datetime.now()
    # スレッド内の自分宛て未読をまとめて既読に
    MessageRecipient.update(read_at=now).where(
        (MessageRecipient.user == u.id) & MessageRecipient.read_at.is_null()
        & MessageRecipient.message.in_([x.id for x in thread])).execute()
    recips = {}
    for r in (MessageRecipient.select(MessageRecipient, User).join(User)
              .where(MessageRecipient.message.in_([x.id for x in thread])).order_by(User.kana)):
        recips.setdefault(r.message_id, []).append(r)
    files = {}
    for f in File.select().where((File.owner_type == 'message') & File.owner_id.in_([x.id for x in thread])):
        files.setdefault(f.owner_id, []).append(f)
    return render('message/view.html', title=m.subject, m=m, rec=rec, thread=thread, recips=recips, files=files)


@app.post('/message/<mid:int>/star')
def message_star(mid):
    u = current_user()
    r = MessageRecipient.get_or_none((MessageRecipient.message == mid) & (MessageRecipient.user == u.id))
    if r:
        r.starred = not r.starred
        r.save()
    return json_response({'ok': True, 'starred': bool(r and r.starred)})


@app.post('/message/<mid:int>/unread')
def message_unread(mid):
    u = current_user()
    MessageRecipient.update(read_at=None).where((MessageRecipient.message == mid) & (MessageRecipient.user == u.id)).execute()
    flash('未読に戻しました。')
    redirect('/message')


@app.get('/message/new')
def message_new():
    u = current_user()
    tokens = []
    subject, body, parent = '', '', None
    rid = request.query.get('reply') or request.query.get('fwd')
    if rid and rid.isdigit():
        src = Message.get_or_none(Message.id == int(rid))
        if src and (src.sender_id == u.id or MessageRecipient.select().where(
                (MessageRecipient.message == src.id) & (MessageRecipient.user == u.id)).exists()):
            quoted = '\n'.join('> ' + line for line in src.body.splitlines())
            head = '\n\n----- {} {} さんのメッセージ -----\n'.format(src.created_at.strftime('%Y/%m/%d %H:%M'), src.sender.name)
            if request.query.get('reply'):
                parent = src
                subject = src.subject if src.subject.startswith('Re:') else 'Re: ' + src.subject
                tokens = ['u:{}'.format(src.sender_id)] if src.sender_id != u.id else []
                if request.query.get('all'):
                    for r in MessageRecipient.select(MessageRecipient.user).where(MessageRecipient.message == src.id):
                        t = 'u:{}'.format(r.user_id)
                        if r.user_id != u.id and t not in tokens:
                            tokens.append(t)
                body = head + quoted
            else:
                subject = 'Fw: ' + src.subject
                body = head + src.body
    else:
        tokens = parse_tokens([request.query.get('to', '')])
    return render('message/form.html', title='メッセージ作成', tokens=tokens, subject=subject, body=body, parent=parent)


@app.post('/message/send')
def message_send():
    u = current_user()
    tokens = parse_tokens(flist('to'))
    subject = fget('subject')[:150]
    body = (request.forms.getunicode('body') or '').strip()
    parent_id = fget('parent')
    errors = []
    ids = expand_targets(tokens, u.id)
    ids.discard(u.id) if len(ids) > 1 else None
    if not ids:
        errors.append('宛先を選択してください。')
    if not subject:
        errors.append('件名を入力してください。')
    if not body:
        errors.append('本文を入力してください。')
    if len(body) > 20000:
        errors.append('本文が長すぎます（20,000文字まで）。')
    parent = Message.get_or_none(Message.id == int(parent_id)) if parent_id.isdigit() else None
    if not errors and filestore.uploads() and not filestore.config.UPLOAD_ENABLED:
        errors.append('デモ環境ではファイル添付は動作しません。')
    if errors:
        return render('message/form.html', title='メッセージ作成', tokens=tokens, subject=subject, body=body,
                      parent=parent, errors=errors)
    try:
        with db.atomic():
            m = Message.create(sender=u.id, subject=subject, body=body, important=request.forms.get('important') == '1',
                               parent_id=parent.id if parent else None,
                               thread_id=(parent.thread_id or parent.id) if parent else None)
            rows = [{'message': m.id, 'user': i} for i in ids]
            for i in range(0, len(rows), 200):
                MessageRecipient.insert_many(rows[i:i + 200]).execute()
            saved = filestore.save_uploads('message', m.id, u)
            if saved:
                m.file_count = len(saved)
                m.save()
    except filestore.UploadError as e:
        return render('message/form.html', title='メッセージ作成', tokens=tokens, subject=subject, body=body,
                      parent=parent, errors=[str(e)])
    audit('message_send', 'message:{}'.format(m.id), '宛先{}名'.format(len(ids)))
    flash('メッセージを送信しました（{}名）。'.format(len(ids)))
    redirect('/message/{}'.format(m.id))
