# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""ログイン・ログアウト・個人設定・マイグループ"""
import datetime
import os

from bottle import request, redirect, abort

from .. import config
from ..web import (app, render, current_user, login_user, logout_user, flash, audit, fget, safe_next,
                   bump_directory, flist, json_response, clean_email)
from ..models import db, User, Group, GroupMember, Department
from ..security import verify_password, hash_password
from ..directory import parse_tokens, expand_targets


# 存在しない職員IDでも同じ時間をかけて検証し、応答時間の差から職員IDの有無を推測されないようにする
_DUMMY_HASH = 'pbkdf2_sha256$260000$a1001c86e56fe4b96a98406e047b7e7b$4336c546cc712a15acca24338f776b7223435843a05cc1684e3090425b70a98c'


def _login_page(**kw):
    demo_users = []
    if config.DEMO_MODE:
        ids = [x for x in (config._get('demo_users', '') or '').split(',') if x.strip()]
        q = User.select().where(User.is_active == True)
        if ids:
            q = q.where(User.login_id.in_(ids))
        else:
            q = q.where(User.prefs.contains('"demo_label"'))
        demo_users = sorted(q, key=lambda u: (u.prefs or {}).get('demo_order', 99))
    return render('login.html', title='ログイン', demo_users=demo_users, user=None, **kw)


@app.get('/login')
def login_form():
    if current_user():
        redirect('/')
    return _login_page(next=request.query.get('next', ''))


