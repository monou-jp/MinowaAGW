# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""管理者アカウントの作成・パスワード再設定（管理者がログインできなくなった場合など）

  python3 scripts/create_admin.py admin                        # パスワードは対話入力（推奨）
  python3 scripts/create_admin.py admin --name "管理 太郎"
  python3 scripts/create_admin.py admin --password '...'       # 自動化用（シェル履歴に残るので注意）

作成・再設定したアカウントは、次回ログイン時にパスワードの変更を求められます。
"""
import argparse
import getpass
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from app import config  # noqa: E402
from app.models import init_db, db, create_tables, User  # noqa: E402
from app.security import hash_password  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description='管理者アカウントの作成・パスワード再設定')
    ap.add_argument('login_id', help='職員ID')
    ap.add_argument('--name', default='管理者', help='氏名（新規作成時）')
    ap.add_argument('--password', help='パスワード（省略すると対話入力）')
    args = ap.parse_args(argv)

    pw = args.password
    if pw is None:
        pw = getpass.getpass('新しいパスワード（{}文字以上）: '.format(config.PASSWORD_MIN_LENGTH))
        if pw != getpass.getpass('もう一度入力: '):
            print('パスワードが一致しません。')
            return 1
    if len(pw) < config.PASSWORD_MIN_LENGTH:
        print('パスワードは{}文字以上にしてください。'.format(config.PASSWORD_MIN_LENGTH))
        return 1

    init_db()
    db.connect()
    create_tables()
    u = User.get_or_none(User.login_id == args.login_id)
    if u:
        u.password_hash = hash_password(pw)
        u.role, u.is_active, u.locked_until, u.failed_logins = 'admin', True, None, 0
        u.must_change_password = True
        u.session_version += 1
        u.save()
        print('更新しました:', args.login_id)
    else:
        User.create(login_id=args.login_id, password_hash=hash_password(pw), name=args.name, role='admin',
                    must_change_password=True)
        print('作成しました:', args.login_id)
    return 0


if __name__ == '__main__':
    sys.exit(main())
