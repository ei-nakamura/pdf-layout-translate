"""翻訳対象のブロックを書式タグ付きで取り出し、訳文JSONを検査する。

使い方:
  python translate.py input.pdf --dump src.json         # 翻訳対象を書き出す
  python translate.py input.pdf --check ja.json         # 訳文JSONを検査する
  python translate.py input.pdf ja.json                 # Claude APIで翻訳する(ANTHROPIC_API_KEYと anthropic パッケージが必要)
"""
import sys, json, re, pymupdf
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from blocks import extract
from fill import attach_styles

MODEL = "claude-opus-5-5"
TAGS = ("b", "sup", "a")

SYSTEM = """あなたは、レイアウトを保ったままPDFを英語から日本語に翻訳する翻訳者です。
入力は1ページ分のテキストブロックの一覧です。訳文は元と同じ枠に、元と同じ書式で配置されます。

# 訳し方
- 自然で簡潔な日本語にする。枠の大きさは変わらないので、冗長な言い回しを避ける。
- ページ全体を1つの文書として読み、用語と文体を揃える。同じ並び(siblings が同じ)のブロックは文末表現を揃える。
- frame が同じブロックは同じカードや円の中にある。直前のブロックの続きとして読まれる場合(大きな数字の直後の説明文など)は、その順に読んで自然につながる訳にする。ブロックの順序と分け方は変えられない。
- lines に複数行が入っているブロックは、行ごとに意味を持つ箇条書き。訳す場合は同じ行数にして改行(\\n)で区切る。

# 書式タグ
- 原文中の <b>…</b>(強調)、<sup>…</sup>(上付きの脚注番号)、<a>…</a>(リンク風の色文字)は書式を表す。
- 訳文では、意味が対応する箇所に同じタグを付ける。語順が変わればタグの位置も動かす。
- 原文にあるタグは訳文にも必ず残す。原文にないタグを足さない。タグは入れ子にしない。

# 訳さない箇所
- action を "keep" にすると原文がそのまま残る(text は空文字にする)。次の場合に使う。
  - 製品名・講座名などの固有名詞だけのブロック。
  - 頭文字の語呂合わせなど、英語の綴りに意味があるブロック。その語呂合わせが指している語の一覧も、対応が崩れるなら keep にする。
  - 数値や記号だけで、訳しても変わらないブロック。
- 文献名・書名は訳さず原題のままタグ内に残す。
- ブロックの一部だけ原文を残したい場合は、action を "translate" にして text の中に英語のまま書く。

# 出力
すべてのブロックについて page・id・action・text を返す。"""

SCHEMA = {
    "type": "object",
    "properties": {"blocks": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"},
                       "page": {"type": "integer"},
                       "action": {"type": "string", "enum": ["translate", "keep"]},
                       "text": {"type": "string"}},
        "required": ["page", "id", "action", "text"], "additionalProperties": False}}},
    "required": ["blocks"], "additionalProperties": False,
}

def tag_of(span, line, st):
    """原文の文字片がどの書式タグに当たるかを返す。"""
    for tag, s in st.items():
        if tag and s["font"] == span["font"] and abs(s["size"] - span["size"]) < 0.05 and s["color"] == span["color"]:
            return tag
    return ""

def tagged_source(b):
    lines = []
    for l in b["L"]:
        out = ""; cur = ""
        for sp in l["spans"]:
            t = tag_of(sp, l, b["st"])
            if t != cur:
                if cur: out += f"</{cur}>"
                if t: out += f"<{t}>"
                cur = t
            out += sp["t"]
        if cur: out += f"</{cur}>"
        lines.append(out.strip())
    # 行をまたいで同じタグが続く場合はつなぐ
    text = " ".join(lines)
    for t in TAGS: text = text.replace(f"</{t}> <{t}>", " ")
    return re.sub(r"\s+(</(?:b|sup|a)>)", r"\1 ", text).replace("  ", " ").strip(), lines

def is_list(b):
    """行ごとに書式の並びが同じで、各行が短い = 箇条書きとみなす。"""
    if b["lines"] < 3 or b["align"] != "left": return False
    pats = {tuple(sp["font"] for sp in l["spans"]) for l in b["L"]}
    return len(pats) == 1 and all(len("".join(sp["t"] for sp in l["spans"]).split()) <= 2 for l in b["L"])

