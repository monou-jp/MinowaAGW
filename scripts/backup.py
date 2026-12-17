# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""
データベースのバックアップ（稼働中でも安全に取得できる SQLite オンラインバックアップ）

  python3 scripts/backup.py [保存先フォルダ] [保持する世代数]

例（毎日2時、14世代保持）:
  0 2 * * * cd /path/to/MinowaAGW && python3 scripts/backup.py /backup/agw 14
Windows はタスクスケジューラで同じコマンドを登録してください。
添付ファイル（data/uploads）は別途フォルダごとコピーしてください。
"""
import datetime
import glob
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from app import config  # noqa: E402

dest = sys.argv[1] if len(sys.argv) > 1 else os.path.join(config.DATA_DIR, 'backup')
keep = int(sys.argv[2]) if len(sys.argv) > 2 else 14
os.makedirs(dest, exist_ok=True)
path = os.path.join(dest, 'agw-{}.db'.format(datetime.datetime.now().strftime('%Y%m%d-%H%M%S')))
src = sqlite3.connect(config.DB_PATH)
dst = sqlite3.connect(path)
with dst:
    src.backup(dst)
dst.close()
src.close()
files = sorted(glob.glob(os.path.join(dest, 'agw-*.db')))
for old in files[:-keep]:
    os.remove(old)
print('backup:', path)
