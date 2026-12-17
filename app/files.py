# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""添付ファイルの保存・取得"""
import mimetypes
import os
import uuid
import datetime

from bottle import request

from . import config
from .models import File

BLOCKED_EXT = {'.exe', '.bat', '.cmd', '.com', '.scr', '.js', '.mjs', '.vbs', '.vbe', '.wsf', '.ps1', '.msi', '.dll', '.jar',
               '.html', '.htm', '.xhtml', '.shtml', '.svg', '.svgz', '.hta', '.lnk', '.reg'}
# ブラウザ内で直接表示してよい形式（これ以外は常にダウンロード扱い）
INLINE_MIMES = {'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'application/pdf'}


class UploadError(Exception):
    pass


def uploads(field='files'):
    """フォームの添付ファイル一覧（空欄は除く）"""
    try:
        return [f for f in request.files.getall(field) if f and f.raw_filename]
    except Exception:
        return []


def save_uploads(owner_type, owner_id, user, field='files'):
    items = uploads(field)
    if not items:
        return []
    if not config.UPLOAD_ENABLED:
        raise UploadError('デモ環境ではファイル添付は動作しません。')
    saved = []
    limit = config.UPLOAD_MAX_MB * 1024 * 1024
    for up in items:
        name = os.path.basename(up.raw_filename.replace('\\', '/'))
        try:
            name = name.encode('latin-1').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        ext = os.path.splitext(name)[1].lower()
        if ext in BLOCKED_EXT:
            raise UploadError('この種類のファイル（{}）は添付できません。'.format(ext))
        sub = datetime.date.today().strftime('%Y%m')
        folder = os.path.join(config.UPLOAD_DIR, sub)
        os.makedirs(folder, exist_ok=True)
        stored = '{}/{}{}'.format(sub, uuid.uuid4().hex, ext)
        path = os.path.join(config.UPLOAD_DIR, stored)
        size = 0
        with open(path, 'wb') as out:
            while True:
                chunk = up.file.read(65536)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    out.close()
                    os.remove(path)
                    raise UploadError('ファイルサイズの上限（{}MB）を超えています: {}'.format(config.UPLOAD_MAX_MB, name))
                out.write(chunk)
        mime = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        saved.append(File.create(owner_type=owner_type, owner_id=owner_id, orig_name=name[:200],
                                 stored_name=stored, size=size, mime=mime, uploaded_by=user.id))
    return saved


def files_for(owner_type, owner_id):
    return list(File.select().where((File.owner_type == owner_type) & (File.owner_id == owner_id)).order_by(File.id))


def path_of(f):
    return os.path.join(config.UPLOAD_DIR, f.stored_name)


def remove_files(owner_type, owner_id):
    """添付ファイルのレコードと実体を削除する"""
    for f in files_for(owner_type, owner_id):
        try:
            os.remove(path_of(f))
        except OSError:
            pass
    File.delete().where((File.owner_type == owner_type) & (File.owner_id == owner_id)).execute()