def payload(page):
    frames, blocks, hidden = extract(page)
    attach_styles(blocks)
    F = {f["id"]: f for f in frames}
    # 読み順: 枠を上から、枠の中は上から。同じ形の枠が横に並ぶものは siblings にまとめる
    def fkey(fid): r = F[fid]["rect"]; return (round(r.y0 / 20), r.x0)
    order = sorted(blocks, key=lambda b: (0 if b["frame"] else b["bbox"][1], fkey(b["frame"]) if b["frame"] else (0, 0), b["bbox"][1], b["bbox"][0]))
    order.sort(key=lambda b: F[b["frame"]]["rect"].y0 if b["frame"] else b["bbox"][1])
    items = []
    for b in order:
        text, lines = tagged_source(b)
        fr = F[b["frame"]]
        it = {"id": b["id"], "frame": b["frame"], "size_pt": round(b["st"][""]["size"], 1), "text": text}
        if fr["kind"] != "page":
            it["siblings"] = f'{fr["kind"]}-{round(fr["rect"].width)}x{round(fr["rect"].height)}'
        # 訳文の長さの目安: 元の文字サイズで1行に入る全角文字数と、原文の行数
        R = fr["rect"]; x0 = b["bbox"][0]; size = b["st"][""]["size"]
        if fr["kind"] == "circle": w = 0.74 * R.width
        elif fr["kind"] == "page": w = R.width - 2 * min(x0, 40) if b["align"] == "center" else R.width - 2 * x0
        else: w = R.width - 2 * max(6, min(40, x0 - R.x0)) if b["align"] == "center" else R.x1 - x0 - max(6, min(40, x0 - R.x0))
        it["chars_per_line"] = max(1, int(w / size)); it["orig_lines"] = b["lines"]
        if is_list(b): it["lines"] = lines; it["text"] = "\n".join(lines)
        items.append(it)
    return items, blocks

def validate(items, result):
    """訳文のタグと網羅性を検査し、問題の一覧を返す。"""
    key = lambda x: (int(x.get("page", 0)), int(x["id"]))
    src = {key(it): it for it in items}; errs = []
    got = {key(x): x for x in result["blocks"]}
    for i in src:
        if i not in got: errs.append((i, "訳文がない"))
    for i, x in got.items():
        if i not in src: errs.append((i, "存在しないid")); continue
        if x.get("action") not in ("translate", "keep"): errs.append((i, "action は translate か keep")); continue
        if x["action"] == "keep": continue
        t = x.get("text", "")
        if not t.strip(): errs.append((i, "訳文が空")); continue
        stack = []
        for m in re.finditer(r"<(/?)([a-z]+)>", t):
            if m.group(2) not in TAGS: errs.append((i, f"未知のタグ <{m.group(2)}>")); continue
            if m.group(1):
                if not stack or stack.pop() != m.group(2): errs.append((i, "タグの閉じ方が不正"))
            else:
                if stack: errs.append((i, "タグが入れ子"))
                stack.append(m.group(2))
        if stack: errs.append((i, "閉じていないタグ"))
        for tag in TAGS:
            a, b_ = f"<{tag}>" in src[i]["text"], f"<{tag}>" in t
            if a and not b_: errs.append((i, f"<{tag}> が訳文で消えた"))
            if b_ and not a: errs.append((i, f"原文にない <{tag}> が付いた"))
        if "lines" in src[i] and len(t.split("\n")) != len(src[i]["lines"]):
            errs.append((i, f'行数が違う({len(src[i]["lines"])}行→{len(t.split(chr(10)))}行)'))
    return errs

def call(items, fix=None):
    import anthropic
    client = anthropic.Anthropic()
    user = "次のブロックを翻訳してください。\n\n" + json.dumps(items, ensure_ascii=False, indent=1)
    if fix: user += "\n\n前回の出力には次の問題がありました。直した全ブロックを返してください。\n" + "\n".join(f"- page {p} id {i}: {m}" for (p, i), m in fix)
    # 安全フィルタで断られた場合に備え、サーバー側フォールバックを有効にしている
    with client.beta.messages.stream(
        model=MODEL, max_tokens=64000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason in ("refusal", "max_tokens"):
        raise SystemExit(f"翻訳が完了しなかった: stop_reason={msg.stop_reason}")
    u = msg.usage
    print(f"model={msg.model} input={u.input_tokens} output={u.output_tokens}", file=sys.stderr)
    return json.loads(next(b.text for b in msg.content if b.type == "text"))

def all_items(path):
    doc = pymupdf.open(path); items = []
    for pno, page in enumerate(doc):
        its, _ = payload(page)
        items += [dict(page=pno, **it) for it in its]
    return items, doc

def main():
    args = sys.argv[1:]
    items, doc = all_items(args[0])
    if not items:
        sys.exit("文字が取り出せない。スキャン(画像)PDFには未対応")
    if "--dump" in args:
        out = args[args.index("--dump") + 1]
        json.dump({"blocks": items}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"{len(doc)}ページ {len(items)}ブロック -> {out}"); return
    if "--check" in args:
        errs = validate(items, json.load(open(args[args.index("--check") + 1], encoding="utf-8")))
    else:
        result = call(items); errs = validate(items, result)
        if errs:
            print("再試行:", errs, file=sys.stderr)
            result = call(items, errs); errs = validate(items, result)
        json.dump(result, open(args[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for (p, i), m in errs: print(f"NG page {p} id {i}: {m}")
    print("検証OK" if not errs else f"検証NG {len(errs)}件")
    sys.exit(1 if errs else 0)

if __name__ == "__main__":
    main()
