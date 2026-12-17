# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 門王 (monou.jp)
"""使用しているアイコンだけを Lucide から抜き出して static/icons.svg（SVGスプライト）を作る
   使い方: python scripts/build_icons.py /path/to/lucide-static/icons"""
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1]
names = set()
pat = [re.compile(r"icon\(\s*'([a-z0-9-]+)'"), re.compile(r'icon\(\s*"([a-z0-9-]+)"'),
       re.compile(r"\{'[a-z_]+':'([a-z0-9-]+)'"), re.compile(r"ICONS?\s*=\s*\[([^\]]+)\]")]
for root, _, files in os.walk(BASE):
    if 'node_modules' in root or '/data' in root:
        continue
    for f in files:
        if f.endswith(('.html', '.js', '.py')):
            s = open(os.path.join(root, f), encoding='utf-8').read()
            for p in pat[:2]:
                names.update(p.findall(s))
            # 辞書・配列で指定しているアイコン名（'icon-name' の形の文字列で lucide に存在するもの）
            for m in re.findall(r"'([a-z][a-z0-9]*(?:-[a-z0-9]+)+|[a-z]{3,})'", s):
                if os.path.exists(os.path.join(src, m + '.svg')):
                    names.add(m)
out = ['<svg xmlns="http://www.w3.org/2000/svg" style="display:none">']
missing = []
for n in sorted(names):
    path = os.path.join(src, n + '.svg')
    if not os.path.exists(path):
        missing.append(n)
        continue
    s = open(path, encoding='utf-8').read()
    inner = re.search(r'<svg[^>]*>(.*)</svg>', s, re.S).group(1)
    inner = re.sub(r'\s+', ' ', inner).strip()
    out.append('<symbol id="{}" viewBox="0 0 24 24">{}</symbol>'.format(n, inner))
out.append('</svg>')
open(os.path.join(BASE, 'static', 'icons.svg'), 'w', encoding='utf-8').write(''.join(out))
print('icons:', len(names) - len(missing), 'missing:', missing)
