# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""データモデル（Peewee / SQLite）"""
import datetime
import json

from peewee import (SqliteDatabase, Model, AutoField, CharField, TextField, IntegerField,
                    BooleanField, DateTimeField, DateField, ForeignKeyField, DeferredForeignKey,
                    fn)

from . import config

db = SqliteDatabase(None)
now = datetime.datetime.now


def init_db(path=None):
    db.init(path or config.DB_PATH, pragmas={
        'journal_mode': config.DB_JOURNAL_MODE.lower(),
        'foreign_keys': 1,
        'busy_timeout': 5000,
        'synchronous': 'normal',
        'cache_size': -8000,
    })
    return db


class JSONField(TextField):
    def db_value(self, value):
        return None if value is None else json.dumps(value, ensure_ascii=False)

    def python_value(self, value):
        if value is None or value == '':
            return None
        try:
            return json.loads(value)
        except ValueError:
            return None


class Base(Model):
    class Meta:
        database = db
        legacy_table_names = False


# ---------------------------------------------------------------- 設定・組織
class Setting(Base):
    key = CharField(primary_key=True)
    value = TextField(null=True)

    @classmethod
    def get_value(cls, key, default=None):
        row = cls.get_or_none(cls.key == key)
        return row.value if row else default

    @classmethod
    def set_value(cls, key, value):
        cls.insert(key=key, value=str(value)).on_conflict_replace().execute()


class Department(Base):
    id = AutoField()
    name = CharField()
    kana = CharField(default='')
    parent = ForeignKeyField('self', null=True, backref='children', on_delete='SET NULL')
    manager = DeferredForeignKey('User', null=True, on_delete='SET NULL')
    sort = IntegerField(default=0)
    is_active = BooleanField(default=True)


class Position(Base):
    id = AutoField()
    name = CharField(unique=True)
    rank = IntegerField(default=50)   # 小さいほど上位（並び順用）
    is_active = BooleanField(default=True)


class User(Base):
    id = AutoField()
    login_id = CharField(unique=True)
    password_hash = CharField()
    name = CharField()
    kana = CharField(default='')
    employee_no = CharField(default='', index=True)
    email = CharField(default='')
    department = ForeignKeyField(Department, null=True, backref='members', on_delete='SET NULL')
    position = ForeignKeyField(Position, null=True, backref='members', on_delete='SET NULL')
    job_title = CharField(default='')       # 職種（医師・看護師など）
    extension = CharField(default='')       # 内線
    phs = CharField(default='')             # 院内PHS
    role = CharField(default='user')        # admin / user
    is_active = BooleanField(default=True, index=True)
    session_version = IntegerField(default=1)
    must_change_password = BooleanField(default=False)
    failed_logins = IntegerField(default=0)
    locked_until = DateTimeField(null=True)
    last_login = DateTimeField(null=True)
    created_at = DateTimeField(default=now)
    prefs = JSONField(default=dict)
    # 在席情報
    p_status = CharField(default='off')     # presence.STATUSES のキー
    p_note = CharField(default='')
    p_until = CharField(default='')         # 戻り予定（自由入力 "15:00" など）
    p_updated = DateTimeField(null=True)

    @property
    def is_admin(self):
        return self.role == 'admin'

    @property
    def initial(self):
        return (self.name or '?')[:1]


class Group(Base):
    """委員会・チームなど部署を横断するグループ"""
    id = AutoField()
    name = CharField()
    description = TextField(default='')
    owner = ForeignKeyField(User, null=True, backref='owned_groups', on_delete='CASCADE')  # null=全体公開(管理者管理)
    created_at = DateTimeField(default=now)


class GroupMember(Base):
    group = ForeignKeyField(Group, backref='members', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='group_links', on_delete='CASCADE')

    class Meta:
        indexes = ((('group', 'user'), True),)


