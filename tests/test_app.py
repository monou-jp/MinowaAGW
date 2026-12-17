# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
主要機能の結合テスト（デモデータを一時ディレクトリに作成して実行）
  pip install pytest webtest
  pytest -q
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix='agw-test-')
os.environ['AGW_DATA_DIR'] = TMP
os.environ['AGW_DB_PATH'] = os.path.join(TMP, 'agw.db')
sys.path.insert(0, BASE)
subprocess.check_call([sys.executable, os.path.join(BASE, 'scripts', 'seed_demo.py')], env=dict(os.environ),
                      stdout=subprocess.DEVNULL)

from webtest import TestApp  # noqa: E402
from app import create_app  # noqa: E402
from app.models import (User, Notice, NoticeRecipient, Message, MessageRecipient, WfRequest, WfStep, Event,  # noqa: E402
                        Facility, ChatRoom, Survey, SurveyRecipient, Notification, db)

APP = create_app()


def client(login_id=None, password='demo1234'):
    c = TestApp(APP)
    if login_id:
        r = c.get('/login')
        csrf = r.html.find('input', {'name': '_csrf'})['value']
        r = c.post('/login', {'_csrf': csrf, 'login_id': login_id, 'password': password})
        assert r.status_int in (302, 303), r.text[:500]
        assert '/login' not in r.headers['Location']
    return c


def csrf_of(c):
    r = c.get('/me/settings')
    return r.html.find('meta', {'name': 'csrf'})['content']


def uid(login):
    db.connect(reuse_if_open=True)
    return User.get(User.login_id == login).id


@pytest.fixture(scope='module')
def nurse():
    return client('nurse')


@pytest.fixture(scope='module')
def head():
    return client('ward_head')


@pytest.fixture(scope='module')
def admin():
    return client('sysadmin')


# ------------------------------------------------------------------ 認証・セキュリティ
def test_requires_login():
    c = client()
    r = c.get('/message')
    assert r.status_int == 303 and r.headers['Location'].startswith('/login?next=')
    r = c.get('/api/poll', expect_errors=True)
    assert r.status_int == 401


def test_bad_password_and_lockout():
    c = client()
    for _ in range(5):
        r = c.get('/login')
        csrf = r.html.find('input', {'name': '_csrf'})['value']
        r = c.post('/login', {'_csrf': csrf, 'login_id': 'u1010', 'password': 'wrong'})
        assert r.status_int == 200
    r = c.get('/login')
    csrf = r.html.find('input', {'name': '_csrf'})['value']
    r = c.post('/login', {'_csrf': csrf, 'login_id': 'u1010', 'password': 'demo1234'})
    assert 'ロック' in r.text


def test_login_by_employee_no():
    c = client()
    db.connect(reuse_if_open=True)
    emp = User.get(User.login_id == 'nurse').employee_no
    r = c.get('/login')
    csrf = r.html.find('input', {'name': '_csrf'})['value']
    r = c.post('/login', {'_csrf': csrf, 'login_id': emp, 'password': 'demo1234'})
    assert r.status_int in (302, 303)


def test_csrf_rejected(nurse):
    r = nurse.post('/message/send', {'subject': 'x', 'body': 'y', 'to': 'u:1'}, expect_errors=True)
    assert r.status_int == 303
    r = nurse.post('/api/presence', {'status': 'in'}, expect_errors=True)
    assert r.status_int == 403


def test_admin_only(nurse):
    for p in ('/admin', '/admin/users', '/admin/audit', '/workflow/export.csv'):
        assert nurse.get(p, expect_errors=True).status_int == 403


def test_security_headers(nurse):
    r = nurse.get('/')
    assert "script-src 'self'" in r.headers['Content-Security-Policy']
    assert r.headers['X-Frame-Options'] == 'SAMEORIGIN'


def test_xss_escaped(nurse):
    csrf = csrf_of(nurse)
    payload = '<script>alert(1)</script>'
    r = nurse.post('/message/send', {'_csrf': csrf, 'to': 'u:{}'.format(uid('ward_head')), 'subject': payload, 'body': payload})
    r = r.follow()
    assert payload not in r.text
    assert '&lt;script&gt;' in r.text


