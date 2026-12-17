# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""文書管理（規程・マニュアル・様式）: フォルダ単位の閲覧/編集権限・版管理"""
import datetime

from bottle import request, redirect, abort
from peewee import JOIN

from ..web import app, render, current_user, flash, fget, flist, qget, query_int, audit, back
from ..models import db, DocFolder, Document, DocVersion, File, User
from ..directory import parse_tokens, expand_targets, target_label
from .. import files as filestore

_cache = {}


def _in_tokens(tokens, u):
    if not tokens:
        return None
    key = (u.id, tuple(tokens))
    if key not in _cache:
        _cache[key] = u.id in expand_targets(tokens, u.id) if 'all' not in tokens else True
    return _cache[key]


def can_view_folder(folder, u):
    if u.is_admin:
        return True
    f = folder
    seen = set()
    while f and f.id not in seen:   # 親フォルダの制限も継承
        seen.add(f.id)
        r = _in_tokens(f.view_tokens or [], u)
        if r is False:
            return False
        f = f.parent
    return True


def can_edit_folder(folder, u):
    if u.is_admin:
        return True
    f = folder
    seen = set()
    while f and f.id not in seen:
        seen.add(f.id)
        if f.edit_tokens and _in_tokens(f.edit_tokens, u):
            return True
        f = f.parent
    return False


def _tree(u):
    folders = list(DocFolder.select().order_by(DocFolder.sort, DocFolder.name))
    byid = {f.id: f for f in folders}
    for f in folders:
        f.parent = byid.get(f.parent_id)   # 親参照をキャッシュ（追加クエリを防ぐ）
    visible = [f for f in folders if can_view_folder(f, u)]
    vis_ids = set(f.id for f in visible)
    children = {}
    for f in visible:
        pid = f.parent_id if f.parent_id in vis_ids else None
        children.setdefault(pid, []).append(f)
    from peewee import fn
    counts = dict(Document.select(Document.folder, fn.COUNT(Document.id)).group_by(Document.folder).tuples())
    return visible, children, counts, byid


@app.get('/docs')
def docs_index():
    _cache.clear()
    u = current_user()
    visible, children, counts, byid = _tree(u)
    fid = query_int('folder')
    q = qget('q')
    folder = byid.get(fid) if fid else None
    if folder and folder.id not in set(f.id for f in visible):
        abort(403)
    vis_ids = [f.id for f in visible]
    query = (Document.select(Document, File, User).join(File, on=(Document.file == File.id), join_type=JOIN.LEFT_OUTER)
             .switch(Document).join(User, on=(Document.updated_by == User.id), join_type=JOIN.LEFT_OUTER)
             .where(Document.folder.in_(vis_ids)))
    if q:
        query = query.where(Document.title.contains(q) | Document.tags.contains(q) | Document.description.contains(q))
    elif folder:
        query = query.where(Document.folder == folder.id)
    else:
        query = query.order_by(Document.updated_at.desc()).limit(20)
    docs = list(query.order_by(Document.title) if (q or folder) else query)
    path = []
    f = folder
    while f:
        path.insert(0, f)
        f = byid.get(f.parent_id)
    return render('docs/index.html', title='文書管理', children=children, counts=counts, folder=folder, docs=docs,
                  q=q, crumbs=path, can_edit=can_edit_folder(folder, u) if folder else u.is_admin, byid=byid,
                  subfolders=children.get(folder.id if folder else None, []))


@app.get('/docs/<did:int>')
def doc_view(did):
    _cache.clear()
    u = current_user()
    d = Document.get_or_none(Document.id == did)
    if not d or not can_view_folder(d.folder, u):
        abort(404)
    versions = list(DocVersion.select(DocVersion, User).join(User, on=(DocVersion.uploaded_by == User.id), join_type=JOIN.LEFT_OUTER)
                    .where(DocVersion.document == did).order_by(DocVersion.version.desc()))
    return render('docs/view.html', title=d.title, d=d, versions=versions, can_edit=can_edit_folder(d.folder, u))


@app.get('/docs/new')
def doc_new():
    _cache.clear()
    u = current_user()
    folder = DocFolder.get_or_none(DocFolder.id == query_int('folder'))
    if not folder or not can_edit_folder(folder, u):
        abort(403, 'このフォルダに文書を登録する権限がありません。')
    return render('docs/form.html', title='文書の登録', d=None, folder=folder)


@app.get('/docs/<did:int>/edit')
def doc_edit(did):
    _cache.clear()
    u = current_user()
    d = Document.get_or_none(Document.id == did)
    if not d or not can_edit_folder(d.folder, u):
        abort(404)
    return render('docs/form.html', title='文書の更新', d=d, folder=d.folder,
                  folders=[f for f in DocFolder.select().order_by(DocFolder.sort) if can_edit_folder(f, u)])


