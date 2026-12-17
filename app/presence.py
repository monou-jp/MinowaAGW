# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""在席ステータス定義"""
from collections import OrderedDict

STATUSES = OrderedDict([
    ('in', '在席'),
    ('ward', '病棟・院内'),
    ('meeting', '会議中'),
    ('out', '外出'),
    ('break', '休憩'),
    ('trip', '出張'),
    ('duty', '当直・夜勤'),
    ('leave', '休暇'),
    ('off', '帰宅・不在'),
])


def label(key):
    return STATUSES.get(key, '不明')