# ---------------------------------------------------------------- 添付ファイル
class File(Base):
    id = AutoField()
    owner_type = CharField(index=True)   # message / notice / doc / wf / chat
    owner_id = IntegerField(null=True, index=True)
    orig_name = CharField()
    stored_name = CharField()
    size = IntegerField(default=0)
    mime = CharField(default='application/octet-stream')
    uploaded_by = ForeignKeyField(User, null=True, on_delete='SET NULL')
    created_at = DateTimeField(default=now)


# ---------------------------------------------------------------- スケジュール・施設
class Facility(Base):
    id = AutoField()
    name = CharField()
    category = CharField(default='会議室')    # 会議室 / 診察・処置室 / 備品 / 車両 ...
    location = CharField(default='')
    capacity = IntegerField(default=0)
    description = TextField(default='')
    sort = IntegerField(default=0)
    is_active = BooleanField(default=True)


class Event(Base):
    id = AutoField()
    title = CharField()
    category = CharField(default='meeting')
    start = DateTimeField(index=True)
    end = DateTimeField(index=True)
    all_day = BooleanField(default=False)
    location = CharField(default='')
    description = TextField(default='')
    owner = ForeignKeyField(User, backref='owned_events', on_delete='CASCADE')
    facility = ForeignKeyField(Facility, null=True, backref='events', on_delete='SET NULL')
    is_private = BooleanField(default=False)
    series_id = CharField(null=True, index=True)
    repeat = JSONField(null=True)
    created_at = DateTimeField(default=now)
    updated_at = DateTimeField(default=now)


class EventAttendee(Base):
    event = ForeignKeyField(Event, backref='attendees', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='attending', on_delete='CASCADE')

    class Meta:
        indexes = ((('event', 'user'), True), (('user', 'event'), False))


# ---------------------------------------------------------------- メッセージ
class Message(Base):
    id = AutoField()
    sender = ForeignKeyField(User, backref='sent_messages', on_delete='CASCADE')
    subject = CharField()
    body = TextField()
    thread_id = IntegerField(null=True, index=True)
    parent_id = IntegerField(null=True)
    important = BooleanField(default=False)
    sender_deleted = BooleanField(default=False)
    file_count = IntegerField(default=0)
    created_at = DateTimeField(default=now, index=True)


class MessageRecipient(Base):
    message = ForeignKeyField(Message, backref='recipients', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='inbox', on_delete='CASCADE')
    kind = CharField(default='to')   # to / cc
    read_at = DateTimeField(null=True)
    starred = BooleanField(default=False)
    deleted = BooleanField(default=False)

    class Meta:
        indexes = ((('user', 'read_at'), False), (('message', 'user'), True))


# ---------------------------------------------------------------- 通達（回覧・掲示）
class Notice(Base):
    id = AutoField()
    title = CharField()
    body = TextField()
    category = CharField(default='お知らせ')
    author = ForeignKeyField(User, backref='notices', on_delete='CASCADE')
    require_confirm = BooleanField(default=False)
    due_date = DateField(null=True)
    pinned = BooleanField(default=False)
    priority = CharField(default='normal')   # normal / high
    allow_comments = BooleanField(default=True)
    target_label = CharField(default='')     # 表示用の宛先概要
    targets = JSONField(default=list)        # ピッカーのトークン
    recipient_count = IntegerField(default=0)
    file_count = IntegerField(default=0)
    created_at = DateTimeField(default=now, index=True)
    updated_at = DateTimeField(default=now)


class NoticeRecipient(Base):
    notice = ForeignKeyField(Notice, backref='recipients', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='notice_links', on_delete='CASCADE')
    read_at = DateTimeField(null=True)
    confirmed_at = DateTimeField(null=True)

    class Meta:
        indexes = ((('notice', 'user'), True), (('user', 'confirmed_at'), False))


class NoticeComment(Base):
    id = AutoField()
    notice = ForeignKeyField(Notice, backref='comments', on_delete='CASCADE')
    user = ForeignKeyField(User, on_delete='CASCADE')
    body = TextField()
    created_at = DateTimeField(default=now)


