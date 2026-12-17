# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""初回起動時の初期データ"""
import logging
import os
import secrets
import sys

from . import config
from .models import db, User, Position, Setting, WfTemplate, DocFolder, Facility
from .security import hash_password

DEFAULT_POSITIONS = [('院長', 1), ('副院長', 2), ('部長', 10), ('事務長', 10), ('看護部長', 10),
                     ('科長', 20), ('師長', 20), ('課長', 20), ('副師長', 30), ('主任', 40), ('係長', 40),
                     ('スタッフ', 90)]

WF_TEMPLATES = [
    {
        'name': '休暇申請', 'category': '勤務', 'sort': 10,
        'description': '年次有給休暇・特別休暇などの取得申請です。',
        'fields': [
            {'key': 'kind', 'label': '休暇の種類', 'type': 'select', 'required': True, 'in_title': True,
             'options': ['年次有給休暇', '夏季休暇', '特別休暇（慶弔）', '代休', '振替休日', 'その他']},
            {'key': 'unit', 'label': '取得単位', 'type': 'radio', 'required': True, 'options': ['全日', '午前半休', '午後半休', '時間単位']},
            {'key': 'from', 'label': '開始日', 'type': 'date', 'required': True, 'in_title': True},
            {'key': 'to', 'label': '終了日', 'type': 'date', 'required': True},
            {'key': 'days', 'label': '日数', 'type': 'number', 'required': False},
            {'key': 'handover', 'label': '業務の引継ぎ先', 'type': 'text', 'required': False},
            {'key': 'reason', 'label': '理由・備考', 'type': 'textarea', 'required': False},
        ],
        'route': [{'type': 'dept_manager', 'label': '所属長'}],
        'title_field': 'kind',
    },
    {
        'name': '時間外勤務申請', 'category': '勤務', 'sort': 20,
        'description': '時間外勤務（残業・休日出勤）の事前／事後申請です。',
        'fields': [
            {'key': 'date', 'label': '勤務日', 'type': 'date', 'required': True, 'in_title': True},
            {'key': 'start', 'label': '開始時刻', 'type': 'time', 'required': True},
            {'key': 'end', 'label': '終了時刻', 'type': 'time', 'required': True},
            {'key': 'timing', 'label': '申請区分', 'type': 'radio', 'required': True, 'options': ['事前', '事後']},
            {'key': 'detail', 'label': '業務内容', 'type': 'textarea', 'required': True},
        ],
        'route': [{'type': 'dept_manager', 'label': '所属長'}],
    },
    {
        'name': '物品購入申請', 'category': '購買', 'sort': 30,
        'description': '診療材料以外の備品・消耗品の購入申請です。',
        'fields': [
            {'key': 'item', 'label': '品名・型番', 'type': 'text', 'required': True, 'in_title': True},
            {'key': 'qty', 'label': '数量', 'type': 'number', 'required': True},
            {'key': 'amount', 'label': '概算金額（税込・円）', 'type': 'number', 'required': True},
            {'key': 'vendor', 'label': '購入先（候補）', 'type': 'text', 'required': False},
            {'key': 'due', 'label': '希望納期', 'type': 'date', 'required': False},
            {'key': 'reason', 'label': '購入理由', 'type': 'textarea', 'required': True},
        ],
        'route': [{'type': 'dept_manager', 'label': '所属長'}, {'type': 'parent_manager', 'label': '部門長'}],
    },
    {
        'name': '出張・研修参加申請', 'category': '勤務', 'sort': 40,
        'description': '学会・研修・出張の参加申請です。',
        'fields': [
            {'key': 'name', 'label': '学会・研修名', 'type': 'text', 'required': True, 'in_title': True},
            {'key': 'place', 'label': '開催地', 'type': 'text', 'required': True},
            {'key': 'from', 'label': '開始日', 'type': 'date', 'required': True},
            {'key': 'to', 'label': '終了日', 'type': 'date', 'required': True},
            {'key': 'cost', 'label': '概算費用（円）', 'type': 'number', 'required': False},
            {'key': 'purpose', 'label': '目的・期待される成果', 'type': 'textarea', 'required': True},
        ],
        'route': [{'type': 'dept_manager', 'label': '所属長'}, {'type': 'parent_manager', 'label': '部門長'}],
    },
    {
        'name': 'インシデント・アクシデント報告', 'category': '医療安全', 'sort': 50,
        'description': 'ヒヤリ・ハット、インシデント、アクシデントの報告です。報告者が不利益を受けることはありません。',
        'fields': [
            {'key': 'occurred', 'label': '発生日', 'type': 'date', 'required': True},
            {'key': 'time', 'label': '発生時刻', 'type': 'time', 'required': False},
            {'key': 'place', 'label': '発生場所', 'type': 'text', 'required': True, 'in_title': True},
            {'key': 'category', 'label': '分類', 'type': 'select', 'required': True, 'in_title': True,
             'options': ['薬剤', '輸血', '治療・処置', '医療機器', 'ドレーン・チューブ', '検査', '療養上の世話',
                         '転倒・転落', '患者確認', '情報・記録', 'その他']},
            {'key': 'level', 'label': '影響レベル', 'type': 'select', 'required': True,
             'options': ['レベル0（実施前に発見）', 'レベル1（影響なし）', 'レベル2（観察強化）', 'レベル3a（簡単な処置）',
                         'レベル3b（濃厚な処置）', 'レベル4（永続的な障害）', 'レベル5（死亡）']},
            {'key': 'summary', 'label': '発生状況', 'type': 'textarea', 'required': True},
            {'key': 'response', 'label': '実施した対応', 'type': 'textarea', 'required': True},
            {'key': 'cause', 'label': '要因・再発防止策（案）', 'type': 'textarea', 'required': False},
        ],
        'route': [{'type': 'dept_manager', 'label': '所属長'}],
        'note': '医療安全管理者を承認経路に追加するには、管理画面で「指定ユーザー」のステップを追加してください。',
    },
    {
        'name': '汎用稟議', 'category': '一般', 'sort': 90,
        'description': '上記に当てはまらない申請・稟議に使います。承認者は申請者が選択します。',
        'fields': [
            {'key': 'subject', 'label': '件名', 'type': 'text', 'required': True, 'in_title': True},
            {'key': 'detail', 'label': '内容', 'type': 'textarea', 'required': True},
            {'key': 'amount', 'label': '金額（該当する場合）', 'type': 'number', 'required': False},
        ],
        'route': [{'type': 'choose', 'label': '承認者1'}, {'type': 'choose', 'label': '承認者2（任意）', 'optional': True}],
    },
]


