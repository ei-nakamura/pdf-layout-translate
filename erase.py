"""試作(使い捨て): 原文の文字だけを消す。図形・画像・リンクは残す。"""
import sys, json, pymupdf
sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/skill/pdf-layout-translate/scripts")
from blocks import extract

def erase(page, blocks, hidden):
    for b in blocks:
        for lb in b["line_boxes"]:
            page.add_redact_annot(pymupdf.Rect(lb), fill=False)
    for h in hidden:
        page.add_redact_annot(pymupdf.Rect(h["bbox"]), fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                          graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)

if __name__ == "__main__":
    src, outdir = sys.argv[1], sys.argv[2]
    doc = pymupdf.open(src); page = doc[0]
    frames, blocks, hidden = extract(page)
    before = page.get_pixmap(dpi=144, colorspace=pymupdf.csRGB)
    stat = lambda p: dict(drawings=len(p.get_drawings()), images=len(p.get_images()),
                          links=len(p.get_links()), chars=len(p.get_text().strip()))
    s0 = stat(page); links0 = [(l["from"], l.get("uri")) for l in page.get_links()]
    erase(page, blocks, hidden)
    doc.save(f"{outdir}/erased.pdf", garbage=3, deflate=True)
    doc = pymupdf.open(f"{outdir}/erased.pdf"); page = doc[0]
    s1 = stat(page); print("before", s0); print("after ", s1)
    print("links kept:", links0 == [(l["from"], l.get("uri")) for l in page.get_links()], [u for _, u in links0])
    print("remaining text:", repr(page.get_text().strip()[:200]))
    after = page.get_pixmap(dpi=144, colorspace=pymupdf.csRGB)
    # 画素比較: 文字の行ボックス外で変化した画素を数える
    import numpy as np
    a = np.frombuffer(before.samples, np.uint8).reshape(before.h, before.w, 3).astype(int)
    c = np.frombuffer(after.samples, np.uint8).reshape(after.h, after.w, 3).astype(int)
    diff = np.abs(a - c).max(axis=2) > 8
    mask = np.zeros_like(diff)
    for b in blocks:
        for x0, y0, x1, y1 in b["line_boxes"]:
            mask[int(y0*2)-2:int(y1*2)+3, int(x0*2)-2:int(x1*2)+3] = True
    for h in hidden:
        x0, y0, x1, y1 = h["bbox"]; mask[int(y0*2)-2:int(y1*2)+3, int(x0*2)-2:int(x1*2)+3] = True
    out = diff & ~mask
    print("changed px total:", int(diff.sum()), " outside text boxes:", int(out.sum()))
    ys, xs = np.nonzero(out)
    if len(ys): print("outside bbox (pt):", xs.min()/2, ys.min()/2, xs.max()/2, ys.max()/2)
    H = page.rect.height
    for k in range(3):
        clip = pymupdf.Rect(0, H*k/3 - (10 if k else 0), page.rect.width, H*(k+1)/3)
        page.get_pixmap(dpi=144, clip=clip).save(f"{outdir}/erased_{k+1}.png")
