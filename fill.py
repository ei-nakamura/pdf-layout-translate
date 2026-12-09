"""試作(使い捨て): 原文を消し、仮訳を枠に流し込む。"""
import sys, re, collections, pymupdf, budoux
BX = budoux.load_default_japanese_parser()
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from blocks import extract
import json
JA = {}
def load_ja(path):
    JA.update({int(x["id"]): (x["text"] if x["action"] == "translate" else None) for x in json.load(open(path))["blocks"]})

class _Fonts(dict):
    def __missing__(self, w):
        self[w] = pymupdf.Font(fontfile=f"{sys.argv[3]}/NotoSansJP-{w}.ttf"); return self[w]
FONTS = _Fonts()
def weight(name): return "Bold" if "Bold" in name else "Medium" if "Medium" in name else "Regular"
NO_START = set("、。，．・：；？！）」』】〕％ー々ゃゅょっャュョッ,.:;!?)%")
NO_END = set("（「『【〔(")
MIN_SCALE = 0.6
DEBUG = set()

def styles_of(b, frame_cnt=None):
    """ブロックの基本書式と、タグ(b/sup/a)に対応する書式を原文から求める。"""
    cnt = collections.Counter(); info = {}
    for l in b["L"]:
        for s in l["spans"]:
            k = (s["font"], round(s["size"], 1), s["color"]); cnt[k] += len(s["t"])
            info.setdefault(k, {"font": s["font"], "size": s["size"], "color": s["color"], "rise": l["base"] - s["base"]})
    rank = {"Regular": 0, "Medium": 1, "Bold": 2}
    big = max(v["size"] for v in info.values())
    cands = [k for k, v in info.items() if v["size"] >= 0.75 * big]
    base = info[min(cands, key=lambda k: (rank[weight(k[0])], -(frame_cnt or {}).get(k[2], 0), -cnt[k]))]
    st = {"": dict(base, rise=0)}
    for k, v in info.items():
        if v is base: continue
        if v["size"] < 0.75 * base["size"]: st.setdefault("sup", v)
        elif v["color"] != base["color"]: st.setdefault("a", dict(v, rise=0))
        else: st.setdefault("b", dict(v, rise=0))
    return st

def attach_styles(blocks):
    cnt = collections.Counter()
    for b in blocks:
        for l in b["L"]:
            for sp in l["spans"]: cnt[sp["color"]] += len(sp["t"])
    for b in blocks: b["st"] = styles_of(b, cnt)

def parse(tagged):
    out = []; cur = ""
    for m in re.finditer(r"<(/?)(b|sup|a)>|(.)", tagged, re.S):
        if m.group(3) is not None: out.append((m.group(3), cur))
        else: cur = "" if m.group(1) else m.group(2)
    return out

def clusters(chars):
    """禁則を守るための分割不可のかたまりを作る。"""
    cl = []; glue_next = False
    for ch, tag in chars:
        prev = cl[-1] if cl else None
        latin = bool(re.match(r"[A-Za-z0-9\-'’&]", ch))
        join = prev is not None and (glue_next or ch in NO_START or ch == " " or tag == "sup"
                                     or (latin and re.match(r"[A-Za-z0-9\-'’&]", prev[-1][0])))
        if join: prev.append((ch, tag))
        else: cl.append([(ch, tag)])
        glue_next = ch in NO_END
    return cl

def phrases(cls):
    """かたまりを文節にまとめる。"""
    text = "".join(c for cl in cls for c, _ in cl)
    cuts = set(); n = 0
    for p in BX.parse(text): n += len(p); cuts.add(n)
    out = [[]]; n = 0
    for cl in cls:
        out[-1].extend(cl); n += len(cl)
        if n in cuts: out.append([])
    return [p for p in out if p]

def cw(cluster, st, scale, strip=False):
    items = cluster
    if strip:
        while items and items[-1][0] == " ": items = items[:-1]
    return sum(FONTS[weight(st[t]["font"])].text_length(c, st[t]["size"] * scale) for c, t in items)

