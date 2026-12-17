# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""チャット（グループ・1対1）。差分取得のポーリングで更新し、サーバ負荷を抑える"""
import datetime

from bottle import request, redirect, abort

from ..web import app, render, current_user, flash, fget, flist, json_response, audit, query_int
from ..models import db, ChatRoom, ChatMember, ChatPost, User
from ..directory import parse_tokens, expand_targets
from .. import config


def _member(rid, uid):
    return ChatMember.get_or_none((ChatMember.room == rid) & (ChatMember.user == uid))


def _rooms(u):
    rows = list(ChatRoom.select(ChatRoom, ChatMember).join(ChatMember)
                .where(ChatMember.user == u.id)
                .order_by(ChatRoom.last_post_at.desc(nulls='LAST'), ChatRoom.id.desc()))
    # DMの相手名
    dm_ids = [r.id for r in rows if r.kind == 'dm']
    partners = {}
    if dm_ids:
        for m in (ChatMember.select(ChatMember.room, User.id, User.name, User.p_status).join(User)
                  .where(ChatMember.room.in_(dm_ids) & (ChatMember.user != u.id)).tuples()):
            partners[m[0]] = {'id': m[1], 'name': m[2], 'status': m[3]}
    last = {}
    ids = [r.last_post_id for r in rows if r.last_post_id]
    if ids:
        for p in ChatPost.select(ChatPost.id, ChatPost.body, ChatPost.deleted, User.name).join(User).where(ChatPost.id.in_(ids)).tuples():
            last[p[0]] = ('（削除されました）' if p[2] else p[1][:60], p[3])
    out = []
    for r in rows:
        p = partners.get(r.id)
        out.append({'id': r.id, 'kind': r.kind, 'name': p['name'] if p else r.name, 'partner': p,
                    'unread': r.last_post_id > r.chatmember.last_read_id, 'last': last.get(r.last_post_id),
                    'at': r.last_post_at})
    return out


def _post_json(p, names):
    return {'id': p.id, 'u': p.user_id, 'n': names.get(p.user_id, ''), 'b': '' if p.deleted else p.body,
            't': p.created_at.strftime('%Y-%m-%d %H:%M'), 'e': bool(p.edited_at), 'd': p.deleted}


def _posts(rid, after=None, before=None, limit=60):
    q = ChatPost.select().where(ChatPost.room == rid)
    if after is not None:
        q = q.where(ChatPost.id > after).order_by(ChatPost.id).limit(200)
        posts = list(q)
    else:
        if before:
            q = q.where(ChatPost.id < before)
        posts = list(reversed(list(q.order_by(ChatPost.id.desc()).limit(limit))))
    uids = set(p.user_id for p in posts)
    names = {u.id: u.name for u in User.select(User.id, User.name).where(User.id.in_(list(uids)))} if uids else {}
    return [_post_json(p, names) for p in posts]


@app.get('/chat')
@app.get('/chat/<rid:int>')
def chat_index(rid=None):
    u = current_user()
    rooms = _rooms(u)
    room = None
    members = []
    data = {'room': None, 'poll': config.CHAT_POLL_SECONDS}
    if rid:
        room = ChatRoom.get_or_none(ChatRoom.id == rid)
        me = _member(rid, u.id) if room else None
        if not room or not me:
            abort(404, 'チャットルームが見つからないか、メンバーではありません。')
        members = list(User.select().join(ChatMember).where(ChatMember.room == rid).order_by(User.kana))
        posts = _posts(rid)
        if room.last_post_id > me.last_read_id:
            me.last_read_id = room.last_post_id
            me.save()
        data['room'] = {'id': rid, 'posts': posts, 'more': len(posts) >= 60, 'admin': me.is_admin or u.is_admin}
    return render('chat/index.html', title='チャット', rooms=rooms, room=room, members=members, data=data,
                  room_name=next((r['name'] for r in rooms if room and r['id'] == room.id), ''))


@app.get('/chat/dm/<uid:int>')
def chat_dm(uid):
    u = current_user()
    other = User.get_or_none((User.id == uid) & (User.is_active == True))
    if not other or other.id == u.id:
        redirect('/chat')
    key = '{}-{}'.format(min(u.id, uid), max(u.id, uid))
    room = ChatRoom.get_or_none(ChatRoom.dm_key == key)
    if not room:
        with db.atomic():
            room = ChatRoom.create(kind='dm', dm_key=key, created_by=u.id)
            ChatMember.insert_many([{'room': room.id, 'user': u.id}, {'room': room.id, 'user': uid}]).execute()
    redirect('/chat/{}'.format(room.id))


@app.get('/chat/new')
def chat_new():
    return render('chat/form.html', title='チャットルーム作成', room=None, tokens=['u:{}'.format(current_user().id)])


@app.get('/chat/<rid:int>/settings')
def chat_settings(rid):
    u = current_user()
    room = ChatRoom.get_or_none(ChatRoom.id == rid)
    me = _member(rid, u.id) if room else None
    if not room or not me or room.kind == 'dm':
        abort(404)
    tokens = ['u:{}'.format(m.user_id) for m in ChatMember.select(ChatMember.user).where(ChatMember.room == rid)]
    return render('chat/form.html', title='ルーム設定', room=room, tokens=tokens, can_edit=me.is_admin or u.is_admin)


