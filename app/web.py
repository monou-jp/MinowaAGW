# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""Webアプリ共通部品: Bottleアプリ本体・テンプレート・セッション・CSRF・権限・通知"""
import datetime
import hmac
import json
import math
import os
import re
import time

import bottle
from bottle import request, response, redirect, abort, HTTPResponse
import jinja2
from markupsafe import Markup, escape

from . import config, security
from .models import db, User, Notification, AuditLog, Setting

bottle.BaseRequest.MEMFILE_MAX = 1024 * 1024 * 2
app = bottle.Bottle()

PUBLIC_PREFIXES = ('/login', '/static/', '/favicon.ico', '/demo-login', '/healthz', '/info')
WEEKDAYS = '月火水木金土日'

# ======================================================================= テンプレート
_cache_dir = os.path.join(config.DATA_DIR, 'cache', 'jinja')
os.makedirs(_cache_dir, exist_ok=True)

jinja = jinja2.Environment(
    loader=jinja2.FileSystemLoader(config.TEMPLATE_DIR),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
    bytecode_cache=jinja2.FileSystemBytecodeCache(_cache_dir),
    auto_reload=True,
    extensions=['jinja2.ext.loopcontrols'],
)

_URL_RE = re.compile(r'(https?://[^\s<>"\'）」]+)')


def f_text(value):
    """プレーンテキスト → エスケープ + URLリンク化 + 改行"""
    if not value:
        return ''
    s = str(escape(value))
    s = _URL_RE.sub(lambda m: '<a href="{0}" target="_blank" rel="noopener noreferrer">{0}</a>'.format(m.group(1)), s)
    return Markup(s.replace('\n', '<br>'))


def f_date(d, fmt='md'):
    if not d:
        return ''
    if isinstance(d, str):
        return d
    wd = WEEKDAYS[d.weekday()]
    if fmt == 'md':
        return '{}/{}({})'.format(d.month, d.day, wd)
    if fmt == 'ymd':
        return '{}/{}/{}({})'.format(d.year, d.month, d.day, wd)
    if fmt == 'iso':
        return d.strftime('%Y-%m-%d')
    return d.strftime(fmt)


def f_dt(d, fmt='auto'):
    if not d:
        return ''
    if fmt == 'hm':
        return d.strftime('%H:%M')
    if fmt == 'full':
        return '{} {}'.format(f_date(d, 'ymd'), d.strftime('%H:%M'))
    today = datetime.date.today()
    if d.date() == today:
        return d.strftime('%H:%M')
    if d.year == today.year:
        return '{} {}'.format(f_date(d), d.strftime('%H:%M'))
    return '{} {}'.format(f_date(d, 'ymd'), d.strftime('%H:%M'))