# ------------------------------------------------------------------ 全ページ表示
PAGES = ['/', '/schedule', '/schedule?view=month', '/schedule?view=group', '/schedule?view=day', '/schedule/new',
         '/facility', '/presence', '/notice', '/notice?tab=confirm', '/notice?tab=mine', '/notice/new', '/message',
         '/message?box=sent', '/message?box=starred', '/message/new', '/chat', '/chat/new', '/workflow', '/workflow?tab=mine',
         '/workflow?tab=done', '/workflow/new', '/docs', '/survey', '/survey?tab=answered', '/survey/new', '/directory',
         '/notifications', '/me/settings', '/me/password', '/me/groups', '/api/directory', '/api/poll', '/api/presence',
         '/api/notifications', '/api/my-groups']


@pytest.mark.parametrize('path', PAGES)
def test_pages_nurse(nurse, path):
    assert nurse.get(path).status_int == 200


ADMIN_PAGES = ['/admin', '/admin/users', '/admin/users/new', '/admin/departments', '/admin/positions', '/admin/groups',
               '/admin/facilities', '/admin/workflow', '/admin/workflow/1', '/admin/workflow/new', '/admin/audit',
               '/admin/users/import', '/admin/users/export.csv', '/admin/audit.csv', '/workflow?tab=all', '/notice?tab=all',
               '/survey?tab=all', '/docs/folder/new', '/workflow/export.csv?t=1']


@pytest.mark.parametrize('path', ADMIN_PAGES)
def test_pages_admin(admin, path):
    assert admin.get(path).status_int == 200


def test_detail_pages(admin):
    db.connect(reuse_if_open=True)
    for model, prefix in ((Notice, '/notice/'), (Message, '/message/'), (WfRequest, '/workflow/'), (Event, '/schedule/event/'),
                          (Survey, '/survey/')):
        for obj in list(model.select().limit(5)):
            r = admin.get(prefix + str(obj.id), expect_errors=True)
            assert r.status_int in (200, 404), (prefix, obj.id, r.status_int)
    db.connect(reuse_if_open=True)
    for s in list(Survey.select()):
        assert admin.get('/survey/{}/results'.format(s.id)).status_int == 200
    db.connect(reuse_if_open=True)
    for r in list(ChatRoom.select()):
        assert admin.get('/chat/{}'.format(r.id), expect_errors=True).status_int in (200, 404)


# ------------------------------------------------------------------ 通達（確認必須）
def test_notice_confirm_flow(head, nurse):
    csrf = csrf_of(head)
    ward_dept = User.get(User.login_id == 'nurse').department_id
    r = head.post('/notice/save', {'_csrf': csrf, 'title': 'テスト通達', 'body': '本文です', 'category': '通達',
                                   'targets': 'd:{}'.format(ward_dept), 'require_confirm': '1', 'due_date': '2099-01-01',
                                   'allow_comments': '1'})
    assert r.status_int in (302, 303)
    nid = int(re.search(r'/notice/(\d+)', r.headers['Location']).group(1))
    db.connect(reuse_if_open=True)
    n = Notice.get_by_id(nid)
    assert n.recipient_count >= 20
    # 宛先外の職員は見られない
    other = client('director')
    assert other.get('/notice/{}'.format(nid), expect_errors=True).status_int == 403
    # 受信者が確認
    r = nurse.get('/notice/{}'.format(nid))
    assert '確認しました' in r.text
    nurse.post('/notice/{}/confirm'.format(nid), {'_csrf': csrf_of(nurse)})
    rec = NoticeRecipient.get((NoticeRecipient.notice == nid) & (NoticeRecipient.user == uid('nurse')))
    assert rec.confirmed_at is not None
    # 作成者は状況・CSV・再通知
    r = head.get('/notice/{}'.format(nid))
    assert '部署別' in r.text
    r = head.get('/notice/{}/status.csv'.format(nid))
    assert '確認日時' in r.text
    before = Notification.select().count()
    head.post('/notice/{}/remind'.format(nid), {'_csrf': csrf})
    assert Notification.select().count() > before


