"""試作(使い捨て): 埋め込みPDFから論理ブロックを組み立てて、枠つき画像とJSONを出す。"""
import sys, json, pymupdf

def style(s):
    return (s["font"], round(s["size"], 1), s["color"])

def extract(page):
    W, H = page.rect.width, page.rect.height
    # 枠 = ある程度大きい塗り図形
    frames = [{"id": 0, "rect": page.rect, "kind": "page"}]
    for g in page.get_drawings():
        r = g["rect"]
        if "f" in g["type"] and r.width > 60 and r.height > 30:
            kinds = {it[0] for it in g["items"]}
            frames.append({"id": len(frames), "rect": r, "fill": g.get("fill"),
                           "kind": "circle" if kinds == {"c"} else "card"})
    def frame_of(rect):
        c = pymupdf.Point((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
        best = frames[0]
        for f in frames[1:]:
            if f["rect"].contains(c) and f["rect"].get_area() < best["rect"].get_area():
                best = f
        return best["id"]

    # 隠し文字の判定用: 大きさを問わない塗り図形（枠にならない細い帯の上の白文字を消さないため）
    fills = [(g["rect"], g["fill"]) for g in page.get_drawings()
             if "f" in g["type"] and g.get("fill") is not None]
    def fill_under(rect):
        c = pymupdf.Point((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
        best = None
        for fr, fc in fills:
            if fr.contains(c) and (best is None or fr.get_area() < best[0].get_area()):
                best = (fr, fc)
        return best[1] if best else None

    spans = []; hidden = []
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 0: continue
        for l in b["lines"]:
            for s in l["spans"]:
                if not s["text"].strip(): continue
                r = pymupdf.Rect(s["bbox"])
                fill = fill_under(r)
                if fill and tuple(round(v * 255) for v in fill) == pymupdf.sRGB_to_rgb(s["color"]):
                    hidden.append({"text": s["text"], "bbox": [round(v, 1) for v in r]}); continue
                spans.append({"text": s["text"], "rect": r, "size": s["size"], "font": s["font"],
                              "color": s["color"], "base": s["origin"][1], "frame": frame_of(r)})
    # 行の組み立て: 大きい文字から。上付きは近くの行に付ける
    lines = []
    for s in sorted(spans, key=lambda s: (-s["size"], s["base"], s["rect"].x0)):
        target = None
        for ln in lines:
            if ln["frame"] != s["frame"]: continue
            gap = max(s["rect"].x0 - ln["rect"].x1, ln["rect"].x0 - s["rect"].x1)
            same = abs(ln["base"] - s["base"]) < 0.3 * ln["size"] and s["size"] > 0.75 * ln["size"] and gap < 0.8 * ln["size"]
            sup = s["size"] < 0.75 * ln["size"] and ln["base"] - 0.7 * ln["size"] < s["base"] <= ln["base"] + 1 and gap < 0.3 * ln["size"]
            if same or sup:
                target = ln; break
        if target:
            target["spans"].append(s); target["rect"] |= s["rect"]
        else:
            lines.append({"frame": s["frame"], "base": s["base"], "size": s["size"],
                          "rect": pymupdf.Rect(s["rect"]), "spans": [s]})
    for ln in lines:
        ln["spans"].sort(key=lambda s: s["rect"].x0)
        main = [s for s in ln["spans"] if s["size"] > 0.75 * ln["size"]]
        sts = {style(s) for s in main}
        ln["uniform"] = sts.pop() if len(sts) == 1 else None
    # 段落の組み立て: 同じ枠・行間が詰まっている・横に重なる・行境界で書式が続いている
    lines.sort(key=lambda l: (l["frame"], l["base"], l["rect"].x0))
    paras = []
    for ln in lines:
        target = None
        for p in reversed(paras):
            last = p["lines"][-1]
            if p["frame"] != ln["frame"]: continue
            dy = ln["base"] - last["base"]
            xov = min(ln["rect"].x1, p["rect"].x1) - max(ln["rect"].x0, p["rect"].x0)
            if 0.5 * ln["size"] < dy < 1.6 * ln["size"] and xov > 0 and abs(last["size"] - ln["size"]) < 0.1 * ln["size"] \
                    and not (last["uniform"] and ln["uniform"] and last["uniform"] != ln["uniform"]):
                target = p; break
        if target:
            target["lines"].append(ln); target["rect"] |= ln["rect"]
        else:
            paras.append({"frame": ln["frame"], "rect": pymupdf.Rect(ln["rect"]), "lines": [ln]})
    out = []
    paras.sort(key=lambda p: (round(p["rect"].y0 / 8), p["rect"].x0))
    for i, p in enumerate(paras):
        fr = frames[p["frame"]]["rect"]
        ls = p["lines"]
        lefts = [l["rect"].x0 for l in ls]; cents = [(l["rect"].x0 + l["rect"].x1) / 2 for l in ls]
        if len(ls) > 1:
            align = "center" if max(cents) - min(cents) < max(lefts) - min(lefts) else "left"
        else:
            sib = any(q is not p and q["frame"] == p["frame"] and abs(q["rect"].x0 - p["rect"].x0) < 1 for q in paras)
            align = "center" if abs(cents[0] - (fr.x0 + fr.x1) / 2) < 3 and not sib else "left"
        text = " ".join("".join(s["text"] for s in l["spans"]).strip() for l in ls)
        styles = []
        for l in ls:
            for s in l["spans"]:
                st = f'{s["font"].split("+")[-1]} {s["size"]:.1f} #{s["color"]:06x}'
                if st not in styles: styles.append(st)
        out.append({"id": i + 1, "frame": p["frame"], "frame_kind": frames[p["frame"]]["kind"],
                    "bbox": [round(v, 1) for v in p["rect"]], "lines": len(ls), "align": align,
                    "text": text, "styles": styles,
                    "L": [{"base": l["base"], "size": l["size"], "spans": [
                        {"t": s["text"], "font": s["font"].split("+")[-1], "size": s["size"], "color": s["color"], "base": s["base"]}
                        for s in l["spans"]]} for l in ls],
                    "line_boxes": [[round(v, 1) for v in l["rect"]] for l in ls]})
    return frames, out, hidden

if __name__ == "__main__":
    src, outdir = sys.argv[1], sys.argv[2]
    doc = pymupdf.open(src); page = doc[0]
    frames, blocks, hidden = extract(page)
    print('hidden:', hidden)
    print('images:', [(round(i['bbox'][0]),round(i['bbox'][1]),round(i['bbox'][2]),round(i['bbox'][3])) for i in page.get_image_info()])
    json.dump(blocks, open(f"{outdir}/blocks.json", "w"), ensure_ascii=False, indent=1)
    for f in frames[1:]:
        page.draw_rect(f["rect"], color=(0.6, 0.6, 0.6), width=0.4, dashes="[2 2]")
    pal = [(0.9, 0, 0.5), (0, 0.5, 0.9), (0.95, 0.5, 0), (0.4, 0.2, 0.9), (0, 0.6, 0.3)]
    for b in blocks:
        c = pal[b["id"] % len(pal)]; r = pymupdf.Rect(b["bbox"])
        page.draw_rect(r, color=c, width=0.8)
        tag = pymupdf.Rect(r.x0 - 11, r.y0 - 1, r.x0 - 0.5, r.y0 + 7.5)
        page.draw_rect(tag, color=c, fill=c, width=0)
        page.insert_text((tag.x0 + 0.8, tag.y1 - 1.8), str(b["id"]), fontsize=6.5, color=(1, 1, 1))
    doc.save(f"{outdir}/blocks_overlay.pdf")
    H = page.rect.height; n = 3
    for k in range(n):
        clip = pymupdf.Rect(0, H * k / n - (10 if k else 0), page.rect.width, H * (k + 1) / n)
        page.get_pixmap(dpi=144, clip=clip).save(f"{outdir}/blocks_{k+1}.png")
    for b in blocks:
        print(b["id"], f'f{b["frame"]}', b["bbox"], b["lines"], b["align"], "|", b["text"][:90], "|", "; ".join(b["styles"]))
