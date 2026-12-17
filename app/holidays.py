# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""日本の祝日（2000〜2099年、法改正のない前提の計算。外部ライブラリ不要）"""
import datetime
from functools import lru_cache


def _nth_monday(y, m, n):
    d = datetime.date(y, m, 1)
    d += datetime.timedelta(days=(7 - d.weekday()) % 7)
    return d + datetime.timedelta(weeks=n - 1)


def _equinox(y, spring):
    if spring:
        day = int(20.8431 + 0.242194 * (y - 1980) - int((y - 1980) / 4))
        return datetime.date(y, 3, day)
    day = int(23.2488 + 0.242194 * (y - 1980) - int((y - 1980) / 4))
    return datetime.date(y, 9, day)


@lru_cache(maxsize=16)
def holidays(year):
    D = datetime.date
    h = {
        D(year, 1, 1): '元日',
        _nth_monday(year, 1, 2): '成人の日',
        D(year, 2, 11): '建国記念の日',
        D(year, 2, 23): '天皇誕生日',
        _equinox(year, True): '春分の日',
        D(year, 4, 29): '昭和の日',
        D(year, 5, 3): '憲法記念日',
        D(year, 5, 4): 'みどりの日',
        D(year, 5, 5): 'こどもの日',
        _nth_monday(year, 7, 3): '海の日',
        D(year, 8, 11): '山の日',
        _nth_monday(year, 9, 3): '敬老の日',
        _equinox(year, False): '秋分の日',
        _nth_monday(year, 10, 2): 'スポーツの日',
        D(year, 11, 3): '文化の日',
        D(year, 11, 23): '勤労感謝の日',
    }
    # 国民の休日（祝日に挟まれた平日）
    days = sorted(h)
    for a, b in zip(days, days[1:]):
        if (b - a).days == 2:
            mid = a + datetime.timedelta(days=1)
            if mid.weekday() != 6 and mid not in h:
                h[mid] = '国民の休日'
    # 振替休日
    for d in sorted(list(h)):
        if d.weekday() == 6:
            n = d + datetime.timedelta(days=1)
            while n in h:
                n += datetime.timedelta(days=1)
            h[n] = '振替休日'
    return h


def holiday_name(d):
    return holidays(d.year).get(d)