# ------------------------------------------------------------------ メッセージ
def test_message_thread_and_read(nurse, head):
    csrf = csrf_of(nurse)
    r = nurse.post('/message/send', {'_csrf': csrf, 'to': 'u:{}'.format(uid('ward_head')), 'subject': '確認', 'body': 'よろしく'})
    mid = int(re.search(r'/message/(\d+)', r.headers['Location']).group(1))
    db.connect(reuse_if_open=True)
    assert MessageRecipient.get(MessageRecipient.message == mid).read_at is None
    head.get('/message/{}'.format(mid))
    assert MessageRecipient.get(MessageRecipient.message == mid).read_at is not None
    r = head.post('/message/send', {'_csrf': csrf_of(head), 'to': 'u:{}'.format(uid('nurse')), 'subject': 'Re: 確認',
                                    'body': '了解', 'parent': str(mid)})
    reply = int(re.search(r'/message/(\d+)', r.headers['Location']).group(1))
    assert Message.get_by_id(reply).thread_id == mid
    # 無関係の職員は閲覧不可
    assert client('director').get('/message/{}'.format(mid), expect_errors=True).status_int == 404


def test_message_to_department_expands(nurse):
    db.connect(reuse_if_open=True)
    dept = User.get(User.login_id == 'nurse').department_id
    r = nurse.post('/message/send', {'_csrf': csrf_of(nurse), 'to': 'd:{}'.format(dept), 'subject': '部署宛', 'body': 'x'})
    mid = int(re.search(r'/message/(\d+)', r.headers['Location']).group(1))
    assert MessageRecipient.select().where(MessageRecipient.message == mid).count() >= 20


# ------------------------------------------------------------------ ワークフロー
def test_workflow_approval_chain(nurse):
    db.connect(reuse_if_open=True)
    from app.models import WfTemplate
    t = WfTemplate.get(WfTemplate.name == '物品購入申請')
    r = nurse.post('/workflow/submit/{}'.format(t.id), {'_csrf': csrf_of(nurse), 'f_item': '血圧計', 'f_qty': '1',
                                                        'f_amount': '12000', 'f_reason': '故障のため'})
    assert r.status_int in (302, 303), r.text[:2000]
    rid = int(re.search(r'/workflow/(\d+)', r.headers['Location']).group(1))
    steps = list(WfStep.select().where(WfStep.request == rid).order_by(WfStep.step_no))
    assert len(steps) == 2 and steps[0].status == 'pending'
    # 承認者以外は承認できない
    r = nurse.post('/workflow/{}/act'.format(rid), {'_csrf': csrf_of(nurse), 'action': 'approve'}, expect_errors=True)
    assert r.status_int == 403
    for s in steps:
        db.connect(reuse_if_open=True)
        ap = client(User.get_by_id(s.approver_id).login_id)
        ap.post('/workflow/{}/act'.format(rid), {'_csrf': csrf_of(ap), 'action': 'approve', 'comment': 'OK'})
    assert WfRequest.get_by_id(rid).status == 'approved'