@app.post('/login')
def login_submit():
    login_id = fget('login_id')
    password = request.forms.getunicode('password') or ''
    nxt = safe_next(fget('next'))
    u = User.get_or_none((User.login_id == login_id) | ((User.employee_no == login_id) & (User.employee_no != '')))
    now = datetime.datetime.now()
    if u and u.locked_until and u.locked_until > now:
        mins = int((u.locked_until - now).total_seconds() // 60) + 1
        return _login_page(error='ログイン失敗が続いたため一時的にロックされています。約{}分後に再度お試しください。'.format(mins),
                           login_id=login_id, next=nxt)
    if not u:
        verify_password(password, _DUMMY_HASH)
    if not u or not u.is_active or not verify_password(password, u.password_hash):
        if u:
            u.failed_logins += 1
            if u.failed_logins >= config.LOGIN_MAX_FAILURES:
                u.locked_until = now + datetime.timedelta(minutes=config.LOGIN_LOCK_MINUTES)
                u.failed_logins = 0
                audit('login_locked', 'user:{}'.format(u.id), user=u)
            u.save()
        audit('login_failed', login_id)
        return _login_page(error='ログインIDまたはパスワードが正しくありません。', login_id=login_id, next=nxt)
    u.failed_logins = 0
    u.locked_until = None
    u.last_login = now
    u.save()
    login_user(u)
    audit('login', 'user:{}'.format(u.id), user=u)
    redirect(nxt)


@app.post('/demo-login')
def demo_login():
    if not config.DEMO_MODE:
        abort(404)
    uid = request.forms.get('uid') or ''
    u = User.get_or_none((User.id == int(uid)) & (User.is_active == True)) if uid.isdigit() else None
    if not u or 'demo_label' not in (u.prefs or {}):
        redirect('/login')
    u.last_login = datetime.datetime.now()
    u.save()
    login_user(u)
    redirect('/')


@app.post('/logout')
def logout():
    u = current_user()
    if u:
        audit('logout', 'user:{}'.format(u.id))
    logout_user()
    flash('ログアウトしました。', 'info')
    redirect('/login')


@app.get('/logout')
def logout_get():
    # GETでのログアウトはCSRF対策のため確認画面を経由
    return render('confirm_logout.html', title='ログアウト')


# ---------------------------------------------------------------- パスワード
@app.get('/me/password')
def password_form():
    return render('me/password.html', title='パスワード変更', required=request.query.get('required'))


@app.post('/me/password')
def password_submit():
    u = current_user()
    cur = request.forms.getunicode('current') or ''
    new = request.forms.getunicode('new') or ''
    new2 = request.forms.getunicode('new2') or ''
    err = None
    if not verify_password(cur, u.password_hash):
        err = '現在のパスワードが正しくありません。'
    elif len(new) < config.PASSWORD_MIN_LENGTH:
        err = 'パスワードは{}文字以上にしてください。'.format(config.PASSWORD_MIN_LENGTH)
    elif new != new2:
        err = '確認用パスワードが一致しません。'
    elif new == cur:
        err = '現在と異なるパスワードを設定してください。'
    elif new.isdigit() or new.isalpha():
        err = '英字と数字を組み合わせてください。'
    elif config.DEMO_MODE and 'demo_label' in (u.prefs or {}):
        err = 'デモ用アカウントのパスワードは変更できません。'
    if err:
        return render('me/password.html', title='パスワード変更', error=err, required=request.query.get('required'))
    u.password_hash = hash_password(new)
    u.must_change_password = False
    u.session_version += 1     # 他の端末のログインを無効化
    u.save()
    if u.login_id == 'admin':
        try:
            from ..bootstrap import INITIAL_PASSWORD_FILE
            os.remove(INITIAL_PASSWORD_FILE)
        except OSError:
            pass
    login_user(u)
    audit('password_change', 'user:{}'.format(u.id))
    flash('パスワードを変更しました。他の端末ではログアウトされます。')
    redirect('/')


# ---------------------------------------------------------------- 個人設定
@app.get('/me/settings')
def settings_form():
    return render('me/settings.html', title='個人設定', depts=list(Department.select().where(Department.is_active == True).order_by(Department.sort)))


@app.post('/me/settings')
def settings_submit():
    u = current_user()
    prefs = dict(u.prefs or {})
    prefs['mail_notify'] = request.forms.get('mail_notify') == '1'
    prefs['schedule_view'] = fget('schedule_view') if fget('schedule_view') in ('month', 'week', 'group') else 'week'
    prefs['home_dept'] = fget('home_dept')
    u.prefs = prefs
    # 連絡先は本人が更新できる
    u.extension = fget('extension')[:20]
    u.phs = fget('phs')[:20]
    u.email = clean_email(fget('email'))
    u.save()
    bump_directory()
    flash('個人設定を保存しました。')
    redirect('/me/settings')


# ---------------------------------------------------------------- マイグループ（よく使う宛先）
@app.get('/me/groups')
def my_groups_page():
    u = current_user()
    groups = list(Group.select().where(Group.owner == u.id).order_by(Group.name))
    members = {}
    for gm in GroupMember.select(GroupMember.group, GroupMember.user).where(GroupMember.group.in_([g.id for g in groups])):
        members.setdefault(gm.group_id, []).append(gm.user_id)
    return render('me/groups.html', title='マイグループ', groups=groups, members=members)


@app.post('/me/groups/save')
def my_group_save():
    u = current_user()
    gid = request.forms.get('id')
    name = fget('name')[:60]
    if not name:
        flash('グループ名を入力してください。', 'danger')
        redirect('/me/groups')
    tokens = parse_tokens(flist('members'))
    ids = expand_targets(tokens, u.id)
    with db.atomic():
        if gid and gid.isdigit():
            g = Group.get_or_none((Group.id == int(gid)) & (Group.owner == u.id))
            if not g:
                abort(404)
            g.name = name
            g.save()
            GroupMember.delete().where(GroupMember.group == g.id).execute()
        else:
            g = Group.create(name=name, owner=u.id)
        GroupMember.insert_many([{'group': g.id, 'user': i} for i in ids]).execute() if ids else None
    flash('マイグループ「{}」を保存しました（{}名）。'.format(name, len(ids)))
    redirect('/me/groups')


@app.post('/me/groups/<gid:int>/delete')
def my_group_delete(gid):
    u = current_user()
    Group.delete().where((Group.id == gid) & (Group.owner == u.id)).execute()
    flash('マイグループを削除しました。')
    redirect('/me/groups')
