# PDFをレイアウトそのままで日本語に翻訳する（試作）

BASTETの手動位置調整をなくすための検証用コード。製品コードではない。
サンプルは「Google Prompting Essentials: Key takeaways」（1ページ、テキスト埋め込み型）。PDF本体はリポジトリに入れていない（`.gitignore` で `*.pdf` を除外）。
検討の経緯は `docs/handoff-2026-12-09.md`。

## 構成

| 場所 | 内容 |
|---|---|
| `skill/pdf-layout-translate/` | Claude向けのskill。`SKILL.md`（手順と翻訳指示）と `scripts/` |
| `skill/.../scripts/blocks.py` | ブロック位置の取得 |
| `skill/.../scripts/translate.py` | 翻訳対象の書き出し、訳文の検査、Claude APIでの翻訳（任意） |
| `skill/.../scripts/fill.py` | 原文の消去と訳文の流し込み |
| `erase.py` | 消去だけを行い、図形・画像が変わらないことを検証する確認用 |
| `ja_placeholder.json` | 初期の流し込み確認に使った手書きの仮訳 |

## 使い方

### skillとして（APIキー不要）

`skill/pdf-layout-translate` をClaudeのskillとして登録し、PDFを渡して日本語への翻訳を頼む。翻訳は会話中のClaudeが行う。

### 手で動かす

```sh
cd skill/pdf-layout-translate/scripts
pip install -r requirements.txt
sh fetch_fonts.sh                                   # ../fonts に Noto Sans JP を取得
python translate.py sample.pdf --dump work/src.json  # 翻訳対象を書き出す
# work/ja.json を書く（形式は SKILL.md）
python translate.py sample.pdf --check work/ja.json  # タグと行数の検査
python fill.py sample.pdf work/ja.json out.pdf --preview work/preview
```

APIで翻訳する場合は `pip install anthropic` のうえ `ANTHROPIC_API_KEY=... python translate.py sample.pdf work/ja.json`。**この経路は未実行。**

## 確認済みのこと

- サンプル1件で、59ブロックの取得・消去（図形269個は無変化）・流し込み（あふれ0件）。
- skillの流れ（書き出し → 会話中のClaudeが翻訳 → 検査 → 流し込み）での通し実行。
- 同じページを2枚並べたPDFでの複数ページ処理。

## 後回しにしている点

- 単語下の図形下線の引き直し（現在は消去）。
- 「8 in 10」のように数字と説明文で語順が逆転する箇所の組み直し（訳文側で吸収している）。
- 箇条書きブロックを訳した場合の配置。改行位置では折り返すが、行が長いと崩れる。
- スキャンPDFの経路。
- 閾値はサンプル1件に合わせたもの。他の文書では未検証。