def test_workflow_return_and_resubmit(nurse):
    db.connect(reuse_if_open=True)
    from app.models import WfTemplate
    t = WfTemplate.get(WfTemplate.name == '時間外勤務申請')
    r = nurse.post('/workflow/submit/{}'.format(t.id), {'_csrf': csrf_of(nurse), 'f_date': '2026-10-01', 'f_start': '17:30',
                                                        'f_end': '19:00', 'f_timing': '事後', 'f_detail': '記録'})
    rid = int(re.search(r'/workflow/(\d+)', r.headers['Location']).group(1))
    step = WfStep.get((WfStep.request == rid) & (WfStep.status == 'pending'))
    ap = client(User.get_by_id(step.approver_id).login_id)
    # コメントなしの差戻しは不可
    ap.post('/workflow/{}/act'.format(rid), {'_csrf': csrf_of(ap), 'action': 'return'})
    assert WfRequest.get_by_id(rid).status == 'pending'
    ap.post('/workflow/{}/act'.format(rid), {'_csrf': csrf_of(ap), 'action': 'return', 'comment': '時刻を確認'})
    assert WfRequest.get_by_id(rid).status == 'returned'
    assert nurse.get('/workflow/{}/edit'.format(rid)).status_int == 200
    nurse.post('/workflow/submit/{}'.format(t.id), {'_csrf': csrf_of(nurse), 'request_id': str(rid), 'f_date': '2026-10-01',
                                                    'f_start': '17:30', 'f_end': '18:30', 'f_timing': '事後', 'f_detail': '記録'})
    assert WfRequest.get_by_id(rid).status == 'pending'


def test_workflow_required_fields(nurse):
    r = nurse.post('/workflow/submit/1', {'_csrf': csrf_of(nurse)})
    assert '入力してください' in r.text or '選択' in r.text


# ------------------------------------------------------------------ スケジュール・施設
def test_schedule_and_facility_conflict(nurse, head):
    db.connect(reuse_if_open=True)
    fac = Facility.get(Facility.name == '第2会議室')
    data = {'_csrf': csrf_of(nurse), 'title': 'テスト会議', 'category': 'meeting', 'd1': '2099-05-01', 't1': '10:00',
            'd2': '2099-05-01', 't2': '11:00', 'facility_id': str(fac.id), 'attendees': 'u:{}'.format(uid('ward_head')), 'force': '1'}
    r = nurse.post('/schedule/save', data)
    assert r.status_int in (302, 303)
    data['_csrf'] = csrf_of(head)
    data['t1'], data['t2'] = '10:30', '11:30'
    r = head.post('/schedule/save', data)
    assert r.status_int == 200 and '予約済み' in r.text
    # 繰り返し予定
    r = nurse.post('/schedule/save', {'_csrf': csrf_of(nurse), 'title': '週次MTG', 'category': 'meeting', 'd1': '2099-06-01',
                                      't1': '09:00', 'd2': '2099-06-01', 't2': '09:30', 'repeat': 'weekly', 'until': '2099-06-29', 'force': '1'})
    assert Event.select().where(Event.title == '週次MTG').count() == 5


def test_free_time_api(nurse):
    r = nurse.post('/api/schedule/free', {'_csrf': csrf_of(nurse), 'date': '2099-05-01', 'attendees': 'u:{}'.format(uid('ward_head'))},
                   headers={'X-CSRF-Token': csrf_of(nurse)})
    assert r.json['ok'] and r.json['free']


# ------------------------------------------------------------------ 在席・チャット・アンケート
def test_presence(nurse):
    c = csrf_of(nurse)
    r = nurse.post('/api/presence', {'status': 'meeting', 'note': '第1会議室'}, headers={'X-CSRF-Token': c})
    assert r.json['label'] == '会議中'
    rows = nurse.get('/api/presence').json['rows']
    assert any(x[0] == uid('nurse') and x[1] == 'meeting' for x in rows)


def test_chat_flow(nurse, head):
    r = nurse.get('/chat/dm/{}'.format(uid('ward_head')))
    rid = int(r.headers['Location'].rsplit('/', 1)[1])
    c = csrf_of(nurse)
    p = nurse.post('/api/chat/{}/post'.format(rid), {'body': 'こんにちは'}, headers={'X-CSRF-Token': c}).json['post']
    j = head.get('/api/chat/{}/posts?after={}'.format(rid, p['id'] - 1)).json
    assert any(x['b'] == 'こんにちは' for x in j['posts'])
    assert client('director').get('/api/chat/{}/posts?after=0'.format(rid), expect_errors=True).status_int == 403


