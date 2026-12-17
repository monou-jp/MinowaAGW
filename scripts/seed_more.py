# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""デモデータ（メッセージ・通達・チャット・申請・文書・アンケート）"""
import datetime
import os
import random
import sys
import uuid

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from app import config  # noqa: E402
from app.models import *  # noqa
from app.directory import expand_targets, target_label


def run(c):
    random.seed(42)
    users, NOW, TODAY = c['users'], c['NOW'], c['TODAY']
    director, managers, ward_head, nurse, it = c['director'], c['managers'], c['ward_head'], c['staff_nurse'], c['it_admin']
    D, G = c['dept_objs'], c['groups']
    ago = lambda **kw: NOW - datetime.timedelta(**kw)
    ward = [u.id for u in User.select().where(User.department == D['3階東病棟'].id)]

    # ------------------------------------------------------------ 通達
    def notice(author, title, body, tokens, cat='お知らせ', confirm=False, due=None, prio='normal', pinned=False,
               when=None, read_ratio=0.7, conf_ratio=0.6, comments=()):
        when = when or ago(days=random.randint(0, 6), hours=random.randint(0, 8))
        ids = expand_targets(tokens, author.id)
        n = Notice.create(title=title, body=body, category=cat, author=author.id, require_confirm=confirm, due_date=due,
                          priority=prio, pinned=pinned, targets=tokens, target_label=target_label(tokens),
                          recipient_count=len(ids), created_at=when, updated_at=when)
        rows = []
        for i in ids:
            demo = i in (nurse.id, ward_head.id, director.id, it.id)
            r = random.random()
            read = (not demo) and r < read_ratio
            conf = confirm and read and random.random() < conf_ratio
            if i == author.id:
                read, conf = True, confirm
            rt = when + datetime.timedelta(minutes=random.randint(5, 3000)) if read else None
            rows.append({'notice': n.id, 'user': i, 'read_at': min(rt, NOW) if rt else None,
                         'confirmed_at': min(rt, NOW) if conf else None})
        for k in range(0, len(rows), 200):
            NoticeRecipient.insert_many(rows[k:k + 200]).execute()
        for who, text in comments:
            NoticeComment.create(notice=n.id, user=who.id, body=text, created_at=when + datetime.timedelta(hours=random.randint(1, 20)))
        return n

    infection = list(User.select().where(User.department == D['感染対策室'].id))[0]
    safety = list(User.select().where(User.department == D['医療安全管理室'].id))[0]
    soumu = D['総務課'].manager
    notice(infection, '【要確認】インフルエンザ流行期における面会制限について',
           '職員各位\n\n市内でインフルエンザの流行が拡大していることから、下記のとおり面会制限を実施します。\n\n1. 期間：本日〜当面の間\n2. 面会時間：14:00〜16:00（1回15分以内）\n3. 面会者：1回につき2名まで（中学生以下の面会は不可）\n4. 発熱・咳などの症状がある方の面会はお断りします\n\n各部署で患者・ご家族への説明をお願いします。掲示物は感染対策室で準備しています。\n\n詳細：感染対策マニュアル 第4章',
           ['all'], cat='感染対策', confirm=True, due=TODAY + datetime.timedelta(days=3), prio='high', pinned=True,
           when=ago(days=1, hours=3), read_ratio=0.75, conf_ratio=0.7,
           comments=[(ward_head, '病棟の掲示は本日中に対応します。ご家族への説明用文書はありますか？'),
                     (infection, '説明用文書を文書管理の「感染対策」フォルダに掲載しました。')])
    notice(safety, '【医療安全】転倒・転落防止策の見直しについて（全職員必読）',
           '先月の医療安全管理委員会において、転倒・転落インシデントの増加が報告されました。\n\n以下の対策を徹底してください。\n・入院時の転倒転落アセスメントスコアの評価（入院当日中）\n・ハイリスク患者へのセンサーマット使用の検討\n・夜間巡視時のベッド柵・ナースコール位置の確認\n\n改訂版の「転倒・転落防止マニュアル」を文書管理に掲載しています。期限までに必ず目を通し、「確認しました」を押してください。',
           ['all'], cat='医療安全', confirm=True, due=TODAY + datetime.timedelta(days=10), when=ago(days=3), read_ratio=0.6, conf_ratio=0.55)
    notice(managers['事務部'], '年末調整書類の提出について',
           '年末調整に必要な書類を各部署に配布しました。11月14日（金）までに総務課へ提出してください。\n\n・扶養控除等（異動）申告書\n・保険料控除申告書\n・基礎控除申告書 兼 配偶者控除等申告書\n\n不明点は総務課（内線2105）までお問い合わせください。',
           ['all'], cat='人事・総務', when=ago(days=2), read_ratio=0.8)
    notice(it, '電子カルテシステム定期メンテナンスのお知らせ（10/19 2:00〜5:00）',
           '電子カルテのサーバー定期メンテナンスを実施します。\n\n日時：10月19日（日）2:00〜5:00\n影響：上記時間帯は電子カルテ・オーダリングが利用できません\n\n停止中は紙運用（ダウンタイム手順書）での対応をお願いします。手順書は各病棟のナースステーションに配置済みです。',
           ['all'], cat='施設・設備', confirm=True, due=TODAY + datetime.timedelta(days=12), prio='high', when=ago(hours=5), read_ratio=0.35, conf_ratio=0.5)
    notice(managers['看護部'], '看護部 11月の勤務希望締切について',
           '11月の勤務希望は10月15日までに各師長へ提出してください。',
           ['d:{}'.format(D['看護部'].id)], cat='通達', when=ago(days=4), read_ratio=0.85)
    notice(ward_head, '3東 病棟会のお知らせ（議題募集）',
           '次回病棟会の議題を募集します。コメント欄に書き込んでください。\n\n・物品配置の見直し\n・新人の夜勤独り立ちスケジュール',
           ['d:{}'.format(D['3階東病棟'].id)], cat='その他', when=ago(days=1), read_ratio=0.6,
           comments=[(User.get_by_id(ward[3]), '点滴台の置き場所を相談したいです。'), (nurse, '夜勤帯の申し送り時間について話し合いたいです。')])
    notice(director, '院長より：地域医療支援病院の承認について',
           '職員の皆さんの日頃の努力により、当院は地域医療支援病院として承認されました。今後とも地域の医療機関との連携を一層進めてまいります。',
           ['all'], cat='お知らせ', when=ago(days=9), read_ratio=0.9)
    notice(soumu, '駐車場の工事に伴う職員駐車場の一時移動について',
           '11月1日より約2週間、第2駐車場の舗装工事を行います。期間中は臨時駐車場（旧グラウンド）をご利用ください。', ['all'],
           cat='施設・設備', when=ago(days=5), read_ratio=0.7)
    notice(infection, '手指衛生 直接観察の結果（9月）', '9月の手指衛生遵守率は 82.4%（前月比 +3.1pt）でした。部署別の結果を添付します。',
           ['g:{}'.format(G['感染対策委員会（ICT）'].id)], cat='委員会', when=ago(days=6), read_ratio=0.8)

    # ------------------------------------------------------------ メッセージ
    def msg(sender, to_ids, subject, body, when, read=True, parent=None, important=False):
        m = Message.create(sender=sender.id, subject=subject, body=body, created_at=when, important=important,
                           parent_id=parent.id if parent else None, thread_id=(parent.thread_id or parent.id) if parent else None)
        for i in to_ids:
            MessageRecipient.create(message=m.id, user=i, read_at=(when + datetime.timedelta(minutes=random.randint(3, 200))) if (read if callable(read) is False else read(i)) else None)
        return m

    m1 = msg(ward_head, [nurse.id], '来週の勤務交代について', '佐藤さん\n\nお疲れさまです。来週水曜の日勤と、木曜の夜勤を交代できる人を探しています。都合がつけば教えてください。\n\n山口', ago(hours=20), read=True)
    msg(nurse, [ward_head.id], 'Re: 来週の勤務交代について', '山口師長\n\n水曜日の日勤、交代できます。木曜は予定があるため難しいです。\n\n佐藤', ago(hours=18), parent=m1)
    msg(ward_head, [nurse.id], 'Re: 来週の勤務交代について', 'ありがとうございます。水曜はお願いします。勤務表を修正しておきます。', ago(hours=2), parent=m1, read=False)
    msg(safety, [nurse.id], 'インシデント報告の内容確認のお願い', '佐藤さん\n\n先日提出いただいたインシデント報告（与薬）について、発生時の状況を少し詳しく伺いたいです。\n今週中に10分ほどお時間いただけますか？\n\n医療安全管理室', ago(hours=6), read=False, important=True)
    msg(it, ward, '病棟PCの入れ替え日程', '3階東病棟の皆さま\n\nナースステーションのPC 2台を入れ替えます。\n日時：10/9（木）14:00〜15:00\n作業中は隣のPCをご利用ください。\n\n情報システム課 木下', ago(days=1), read=lambda i: random.random() < 0.6)
    for k in range(25):
        s = random.choice(users)
        r = random.sample([u for u in users if u.id != s.id], random.randint(1, 4))
        msg(s, [x.id for x in r], random.choice(['資料送付の件', '会議日程の調整', '研修参加者の確認', '物品の在庫について', '勉強会のご案内', 'シフトの件']),
            'お疲れさまです。\n\n標記の件、ご確認をお願いします。\n\nよろしくお願いします。', ago(days=random.randint(0, 14), hours=random.randint(0, 10)),
            read=lambda i: random.random() < 0.8)
    msg(managers['事務部'], [nurse.id, ward_head.id], '職員駐車場の登録更新', '駐車場の登録更新をお願いします。総務課窓口にて受付中です。', ago(days=2), read=False)

    # ------------------------------------------------------------ チャット
    def room(name, members, posts, kind='group', dm_key=None):
        r = ChatRoom.create(name=name, kind=kind, dm_key=dm_key, created_by=members[0].id)
        for m in {x.id for x in members}:
            ChatMember.create(room=r.id, user=m, is_admin=m == members[0].id)
        t = ago(hours=len(posts) * 0.4 + 1)
        last = None
        for who, text in posts:
            t += datetime.timedelta(minutes=random.randint(2, 30))
            last = ChatPost.create(room=r.id, user=who.id, body=text, created_at=min(t, NOW))
        if last:
            r.last_post_id, r.last_post_at = last.id, last.created_at
            r.save()
            # 既読位置（デモユーザーは最後の2件を未読に）
            for cm in ChatMember.select().where(ChatMember.room == r.id):
                cm.last_read_id = last.id if cm.user_id not in (nurse.id,) else max(0, last.id - 2)
                cm.save()
        return r

    w = [User.get_by_id(i) for i in ward]
    room('3東 日勤連絡', [ward_head, nurse] + w[2:12], [
        (ward_head, 'おはようございます。本日の日勤リーダーは小林さんです。'),
        (w[2], '了解しました。305号室の方、10時に検査出しです。'),
        (nurse, '308号室の点滴、更新しておきました。'),
        (w[4], '午後の入院2件、1件は救急外来から13時頃の予定です。'),
        (ward_head, 'ありがとうございます。入院対応は佐藤さんと阿部さんでお願いします。'),
        (w[5], 'リネン庫の補充、終わりました。'),
        (w[2], '310号室のご家族、15時に病状説明の予定です（面談室1を予約済み）。'),
        (ward_head, '15時の説明、主治医の確認とれました。'),
    ])
    room('電子カルテ更新プロジェクト', [it, managers['事務部'], ward_head] + random.sample(users, 5), [
        (it, '来月のリハーサル日程案を共有します。11/8（土）午後を予定しています。'),
        (managers['事務部'], '承知しました。外来の影響はありませんね？'),
        (it, 'はい、土曜午後なので外来への影響はありません。'),
        (ward_head, '病棟は当日のリーダーに説明しておきます。'),
    ])
    room('', [nurse, ward_head], [(ward_head, '明日の面談、16時からで大丈夫？'), (nurse, 'はい、大丈夫です！')],
         kind='dm', dm_key='{}-{}'.format(min(nurse.id, ward_head.id), max(nurse.id, ward_head.id)))
    room('新人教育委員会', list(User.select().join(GroupMember).where(GroupMember.group == G['新人教育委員会'].id)), [
        (managers['看護部'], '来月の新人研修テーマ、案があれば挙げてください。'),
        (ward_head, '急変対応のシミュレーションを提案します。'),
    ])

    # ------------------------------------------------------------ 申請
    T = {t.name: t for t in WfTemplate.select()}
    # 医療安全管理者を承認経路に追加
    t = T['インシデント・アクシデント報告']
    t.route = [{'type': 'dept_manager', 'label': '所属長'}, {'type': 'user', 'user_id': safety.id, 'label': '医療安全管理者'}]
    t.save()
    from app.routes.workflow import resolve_route, _clean_route, _title

    def wf(applicant, tname, data, status='pending', acted=0, when=None, comment=''):
        tpl = T[tname]
        when = when or ago(days=random.randint(0, 10), hours=random.randint(1, 8))
        steps = _clean_route(resolve_route(tpl, applicant, {0: director.id}), applicant)
        r = WfRequest.create(template=tpl.id, applicant=applicant.id, title=_title(tpl, data), data=data, status=status,
                             created_at=when, updated_at=when)
        for i, (label, ap) in enumerate(steps, 1):
            st = 'waiting'
            at = None
            if i <= acted:
                st, at = 'approved', when + datetime.timedelta(hours=i * 3)
            elif i == acted + 1:
                st = {'pending': 'pending', 'rejected': 'rejected', 'returned': 'returned'}.get(status, 'approved' if status == 'approved' else 'waiting')
                if st != 'pending':
                    at = when + datetime.timedelta(hours=i * 3)
            elif status == 'approved':
                st, at = 'approved', when + datetime.timedelta(hours=i * 3)
            elif status in ('rejected', 'returned'):
                st = 'skipped'
            WfStep.create(request=r.id, step_no=i, label=label, approver=ap.id, status=st, acted_at=at,
                          comment=comment if st in ('rejected', 'returned') else '')
        if status in ('approved', 'rejected'):
            r.finished_at = when + datetime.timedelta(hours=6)
            r.save()
        return r

    d = lambda n: (TODAY + datetime.timedelta(days=n)).isoformat()
    wf(nurse, '休暇申請', {'kind': '年次有給休暇', 'unit': '全日', 'from': d(6), 'to': d(6), 'days': '1', 'handover': '阿部', 'reason': '私用のため'}, 'approved', when=ago(days=5))
    wf(nurse, '時間外勤務申請', {'date': d(-1), 'start': '17:30', 'end': '19:00', 'timing': '事後', 'detail': '急変対応および記録'}, 'pending', when=ago(hours=14))
    wf(nurse, 'インシデント・アクシデント報告', {'occurred': d(-3), 'time': '10:20', 'place': '3階東病棟 305号室', 'category': '薬剤',
                                              'level': 'レベル1（影響なし）', 'summary': '内服薬の配薬時、別患者の薬袋を持参しかけたが、患者確認（リストバンド照合）の段階で気づき、誤薬には至らなかった。',
                                              'response': '正しい薬剤を配薬。リーダーおよび主治医に報告。', 'cause': '配薬カートの患者ごとの区分が不明瞭。カートの仕切りを追加する。'}, 'pending', acted=1, when=ago(days=3))
    wf(nurse, '出張・研修参加申請', {'name': '日本看護学会 学術集会', 'place': '神戸国際会議場', 'from': d(30), 'to': d(31), 'cost': '42000', 'purpose': '病棟での転倒予防の取組みを発表するため'},
       'returned', when=ago(days=2), comment='費用の内訳（交通費・参加費）を追記してください。')
    for u in random.sample(ward, 6):
        a = User.get_by_id(u)
        if a.id in (ward_head.id, nurse.id):
            continue
        wf(a, random.choice(['休暇申請', '時間外勤務申請']),
           {'kind': '年次有給休暇', 'unit': random.choice(['全日', '午前半休']), 'from': d(random.randint(3, 20)), 'to': d(random.randint(3, 20)),
            'date': d(-random.randint(1, 4)), 'start': '17:30', 'end': '18:45', 'timing': '事後', 'detail': '記録・申し送り'}, 'pending',
           when=ago(hours=random.randint(2, 40)))
    wf(ward_head, '物品購入申請', {'item': '低床ベッド用センサーマット', 'qty': '4', 'amount': '186000', 'vendor': '○○メディカル', 'due': d(20), 'reason': '転倒ハイリスク患者の増加に対応するため'},
       'pending', acted=1, when=ago(days=1))
    for k in range(20):
        a = random.choice(users)
        tn = random.choice(['休暇申請', '時間外勤務申請', '物品購入申請'])
        wf(a, tn, {'kind': '年次有給休暇', 'unit': '全日', 'from': d(-random.randint(5, 40)), 'to': d(-random.randint(1, 4)), 'date': d(-random.randint(5, 40)),
                   'start': '17:30', 'end': '19:00', 'timing': '事前', 'detail': '委員会資料作成', 'item': 'トナーカートリッジ', 'qty': '2', 'amount': '24800', 'reason': '在庫切れ'},
           random.choice(['approved', 'approved', 'approved', 'rejected']), when=ago(days=random.randint(5, 40)), comment='予算超過のため次年度に再申請してください。')

    # ------------------------------------------------------------ 文書（小さなテキストファイルを実際に配置）
    F = {f.name: f for f in DocFolder.select()}
    F['医療安全'].edit_tokens = ['d:{}'.format(D['医療安全管理室'].id)]
    F['医療安全'].save()
    F['感染対策'].edit_tokens = ['d:{}'.format(D['感染対策室'].id), 'g:{}'.format(G['感染対策委員会（ICT）'].id)]
    F['感染対策'].save()
    F['規程・規則'].edit_tokens = ['d:{}'.format(D['総務課'].id)]
    F['規程・規則'].save()
    sub = DocFolder.create(name='看護部 手順書', parent=F['院内マニュアル'].id, edit_tokens=['d:{}'.format(D['看護部'].id)])
    F['委員会議事録'].view_tokens = ['g:{}'.format(G['医療安全管理委員会'].id), 'g:{}'.format(G['感染対策委員会（ICT）'].id),
                                  'u:{}'.format(managers['事務部'].id)]
    F['委員会議事録'].description = '委員会メンバーのみ閲覧できます。'
    F['委員会議事録'].save()
    os.makedirs(os.path.join(config.UPLOAD_DIR, 'demo'), exist_ok=True)

    def doc(folder, title, desc, tags, fname, content, versions=1, author=None):
        author = author or it
        dd = Document.create(folder=folder.id, title=title, description=desc, tags=tags, version=0, updated_by=author.id,
                             created_at=ago(days=200), updated_at=ago(days=random.randint(1, 120)))
        for v in range(1, versions + 1):
            stored = 'demo/{}{}'.format(uuid.uuid4().hex, os.path.splitext(fname)[1])
            body = (content + '\n\n（第{}版）\n'.format(v)).encode('utf-8-sig')
            with open(os.path.join(config.UPLOAD_DIR, stored), 'wb') as fh:
                fh.write(body)
            f = File.create(owner_type='doc', owner_id=dd.id, orig_name=fname, stored_name=stored, size=len(body),
                            mime='text/plain' if fname.endswith('.txt') else 'text/csv', uploaded_by=author.id)
            DocVersion.create(document=dd.id, version=v, file=f.id, note='初版' if v == 1 else random.choice(['誤字修正', '手順を一部追加', '様式を更新', '法改正に伴う改訂']),
                              uploaded_by=author.id, uploaded_at=ago(days=(versions - v) * 90 + random.randint(1, 30)))
            dd.version, dd.file = v, f.id
        dd.downloads = random.randint(3, 180)
        dd.save()

    sample = 'このファイルはデモ用のサンプルです。\n実際の運用では PDF・Word・Excel などの文書を登録します。'
    doc(F['規程・規則'], '就業規則', '職員の労働条件・服務規律を定めた規則です。', '人事,必読', '就業規則.txt', sample, 3, managers['事務部'])
    doc(F['規程・規則'], '育児・介護休業規程', '', '人事', '育児介護休業規程.txt', sample, 2)
    doc(F['規程・規則'], '個人情報保護規程', '患者・職員の個人情報の取扱いに関する規程', '情報管理,必読', '個人情報保護規程.txt', sample, 1)
    doc(F['医療安全'], '転倒・転落防止マニュアル', 'アセスメント、予防策、発生時の対応手順。2026年度改訂版。', '医療安全,看護部,必読', '転倒転落防止マニュアル.txt', sample, 4, safety)
    doc(F['医療安全'], '患者誤認防止マニュアル', 'フルネーム・生年月日・リストバンドによる確認手順', '医療安全', '患者誤認防止マニュアル.txt', sample, 2, safety)
    doc(F['医療安全'], 'インシデント影響レベル分類表', '', '医療安全', '影響レベル分類.csv', 'レベル,内容\n0,実施前に発見\n1,影響なし\n2,観察強化\n3a,簡単な処置\n3b,濃厚な処置\n4,永続的な障害\n5,死亡', 1, safety)
    doc(F['感染対策'], '感染対策マニュアル', '標準予防策・経路別予防策・職業感染対策', '感染対策,必読', '感染対策マニュアル.txt', sample, 5, infection)
    doc(F['感染対策'], '面会制限についてのご案内（掲示用）', '患者・ご家族向け掲示物', '感染対策,掲示', '面会制限案内.txt', sample, 1, infection)
    doc(F['院内マニュアル'], '災害対策マニュアル（地震・火災）', '', '防災', '災害対策マニュアル.txt', sample, 2)
    doc(F['院内マニュアル'], '電子カルテ ダウンタイム手順書', 'システム停止時の紙運用手順', 'システム,必読', 'ダウンタイム手順書.txt', sample, 2, it)
    doc(sub, '採血手順', '', '看護部,手順', '採血手順.txt', sample, 1, managers['看護部'])
    doc(sub, '吸引手順', '', '看護部,手順', '吸引手順.txt', sample, 1, managers['看護部'])
    doc(F['各種様式'], '休暇届（紙運用時）', 'システム停止時に使用', '様式,人事', '休暇届.txt', sample, 1, managers['事務部'])
    doc(F['各種様式'], '時間外勤務命令簿', '', '様式,人事', '時間外勤務命令簿.csv', '日付,開始,終了,業務内容,所属長印', 1, managers['事務部'])
    doc(F['委員会議事録'], '医療安全管理委員会 議事録（9月）', '', '議事録', '医療安全委員会_9月.txt', sample, 1, safety)

    # ------------------------------------------------------------ アンケート
    def survey(author, title, desc, tokens, qs, anonymous=False, deadline=None, ratio=0.5, public=False, when=None, answer=None):
        ids = expand_targets(tokens, author.id)
        s = Survey.create(title=title, description=desc, author=author.id, anonymous=anonymous, results_public=public,
                          deadline=deadline, targets=tokens, target_label=target_label(tokens), recipient_count=len(ids),
                          created_at=when or ago(days=3))
        qobjs = [SurveyQuestion.create(survey=s.id, sort=i, kind=k, text=t, options=o, required=r) for i, (k, t, o, r) in enumerate(qs)]
        n = 0
        for uid in ids:
            if uid in (nurse.id, ward_head.id) or random.random() > ratio:
                SurveyRecipient.create(survey=s.id, user=uid)
                continue
            ans = {}
            for q in qobjs:
                if q.kind == 'single':
                    ans[str(q.id)] = random.choice(q.options)
                elif q.kind == 'multi':
                    ans[str(q.id)] = random.sample(q.options, random.randint(1, 2))
                elif q.kind == 'scale':
                    ans[str(q.id)] = str(random.choice([2, 3, 3, 4, 4, 4, 5, 5]))
                elif random.random() < 0.25:
                    ans[str(q.id)] = random.choice(answer or ['特になし', '休憩室を広くしてほしい', '電子カルテの操作研修を増やしてほしい'])
            t = s.created_at + datetime.timedelta(hours=random.randint(1, 60))
            SurveyResponse.create(survey=s.id, user=None if anonymous else uid, answers=ans, created_at=min(t, NOW))
            SurveyRecipient.create(survey=s.id, user=uid, responded_at=min(t, NOW))
            n += 1
        s.response_count = n
        s.save()
        return s

    survey(managers['事務部'], '2026年度 職員満足度調査', '職場環境の改善のため、率直なご意見をお聞かせください。回答は匿名で集計されます。', ['all'], [
        ('scale', '現在の職場に総合的にどの程度満足していますか', [], True),
        ('scale', '業務量は適切だと感じますか', [], True),
        ('single', '有給休暇は取得しやすいですか', ['取得しやすい', 'どちらともいえない', '取得しにくい'], True),
        ('multi', '改善してほしいこと（複数選択可）', ['人員配置', '休憩環境', '研修機会', 'ICT環境', '給与・手当', '人間関係'], False),
        ('text', 'その他ご意見', [], False)], anonymous=True, deadline=TODAY + datetime.timedelta(days=7), ratio=0.55)
    survey(managers['看護部'], '急変対応研修 参加希望調査', '', ['d:{}'.format(D['看護部'].id)], [
        ('single', '参加希望日', ['10/20（月）17:30', '10/23（木）17:30', '参加できない'], True),
        ('text', '研修で取り上げてほしい内容', [], False)], deadline=TODAY + datetime.timedelta(days=4), ratio=0.4, public=True)
    survey(it, '院内Wi-Fiの利用状況アンケート', '', ['all'], [
        ('single', '業務で院内Wi-Fiを利用していますか', ['毎日利用', '時々利用', '利用していない'], True),
        ('scale', '通信速度の満足度', [], True)], deadline=TODAY - datetime.timedelta(days=5), ratio=0.7, when=ago(days=20))

    # ------------------------------------------------------------ 通知（デモユーザー向け）
    for u, kind, title, url in [
        (nurse, 'wf', '申請が差戻しされました：出張・研修参加申請（日本看護学会 学術集会 / 神戸国際会議場）', '/workflow?tab=mine'),
        (nurse, 'notice', '【重要】【要確認】「電子カルテシステム定期メンテナンスのお知らせ（10/19 2:00〜5:00）」', '/notice?tab=confirm'),
        (nurse, 'schedule', '山口 由美さんが予定に追加しました：プリセプター面談', '/schedule'),
        (nurse, 'survey', 'アンケートのお願い：2026年度 職員満足度調査', '/survey'),
        (ward_head, 'wf', '佐藤 美咲さんから承認依頼：時間外勤務申請', '/workflow?tab=todo'),
    ]:
        Notification.create(user=u.id, kind=kind, title=title, url=url, created_at=ago(minutes=random.randint(10, 600)))

    # ------------------------------------------------------------ 監査ログ（見本）
    for u in random.sample(users, 40):
        AuditLog.create(user=u.id, action='login', target='user:{}'.format(u.id), ip='192.168.10.{}'.format(random.randint(10, 250)),
                        created_at=ago(minutes=random.randint(5, 3000)))
        u.last_login = ago(minutes=random.randint(5, 5000))
        u.save()