@app.post('/chat/save')
def chat_save():
    u = current_user()
    rid = fget('id')
    name = fget('name')[:60]
    tokens = parse_tokens(flist('members'))
    ids = expand_targets(tokens, u.id) | {u.id}
    if not name:
        flash('ルーム名を入力してください。', 'danger')
        redirect('/chat/new')
    with db.atomic():
        if rid.isdigit():
            room = ChatRoom.get_or_none(ChatRoom.id == int(rid))
            me = _member(room.id, u.id) if room else None
            if not room or not me or not (me.is_admin or u.is_admin):
                abort(403)
            room.name = name
            room.description = fget('description')[:300]
            room.save()
            existing = set(m.user_id for m in ChatMember.select(ChatMember.user).where(ChatMember.room == room.id))
            ChatMember.delete().where((ChatMember.room == room.id) & ChatMember.user.in_(list(existing - ids))).execute()
            add = ids - existing
            msg = '更新しました'
        else:
            room = ChatRoom.create(name=name, kind='group', description=fget('description')[:300], created_by=u.id)
            add = ids
            msg = '作成しました'
        if add:
            ChatMember.insert_many([{'room': room.id, 'user': i, 'is_admin': i == u.id and not rid,
                                     'last_read_id': room.last_post_id} for i in add]).execute()
    flash('チャットルームを{}（{}名）。'.format(msg, len(ids)))
    redirect('/chat/{}'.format(room.id))


@app.post('/chat/<rid:int>/leave')
def chat_leave(rid):
    u = current_user()
    ChatMember.delete().where((ChatMember.room == rid) & (ChatMember.user == u.id)).execute()
    if not ChatMember.select().where(ChatMember.room == rid).exists():
        ChatRoom.delete().where(ChatRoom.id == rid).execute()
    flash('ルームから退出しました。')
    redirect('/chat')


# ---------------------------------------------------------------- API
@app.get('/api/chat/<rid:int>/posts')
def api_posts(rid):
    u = current_user()
    me = _member(rid, u.id)
    if not me:
        return json_response({'ok': False, 'error': 'メンバーではありません'}, 403)
    after = query_int('after')
    before = query_int('before')
    if after is not None:
        room = ChatRoom.get_by_id(rid)
        if room.last_post_id <= after:
            posts = []      # 新着なし: 投稿テーブルを読まない
        else:
            posts = _posts(rid, after=after)
            me.last_read_id = max(me.last_read_id, room.last_post_id)
            me.save()
        # 他のルームの未読有無（ルーム一覧の太字更新用）
        unread = [r[0] for r in (ChatRoom.select(ChatRoom.id).join(ChatMember)
                                 .where((ChatMember.user == u.id) & (ChatRoom.last_post_id > ChatMember.last_read_id)).tuples())]
        edits = []
        since = request.query.get('since')
        if since:
            try:
                ts = datetime.datetime.strptime(since, '%Y-%m-%dT%H:%M:%S')
                names = {}
                for p in ChatPost.select().where((ChatPost.room == rid) & (ChatPost.edited_at > ts) & (ChatPost.id <= after)):
                    names.setdefault(p.user_id, User.get_by_id(p.user_id).name)
                    edits.append(_post_json(p, names))
            except ValueError:
                pass
        return json_response({'ok': True, 'posts': posts, 'unread': unread, 'edits': edits,
                              'now': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')})
    posts = _posts(rid, before=before)
    return json_response({'ok': True, 'posts': posts, 'more': len(posts) >= 60})


@app.post('/api/chat/<rid:int>/post')
def api_post(rid):
    u = current_user()
    if not _member(rid, u.id):
        return json_response({'ok': False, 'error': 'メンバーではありません'}, 403)
    body = (request.forms.getunicode('body') or '').strip()
    if not body:
        return json_response({'ok': False, 'error': '本文が空です'}, 400)
    if len(body) > 5000:
        return json_response({'ok': False, 'error': '5000文字以内で入力してください'}, 400)
    now = datetime.datetime.now()
    with db.atomic():
        p = ChatPost.create(room=rid, user=u.id, body=body, created_at=now)
        ChatRoom.update(last_post_id=p.id, last_post_at=now).where(ChatRoom.id == rid).execute()
        ChatMember.update(last_read_id=p.id).where((ChatMember.room == rid) & (ChatMember.user == u.id)).execute()
    return json_response({'ok': True, 'post': _post_json(p, {u.id: u.name})})


@app.post('/api/chat/post/<pid:int>/edit')
def api_post_edit(pid):
    u = current_user()
    p = ChatPost.get_or_none(ChatPost.id == pid)
    if not p or (p.user_id != u.id and not u.is_admin):
        return json_response({'ok': False, 'error': '権限がありません'}, 403)
    if request.forms.get('delete') == '1':
        p.deleted = True
        audit('chat_delete', 'chat_post:{}'.format(pid), p.body[:200])
    else:
        body = (request.forms.getunicode('body') or '').strip()[:5000]
        if not body:
            return json_response({'ok': False, 'error': '本文が空です'}, 400)
        p.body = body
    p.edited_at = datetime.datetime.now()
    p.save()
    return json_response({'ok': True, 'post': _post_json(p, {p.user_id: User.get_by_id(p.user_id).name})})