def test_survey_flow(head, nurse):
    import json
    dept = User.get(User.login_id == 'nurse').department_id
    qs = [{'kind': 'single', 'text': '参加しますか', 'options': ['はい', 'いいえ'], 'required': True},
          {'kind': 'scale', 'text': '満足度', 'required': True}]
    r = head.post('/survey/save', {'_csrf': csrf_of(head), 'title': 'テスト調査', 'targets': 'd:{}'.format(dept),
                                   'questions_json': json.dumps(qs), 'anonymous': '1'})
    sid = int(re.search(r'/survey/(\d+)', r.headers['Location']).group(1))
    page = nurse.get('/survey/{}'.format(sid))
    qids = [int(x) for x in re.findall(r'name="q(\d+)"', page.text)]
    nurse.post('/survey/{}/answer'.format(sid), {'_csrf': csrf_of(nurse), 'q{}'.format(qids[0]): 'はい', 'q{}'.format(qids[-1]): '4'})
    db.connect(reuse_if_open=True)
    assert Survey.get_by_id(sid).response_count == 1
    from app.models import SurveyResponse
    assert SurveyResponse.get(SurveyResponse.survey == sid).user_id is None   # 匿名
    r = head.get('/survey/{}/results'.format(sid))
    assert '回答 1' in r.text
    assert nurse.get('/survey/{}/results'.format(sid), expect_errors=True).status_int == 403


# ------------------------------------------------------------------ 文書の権限
def test_doc_folder_permission():
    from app.models import DocFolder, Document
    db.connect(reuse_if_open=True)
    restricted = DocFolder.get(DocFolder.name == '委員会議事録')
    d = Document.get(Document.folder == restricted.id)
    from app.models import GroupMember
    members = set(m.user_id for m in GroupMember.select())
    o = User.select().where((User.role == 'user') & User.id.not_in(list(members)) & (User.login_id.startswith('u'))).first()
    outsider = client(o.login_id)
    assert outsider.get('/docs/{}'.format(d.id), expect_errors=True).status_int == 404
    assert outsider.get('/files/{}'.format(d.file_id), expect_errors=True).status_int == 404
    assert client('sysadmin').get('/files/{}'.format(d.file_id)).status_int == 200


# ------------------------------------------------------------------ 管理
def test_admin_user_create_and_disable(admin):
    c = csrf_of(admin)
    r = admin.post('/admin/users/save', {'_csrf': c, 'login_id': 'newbie', 'name': '新人 太郎', 'kana': 'しんじん たろう',
                                         'password': 'Temp12345', 'role': 'user', 'is_active': '1'})
    assert r.status_int in (302, 303)
    newbie = client('newbie', 'Temp12345')
    assert newbie.get('/').headers['Location'].startswith('/me/password')   # 初回はパスワード変更を強制
    nid = uid('newbie')
    admin.post('/admin/users/save', {'_csrf': c, 'id': str(nid), 'login_id': 'newbie', 'name': '新人 太郎', 'role': 'user'})
    assert newbie.get('/me/settings', expect_errors=True).status_int == 303   # 無効化で即ログアウト


def test_admin_csv_import(admin):
    csv_text = '職員ID,氏名,ふりがな,部署,役職,職種\nimp001,取込 花子,とりこみ はなこ,外来,スタッフ,看護師\nimp002,取込 次郎,,存在しない部署,,\n'
    r = admin.post('/admin/users/import', {'_csrf': csrf_of(admin), 'dry': ''},
                   upload_files=[('csv', 'u.csv', csv_text.encode('cp932'))])
    assert '新規 1名' in r.text and 'エラー 1件' in r.text
    db.connect(reuse_if_open=True)
    assert User.get_or_none(User.login_id == 'imp001') is not None


def test_directory_version_bumps(admin):
    v1 = admin.get('/api/poll').json['dv']
    admin.post('/me/settings', {'_csrf': csrf_of(admin), 'extension': '9999', 'schedule_view': 'week'})
    v2 = admin.get('/api/poll').json['dv']
    assert v1 != v2


# ------------------------------------------------------------------ 公開前の監査で追加したテスト
CRLF = chr(13) + chr(10)


