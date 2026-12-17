# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""画面共通の定数"""
from collections import OrderedDict

EVENT_CATEGORIES = OrderedDict([
    ('meeting', '会議'),
    ('conference', '委員会'),
    ('out', '外出'),
    ('visitor', '来客'),
    ('training', '研修'),
    ('surgery', '手術・処置'),
    ('duty', '当直'),
    ('leave', '休暇'),
    ('other', 'その他'),
])

NOTICE_CATEGORIES = ['お知らせ', '通達', '医療安全', '感染対策', '委員会', '人事・総務', '施設・設備', '研修', 'その他']
