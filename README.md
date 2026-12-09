# PDF自動翻訳の試作（使い捨て）

BASTETの手動位置調整をなくすための検証用コード。製品コードではない。
サンプルは「Google Prompting Essentials: Key takeaways」（1ページ、テキスト埋め込み型）。PDF本体はリポジトリに入れていない（`.gitignore` で `*.pdf` を除外）。
検討の経緯は `docs/handoff-2026-12-09.md`。

## 段階と状態

| 段階 | ファイル | 状態 |
|---|---|---|
| 1. ブロック位置の取得 | `blocks.py` | 確認済み。71断片 → 59ブロック |
| 2. 原文の消去 | `erase.py` | 確認済み。図形269個は無変化 |
| 3. 流し込み | `fill.py` | 確認済み（手書きの仮訳 `ja_placeholder.json` で、あふれ0件） |
| 4. 翻訳 | `translate.py` | コードと検証器は完成。**APIは未実行**（キー未設定のため） |

## 実行

```sh
pip install -r requirements.txt
./fetch_fonts.sh fonts
mkdir -p out
python blocks.py sample.pdf out                       # ブロック枠の確認画像
python erase.py sample.pdf out                        # 消去の検証
python fill.py sample.pdf out fonts ja_placeholder.json   # 仮訳で流し込み
python translate.py sample.pdf --dry-run              # APIに送る内容の確認
ANTHROPIC_API_KEY=... python translate.py sample.pdf out/ja.json   # 翻訳
python fill.py sample.pdf out fonts out/ja.json       # 実訳で流し込み
```

## 後回しにしている点

- 単語下の図形下線の引き直し（現在は消去）。
- 「8 in 10」のように数字と説明文で語順が逆転する箇所の組み直し。
- 箇条書きブロック（訳文に改行を含むもの）の流し込み。現状は頭字語の2列を原文のまま残す前提。
- スキャンPDFの経路。
- 閾値はサンプル1件に合わせたもの。他の文書では未検証。
