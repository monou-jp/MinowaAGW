# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
職員名簿（ディレクトリ）と宛先展開

クライアントには名簿全体を1つのコンパクトなJSONとして渡し、検索・絞り込みはブラウザ側で行う。
URLにバージョンを含め長期キャッシュさせるため、名簿が変わらない限りサーバへの再要求は発生しない。
"""
from .models import User, Department, Position, Group, GroupMember


def dept_children_map():
    m = {}
    for d in Department.select(Department.id, Department.parent).where(Department.is_active == True):
        m.setdefault(d.parent_id, []).append(d.id)
    return m


def dept_descendants(dept_id, cmap=None):
    cmap = cmap or dept_children_map()
    out, stack = [], [dept_id]
    while stack:
        d = stack.pop()
        if d in out:
            continue
        out.append(d)
        stack.extend(cmap.get(d, []))
    return out


def directory_payload(version):
    depts = [[d.id, d.name, d.kana, d.parent_id, d.sort, d.manager_id]
             for d in Department.select().where(Department.is_active == True).order_by(Department.sort, Department.id)]
    positions = [[p.id, p.name, p.rank] for p in Position.select().order_by(Position.rank, Position.id)]
    users = [[u.id, u.name, u.kana, u.department_id, u.position_id, u.job_title, u.extension, u.phs,
              u.employee_no, u.login_id]
             for u in User.select(User.id, User.name, User.kana, User.department, User.position, User.job_title,
                                  User.extension, User.phs, User.employee_no, User.login_id)
                          .where(User.is_active == True).order_by(User.kana, User.id)]
    gm = {}
    for row in GroupMember.select(GroupMember.group, GroupMember.user).join(Group).where(Group.owner.is_null()).tuples():
        gm.setdefault(row[0], []).append(row[1])
    groups = [[g.id, g.name, gm.get(g.id, [])] for g in Group.select().where(Group.owner.is_null()).order_by(Group.name)]
    return {'v': version, 'depts': depts, 'positions': positions, 'users': users, 'groups': groups,
            'cols': {'users': ['id', 'name', 'kana', 'dept', 'pos', 'job', 'ext', 'phs', 'empno', 'login'],
                     'depts': ['id', 'name', 'kana', 'parent', 'sort', 'manager']}}


def my_groups(uid):
    gm = {}
    q = (GroupMember.select(GroupMember.group, GroupMember.user).join(Group)
         .where(Group.owner == uid).tuples())
    for row in q:
        gm.setdefault(row[0], []).append(row[1])
    return [[g.id, g.name, gm.get(g.id, [])] for g in Group.select().where(Group.owner == uid).order_by(Group.name)]


def parse_tokens(values):
    """フォームから受け取った宛先トークン（'u:1','d:2','g:3','all'）を正規化"""
    out = []
    for v in values:
        for t in str(v).split(','):
            t = t.strip()
            if t == 'all' or (len(t) > 2 and t[1] == ':' and t[0] in 'udg' and t[2:].isdigit()):
                if t not in out:
                    out.append(t)
    return out


def expand_targets(tokens, viewer_id=None):
    """宛先トークンをユーザーIDの集合に展開（部署は配下部署も含む、退職者は除外）"""
    ids = set()
    if 'all' in tokens:
        return set(u.id for u in User.select(User.id).where(User.is_active == True))
    cmap = None
    dept_ids, group_ids = [], []
    for t in tokens:
        kind, _, val = t.partition(':')
        if kind == 'u':
            ids.add(int(val))
        elif kind == 'd':
            cmap = cmap or dept_children_map()
            dept_ids.extend(dept_descendants(int(val), cmap))
        elif kind == 'g':
            group_ids.append(int(val))
    if dept_ids:
        ids.update(u.id for u in User.select(User.id).where(User.department.in_(dept_ids)))
    if group_ids:
        # 他人の個人グループは使えない
        allowed = [g.id for g in Group.select(Group.id).where(
            Group.id.in_(group_ids) & (Group.owner.is_null() | (Group.owner == viewer_id)))]
        if allowed:
            ids.update(m.user_id for m in GroupMember.select(GroupMember.user).where(GroupMember.group.in_(allowed)))
    if ids:
        ids = set(u.id for u in User.select(User.id).where(User.id.in_(list(ids)) & (User.is_active == True)))
    return ids


def target_label(tokens, limit=3):
    if 'all' in tokens:
        return '全職員'
    names = []
    for t in tokens:
        kind, _, val = t.partition(':')
        obj = None
        if kind == 'd':
            obj = Department.get_or_none(Department.id == int(val))
        elif kind == 'g':
            obj = Group.get_or_none(Group.id == int(val))
        elif kind == 'u':
            obj = User.get_or_none(User.id == int(val))
        if obj:
            names.append(obj.name)
    if len(names) > limit:
        return '、'.join(names[:limit]) + ' 他{}件'.format(len(names) - limit)
    return '、'.join(names)


def token_chips(tokens):
    """編集画面で選択済みチップを復元するための情報"""
    return tokens
