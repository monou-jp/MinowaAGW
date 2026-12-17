# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""共通ルート: 静的ファイル・名簿API・ポーリング・通知・添付ダウンロード・パレット検索"""
import datetime
import json
import os
import zlib

from bottle import static_file, request, response, abort, redirect, HTTPResponse

from .. import config, files as filestore
from ..web import app, render, current_user, json_response, directory_version, flash, query_int
from ..models import (db, Notification, File, Message, MessageRecipient, Notice, NoticeRecipient, Document,
                      DocFolder, WfRequest, WfStep, ChatMember, ChatPost)
from ..directory import directory_payload, my_groups
from ..poll_core import poll_payload


@app.route('/static/<path:path>')
def static(path):
    resp = static_file(path, root=config.STATIC_DIR)
    if request.query.get('v'):
        resp.set_header('Cache-Control', 'public, max-age=31536000, immutable')
    else:
        resp.set_header('Cache-Control', 'public, max-age=3600')
    return resp


@app.route('/favicon.ico')
def favicon():
    return static_file('favicon.svg', root=config.STATIC_DIR, mimetype='image/svg+xml')


@app.route('/info')
@app.route('/info/')
def info_page():
    return render('info.html', user=current_user())


@app.route('/healthz')
def healthz():
    return 'ok'


# ---------------------------------------------------------------- 名簿API
@app.route('/api/directory')
def api_directory():
    """名簿全体。URLの v= が変わらない限りブラウザがキャッシュを使う（再取得しない）"""
    ver = directory_version()
    etag = '"dir-{}"'.format(ver)
    if request.headers.get('If-None-Match') == etag:
        return HTTPResponse(status=304)
    body = json.dumps(directory_payload(ver), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    response.content_type = 'application/json; charset=utf-8'
    response.set_header('ETag', etag)
    if request.query.get('v') == ver:
        response.set_header('Cache-Control', 'private, max-age=31536000, immutable')
    else:
        response.set_header('Cache-Control', 'private, no-cache')
    if 'gzip' in (request.headers.get('Accept-Encoding') or '') and len(body) > 2048:
        c = zlib.compressobj(6, zlib.DEFLATED, 31)
        body = c.compress(body) + c.flush()
        response.set_header('Content-Encoding', 'gzip')
        response.set_header('Vary', 'Accept-Encoding')
    return body


@app.route('/api/my-groups')
def api_my_groups():
    return json_response({'ok': True, 'groups': my_groups(current_user().id)})


@app.route('/api/poll')
def api_poll():
    # 常駐(WSGI)時はここ。CGI時は .htaccess により poll.py が直接応答する
    return json_response(poll_payload(db.connection(), current_user().id))


# ---------------------------------------------------------------- 通知
@app.route('/api/notifications')
def api_notifications():
    u = current_user()
    rows = (Notification.select().where(Notification.user == u.id)
            .order_by(Notification.id.desc()).limit(15))
    from ..web import f_ago
    return json_response({'ok': True, 'items': [
        {'id': n.id, 'kind': n.kind, 'title': n.title, 'url': n.url, 'ago': f_ago(n.created_at),
         'unread': n.read_at is None} for n in rows]})


@app.post('/api/notifications/read')
def api_notifications_read():
    u = current_user()
    q = Notification.update(read_at=datetime.datetime.now()).where(
        (Notification.user == u.id) & Notification.read_at.is_null())
    nid = request.forms.get('id')
    if nid and nid.isdigit():
        q = q.where(Notification.id == int(nid))
    q.execute()
    return json_response({'ok': True})


@app.route('/notifications')
def notifications_page():
    from ..web import Pager
    u = current_user()
    pager = Pager(Notification.select().where(Notification.user == u.id).order_by(Notification.id.desc()), 40)
    return render('notifications.html', title='通知', pager=pager)


@app.route('/n/<nid:int>')
def notification_go(nid):
    """通知をクリック → 既読にして遷移"""
    u = current_user()
    n = Notification.get_or_none((Notification.id == nid) & (Notification.user == u.id))
    if not n:
        redirect('/notifications')
    if n.read_at is None:
        n.read_at = datetime.datetime.now()
        n.save()
    redirect(n.url or '/notifications')


# ---------------------------------------------------------------- 添付ファイル
def can_access(f, u):
    if u.is_admin:
        return True
    t, oid = f.owner_type, f.owner_id
    if t == 'message':
        m = Message.get_or_none(Message.id == oid)
        return bool(m) and (m.sender_id == u.id or MessageRecipient.select().where(
            (MessageRecipient.message == oid) & (MessageRecipient.user == u.id)).exists())
    if t == 'notice':
        n = Notice.get_or_none(Notice.id == oid)
        return bool(n) and (n.author_id == u.id or NoticeRecipient.select().where(
            (NoticeRecipient.notice == oid) & (NoticeRecipient.user == u.id)).exists())
    if t == 'doc':
        from .docs import can_view_folder
        d = Document.get_or_none(Document.id == oid)
        return bool(d) and can_view_folder(d.folder, u)
    if t == 'wf':
        r = WfRequest.get_or_none(WfRequest.id == oid)
        return bool(r) and (r.applicant_id == u.id or WfStep.select().where(
            (WfStep.request == oid) & (WfStep.approver == u.id)).exists())
    if t == 'chat':
        p = ChatPost.get_or_none(ChatPost.id == oid)
        return bool(p) and ChatMember.select().where((ChatMember.room == p.room_id) & (ChatMember.user == u.id)).exists()
    return False


@app.route('/files/<fid:int>/<name>')
@app.route('/files/<fid:int>')
def file_download(fid, name=None):
    u = current_user()
    f = File.get_or_none(File.id == fid)
    if not f or not can_access(f, u):
        abort(404)
    path = filestore.path_of(f)
    if not os.path.exists(path):
        abort(404, 'ファイルが見つかりません。')
    if f.owner_type == 'doc':
        Document.update(downloads=Document.downloads + 1).where(Document.id == f.owner_id).execute()
    inline = request.query.get('inline') == '1' and f.mime in filestore.INLINE_MIMES
    resp = static_file(f.stored_name, root=config.UPLOAD_DIR, mimetype=f.mime,
                       download=False if inline else f.orig_name)
    if not inline:
        from urllib.parse import quote
        resp.set_header('Content-Disposition', "attachment; filename*=UTF-8''{}".format(quote(f.orig_name)))
    resp.set_header('Cache-Control', 'private, max-age=600')
    return resp