# ---------------------------------------------------------------- チャット
class ChatRoom(Base):
    id = AutoField()
    name = CharField(default='')
    kind = CharField(default='group')    # group / dm
    description = TextField(default='')
    created_by = ForeignKeyField(User, null=True, on_delete='SET NULL')
    last_post_id = IntegerField(default=0)
    last_post_at = DateTimeField(null=True, index=True)
    dm_key = CharField(null=True, unique=True)   # "小ID-大ID"
    created_at = DateTimeField(default=now)


class ChatMember(Base):
    room = ForeignKeyField(ChatRoom, backref='members', on_delete='CASCADE')
    user = ForeignKeyField(User, backref='chat_links', on_delete='CASCADE')
    last_read_id = IntegerField(default=0)
    is_admin = BooleanField(default=False)
    joined_at = DateTimeField(default=now)

    class Meta:
        indexes = ((('room', 'user'), True), (('user', 'room'), False))


class ChatPost(Base):
    id = AutoField()
    room = ForeignKeyField(ChatRoom, backref='posts', on_delete='CASCADE')
    user = ForeignKeyField(User, on_delete='CASCADE')
    body = TextField()
    created_at = DateTimeField(default=now)
    edited_at = DateTimeField(null=True)
    deleted = BooleanField(default=False)

    class Meta:
        indexes = ((('room', 'id'), False),)


# ---------------------------------------------------------------- ワークフロー
class WfTemplate(Base):
    id = AutoField()
    name = CharField()
    category = CharField(default='一般')
    description = TextField(default='')
    fields = JSONField(default=list)   # [{key,label,type,required,options}]
    route = JSONField(default=list)    # [{type:'dept_manager'|'parent_manager'|'user'|'choose', user_id, label}]
    is_active = BooleanField(default=True)
    sort = IntegerField(default=0)


class WfRequest(Base):
    id = AutoField()
    template = ForeignKeyField(WfTemplate, backref='requests', on_delete='CASCADE')
    applicant = ForeignKeyField(User, backref='wf_requests', on_delete='CASCADE')
    title = CharField()
    data = JSONField(default=dict)
    status = CharField(default='pending', index=True)  # pending/approved/rejected/returned/withdrawn
    current_step = IntegerField(default=1)
    file_count = IntegerField(default=0)
    created_at = DateTimeField(default=now)
    updated_at = DateTimeField(default=now)
    finished_at = DateTimeField(null=True)


class WfStep(Base):
    id = AutoField()
    request = ForeignKeyField(WfRequest, backref='steps', on_delete='CASCADE')
    step_no = IntegerField()
    label = CharField(default='')
    approver = ForeignKeyField(User, backref='wf_steps', on_delete='CASCADE')
    status = CharField(default='waiting')  # waiting/pending/approved/rejected/returned/skipped
    comment = TextField(default='')
    acted_at = DateTimeField(null=True)

    class Meta:
        indexes = ((('approver', 'status'), False),)


# ---------------------------------------------------------------- 文書管理
class DocFolder(Base):
    id = AutoField()
    name = CharField()
    parent = ForeignKeyField('self', null=True, backref='children', on_delete='CASCADE')
    view_tokens = JSONField(default=list)   # 閲覧可能な宛先トークン。空 = 全職員
    edit_tokens = JSONField(default=list)   # 登録・更新できる宛先トークン。空 = 管理者のみ
    description = CharField(default='')
    sort = IntegerField(default=0)


class Document(Base):
    id = AutoField()
    folder = ForeignKeyField(DocFolder, backref='documents', on_delete='CASCADE')
    title = CharField()
    description = TextField(default='')
    tags = CharField(default='')
    version = IntegerField(default=1)
    file = ForeignKeyField(File, null=True, on_delete='SET NULL')
    updated_by = ForeignKeyField(User, null=True, on_delete='SET NULL')
    updated_at = DateTimeField(default=now)
    created_at = DateTimeField(default=now)
    downloads = IntegerField(default=0)