def f_ago(d):
    if not d:
        return ''
    sec = (datetime.datetime.now() - d).total_seconds()
    if sec < 60:
        return 'たった今'
    if sec < 3600:
        return '{}分前'.format(int(sec // 60))
    if sec < 86400:
        return '{}時間前'.format(int(sec // 3600))
    if sec < 86400 * 7:
        return '{}日前'.format(int(sec // 86400))
    return f_date(d.date(), 'ymd')


def f_filesize(n):
    n = n or 0
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024:
            return '{:.0f}{}'.format(n, unit) if unit == 'B' else '{:.1f}{}'.format(n, unit)
        n /= 1024.0
    return '{:.1f}TB'.format(n)


def icon(name, cls=''):
    return Markup('<svg class="i {}" aria-hidden="true"><use href="/static/icons.svg?v={}#{}"></use></svg>'
                  .format(escape(cls), config.APP_VERSION, escape(name)))


def f_js(obj):
    """<script type="application/json"> に埋め込むためのJSON（</script> 等を無害化）"""
    s = json.dumps(obj, ensure_ascii=False, default=_json_default, separators=(',', ':'))
    return Markup(s.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026'))


jinja.filters.update(js=f_js, text=f_text, date=f_date, dt=f_dt, ago=f_ago, filesize=f_filesize)
jinja.globals.update(icon=icon, config=config, WEEKDAYS=WEEKDAYS)


def render(name, **ctx):
    user = current_user()
    sess = request.environ.get('agw.session') or {}
    ctx.setdefault('user', user)
    ctx.setdefault('csrf', sess.get('c', ''))
    ctx.setdefault('request', request)
    ctx.setdefault('path', request.path)
    ctx['flash'] = pop_flash()
    if user is not None and 'badges' not in ctx:
        ctx['badges'] = badge_counts(user.id)
    ctx.setdefault('dir_version', directory_version())
    return jinja.get_template(name).render(**ctx)


# ======================================================================= セッション
def _session():
    return request.environ.get('agw.session')


def current_user():
    return request.environ.get('agw.user')


def set_session_cookie(data):
    response.set_cookie(security.COOKIE_NAME, security.sign(data, config.SECRET_KEY), path='/',
                        httponly=True, samesite='Lax', secure=config.SECURE_COOKIE,
                        max_age=config.SESSION_HOURS * 3600)


def login_user(user):
    data = security.new_session(user.id, user.session_version)
    request.environ['agw.session'] = data
    request.environ['agw.session_dirty'] = True
    request.environ['agw.user'] = user


def logout_user():
    data = security.new_session(0, 0)
    request.environ['agw.session'] = data
    request.environ['agw.session_dirty'] = True
    request.environ['agw.user'] = None


def flash(message, kind='success'):
    s = _session()
    if s is not None:
        s['f'] = [kind, message]
        request.environ['agw.session_dirty'] = True


def pop_flash():
    s = _session()
    if s and s.get('f'):
        f = s.pop('f')
        request.environ['agw.session_dirty'] = True
        return {'kind': f[0], 'message': f[1]}
    return None


def _load_session():
    """Cookieからセッションとユーザーを復元し、CSRF・ログイン必須をチェックする"""
    path = request.path
    raw = request.get_cookie(security.COOKIE_NAME)
    data = security.unsign(raw, config.SECRET_KEY, max_age=config.SESSION_HOURS * 3600) if raw else None
    user = None
    if data and data.get('u'):
        user = User.get_or_none(User.id == data['u'])
        if user is None or not user.is_active or user.session_version != data.get('v'):
            user = None
            data = None
    if data is None:
        data = security.new_session(0, 0)
        request.environ['agw.session_dirty'] = True
    elif time.time() - data.get('t', 0) > 1800:
        data['t'] = int(time.time())          # スライディング有効期限
        request.environ['agw.session_dirty'] = True
    request.environ['agw.session'] = data
    request.environ['agw.user'] = user

    if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        token = request.headers.get('X-CSRF-Token') or request.forms.get('_csrf')
        if not token or not hmac.compare_digest(str(token), str(data.get('c', ''))):
            if path.startswith('/api/') or request.headers.get('X-Requested-With'):
                raise HTTPResponse(json.dumps({'ok': False, 'error': '画面の有効期限が切れました。再読み込みしてください。'}),
                                   status=403, headers={'Content-Type': 'application/json'})
            flash('画面の有効期限が切れたため、操作を中止しました。もう一度お試しください。', 'danger')
            raise HTTPResponse(status=303, headers={'Location': safe_next(_referer_path(), '/')})

    if user is None and not path.startswith(PUBLIC_PREFIXES):
        if path.startswith('/api/'):
            raise HTTPResponse(json.dumps({'ok': False, 'error': 'ログインが必要です。'}), status=401,
                               headers={'Content-Type': 'application/json'})
        if path == '/' and config.DEMO_MODE:
            raise HTTPResponse(status=303, headers={'Location': '/info'})
        nxt = request.fullpath + ('?' + request.query_string if request.query_string else '')
        raise HTTPResponse(status=303, headers={
            'Location': '/login' + ('?next=' + bottle.urlquote(nxt) if path != '/' else '')})

    if user is not None and user.must_change_password and not path.startswith(('/me/password', '/logout', '/api/', '/static/')):
        raise HTTPResponse(status=303, headers={'Location': '/me/password?required=1'})


def _referer_path():
    ref = request.headers.get('Referer') or ''
    host = request.urlparts.netloc
    if '://' in ref:
        rest = ref.split('://', 1)[1]
        if rest.split('/', 1)[0] != host:
            return '/'
        return '/' + rest.split('/', 1)[1] if '/' in rest else '/'
    return ref or '/'


def _decorate(resp):
    """レスポンス（通常 / HTTPResponse どちらでも）にセッションCookieとセキュリティヘッダーを付与"""
    env = request.environ
    if env.get('agw.session_dirty') and env.get('agw.session') is not None:
        resp.set_cookie(security.COOKIE_NAME, security.sign(env['agw.session'], config.SECRET_KEY), path='/',
                        httponly=True, samesite='Lax', secure=config.SECURE_COOKIE,
                        max_age=config.SESSION_HOURS * 3600)
        env['agw.session_dirty'] = False
    h = resp.headers
    h['X-Content-Type-Options'] = 'nosniff'
    h['X-Frame-Options'] = 'SAMEORIGIN'
    h['Referrer-Policy'] = 'same-origin'
    if 'Content-Security-Policy' not in h:
        h['Content-Security-Policy'] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                        "img-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; "
                                        "base-uri 'self'; form-action 'self'; object-src 'none'")
    if 'Cache-Control' not in h:
        h['Cache-Control'] = 'no-store'
    if config.SECURE_COOKIE:
        h['Strict-Transport-Security'] = 'max-age=31536000'


def agw_plugin(callback):
    def wrapper(*args, **kwargs):
        if request.path.startswith('/static/'):
            return callback(*args, **kwargs)
        if config.DEMO_MODE and not config.IS_CGI:
            from . import demo
            demo.maybe_reset()       # 常駐動作のデモでも定期リセット（ファイル時刻を見るだけ）
        db.connect(reuse_if_open=True)
        try:
            try:
                _load_session()
                rv = callback(*args, **kwargs)
            except HTTPResponse as r:
                if not isinstance(r, bottle.HTTPError):
                    _decorate(r)
                else:
                    _decorate(response)
                raise
            if isinstance(rv, HTTPResponse):
                _decorate(rv)
            else:
                _decorate(response)
            return rv
        finally:
            if not db.is_closed() and not db.in_transaction():
                db.close()
    return wrapper


app.install(agw_plugin)


# ======================================================================= 権限・ユーティリティ
def require_admin():
    u = current_user()
    if u is None or not u.is_admin:
        abort(403, 'この操作には管理者権限が必要です。')
    return u


def client_ip():
    if config.TRUST_PROXY:
        fwd = request.environ.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
        if fwd:
            return fwd[:64]
    return request.environ.get('REMOTE_ADDR', '')


def audit(action, target='', detail='', user=None):
    u = user or current_user()
    try:
        AuditLog.create(user=u.id if u else None, action=action, target=str(target)[:255],
                        detail=str(detail)[:2000], ip=client_ip())
    except Exception:
        pass


def json_response(data, status=200):
    response.status = status
    response.content_type = 'application/json; charset=utf-8'
    return json.dumps(data, ensure_ascii=False, default=_json_default, separators=(',', ':'))


def _json_default(o):
    if isinstance(o, (datetime.datetime, datetime.date)):
        return o.isoformat()
    raise TypeError(repr(o))


def wants_json():
    return request.headers.get('X-Requested-With') == 'fetch' or 'application/json' in (request.headers.get('Accept') or '')


def back(default='/'):
    """_back フォーム値または Referer（同一ホストのパスのみ）へ戻る"""
    ref = request.forms.get('_back')
    if not ref:
        ref = _referer_path() if request.headers.get('Referer') else default
    redirect(safe_next(ref, default))


def safe_next(url, default='/'):
    """同一サイト内のパスだけを許可する（オープンリダイレクト対策）。
    `//host` や `/` + バックスラッシュ + `host` のほか、制御文字・改行を含むものも拒否する。"""
    if (url and url.startswith('/') and not url.startswith('//') and chr(92) not in url
            and not any(ord(c) < 32 or ord(c) == 127 for c in url)):
        return url
    return default


def csv_safe(v):
    """CSV の数式インジェクション対策（Excel 等が式として解釈する先頭文字を無害化）"""
    if isinstance(v, str) and v and v[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + v
    return v


def clean_email(v):
    """メールアドレスの簡易検証（ヘッダーインジェクション防止）。不正な値は空文字にする"""
    v = (v or '').strip()[:120]
    if v.count('@') != 1 or any(c.isspace() or c in '<>,;()"' or ord(c) < 32 for c in v):
        return ''
    local, _, domain = v.partition('@')
    return v if local and '.' in domain else ''


class _SafeCsvWriter(object):
    def __init__(self, w):
        self._w = w

    def writerow(self, row):
        self._w.writerow([csv_safe(c) for c in row])


def csv_writer(buf):
    """数式インジェクション対策済みの csv.writer"""
    import csv
    return _SafeCsvWriter(csv.writer(buf))


def form_int(name, default=None):
    try:
        return int(request.forms.get(name))
    except (TypeError, ValueError):
        return default


def query_int(name, default=None):
    try:
        return int(request.query.get(name))
    except (TypeError, ValueError):
        return default


def fget(name, default=''):
    """フォーム値（UTF-8で取得・前後空白除去）"""
    v = request.forms.getunicode(name)
    if v is None:
        return default
    return v.strip()


def qget(name, default=''):
    v = request.query.getunicode(name)
    if v is None:
        return default
    return v.strip()


def _u(v):
    try:
        return v.encode('latin-1').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return v


def flist(name):
    """同名フィールドの複数値（UTF-8に変換）"""
    return [v for v in (_u(x).strip() for x in request.forms.getall(name)) if v]


class Pager(object):
    def __init__(self, query, per_page=30, page=None):
        self.per_page = per_page
        self.page = max(1, page or query_int('page', 1) or 1)
        self.total = query.count()
        self.pages = max(1, int(math.ceil(self.total / float(per_page))))
        self.page = min(self.page, self.pages)
        self.items = list(query.paginate(self.page, per_page))

    def url(self, page):
        q = dict(request.query.decode())
        q['page'] = page
        return request.path + '?' + bottle.urlencode(q)


def parse_date(s):
    try:
        return datetime.datetime.strptime(s, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def parse_dt(date_s, time_s='00:00'):
    try:
        return datetime.datetime.strptime('{} {}'.format(date_s, time_s or '00:00'), '%Y-%m-%d %H:%M')
    except (TypeError, ValueError):
        return None


# ======================================================================= 通知・バッジ
def notify(user_ids, kind, title, url=''):
    """アプリ内通知を一括作成（送信者自身は除外）"""
    me = current_user()
    ids = [i for i in set(user_ids) if not (me and i == me.id)]
    if not ids:
        return
    ts = datetime.datetime.now()
    rows = [{'user': i, 'kind': kind, 'title': title[:250], 'url': url, 'created_at': ts} for i in ids]
    with db.atomic():
        for i in range(0, len(rows), 200):
            Notification.insert_many(rows[i:i + 200]).execute()
    # メール通知は scripts/send_notifications.py（cron）がまとめて送信する


def badge_counts(uid):
    """サイドバーのバッジ数。poll.py と同じSQLを使う"""
    from .poll_core import counts
    try:
        return counts(db.connection(), uid)
    except Exception:
        return {}


def directory_version():
    return Setting.get_value('dir_version', '1')


def bump_directory():
    """職員・部署・役職・グループの変更時に呼ぶ（クライアントのキャッシュを更新させる）"""
    Setting.set_value('dir_version', str(int(time.time() * 1000)))


@app.error(404)
def _e404(err):
    return _error_page(404, 'ページが見つかりません', 'URLが間違っているか、削除された可能性があります。')


@app.error(403)
def _e403(err):
    return _error_page(403, 'アクセスできません', err.body if isinstance(err.body, str) else '権限がありません。')


@app.error(500)
def _e500(err):
    import logging
    logging.getLogger('agw').error('500: %s\n%s', err.exception, err.traceback)
    return _error_page(500, 'エラーが発生しました', '時間をおいて再度お試しください。問題が続く場合は管理者へご連絡ください。')


def _error_page(code, title, message):
    try:
        if request.path.startswith('/api/'):
            return json_response({'ok': False, 'error': message}, code)
        db.connect(reuse_if_open=True)
        try:
            return render('error.html', code=code, title=title, message=message)
        finally:
            _decorate(response)
    except Exception:
        return '<h1>{}</h1><p>{}</p>'.format(code, escape(message))
