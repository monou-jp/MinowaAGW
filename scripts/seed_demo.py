# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
デモ用データの作成（約250名の病院を想定）

  python scripts/seed_demo.py            … data/agw.db を作成してデモデータを投入（DB が無いときだけ）
  python scripts/seed_demo.py --force    … 既存の DB を削除して作り直す
  python scripts/seed_demo.py --seed     … さらに data/demo_seed.db（デモの定期リセット元）を作成

※ 作成されるアカウントのパスワードはすべて demo1234 です（誰でも知っている値）。
   試用・デモ専用で、本番環境では絶対に実行・使用しないでください。
"""
import datetime
import os
import random
import secrets
import shutil
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
# デモでは初期管理者(admin)を使わない（無効化する）ので、使い捨てのパスワードを設定して表示・保存を避ける
os.environ.setdefault('AGW_INITIAL_ADMIN_PASSWORD', secrets.token_urlsafe(24))
from app import config  # noqa: E402

random.seed(20261005)

if os.path.exists(config.DB_PATH) and '--force' not in sys.argv:
    print('既に {} が存在します。上書きしてよい場合は --force を付けて実行してください（既存のデータは失われます）。'.format(config.DB_PATH))
    sys.exit(1)

for ext in ('', '-wal', '-shm'):
    try:
        os.remove(config.DB_PATH + ext)
    except OSError:
        pass
shutil.rmtree(os.path.join(config.UPLOAD_DIR, 'demo'), ignore_errors=True)
try:
    os.remove(os.path.join(config.DATA_DIR, '.schema_version'))
except OSError:
    pass

from app.models import *  # noqa
from app.models import init_db, create_tables  # noqa
from app.security import hash_password  # noqa
from app.bootstrap import ensure_initial_data  # noqa
from app.directory import expand_targets, target_label  # noqa

init_db()
db.connect()
create_tables()
ensure_initial_data()

NOW = datetime.datetime.now().replace(second=0, microsecond=0)
TODAY = datetime.date.today()
PW = hash_password('demo1234', iterations=60000)

SURNAMES = [('佐藤', 'さとう'), ('鈴木', 'すずき'), ('高橋', 'たかはし'), ('田中', 'たなか'), ('伊藤', 'いとう'), ('渡辺', 'わたなべ'),
            ('山本', 'やまもと'), ('中村', 'なかむら'), ('小林', 'こばやし'), ('加藤', 'かとう'), ('吉田', 'よしだ'), ('山田', 'やまだ'),
            ('佐々木', 'ささき'), ('山口', 'やまぐち'), ('松本', 'まつもと'), ('井上', 'いのうえ'), ('木村', 'きむら'), ('林', 'はやし'),
            ('斎藤', 'さいとう'), ('清水', 'しみず'), ('山崎', 'やまざき'), ('森', 'もり'), ('池田', 'いけだ'), ('橋本', 'はしもと'),
            ('阿部', 'あべ'), ('石川', 'いしかわ'), ('山下', 'やました'), ('中島', 'なかじま'), ('石井', 'いしい'), ('小川', 'おがわ'),
            ('前田', 'まえだ'), ('岡田', 'おかだ'), ('長谷川', 'はせがわ'), ('藤田', 'ふじた'), ('後藤', 'ごとう'), ('近藤', 'こんどう'),
            ('村上', 'むらかみ'), ('遠藤', 'えんどう'), ('青木', 'あおき'), ('坂本', 'さかもと'), ('西村', 'にしむら'), ('福田', 'ふくだ'),
            ('太田', 'おおた'), ('三浦', 'みうら'), ('藤井', 'ふじい'), ('岡本', 'おかもと'), ('松田', 'まつだ'), ('中川', 'なかがわ'),
            ('中野', 'なかの'), ('原田', 'はらだ'), ('小野', 'おの'), ('田村', 'たむら'), ('竹内', 'たけうち'), ('金子', 'かねこ'),
            ('和田', 'わだ'), ('中山', 'なかやま'), ('石田', 'いしだ'), ('上田', 'うえだ'), ('森田', 'もりた'), ('原', 'はら'),
            ('柴田', 'しばた'), ('酒井', 'さかい'), ('工藤', 'くどう'), ('横山', 'よこやま'), ('宮崎', 'みやざき'), ('宮本', 'みやもと'),
            ('内田', 'うちだ'), ('高木', 'たかぎ'), ('安藤', 'あんどう'), ('谷口', 'たにぐち'), ('大野', 'おおの'), ('丸山', 'まるやま'),
            ('今井', 'いまい'), ('河野', 'こうの'), ('藤原', 'ふじわら'), ('村田', 'むらた'), ('武田', 'たけだ'), ('上野', 'うえの'),
            ('杉山', 'すぎやま'), ('増田', 'ますだ'), ('平野', 'ひらの'), ('大塚', 'おおつか'), ('千葉', 'ちば'), ('久保', 'くぼ'),
            ('松井', 'まつい'), ('小島', 'こじま'), ('岩崎', 'いわさき'), ('桜井', 'さくらい'), ('野口', 'のぐち'), ('松尾', 'まつお'),
            ('菊地', 'きくち'), ('野村', 'のむら'), ('新井', 'あらい'), ('渡部', 'わたべ'), ('篠原', 'しのはら'), ('細川', 'ほそかわ')]
GIVEN_F = [('美咲', 'みさき'), ('陽菜', 'ひな'), ('結衣', 'ゆい'), ('さくら', 'さくら'), ('真由美', 'まゆみ'), ('恵子', 'けいこ'),
           ('裕子', 'ゆうこ'), ('由美', 'ゆみ'), ('明美', 'あけみ'), ('直美', 'なおみ'), ('智子', 'ともこ'), ('久美子', 'くみこ'),
           ('彩', 'あや'), ('愛', 'あい'), ('千尋', 'ちひろ'), ('優子', 'ゆうこ'), ('麻衣', 'まい'), ('香織', 'かおり'),
           ('奈々', 'なな'), ('瞳', 'ひとみ'), ('理恵', 'りえ'), ('舞', 'まい'), ('友美', 'ともみ'), ('沙織', 'さおり'),
           ('彩花', 'あやか'), ('陽子', 'ようこ'), ('早苗', 'さなえ'), ('真紀', 'まき'), ('亜希子', 'あきこ'), ('葵', 'あおい')]
GIVEN_M = [('大輔', 'だいすけ'), ('翔太', 'しょうた'), ('健太', 'けんた'), ('拓也', 'たくや'), ('直樹', 'なおき'), ('誠', 'まこと'),
           ('浩二', 'こうじ'), ('隆', 'たかし'), ('剛', 'つよし'), ('博之', 'ひろゆき'), ('哲也', 'てつや'), ('和也', 'かずや'),
           ('亮', 'りょう'), ('悠斗', 'ゆうと'), ('雄一', 'ゆういち'), ('修', 'おさむ'), ('健一', 'けんいち'), ('正樹', 'まさき'),
           ('真也', 'まさや'), ('智宏', 'ともひろ'), ('慎吾', 'しんご'), ('達也', 'たつや'), ('洋平', 'ようへい'), ('大樹', 'だいき')]

used_names = set()


def person(female_ratio):
    for _ in range(100):
        s = random.choice(SURNAMES)
        g = random.choice(GIVEN_F if random.random() < female_ratio else GIVEN_M)
        name = '{} {}'.format(s[0], g[0])
        if name not in used_names:
            used_names.add(name)
            return name, '{} {}'.format(s[1], g[1])
    return name + str(random.randint(1, 99)), s[1] + g[1]


POS = {p.name: p for p in Position.select()}

# ------------------------------------------------------------------ 組織
ORG = [
    ('院長室', 'いんちょうしつ', None, [
        ('医療安全管理室', 'いりょうあんぜん', 3, ('看護師', 0.8)),
        ('感染対策室', 'かんせんたいさく', 3, ('看護師', 0.8)),
    ], 0),
    ('診療部', 'しんりょうぶ', None, [
        ('内科', 'ないか', 10, ('医師', 0.3)), ('外科', 'げか', 7, ('医師', 0.2)), ('整形外科', 'せいけいげか', 5, ('医師', 0.2)),
        ('小児科', 'しょうにか', 4, ('医師', 0.5)), ('麻酔科', 'ますいか', 3, ('医師', 0.4)), ('放射線診断科', 'ほうしゃせんしんだんか', 2, ('医師', 0.3)),
    ], 0),
    ('看護部', 'かんごぶ', None, [
        ('外来', 'がいらい', 22, ('看護師', 0.92)), ('3階東病棟', 'さんかいひがし', 28, ('看護師', 0.9)),
        ('3階西病棟', 'さんかいにし', 28, ('看護師', 0.9)), ('4階病棟（地域包括ケア）', 'よんかい', 26, ('看護師', 0.9)),
        ('手術室・中央材料室', 'しゅじゅつしつ', 14, ('看護師', 0.85)), ('透析室', 'とうせきしつ', 8, ('看護師', 0.85)),
    ], 2),
    ('医療技術部', 'いりょうぎじゅつぶ', None, [
        ('薬剤部', 'やくざいぶ', 9, ('薬剤師', 0.6)), ('放射線技術科', 'ほうしゃせんぎじゅつか', 7, ('診療放射線技師', 0.3)),
        ('臨床検査科', 'りんしょうけんさか', 8, ('臨床検査技師', 0.7)), ('リハビリテーション科', 'りはびり', 12, ('理学療法士', 0.5)),
        ('栄養科', 'えいようか', 5, ('管理栄養士', 0.9)), ('臨床工学科', 'りんしょうこうがく', 4, ('臨床工学技士', 0.2)),
    ], 0),
    ('事務部', 'じむぶ', None, [
        ('総務課', 'そうむか', 7, ('事務員', 0.6)), ('医事課', 'いじか', 11, ('医療事務', 0.85)), ('経理課', 'けいりか', 4, ('事務員', 0.6)),
        ('地域医療連携室', 'ちいきれんけい', 5, ('医療ソーシャルワーカー', 0.7)), ('情報システム課', 'じょうほうしすてむ', 3, ('システムエンジニア', 0.2)),
    ], 0),
]

users = []
dept_objs = {}
emp = [1000]
ext_no = [2100]
sort = [0]
managers = {}


def mk_user(name, kana, dept, pos, job, role='user', login=None):
    emp[0] += 1
    ext_no[0] += 1
    login_id = login or 'u{}'.format(emp[0])
    u = User.create(login_id=login_id, password_hash=PW, name=name, kana=kana, employee_no=str(emp[0]),
                    email='{}@example.jp'.format(login_id), department=dept.id if dept else None,
                    position=POS[pos].id if pos else None, job_title=job, extension=str(ext_no[0]) if random.random() < 0.7 or pos != 'スタッフ' else '',
                    phs='7{:03d}'.format(random.randint(1, 999)) if job in ('医師', '看護師', '薬剤師', '臨床工学技士') or pos != 'スタッフ' else '',
                    role=role, prefs={})
    users.append(u)
    return u


for top_name, top_kana, _, children, _ in ORG:
    sort[0] += 10
    top = Department.create(name=top_name, kana=top_kana, sort=sort[0])
    dept_objs[top_name] = top
    for cname, ckana, n, (job, fr) in children:
        sort[0] += 1
        d = Department.create(name=cname, kana=ckana, parent=top.id, sort=sort[0])
        dept_objs[cname] = d

# 主要人物（デモアカウント）
director = mk_user('松本 隆', 'まつもと たかし', dept_objs['院長室'], '院長', '医師', login='director')
director.prefs = {'demo_label': '院長（全体の確認・承認）', 'demo_order': 9}
director.save()
dept_objs['院長室'].manager = director.id
dept_objs['院長室'].save()

heads = {
    '診療部': ('副院長', '医師', '岡田 正樹', 'おかだ まさき'),
    '看護部': ('看護部長', '看護師', '長谷川 恵子', 'はせがわ けいこ'),
    '医療技術部': ('部長', '薬剤師', '石田 浩二', 'いしだ こうじ'),
    '事務部': ('事務長', '事務員', '中村 博之', 'なかむら ひろゆき'),
}
for top, (pos, job, nm, kn) in heads.items():
    u = mk_user(nm, kn, dept_objs[top], pos, job, login={'看護部': 'nurse_director', '事務部': 'jimucho'}.get(top))
    dept_objs[top].manager = u.id
    dept_objs[top].save()
    managers[top] = u
managers['看護部'].prefs = {'demo_label': '看護部長（部門長として承認）', 'demo_order': 3}
managers['看護部'].save()
managers['事務部'].prefs = {'demo_label': '事務長（物品購入などの承認）', 'demo_order': 4}
managers['事務部'].save()

ward_head = None
staff_nurse = None
it_admin = None
for top_name, _, _, children, _ in ORG:
    for cname, _, n, (job, fr) in children:
        d = dept_objs[cname]
        head_pos = {'看護師': '師長', '医師': '科長'}.get(job, '課長' if top_name == '事務部' else '科長')
        if cname in ('医療安全管理室', '感染対策室'):
            head_pos = '師長'
        if cname == '3階東病棟':
            h = mk_user('山口 由美', 'やまぐち ゆみ', d, head_pos, job, login='ward_head')
            h.prefs = {'demo_label': '3階東病棟 師長（承認者）', 'demo_order': 2}
            h.save()
            ward_head = h
        elif cname == '情報システム課':
            h = mk_user('木下 健', 'きのした けん', d, '課長', 'システムエンジニア', role='admin', login='sysadmin')
            h.prefs = {'demo_label': 'システム管理者（管理画面）', 'demo_order': 5}
            h.save()
            it_admin = h
        else:
            nm, kn = person(fr)
            h = mk_user(nm, kn, d, head_pos, job)
        d.manager = h.id
        d.save()
        sub = 1 if n >= 10 else 0
        for i in range(n - 1):
            if cname == '3階東病棟' and i == 0:
                s = mk_user('佐藤 美咲', 'さとう みさき', d, 'スタッフ', '看護師', login='nurse')
                s.prefs = {'demo_label': '3階東病棟 看護師（一般職員）', 'demo_order': 1}
                s.save()
                staff_nurse = s
                continue
            nm, kn = person(fr)
            pos = '副師長' if (job == '看護師' and i < sub + 1) else ('主任' if i < sub else 'スタッフ')
            j = job
            if cname == 'リハビリテーション科' and i % 3 == 1:
                j = '作業療法士'
            if cname == 'リハビリテーション科' and i % 5 == 4:
                j = '言語聴覚士'
            if job == '看護師' and i % 7 == 6:
                j = '看護補助者'
            mk_user(nm, kn, d, pos, j)

print('users:', User.select().count())

# ------------------------------------------------------------------ グループ（委員会）
def U(n):
    return random.sample(users, n)


committees = {
    '医療安全管理委員会': [director, managers['看護部'], managers['事務部'], ward_head] + list(User.select().where(User.department == dept_objs['医療安全管理室'].id)) + U(6),
    '感染対策委員会（ICT）': [managers['看護部'], ward_head] + list(User.select().where(User.department == dept_objs['感染対策室'].id)) + U(7),
    '褥瘡対策チーム': [staff_nurse] + U(6),
    '栄養サポートチーム（NST）': list(User.select().where(User.department == dept_objs['栄養科'].id).limit(2)) + U(6),
    '電子カルテ運用委員会': [it_admin, managers['事務部'], ward_head] + U(6),
    '衛生委員会': [managers['事務部'], staff_nurse] + U(5),
    '新人教育委員会': [managers['看護部'], ward_head] + U(5),
}
groups = {}
for name, members in committees.items():
    g = Group.create(name=name, description='')
    groups[name] = g
    for m in {x.id for x in members}:
        GroupMember.create(group=g.id, user=m)
# マイグループ例
g = Group.create(name='3東リーダー会', owner=staff_nurse.id)
for m in User.select().where((User.department == dept_objs['3階東病棟'].id) & (User.position != POS['スタッフ'].id)):
    GroupMember.create(group=g.id, user=m.id)

# ------------------------------------------------------------------ 施設
Facility.delete().execute()
facs = {}
for i, (name, cat, loc, cap, desc) in enumerate([
        ('第1会議室', '会議室', '管理棟2階', 24, 'プロジェクター・ホワイトボード常設。Web会議用カメラあり。'),
        ('第2会議室', '会議室', '管理棟2階', 10, ''),
        ('講堂', '会議室', '本館5階', 120, '院内研修・全体会議用。マイク4本。'),
        ('カンファレンスルームA', '会議室', '3階東病棟', 8, ''),
        ('面談室1', '面談室', '1階 地域医療連携室横', 4, 'ご家族への病状説明（IC）に使用'),
        ('面談室2', '面談室', '3階西病棟', 4, ''),
        ('ポータブルエコー', '医療機器', '臨床工学科', 0, '使用後は清拭・充電して返却してください。'),
        ('研修用AED・蘇生人形', '研修備品', '総務課', 0, ''),
        ('プロジェクター（貸出用）', '事務備品', '総務課', 0, ''),
        ('公用車（プリウス）', '車両', '職員駐車場', 5, '鍵は総務課。走行記録簿に記入。'),
        ('公用車（軽バン）', '車両', '職員駐車場', 2, '訪問・送迎用')]):
    facs[name] = Facility.create(name=name, category=cat, location=loc, capacity=cap, description=desc, sort=i)


# ------------------------------------------------------------------ 予定
def at(day_offset, h, m=0):
    return datetime.datetime.combine(TODAY + datetime.timedelta(days=day_offset), datetime.time(h, m))


def ev(title, cat, start, end, owner, attendees, fac=None, loc='', desc='', all_day=False, private=False):
    e = Event.create(title=title, category=cat, start=start, end=end, owner=owner.id, location=loc, description=desc,
                     facility=facs[fac].id if fac else None, all_day=all_day, is_private=private,
                     created_at=NOW - datetime.timedelta(days=random.randint(1, 10)))
    for a in {x.id for x in attendees} | {owner.id}:
        EventAttendee.create(event=e.id, user=a)
    return e


ward = list(User.select().where(User.department == dept_objs['3階東病棟'].id))
week0 = TODAY - datetime.timedelta(days=TODAY.weekday())
for w in range(-1, 3):
    base = (week0 + datetime.timedelta(weeks=w) - TODAY).days
    ev('病棟カンファレンス', 'meeting', at(base + 1, 13, 30), at(base + 1, 14, 0), ward_head, ward, fac='カンファレンスルームA')
    ev('医療安全管理委員会', 'conference', at(base + 2, 16, 0), at(base + 2, 17, 0), director, committees['医療安全管理委員会'], fac='第1会議室',
       desc='議題\n1. 今月のインシデント報告集計\n2. 転倒・転落対策の進捗\n3. その他')
    ev('感染対策ラウンド', 'conference', at(base + 3, 14, 0), at(base + 3, 15, 0), managers['看護部'], committees['感染対策委員会（ICT）'], loc='院内各部署')
    ev('師長会', 'meeting', at(base + 4, 15, 0), at(base + 4, 16, 0), managers['看護部'],
       [x for x in users if x.position_id in (POS['師長'].id, POS['看護部長'].id)], fac='第2会議室')
ev('新人看護師研修（急変対応）', 'training', at(2, 17, 30), at(2, 19, 0), managers['看護部'], U(20), fac='講堂', desc='BLS・AEDの実技を行います。動きやすい服装で参加してください。')
ev('電子カルテ更新 説明会', 'training', at(4, 17, 30), at(4, 18, 30), it_admin, U(40), fac='講堂')
ev('全職員研修：個人情報保護', 'training', at(9, 17, 30), at(9, 18, 30), managers['事務部'], users[:5], fac='講堂', desc='全職員必須研修です（2回開催のうちいずれかに参加）。')
ev('地域連携会議（医師会）', 'out', at(1, 18, 30), at(1, 20, 30), director, [director, managers['事務部']], loc='市医師会館', fac='公用車（プリウス）')
ev('業者打合せ（電子カルテ）', 'visitor', at(0, 10, 0), at(0, 11, 0), it_admin, [it_admin, managers['事務部']], fac='第2会議室')
ev('病状説明（ご家族）', 'meeting', at(0, 15, 0), at(0, 15, 30), ward_head, [ward_head, staff_nurse], fac='面談室1', private=True)
demo_ids = {director.id, ward_head.id, staff_nurse.id, it_admin.id} | {m.id for m in managers.values()}
for u in random.sample([x for x in users if x.id not in demo_ids], 60):
    d = random.randint(-7, 20)
    kind = random.choice(['leave', 'leave', 'out', 'training', 'duty', 'meeting'])
    if kind == 'leave':
        ev('年休', 'leave', at(d, 0), at(d + 1, 0), u, [u], all_day=True)
    elif kind == 'duty':
        ev('当直', 'duty', at(d, 17), at(d + 1, 8, 30), u, [u])
    elif kind == 'out':
        ev(random.choice(['訪問看護同行', '退院前訪問', '市役所（届出）', '研修会参加']), 'out', at(d, 13), at(d, 16), u, [u])
    elif kind == 'training':
        ev(random.choice(['院外研修', 'e-ラーニング受講', '学会参加']), 'training', at(d, 9), at(d, 17), u, [u])
    else:
        ev('部署ミーティング', 'meeting', at(d, 8, 30), at(d, 9), u, [u])
for d in range(-3, 10):
    if (TODAY + datetime.timedelta(days=d)).weekday() < 5:
        ev('手術（{}）'.format(random.choice(['腹腔鏡下胆嚢摘出術', '人工膝関節置換術', 'ヘルニア根治術', '大腿骨骨折観血的手術'])), 'surgery',
           at(d, 9), at(d, 12), random.choice(list(User.select().where(User.department == dept_objs['外科'].id))),
           list(User.select().where(User.department == dept_objs['手術室・中央材料室'].id).limit(3)), loc='手術室2')
ev('当直', 'duty', at(0, 17), at(1, 8, 30), staff_nurse, [staff_nurse])
ev('年休', 'leave', at(6, 0), at(7, 0), staff_nurse, [staff_nurse], all_day=True)
ev('プリセプター面談', 'meeting', at(1, 16, 0), at(1, 16, 30), ward_head, [ward_head, staff_nurse], fac='カンファレンスルームA')

# ------------------------------------------------------------------ 在席
statuses = ['in'] * 10 + ['ward'] * 6 + ['meeting', 'out', 'break', 'leave', 'duty', 'off', 'off']
notes = {'ward': ['3東', '外来', 'ICU', '透析室', '救急外来'], 'meeting': ['第1会議室', '委員会'], 'out': ['市役所', '訪問', '銀行'],
         'break': [''], 'leave': [''], 'duty': [''], 'off': [''], 'in': ['']}
for u in users:
    st = random.choice(statuses)
    u.p_status = st
    u.p_note = random.choice(notes[st])
    u.p_until = random.choice(['', '', '15:00', '16:30', '明日']) if st in ('out', 'meeting', 'ward') else ''
    u.p_updated = NOW - datetime.timedelta(minutes=random.randint(5, 600))
    u.save()
staff_nurse.p_status, staff_nurse.p_note = 'ward', '3階東病棟'
staff_nurse.save()

Setting.set_value('seed_date', TODAY.isoformat())
# 初期管理者(admin)はデモでは使わせない
User.update(is_active=False).where(User.login_id == 'admin').execute()
Setting.set_value('dir_version', str(int(NOW.timestamp())))

# 他モジュールのデモデータ
from scripts import seed_more  # noqa: E402
seed_more.run(dict(users=users, director=director, managers=managers, ward_head=ward_head, staff_nurse=staff_nurse,
                   it_admin=it_admin, groups=groups, dept_objs=dept_objs, NOW=NOW, TODAY=TODAY, facs=facs))

db.execute_sql('VACUUM')
db.close()
print('done:', config.DB_PATH)
print('デモ用アカウント: sysadmin（管理者）/ ward_head（師長）/ nurse（看護師）  パスワードはすべて demo1234')
print('※ 試用専用です。このデータベースを本番で使わないでください。')

if '--seed' in sys.argv:
    from app.models import db as _db
    shutil.copyfile(config.DB_PATH, os.path.join(config.DATA_DIR, 'demo_seed.db'))
    open(os.path.join(config.DATA_DIR, '.demo_reset'), 'w').close()
    print('demo seed:', os.path.join(config.DATA_DIR, 'demo_seed.db'))