class DocVersion(Base):
    id = AutoField()
    document = ForeignKeyField(Document, backref='versions', on_delete='CASCADE')
    version = IntegerField()
    file = ForeignKeyField(File, null=True, on_delete='SET NULL')
    note = CharField(default='')
    uploaded_by = ForeignKeyField(User, null=True, on_delete='SET NULL')
    uploaded_at = DateTimeField(default=now)


# ---------------------------------------------------------------- アンケート
class Survey(Base):
    id = AutoField()
    title = CharField()
    description = TextField(default='')
    author = ForeignKeyField(User, backref='surveys', on_delete='CASCADE')
    anonymous = BooleanField(default=False)
    results_public = BooleanField(default=False)   # 回答者にも集計結果を公開
    deadline = DateField(null=True)
    status = CharField(default='open')   # open / closed
    targets = JSONField(default=list)
    target_label = CharField(default='')
    recipient_count = IntegerField(default=0)
    response_count = IntegerField(default=0)
    created_at = DateTimeField(default=now)


class SurveyQuestion(Base):
    id = AutoField()
    survey = ForeignKeyField(Survey, backref='questions', on_delete='CASCADE')
    sort = IntegerField(default=0)
    kind = CharField(default='single')   # single / multi / text / scale
    text = CharField()
    options = JSONField(default=list)
    required = BooleanField(default=True)


class SurveyRecipient(Base):
    survey = ForeignKeyField(Survey, backref='recipients', on_delete='CASCADE')
    user = ForeignKeyField(User, on_delete='CASCADE')
    responded_at = DateTimeField(null=True)

    class Meta:
        indexes = ((('survey', 'user'), True), (('user', 'responded_at'), False))


class SurveyResponse(Base):
    id = AutoField()
    survey = ForeignKeyField(Survey, backref='responses', on_delete='CASCADE')
    user = ForeignKeyField(User, null=True, on_delete='SET NULL')   # 匿名時は null
    answers = JSONField(default=dict)   # {question_id: value or [values]}
    created_at = DateTimeField(default=now)


# ---------------------------------------------------------------- 通知・監査
class Notification(Base):
    id = AutoField()
    user = ForeignKeyField(User, backref='notifications', on_delete='CASCADE')
    kind = CharField()      # notice / wf / schedule / survey / system
    title = CharField()
    url = CharField(default='')
    created_at = DateTimeField(default=now)
    read_at = DateTimeField(null=True)
    emailed = BooleanField(default=False)

    class Meta:
        indexes = ((('user', 'read_at'), False),)


class AuditLog(Base):
    id = AutoField()
    user = ForeignKeyField(User, null=True, on_delete='SET NULL')
    action = CharField(index=True)
    target = CharField(default='')
    detail = TextField(default='')
    ip = CharField(default='')
    created_at = DateTimeField(default=now, index=True)


ALL_MODELS = [Setting, Department, Position, User, Group, GroupMember, File, Facility, Event,
              EventAttendee, Message, MessageRecipient, Notice, NoticeRecipient, NoticeComment,
              ChatRoom, ChatMember, ChatPost, WfTemplate, WfRequest, WfStep, DocFolder, Document,
              DocVersion, Survey, SurveyQuestion, SurveyRecipient, SurveyResponse, Notification,
              AuditLog]


def create_tables():
    """テーブル作成＋既存テーブルへの不足カラム追加（バージョンアップ時の簡易マイグレーション）"""
    db.create_tables(ALL_MODELS, safe=True)
    from playhouse.migrate import SqliteMigrator, migrate
    migrator = SqliteMigrator(db)
    ops = []
    for m in ALL_MODELS:
        table = m._meta.table_name
        existing = set(c.name for c in db.get_columns(table))
        for f in m._meta.sorted_fields:
            if f.column_name not in existing:
                if not f.null and f.default is None:
                    f = f.clone() if hasattr(f, 'clone') else f
                    f.null = True
                ops.append(migrator.add_column(table, f.column_name, f))
    if ops:
        migrate(*ops)