@app.post('/docs/save')
def doc_save():
    _cache.clear()
    u = current_user()
    did = fget('id')
    d = Document.get_or_none(Document.id == int(did)) if did.isdigit() else None
    folder = DocFolder.get_or_none(DocFolder.id == int(fget('folder') or 0))
    if not folder or not can_edit_folder(folder, u) or (d and not can_edit_folder(d.folder, u)):
        abort(403)
    title = fget('title')[:150]
    if not title:
        flash('文書名を入力してください。', 'danger')
        back('/docs')
    has_file = bool(filestore.uploads('file'))
    if not d and not has_file and filestore.config.UPLOAD_ENABLED:
        flash('ファイルを選択してください。', 'danger')
        redirect('/docs/new?folder={}'.format(folder.id))
    now = datetime.datetime.now()
    try:
        with db.atomic():
            if not d:
                d = Document.create(folder=folder.id, title=title, description=fget('description')[:2000],
                                    tags=fget('tags')[:200], version=0, updated_by=u.id, updated_at=now)
            else:
                d.title, d.description, d.tags, d.folder = title, fget('description')[:2000], fget('tags')[:200], folder.id
            saved = filestore.save_uploads('doc', d.id, u, field='file')
            if saved:
                d.version += 1
                d.file = saved[0].id
                d.updated_at = now
                d.updated_by = u.id
                DocVersion.create(document=d.id, version=d.version, file=saved[0].id, note=fget('note')[:200], uploaded_by=u.id)
            d.save()
    except filestore.UploadError as e:
        flash(str(e), 'danger')
        redirect('/docs/{}'.format(d.id) if d and d.id else '/docs?folder={}'.format(folder.id))
    audit('doc_save', 'doc:{}'.format(d.id), '{} v{}'.format(d.title, d.version))
    flash('文書を保存しました{}。'.format('（第{}版）'.format(d.version) if d.version else ''))
    redirect('/docs/{}'.format(d.id))


@app.post('/docs/<did:int>/delete')
def doc_delete(did):
    _cache.clear()
    u = current_user()
    d = Document.get_or_none(Document.id == did)
    if not d or not can_edit_folder(d.folder, u):
        abort(404)
    fid = d.folder_id
    filestore.remove_files('doc', did)
    d.delete_instance(recursive=True)
    audit('doc_delete', 'doc:{}'.format(did), d.title)
    flash('文書を削除しました。')
    redirect('/docs?folder={}'.format(fid))


# ---------------------------------------------------------------- フォルダ（管理者）
@app.get('/docs/folder/new')
@app.get('/docs/folder/<fid:int>/edit')
def folder_form(fid=None):
    u = current_user()
    if not u.is_admin:
        abort(403)
    f = DocFolder.get_or_none(DocFolder.id == fid) if fid else None
    parents = [x for x in DocFolder.select().order_by(DocFolder.sort) if not f or x.id != f.id]
    return render('docs/folder.html', title='フォルダ設定', f=f, parents=parents, parent_id=query_int('parent'))


@app.post('/docs/folder/save')
def folder_save():
    u = current_user()
    if not u.is_admin:
        abort(403)
    fid = fget('id')
    f = DocFolder.get_or_none(DocFolder.id == int(fid)) if fid.isdigit() else DocFolder()
    f.name = fget('name')[:80] or '新しいフォルダ'
    f.description = fget('description')[:200]
    pid = int(fget('parent') or 0) or None
    f.parent = pid if pid != f.id else None
    f.view_tokens = parse_tokens(flist('view'))
    f.edit_tokens = parse_tokens(flist('edit'))
    f.sort = int(fget('sort') or 0) if fget('sort').lstrip('-').isdigit() else 0
    f.save()
    audit('doc_folder_save', 'folder:{}'.format(f.id), f.name)
    flash('フォルダを保存しました。')
    redirect('/docs?folder={}'.format(f.id))


@app.post('/docs/folder/<fid:int>/delete')
def folder_delete(fid):
    u = current_user()
    if not u.is_admin:
        abort(403)
    f = DocFolder.get_or_none(DocFolder.id == fid)
    if f and not Document.select().where(Document.folder == fid).exists() and not DocFolder.select().where(DocFolder.parent == fid).exists():
        f.delete_instance()
        flash('フォルダを削除しました。')
    else:
        flash('文書またはサブフォルダがあるため削除できません。', 'danger')
    redirect('/docs')
