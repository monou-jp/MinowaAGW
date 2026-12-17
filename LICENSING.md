# ライセンスについて / Licensing

Minowa AGW は **デュアルライセンス** で提供しています。

| | オープンソース版 | 商用ライセンス（有償） |
| --- | --- | --- |
| ライセンス | [GNU AGPL v3.0 以降](LICENSE)（`AGPL-3.0-or-later`） | 個別契約による独自ライセンス |
| 費用 | 無償 | 有償（ご相談ください） |
| 改変したソースコードの公開 | **必要**（下記参照） | 不要 |
| ネットワーク経由で利用させる場合のソース提供義務（AGPL 第13条） | あり | なし |
| 自社製品・サービスへの組み込み | AGPL の条件に従う限り可 | 契約の範囲で可 |

## オープンソース版（AGPL-3.0-or-later）

Copyright (C) 2026 門王 (monou.jp)

This program is free software: you can redistribute it and/or modify it under the terms of the
GNU Affero General Public License as published by the Free Software Foundation, either version 3
of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See the GNU Affero General Public License for more details.

### 利用者が守ること（要点）

以下は参考のための要約です。正確な条件は [LICENSE](LICENSE) の本文に従います。

- **改変せずに院内で使うだけ**であれば、追加の手続きは不要です。
- **改変したものをネットワーク経由で利用させる場合**（院内 LAN の職員向けを含む）、その利用者が
  改変後のソースコードを入手できるようにする必要があります（AGPL 第13条）。
  Minowa AGW はログイン画面・ユーザーメニュー・管理画面・製品紹介ページにソースコードへのリンクを表示します。
  改変した場合は `data/settings.ini` の `source_url` を、改変後のソースの公開先に変更してください。
- **配布する場合**（他の施設へ渡す・販売するなど）は、AGPL の条件でソースコードを提供し、
  著作権表示とライセンス文を残してください。

## 商用ライセンス（独自ライセンス）

次のような場合は、AGPL ではなく有償の商用ライセンスでの提供が可能です。

- 改変したソースコードを公開せずに運用・提供したい
- 自社の製品・クラウドサービスに組み込んで提供したい
- AGPL を採用できない社内規程・調達条件がある

お問い合わせ: [門王（monou.jp）](https://monou.jp/)

## 同梱している第三者のソフトウェア

アイコン（Lucide、ISC License）を同梱しています。
詳細は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を参照してください。

## コントリビューション（プルリクエスト）について

デュアルライセンスを維持するため、プルリクエストを送る方には
[コントリビューターライセンス契約（CLA）](CLA.md) への同意をお願いしています。
詳しくは [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

---

## English summary

Minowa AGW is dual-licensed:

1. **GNU Affero General Public License v3.0 or later** (`AGPL-3.0-or-later`), free of charge.
   If you run a modified version and let users interact with it over a network, you must offer
   them the corresponding source code (AGPL section 13). Set `source_url` in `data/settings.ini`
   to where your modified source is published.
2. **Commercial license** (paid), for those who cannot comply with the AGPL — e.g. who want to
   keep their modifications private or embed Minowa AGW in a proprietary product or service.
   Contact: <https://monou.jp/>

Contributions are accepted under the [Contributor License Agreement](CLA.md), which allows the
copyright holder to distribute contributions under both licenses.