INITIAL_PASSWORD_FILE = os.path.join(config.DATA_DIR, 'initial_admin_password.txt')


def _initial_admin_password():
    """初期管理者のパスワード。既定の固定パスワードは使わず、初回起動時にランダム生成する。

    環境変数 AGW_INITIAL_ADMIN_PASSWORD があればそれを使う。なければ生成して
    data/initial_admin_password.txt（所有者のみ読み取り可）に保存し、標準エラーにも表示する。
    ログイン後にパスワードを変更するとこのファイルは削除される。
    """
    pw = os.environ.get('AGW_INITIAL_ADMIN_PASSWORD')
    if pw:
        return pw
    alphabet = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    pw = ''.join(secrets.choice(alphabet) for _ in range(14))
    old = os.umask(0o077)
    try:
        with open(INITIAL_PASSWORD_FILE, 'w', encoding='utf-8') as f:
            f.write('職員ID: admin\nパスワード: {}\n(初回ログイン後にパスワードを変更すると、このファイルは削除されます)\n'.format(pw))
    finally:
        os.umask(old)
    msg = 'Minowa AGW: initial admin account created.  login_id=admin  password={}  (also saved to {})'.format(pw, INITIAL_PASSWORD_FILE)
    logging.getLogger('agw').warning('初期管理者を作成しました。パスワードは %s を参照してください。', INITIAL_PASSWORD_FILE)  # ログにはパスワードを残さない
    try:
        sys.stderr.write(msg + '\n')
    except Exception:
        pass
    return pw


def ensure_initial_data():
    with db.atomic():
        if Position.select().count() == 0:
            for name, rank in DEFAULT_POSITIONS:
                Position.create(name=name, rank=rank)
        if User.select().count() == 0:
            User.create(login_id='admin', password_hash=hash_password(_initial_admin_password()), name='システム管理者',
                        kana='しすてむかんりしゃ', role='admin', must_change_password=True)
        if WfTemplate.select().count() == 0:
            for t in WF_TEMPLATES:
                WfTemplate.create(name=t['name'], category=t['category'], description=t['description'],
                                  fields=t['fields'], route=t['route'], sort=t['sort'])
        if DocFolder.select().count() == 0:
            for i, name in enumerate(['規程・規則', '院内マニュアル', '医療安全', '感染対策', '各種様式', '委員会議事録']):
                DocFolder.create(name=name, sort=i)
        if Facility.select().count() == 0:
            for i, (name, cat, loc, cap) in enumerate([('第1会議室', '会議室', '管理棟2階', 20),
                                                        ('第2会議室', '会議室', '管理棟2階', 10),
                                                        ('講堂', '会議室', '本館5階', 120),
                                                        ('プロジェクター', '備品', '総務課', 0)]):
                Facility.create(name=name, category=cat, location=loc, capacity=cap, sort=i)
        if Setting.get_value('dir_version') is None:
            Setting.set_value('dir_version', '1')