def wrap(cls, st, scale, width_fn):
    lines = [[]]; w = 0
    for c in cls:
        full = cw(c, st, scale)
        if lines[-1] and w + cw(c, st, scale, True) > width_fn(len(lines) - 1) + 0.01:
            lines.append([]); w = 0
        lines[-1].append(c); w += full
    return lines

def main():
    src, outdir = sys.argv[1], sys.argv[2]
    load_ja(sys.argv[4])
    doc = pymupdf.open(src); page = doc[0]
    frames, blocks, hidden = extract(page)
    F = {f["id"]: f for f in frames}
    frame_ids = set()
    draws = page.get_drawings()
    # 図形の分類: 枠 / 下線 / 障害物(アイコン等)
    all_lines = [(pymupdf.Rect(lb), b) for b in blocks for lb in b["line_boxes"]]
    underlines, obstacles = [], []
    for g in draws:
        r = g["rect"]
        if "f" in g["type"] and r.width > 60 and r.height > 30: continue
        is_ul = False
        if r.height < 6 and r.width > 15:
            for lr, b in all_lines:
                ov = min(r.x1, lr.x1) - max(r.x0, lr.x0)
                if ov > 0.8 * r.width and lr.y1 - 9 < r.y0 and r.y1 < lr.y1 + 5: is_ul = True; break
        if is_ul: underlines.append(r)
        elif r.width * r.height > 9 or max(r.width, r.height) > 20: obstacles.append(r)

    by_frame = collections.defaultdict(list)
    attach_styles(blocks)
    for b in blocks:
        b["rect"] = pymupdf.Rect(b["bbox"]); b["keep"] = JA.get(b["id"]) is None
        b["size0"] = b["st"][""]["size"]
        bases = [l["base"] for l in b["L"]]
        b["pitch0"] = (bases[-1] - bases[0]) / (len(bases) - 1) if len(bases) > 1 else 1.3 * b["size0"]
        by_frame[b["frame"]].append(b)

    # 枠ごとの余白と、縦に連なるブロックの鎖
    chains = []
    for fid, bs in by_frame.items():
        fr = F[fid]; R = fr["rect"]
        if fr["kind"] == "page":
            padl = min(b["rect"].x0 for b in blocks); padr = padl; yb = R.y1 - 20
        else:
            padl = max(6, min(40, min(b["rect"].x0 - R.x0 for b in bs)))
            padr = max(6, min(padl, min(R.x1 - b["rect"].x1 for b in bs)))
            yb = R.y1 - (0.12 * R.height if fr["kind"] == "circle" else max(6, min(12, padl)))
        yb = max(yb, max(b["rect"].y1 for b in bs))
        bs.sort(key=lambda b: (b["rect"].y0, b["rect"].x0))
        used = set()
        for b in bs:
            b["xl"], b["xr"], b["yb"] = R.x0 + padl, R.x1 - padr, yb
            if fr["kind"] == "circle":
                c = (R.x0 + R.x1) / 2; b["xl"], b["xr"] = c - 0.37 * R.width, c + 0.37 * R.width
        for b in bs:
            if b["id"] in used or b["keep"]: continue
            chain = [b]; used.add(b["id"])
            while True:
                last = chain[-1]; nxt = None
                for q in bs:
                    if q["id"] in used or q["rect"].y0 <= last["rect"].y0: continue
                    if min(q["rect"].x1, last["rect"].x1) - max(q["rect"].x0, last["rect"].x0) <= 0: continue
                    nxt = q; break
                if nxt is None: break
                if nxt["keep"] or nxt["rect"].y0 - last["rect"].y1 > 0.8 * nxt["size0"]:
                    for c in chain: c["yb"] = min(c["yb"], nxt["rect"].y0 - 2)
                    break
                chain.append(nxt); used.add(nxt["id"])
            chains.append(chain)

    def layout_chain(chain, scale):
        shift = 0; res = []; ok = True
        for b in chain:
            chain_scale = scale; scale = chain_scale * b.get("pre", 1.0)
            st = b["st"]; size = b["size0"] * scale; pitch = b["pitch0"] * scale
            top = b["rect"].y0 + shift
            base1 = top + (b["L"][0]["base"] - b["rect"].y0) * scale
            center = b["align"] == "center"
            cx = (b["rect"].x0 + b["rect"].x1) / 2
            fc = (F[b["frame"]]["rect"].x0 + F[b["frame"]]["rect"].x1) / 2
            if center and abs(cx - fc) < 3: cx = fc
            x0 = b["rect"].x0
            ylim = b["yb"]
            for o in obstacles:   # 真下にある図形は縦の限界
                if o.y0 > b["rect"].y0 + 0.5 * b["size0"] and min(o.x1, b["rect"].x1) - max(o.x0, b["rect"].x0) > 0 and o.y0 < ylim:
                    if F[b["frame"]]["rect"].contains(o): ylim = min(ylim, o.y0 - 2)
            lim = {}
            def width_fn(i):
                ya, yb_ = base1 + i * pitch - 0.85 * size, base1 + i * pitch + 0.2 * size
                if center:
                    L, Rr = b["xl"], b["xr"]
                    for o in obstacles:
                        if o.y1 > ya and o.y0 < yb_:
                            if o.x0 >= cx: Rr = min(Rr, o.x0 - 4)
                            elif o.x1 <= cx: L = max(L, o.x1 + 4)
                    lim[i] = (L, Rr)
                    return max(Rr - L, size * 2)
                xr = b["xr"]
                for o in obstacles:
                    if o.y1 > ya and o.y0 < yb_ and o.x0 > x0 + size and o.x0 < xr: xr = min(xr, o.x0 - 4)
                return max(xr - x0, size * 2)
            cls = clusters(parse(JA[b["id"]]))
            heading = weight(st[""]["font"]) == "Bold" or b["size0"] >= 13
            if center or heading:
                ph = phrases(cls)
                if all(cw(p, st, scale, True) <= width_fn(0) for p in ph): cls = ph
            lines = wrap(cls, st, scale, width_fn)
            if center and len(lines) > 1:   # 中央揃えは行の長さを均す
                lo, hi = 0.3, 1.0
                for _ in range(12):
                    mid = (lo + hi) / 2
                    if len(wrap(cls, st, scale, lambda i: width_fn(i) * mid)) <= len(lines): hi = mid
                    else: lo = mid
                lines = wrap(cls, st, scale, lambda i: width_fn(i) * hi)
            height = len(lines) * pitch
            bottom = base1 + (len(lines) - 1) * pitch + 0.2 * size
            if bottom > ylim + 0.01: ok = False
            if DEBUG and b["id"] in DEBUG and scale == 1.0:
                print("DBG", b["id"], "w0", round(width_fn(0),1), "ylim", round(ylim,1), "bottom", round(bottom,1), "xl,xr", round(b["xl"],1), round(b["xr"],1), "cx", round(cx,1),
                      [[round(v) for v in o] for o in obstacles if o.y1 > top and o.y0 < top + pitch + 10 and o.x1 > b["xl"] and o.x0 < b["xr"]])
            for i, ln in enumerate(lines):
                if sum(cw(c, st, scale, k == len(ln) - 1) for k, c in enumerate(ln)) > width_fn(i) + 0.5: ok = False
            res.append(dict(b=b, lines=lines, scale=scale, base1=base1, pitch=pitch, cx=cx, x0=x0, center=center, bottom=bottom, lim=dict(lim)))
            shift += height - b["lines"] * b["pitch0"]
            scale = chain_scale
        return ok, res

    # 収まる倍率を鎖ごとに探し、同じ並びの枠で揃える
    def fit(chain, start=1.0):
        s = start
        while True:
            ok, res = layout_chain(chain, s)
            if ok or s <= MIN_SCALE + 1e-6: return s, ok, res
            s = max(MIN_SCALE, round(s - 0.025, 3))
    for ch in chains:
        for b in ch:
            if b["lines"] == 1 and b["size0"] >= 13:
                for p in [1 - 0.025 * k for k in range(17)]:
                    b["pre"] = p
                    r = [x for x in layout_chain([b], 1.0)[1]][0]
                    if len(r["lines"]) == 1: break
                else: b["pre"] = 1.0
    group = collections.defaultdict(list)
    for ch in chains:
        fr = F[ch[0]["frame"]]
        key = ("page", ch[0]["id"]) if fr["kind"] == "page" else (fr["kind"], round(fr["rect"].width), round(ch[0]["size0"]))
        group[key].append(ch)
    results = []
    for key, chs in group.items():
        s = min(fit(ch)[0] for ch in chs)
        for ch in chs:
            s2, ok, res = fit(ch, s)
            for r in res: r["ok"] = ok
            results += res

    # 消去: 訳すブロックの文字、隠れ文字、下線
    for b in blocks:
        if b["keep"]: continue
        for lb in b["line_boxes"]:
            r = pymupdf.Rect(lb); r.y0 += 0.3; r.y1 -= 0.3
            page.add_redact_annot(r, fill=False)
    for h in hidden: page.add_redact_annot(pymupdf.Rect(h["bbox"]), fill=False)
    page.apply_redactions(images=0, graphics=0, text=0)
    for r in underlines: page.add_redact_annot(r + (-1, -1, 1, 1), fill=False)
    page.apply_redactions(images=0, graphics=1, text=0)

    # 描画
    writers = {}
    def tw(color):
        if color not in writers: writers[color] = pymupdf.TextWriter(page.rect)
        return writers[color]
    for r in results:
        b = r["b"]; st = b["st"]; sc = r["scale"]
        for i, ln in enumerate(r["lines"]):
            chars = [x for c in ln for x in c]
            while chars and chars[-1][0] == " ": chars.pop()
            w = sum(FONTS[weight(st[t]["font"])].text_length(c, st[t]["size"] * sc) for c, t in chars)
            x = r["x0"]
            if r["center"]:
                L, Rr = r["lim"].get(i, (-1e9, 1e9))
                x = max(L, min(r["cx"] - w / 2, Rr - w))
            y = r["base1"] + i * r["pitch"]
            j = 0
            while j < len(chars):
                k = j
                while k < len(chars) and chars[k][1] == chars[j][1]: k += 1
                s = st[chars[j][1]]; txt = "".join(c for c, _ in chars[j:k])
                font = FONTS[weight(s["font"])]; fs = s["size"] * sc
                tw(s["color"]).append((x, y - s["rise"] * sc), txt, font=font, fontsize=fs)
                adv = font.text_length(txt, fs)
                if chars[j][1] == "a":
                    page.draw_line((x, y + 1.3), (x + adv, y + 1.3), color=pymupdf.sRGB_to_pdf(s["color"]), width=0.4)
                x += adv; j = k
    for color, w in writers.items(): w.write_text(page, color=pymupdf.sRGB_to_pdf(color))
    doc.subset_fonts()
    doc.save(f"{outdir}/filled.pdf", garbage=3, deflate=True)

    print("underlines removed:", len(underlines), " drawings:", len(draws), "->", len(page.get_drawings()))
    print("id  size  lines  ok  text")
    for r in sorted(results, key=lambda r: r["b"]["id"]):
        b = r["b"]; flag = "" if r["ok"] else "  <-- OVERFLOW"
        if r["scale"] < 1 or not r["ok"] or len(r["lines"]) != b["lines"]:
            print(f'{b["id"]:>2}  {b["size0"]:.1f}->{b["size0"]*r["scale"]:.1f}  {b["lines"]}->{len(r["lines"])}{flag}')
    doc = pymupdf.open(f"{outdir}/filled.pdf"); page = doc[0]
    H = page.rect.height
    for k in range(3):
        clip = pymupdf.Rect(0, H*k/3 - (10 if k else 0), page.rect.width, H*(k+1)/3)
        page.get_pixmap(dpi=144, clip=clip).save(f"{outdir}/filled_{k+1}.png")
if __name__ == "__main__":
    main()
