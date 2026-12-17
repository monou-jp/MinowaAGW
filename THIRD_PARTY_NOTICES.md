# 第三者ソフトウェアのライセンス

Minowa AGW は次の第三者ソフトウェアを利用しています。

## 同梱しているもの

| ソフトウェア | 場所 | ライセンス |
| --- | --- | --- |
| [Lucide](https://lucide.dev/)（アイコンの一部を抜き出して SVG スプライト化） | `static/icons.svg` | ISC License（一部は Feather の MIT License） |

### Lucide

```
ISC License

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT).
All other copyright (c) for Lucide are held by Lucide Contributors 2022.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

Feather の MIT License 全文: <https://github.com/feathericons/feather/blob/main/LICENSE>

## pip でインストールするもの（`requirements.txt`、同梱しない）

| ソフトウェア | ライセンス |
| --- | --- |
| [Bottle](https://bottlepy.org/) | MIT |
| [peewee](https://github.com/coleifer/peewee) | MIT |
| [Jinja2](https://jinja.palletsprojects.com/) / MarkupSafe | BSD-3-Clause |
| [waitress](https://docs.pylonsproject.org/projects/waitress/)（任意・推奨） | ZPL-2.1 |

テスト用: pytest（MIT）、WebTest（MIT）。

いずれも AGPL-3.0 および商用ライセンスでの頒布と両立するライセンスです。
`pip install --target=lib` で `lib/` に入れて配布する場合は、各ライブラリのライセンス文も一緒に配布してください。

## 製品紹介ページの画像

`static/info/` のスクリーンショットは、本ソフトウェアのデモデータ（架空の病院・職員）を撮影したものです。