def test_safe_next_blocks_open_redirect():
    from app.web import safe_next
    assert safe_next('/notice/1?tab=mine') == '/notice/1?tab=mine'
    for bad in ('//evil.example', '/' + chr(92) + 'evil.example', 'https://evil.example', 'javascript:alert(1)',
                '/ok' + CRLF + 'Set-Cookie: x=1', '', None):
        assert safe_next(bad) == '/'


def test_back_param_open_redirect(nurse):
    c = csrf_of(nurse)
    for bad in ('//evil.example/x', '/' + chr(92) + 'evil.example'):
        r = nurse.post('/message/bulk', {'_csrf': c, 'action': 'read', 'ids': '1', '_back': bad})
        assert urlparse(r.headers['Location']).path == '/message' and urlparse(r.headers['Location']).netloc in ('', 'localhost:80')
    r = nurse.post('/message/bulk', {'_csrf': c, 'action': 'read', 'ids': '1', '_back': '/notice'})
    assert urlparse(r.headers['Location']).path == '/notice'


def test_csv_formula_injection_is_neutralized(admin):
    c = csrf_of(admin)
    admin.post('/admin/users/save', {'_csrf': c, 'login_id': 'csvx', 'name': '=HYPERLINK("http://evil.example")',
                                     'password': 'Temp12345', 'role': 'user', 'is_active': '1'})
    text = admin.get('/admin/users/export.csv').text
    assert "'=HYPERLINK" in text and ',=HYPERLINK' not in text


def test_clean_email():
    from app.web import clean_email
    assert clean_email('taro@example.jp') == 'taro@example.jp'
    for bad in ('a@b', 'a@b.jp' + CRLF + 'Bcc: x@y.jp', 'a b@c.jp', 'a@@b.jp', 'a@b.jp,c@d.jp', '<a@b.jp>', ''):
        assert clean_email(bad) == ''


def test_dangerous_attachment_types_are_rejected(nurse):
    c = csrf_of(nurse)
    for name in ('x.svg', 'x.svgz', 'x.html', 'x.exe'):
        r = nurse.post('/message/send', {'_csrf': c, 'to': 'u:{}'.format(uid('ward_head')), 'subject': 'att', 'body': 'b'},
                       upload_files=[('files', name, b'data')])
        assert '添付できません' in r.text, name


def test_initial_admin_password_is_random(monkeypatch):
    from app import bootstrap
    monkeypatch.delenv('AGW_INITIAL_ADMIN_PASSWORD', raising=False)
    a, b = bootstrap._initial_admin_password(), bootstrap._initial_admin_password()
    assert a != b and len(a) >= 12 and a not in ('admin', 'password')
    with open(bootstrap.INITIAL_PASSWORD_FILE, encoding='utf-8') as f:
        assert b in f.read()
    os.remove(bootstrap.INITIAL_PASSWORD_FILE)
    monkeypatch.setenv('AGW_INITIAL_ADMIN_PASSWORD', 'FromEnv12345')
    assert bootstrap._initial_admin_password() == 'FromEnv12345'
    assert not os.path.exists(bootstrap.INITIAL_PASSWORD_FILE)


def test_x_forwarded_for_not_trusted_by_default():
    from app.models import AuditLog
    c = TestApp(APP)
    r = c.get('/login')
    csrf = r.html.find('input', {'name': '_csrf'})['value']
    c.post('/login', {'_csrf': csrf, 'login_id': 'nobody-here', 'password': 'x'}, headers={'X-Forwarded-For': '203.0.113.9'})
    db.connect(reuse_if_open=True)
    row = AuditLog.select().where(AuditLog.target == 'nobody-here').order_by(AuditLog.id.desc()).first()
    assert row is not None and row.ip != '203.0.113.9'


def test_source_link_is_shown_for_agpl(nurse):
    assert 'ソースコード' in nurse.get('/').text
    assert 'ソースコード' in TestApp(APP).get('/login').text


def teardown_module(module):
    shutil.rmtree(TMP, ignore_errors=True)
