"""Image, Word, Slides and extra PDF tools. Registers into the pdftools registry."""
import difflib, io, os, re, shutil, subprocess, tempfile, zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
from pdftools import (tool, O, TOOLS, fitz, openpdf, save, stem, kb, MM, flat, pages_from, rgb, PW, PAGES, IMG, _soffice)

TOOLS.pop("office_to_pdf", None)
OFFICE_ERR = "LibreOffice not found. Install it free from libreoffice.org, then retry."


def _office_pdf(name, b):
    so = _soffice()
    if not so: raise ValueError(OFFICE_ERR)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td, "in" + os.path.splitext(name)[1]); src.write_bytes(b)
        subprocess.run([so, "--headless", f"-env:UserInstallation={Path(td, 'lo').as_uri()}", "--convert-to", "pdf", "--outdir", td, str(src)], capture_output=True, timeout=300)
        out = Path(td, "in.pdf")
        if not out.exists(): raise ValueError(f"Could not convert {name}")
        return out.read_bytes()


def _mk_pdf(tid, title, desc, acc):
    @tool(tid, title, desc + " Needs free LibreOffice.", accept=acc, multi=True)
    def f(files, o, x):
        res = [(stem(n) + ".pdf", _office_pdf(n, b)) for n, b in files]
        return res, f"{len(res)} converted"


_mk_pdf("word_to_pdf", "Word to PDF", "Convert DOC/DOCX to PDF.", ".doc,.docx,.odt,.rtf,.txt")
_mk_pdf("ppt_to_pdf", "PowerPoint to PDF", "Convert PPT/PPTX slides to PDF.", ".ppt,.pptx,.odp")
_mk_pdf("excel_to_pdf", "Excel to PDF", "Convert XLS/XLSX sheets to PDF.", ".xls,.xlsx,.ods,.csv")


def _mk_jpg(tid, title, desc, acc):
    @tool(tid, title, desc + " Needs LibreOffice.", accept=acc, opts=[O("fmt", "Format", "select", "jpg", [["jpg", "JPG"], ["png", "PNG"]]),
          O("dpi", "Quality", "select", "150", [["72", "72 dpi"], ["150", "150 dpi"], ["200", "200 dpi"]])])
    def f(files, o, x):
        n, b = files[0]; d = fitz.open(stream=_office_pdf(n, b), filetype="pdf"); fm = o.get("fmt", "jpg"); res = []
        for i, p in enumerate(d, 1):
            pix = p.get_pixmap(dpi=int(o.get("dpi") or 150))
            res.append((f"{stem(n)}_page{i:03d}.{fm}", pix.tobytes("jpg", jpg_quality=90) if fm == "jpg" else pix.tobytes("png")))
        return res, f"{len(res)} image(s)"


_mk_jpg("word_to_jpg", "Word to JPG", "Render each Word page as an image.", ".doc,.docx,.odt,.rtf")
_mk_jpg("ppt_to_jpg", "PowerPoint to JPG", "Render each slide as an image.", ".ppt,.pptx,.odp")

# ---------------- images ----------------
FMT = O("fmt", "Output format", "select", "keep", [["keep", "Keep original"], ["jpg", "JPG"], ["png", "PNG"], ["webp", "WEBP"]])


def _load(b): return ImageOps.exif_transpose(Image.open(io.BytesIO(b)))


def _outext(n, fmt):
    if fmt != "keep": return fmt
    e = os.path.splitext(n)[1].lower().lstrip(".")
    return {"jpg": "jpg", "jpeg": "jpg", "png": "png", "webp": "webp"}.get(e, "jpg")


def _enc(im, ext, q):
    buf = io.BytesIO()
    if ext == "jpg": flat(im).save(buf, "JPEG", quality=q, optimize=True)
    elif ext == "webp": (im if im.mode in ("RGB", "RGBA") else im.convert("RGB")).save(buf, "WEBP", quality=q)
    else: (im if im.mode in ("RGB", "RGBA", "L", "P", "LA") else im.convert("RGB")).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _imgtool(tid, title, desc, opts, fn, cat, q="90", extra=None):
    @tool(tid, title, desc, accept=IMG, multi=True, extra=extra, opts=opts + [FMT, O("quality", "Quality (JPG/WEBP, 1-100)", "number", q)])
    def run(files, o, x):
        res, tin, tout = [], 0, 0
        for n, b in files:
            ext = _outext(n, o.get("fmt", "keep"))
            data = _enc(fn(_load(b), o, x, ext), ext, max(1, min(100, int(o.get("quality") or 90))))
            res.append((f"{stem(n)}_{tid[4:]}.{ext}", data)); tin += len(b); tout += len(data)
        return res, f"{len(res)} image(s), {kb(tin)} -> {kb(tout)}"
    TOOLS[tid]["cat"], TOOLS[tid]["groups"] = cat, ["image"]


def _compress(im, o, x, ext):
    ms = int(o.get("max_side") or 0)
    if ms and max(im.size) > ms: im.thumbnail((ms, ms), Image.LANCZOS)
    pc = int(o.get("colors") or 0)
    if ext == "png" and pc:
        a = im.mode in ("RGBA", "LA", "P"); im = im.convert("RGBA" if a else "RGB").quantize(pc, method=Image.FASTOCTREE if a else Image.MEDIANCUT)
    return im


_imgtool("img_compress", "Compress image", "Shrink JPG, PNG, WEBP files. Lower quality = smaller file.", [
    O("max_side", "Limit longest side to (px, 0 = keep size)", "number", "0"),
    O("colors", "PNG colours", "select", "0", [["0", "Lossless"], ["256", "256 colours"], ["64", "64 colours (smallest)"]])], _compress, "Optimize", q="65")


def _resize(im, o, x, ext):
    w, h = im.size
    if o.get("mode", "pixels") == "percent":
        p = float(o.get("percent") or 100) / 100; nw, nh = round(w * p), round(h * p)
    else:
        W, H = int(o.get("width") or 0), int(o.get("height") or 0)
        if W and H: s = min(W / w, H / h); nw, nh = (round(w * s), round(h * s)) if o.get("keep") == "1" else (W, H)
        elif W: nw, nh = W, round(h * W / w)
        elif H: nw, nh = round(w * H / h), H
        else: raise ValueError("Enter a width and/or a height")
    if o.get("noenlarge") == "1" and (nw > w or nh > h): return im
    return im.resize((max(1, nw), max(1, nh)), Image.LANCZOS)


_imgtool("img_resize", "Resize image", "By pixels or percent. Also upscales (use >100%).", [
    O("mode", "Resize by", "select", "pixels", [["pixels", "Pixels"], ["percent", "Percent"]]),
    O("width", "Width (px)", "number", ""), O("height", "Height (px)", "number", ""), O("percent", "Percent", "number", "50"),
    O("keep", "Keep aspect ratio when both width and height are set", "check", "1"), O("noenlarge", "Do not enlarge", "check", "0")], _resize, "Edit")


def _crop(im, o, x, ext):
    w, h = im.size
    if o.get("mode") == "margins":
        l, t, r, b = (int(o.get(k) or 0) for k in ("left", "top", "right", "bottom")); box = (l, t, w - r, h - b)
    else:
        a, c = map(float, o.get("ratio", "1:1").split(":")); tr = a / c
        if w / h > tr: nw = round(h * tr); box = ((w - nw) // 2, 0, (w - nw) // 2 + nw, h)
        else: nh = round(w / tr); box = (0, (h - nh) // 2, w, (h - nh) // 2 + nh)
    if box[2] - box[0] < 1 or box[3] - box[1] < 1: raise ValueError("Crop is larger than the image")
    return im.crop(box)


_imgtool("img_crop", "Crop image", "Centre-crop to a ratio, or trim pixel margins.", [
    O("mode", "Crop by", "select", "ratio", [["ratio", "Aspect ratio (centred)"], ["margins", "Pixel margins"]]),
    O("ratio", "Ratio", "select", "1:1", [["1:1", "1:1 square"], ["4:3", "4:3"], ["3:2", "3:2"], ["16:9", "16:9"], ["3:4", "3:4"], ["9:16", "9:16"]]),
    O("left", "Left (px)", "number", "0"), O("top", "Top (px)", "number", "0"), O("right", "Right (px)", "number", "0"), O("bottom", "Bottom (px)", "number", "0")], _crop, "Edit")


def _rotate(im, o, x, ext):
    a = float(o.get("angle") or 0) % 360
    if o.get("flip_h") == "1": im = ImageOps.mirror(im)
    if o.get("flip_v") == "1": im = ImageOps.flip(im)
    if a == 0: return im
    if a % 90 == 0: return im.transpose({90: Image.ROTATE_270, 180: Image.ROTATE_180, 270: Image.ROTATE_90}[int(a)])
    c = tuple(int(v * 255) for v in rgb(o.get("fill") or "#ffffff"))
    return im.convert("RGBA").rotate(-a, expand=True, resample=Image.BICUBIC, fillcolor=c + (255,))


_imgtool("img_rotate", "Rotate / flip image", "Rotate by any angle, flip horizontally or vertically.", [
    O("angle", "Rotate clockwise (degrees)", "number", "90"), O("flip_h", "Flip horizontally", "check", "0"),
    O("flip_v", "Flip vertically", "check", "0"), O("fill", "Background for odd angles", "color", "#ffffff")], _rotate, "Edit")


def _adjust(im, o, x, ext):
    a = im.getchannel("A") if im.mode in ("RGBA", "LA") else None
    im = im.convert("RGB")
    for k, E in (("brightness", ImageEnhance.Brightness), ("contrast", ImageEnhance.Contrast), ("saturation", ImageEnhance.Color), ("sharpness", ImageEnhance.Sharpness)):
        v = float(o.get(k) or 100) / 100
        if v != 1: im = E(im).enhance(v)
    if float(o.get("blur") or 0): im = im.filter(ImageFilter.GaussianBlur(float(o["blur"])))
    if o.get("gray") == "1": im = ImageOps.grayscale(im).convert("RGB")
    if o.get("sepia") == "1": im = ImageOps.colorize(ImageOps.grayscale(im), "#2b1a0a", "#f0dcb8")
    if o.get("invert") == "1": im = ImageOps.invert(im)
    if a: im.putalpha(a)
    return im


_imgtool("img_adjust", "Photo editor", "Brightness, contrast, saturation, sharpness, blur, grayscale, sepia, invert.", [
    O("brightness", "Brightness % (100 = unchanged)", "number", "100"), O("contrast", "Contrast %", "number", "100"),
    O("saturation", "Saturation %", "number", "100"), O("sharpness", "Sharpness %", "number", "100"), O("blur", "Blur radius (px)", "number", "0"),
    O("gray", "Grayscale", "check", "0"), O("sepia", "Sepia", "check", "0"), O("invert", "Invert colours", "check", "0")], _adjust, "Edit")

POS = {"tl": (0, 0), "tc": (.5, 0), "tr": (1, 0), "cl": (0, .5), "cc": (.5, .5), "cr": (1, .5), "bl": (0, 1), "bc": (.5, 1), "br": (1, 1)}


def _font(sz):
    for f in ("arial.ttf", "DejaVuSans.ttf", "Arial.ttf"):
        try: return ImageFont.truetype(f, sz)
        except OSError: pass
    return ImageFont.load_default(sz)


def _wm(im, o, x, ext):
    base = im.convert("RGBA"); w, h = base.size; op = float(o.get("opacity") or .5); fx, fy = POS[o.get("pos", "br")]; mg = int(min(w, h) * .03)
    if x:
        lg = Image.open(io.BytesIO(x)).convert("RGBA"); lw = max(1, int(w * float(o.get("scale") or 20) / 100))
        layer = lg.resize((lw, max(1, round(lg.height * lw / lg.width))), Image.LANCZOS)
    else:
        txt = o.get("text") or "Sample"; f = _font(max(8, int(h * float(o.get("size") or 5) / 100)))
        bb = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), txt, font=f)
        layer = Image.new("RGBA", (bb[2] - bb[0] + 4, bb[3] - bb[1] + 4), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((2 - bb[0], 2 - bb[1]), txt, font=f, fill=tuple(int(v * 255) for v in rgb(o.get("color") or "#ffffff")) + (255,))
    if layer.width > w or layer.height > h: layer.thumbnail((w, h))
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * op)))
    base.alpha_composite(layer, (max(0, int(mg + (w - 2 * mg - layer.width) * fx)), max(0, int(mg + (h - 2 * mg - layer.height) * fy))))
    return base


_imgtool("img_watermark", "Watermark image", "Stamp text or a logo on your images.", [
    O("text", "Text (ignored if a logo is uploaded)", "text", "© Your name"), O("size", "Text size (% of height)", "number", "5"),
    O("scale", "Logo width (% of image)", "number", "20"), O("opacity", "Opacity (0.05-1)", "number", "0.5"), O("color", "Text colour", "color", "#ffffff"),
    O("pos", "Position", "select", "br", [["br", "Bottom right"], ["bl", "Bottom left"], ["bc", "Bottom centre"], ["tl", "Top left"], ["tc", "Top centre"], ["tr", "Top right"], ["cc", "Centre"], ["cl", "Centre left"], ["cr", "Centre right"]])],
    _wm, "Edit", extra="Logo image (optional)")

# ---------------- Word ----------------
@tool("word_to_text", "Word to Text / Markdown", "Extract the content of a .docx as Markdown or plain text.", accept=".docx", multi=True,
      opts=[O("fmt", "Format", "select", "md", [["md", "Markdown"], ["txt", "Plain text"]])])
def t_w2t(files, o, x):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    res, md = [], o.get("fmt", "md") == "md"
    for n, b in files:
        d, out = Document(io.BytesIO(b)), []
        for el in d.element.body.iterchildren():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "p":
                p = Paragraph(el, d); t = p.text.strip(); st = p.style.name if p.style is not None else ""
                if not t: out.append(""); continue
                if md and st == "Title": out.append("# " + t)
                elif md and st.startswith("Heading") and st.split()[-1].isdigit(): out.append("#" * min(6, int(st.split()[-1])) + " " + t)
                elif md and "List" in st: out.append("- " + t)
                else: out.append(t)
            elif tag == "tbl":
                rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in Table(el, d).rows]
                if md and rows: out += ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])] + ["| " + " | ".join(r) + " |" for r in rows[1:]]
                else: out += ["\t".join(r) for r in rows]
        res.append((stem(n) + (".md" if md else ".txt"), "\n".join(out).encode("utf-8")))
    return res, f"{len(res)} file(s)"


@tool("word_replace", "Word Find & Replace", "Replace text in a .docx (body, tables, headers, footers).", accept=".docx",
      opts=[O("pairs", "One per line:  find => replace", "textarea"), O("case", "Match case", "check", "1")])
def t_wrep(files, o, x):
    from docx import Document
    pairs = [tuple(s.strip() for s in ln.split("=>", 1)) for ln in (o.get("pairs") or "").splitlines() if "=>" in ln and ln.split("=>", 1)[0].strip()]
    if not pairs: raise ValueError("Write at least one line like:  old text => new text")
    fl = 0 if o.get("case") == "1" else re.I; cnt = 0; n, b = files[0]; d = Document(io.BytesIO(b))
    def paras():
        yield from d.paragraphs
        for t in d.tables:
            for r in t.rows:
                for c in r.cells: yield from c.paragraphs
        for s in d.sections:
            yield from s.header.paragraphs; yield from s.footer.paragraphs
    for p in paras():
        for a, r in pairs:
            pat = re.compile(re.escape(a), fl)
            if not pat.search(p.text): continue
            hit = False
            for run in p.runs:
                new, k = pat.subn(lambda m: r, run.text)
                if k: run.text = new; cnt += k; hit = True
            if not hit and p.runs:
                new, k = pat.subn(lambda m: r, p.text); p.runs[0].text = new; cnt += k
                for run in p.runs[1:]: run.text = ""
    buf = io.BytesIO(); d.save(buf)
    return [(stem(n) + "_replaced.docx", buf.getvalue())], f"{cnt} replacement(s)"


def _ooxml_compress(b, maxpx, q):
    zin, out = zipfile.ZipFile(io.BytesIO(b)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for it in zin.infolist():
            data, ext = zin.read(it.filename), it.filename.lower().rsplit(".", 1)[-1]
            if "/media/" in it.filename.lower() and ext in ("jpg", "jpeg", "png"):
                try:
                    im = Image.open(io.BytesIO(data))
                    if max(im.size) > maxpx: im.thumbnail((maxpx, maxpx), Image.LANCZOS)
                    buf = io.BytesIO()
                    if ext == "png": im.save(buf, "PNG", optimize=True)
                    else: im.convert("RGB").save(buf, "JPEG", quality=q, optimize=True)
                    if len(buf.getvalue()) < len(data): data = buf.getvalue()
                except Exception: pass
            z.writestr(it, data, compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()


LV = O("level", "Compression", "select", "rec", [["low", "Low (images up to 2400 px)"], ["rec", "Recommended (1600 px)"], ["max", "Extreme (1024 px, low quality)"]])


def _mk_oc(tid, title, desc, acc):
    @tool(tid, title, desc, accept=acc, opts=[LV])
    def f(files, o, x):
        n, b = files[0]; px, q = {"low": (2400, 85), "rec": (1600, 70), "max": (1024, 50)}[o.get("level", "rec")]
        data = _ooxml_compress(b, px, q); ext = os.path.splitext(n)[1]
        return [(f"{stem(n)}_compressed{ext}", data if len(data) < len(b) else b)], f"{kb(len(b))} -> {kb(min(len(data), len(b)))}"


_mk_oc("word_compress", "Compress Word", "Shrink a .docx by downsizing embedded images.", ".docx")
_mk_oc("ppt_compress", "Compress PowerPoint", "Shrink a .pptx by downsizing embedded images.", ".pptx")

# ---------------- Slides ----------------
@tool("images_to_ppt", "Images to PowerPoint", "One image per slide (16:9).", accept=IMG, multi=True)
def t_img2ppt(files, o, x):
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for _, b in files:
        im = flat(Image.open(io.BytesIO(b))); buf = io.BytesIO(); im.save(buf, "JPEG", quality=92)
        s = prs.slides.add_slide(prs.slide_layouts[6]); sc = min(prs.slide_width / im.width, prs.slide_height / im.height); w, h = int(im.width * sc), int(im.height * sc)
        s.shapes.add_picture(io.BytesIO(buf.getvalue()), (prs.slide_width - w) // 2, (prs.slide_height - h) // 2, w, h)
    out = io.BytesIO(); prs.save(out); return [("images.pptx", out.getvalue())], f"{len(files)} slides"


@tool("ppt_text", "Extract text from PowerPoint", "All slide text (and optionally speaker notes) as Markdown.", accept=".pptx",
      opts=[O("notes", "Include speaker notes", "check", "1")])
def t_ppttext(files, o, x):
    from pptx import Presentation
    n, b = files[0]; prs = Presentation(io.BytesIO(b)); out = []
    for i, s in enumerate(prs.slides, 1):
        out.append(f"## Slide {i}")
        for sh in s.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip(): out.append(sh.text_frame.text.strip())
            if getattr(sh, "has_table", False) and sh.has_table: out += [" | ".join(c.text for c in r.cells) for r in sh.table.rows]
        if o.get("notes") == "1" and s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip(): out.append("Notes: " + s.notes_slide.notes_text_frame.text.strip())
        out.append("")
    return [(stem(n) + ".md", "\n".join(out).encode("utf-8"))], f"{len(prs.slides)} slides"


@tool("pdf_to_ppt", "PDF to PowerPoint", "Each PDF page becomes a slide.", opts=[PW,
      O("mode", "Mode", "select", "image", [["image", "Slides as images (exact look)"], ["text", "Editable text boxes (approximate layout)"]]),
      O("dpi", "Image quality", "select", "150", [["96", "96 dpi"], ["150", "150 dpi"], ["200", "200 dpi"]])])
def t_pdf2ppt(files, o, x):
    from pptx import Presentation
    from pptx.util import Emu, Pt
    n, b = files[0]; d = openpdf(b, o.get("password")); prs = Presentation(); E = 12700
    prs.slide_width, prs.slide_height = Emu(int(d[0].rect.width * E)), Emu(int(d[0].rect.height * E))
    for p in d:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        if o.get("mode", "image") == "image":
            s.shapes.add_picture(io.BytesIO(p.get_pixmap(dpi=int(o.get("dpi") or 150)).tobytes("png")), 0, 0, prs.slide_width, prs.slide_height)
            continue
        for blk in p.get_text("dict")["blocks"]:
            if blk.get("type") != 0: continue
            x0, y0, x1, y1 = blk["bbox"]; tf = s.shapes.add_textbox(Emu(int(x0 * E)), Emu(int(y0 * E)), Emu(int((x1 - x0 + 6) * E)), Emu(int((y1 - y0) * E))).text_frame
            tf.word_wrap = True; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            for k, ln in enumerate(blk["lines"]):
                para = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                for sp in ln["spans"]:
                    r = para.add_run(); r.text = sp["text"]; r.font.size = Pt(max(4, sp["size"])); r.font.bold = bool(sp["flags"] & 16)
    out = io.BytesIO(); prs.save(out); return [(stem(n) + ".pptx", out.getvalue())], f"{len(d)} slides"

# ---------------- extra PDF ----------------
def _place(d, data, w, h, sz, orient, m):
    if sz == "fit": pw, ph = w * .75 + 2 * m, h * .75 + 2 * m
    else:
        pw, ph = {"a4": (595.28, 841.89), "letter": (612, 792)}[sz]
        if orient == "landscape" or (orient == "auto" and w > h): pw, ph = ph, pw
    d.new_page(width=pw, height=ph).insert_image(fitz.Rect(m, m, pw - m, ph - m), stream=data)


@tool("scan_to_pdf", "Scan to PDF", "Turn photos or scans of paper into a clean PDF (phone camera capture is not supported: app is local-only).", accept=IMG, multi=True, opts=[
      O("mode", "Look", "select", "gray", [["color", "Colour (auto contrast)"], ["gray", "Grayscale"], ["bw", "Black and white (text docs)"]]),
      O("threshold", "B/W threshold (0-255)", "number", "165"), O("size", "Page size", "select", "a4", [["a4", "A4"], ["letter", "US Letter"], ["fit", "Same as image"]]),
      O("margin", "Margin (mm)", "number", "0")])
def t_scan(files, o, x):
    d, m, th, md = fitz.open(), float(o.get("margin") or 0) * MM, int(o.get("threshold") or 165), o.get("mode", "gray")
    for _, b in files:
        im = flat(Image.open(io.BytesIO(b))); buf = io.BytesIO()
        if md == "color": ImageOps.autocontrast(im, cutoff=1).save(buf, "JPEG", quality=88)
        else:
            g = ImageOps.autocontrast(ImageOps.grayscale(im), cutoff=1)
            if md == "bw": g.point(lambda v: 255 if v > th else 0).convert("1").save(buf, "PNG", optimize=True)
            else: g.save(buf, "JPEG", quality=85)
        _place(d, buf.getvalue(), im.width, im.height, o.get("size", "a4"), "auto", m)
    return [("scan.pdf", save(d))], f"{len(d)} pages"


@tool("ocr", "OCR PDF", "Make a scanned PDF searchable. Needs Tesseract OCR installed.", opts=[PW,
      O("lang", "Language code(s), e.g. eng or eng+deu", "text", "eng"), O("dpi", "Scan quality", "select", "200", [["150", "150 dpi"], ["200", "200 dpi"], ["300", "300 dpi"]])])
def t_ocr(files, o, x):
    n, b = files[0]; d = openpdf(b, o.get("password"))
    try: td = fitz.get_tessdata()
    except Exception: td = None
    if not td: raise ValueError("Tesseract OCR not found. Install it (Windows: github.com/UB-Mannheim/tesseract/wiki), then retry.")
    out = fitz.open()
    for p in d:
        pix = p.get_pixmap(dpi=int(o.get("dpi") or 200)); out.insert_pdf(fitz.open("pdf", pix.pdfocr_tobytes(language=o.get("lang") or "eng", tessdata=td)))
    return [(f"{stem(n)}_ocr.pdf", save(out))], f"{len(out)} pages (pages are now images with a text layer)"


@tool("pdf_to_excel", "PDF to Excel", "Pull tables out of a PDF into .xlsx (one sheet per table).", opts=[PW, PAGES])
def t_pdf2xl(files, o, x):
    from openpyxl import Workbook
    cl = lambda s: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s) if isinstance(s, str) else ("" if s is None else s)
    n, b = files[0]; d = openpdf(b, o.get("password")); idx = pages_from(o.get("pages"), len(d)); wb = Workbook(); wb.remove(wb.active); cnt = 0
    for i in idx:
        try: tabs = d[i].find_tables().tables
        except Exception: tabs = []
        for j, t in enumerate(tabs, 1):
            ws = wb.create_sheet(f"p{i + 1}_t{j}")
            for row in t.extract(): ws.append([cl(c) for c in row])
            cnt += 1
    note = f"{cnt} table(s) found"
    if not cnt:
        ws = wb.create_sheet("text")
        for i in idx:
            for ln in d[i].get_text().splitlines(): ws.append([cl(ln)])
        note = "No tables detected: exported text lines instead"
    out = io.BytesIO(); wb.save(out); return [(stem(n) + ".xlsx", out.getvalue())], note


@tool("pdf_to_markdown", "PDF to Markdown", "Headings, lists and tables kept as Markdown.", opts=[PW])
def t_pdf2md(files, o, x):
    try: import pymupdf4llm
    except ImportError: raise ValueError("pymupdf4llm is not installed. Run run.bat again.")
    n, b = files[0]; d = openpdf(b, o.get("password"))
    return [(stem(n) + ".md", pymupdf4llm.to_markdown(d).encode("utf-8"))], f"{len(d)} pages"


@tool("compare", "Compare PDF", "Side-by-side text differences between two PDFs (HTML report).", multi=True, opts=[PW])
def t_compare(files, o, x):
    if len(files) != 2: raise ValueError("Add exactly 2 PDFs")
    def lines(d): return [f"[p{i}] {l}" for i, p in enumerate(d, 1) for l in p.get_text().splitlines() if l.strip()]
    la, lb = (lines(openpdf(b, o.get("password"))) for _, b in files)
    h = difflib.HtmlDiff(wrapcolumn=90).make_file(la, lb, files[0][0], files[1][0], context=True, numlines=2).replace("ISO-8859-1", "utf-8")
    ch = sum(1 for l in difflib.ndiff(la, lb) if l[:1] in "+-")
    return [("comparison.html", h.encode("utf-8"))], "Text is identical" if la == lb else f"{ch} changed line(s). Open the HTML report"


def _which(*names, extra=()):
    for c in [shutil.which(n) for n in names] + list(extra):
        if c and os.path.exists(c): return c


@tool("pdf_to_pdfa", "PDF to PDF/A", "Archive-style PDF/A-2 via Ghostscript (best effort; validate with veraPDF).", opts=[PW])
def t_pdfa(files, o, x):
    gs = _which("gswin64c", "gswin32c", "gs", extra=(r"C:\Program Files\gs\gs10.04.0\bin\gswin64c.exe",))
    if not gs:
        import glob
        c = sorted(glob.glob(r"C:\Program Files\gs\gs*\bin\gswin64c.exe")); gs = c[-1] if c else None
    if not gs: raise ValueError("Ghostscript not found. Install it free from ghostscript.com, then retry.")
    n, b = files[0]; d = openpdf(b, o.get("password"))
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td, "in.pdf"), Path(td, "out.pdf"); src.write_bytes(save(d))
        subprocess.run([gs, "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dQUIET", "-sColorConversionStrategy=RGB", "-sDEVICE=pdfwrite", "-dPDFACompatibilityPolicy=1", f"-sOutputFile={dst}", str(src)], capture_output=True, timeout=300)
        if not dst.exists(): raise ValueError("Ghostscript could not convert this PDF")
        return [(stem(n) + "_pdfa.pdf", dst.read_bytes())], "Converted (not formally validated)"


def _browser():
    for c in (os.environ.get("PDF_BROWSER"), shutil.which("msedge"), shutil.which("chrome"), shutil.which("google-chrome"), shutil.which("chromium"),
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
        if c and os.path.exists(c): return c


@tool("html_to_pdf", "HTML to PDF", "Web page URL or HTML file to PDF. Uses Edge/Chrome (already on Windows).", accept=".html,.htm", nofile=True,
      opts=[O("url", "Web page URL (leave blank if you upload an HTML file)"), O("wait", "Wait for page scripts (seconds)", "number", "3")])
def t_html(files, o, x):
    url = (o.get("url") or "").strip()
    if not url and not files: raise ValueError("Enter a URL or add an HTML file")
    if url and re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I) and not re.match(r"^https?://", url, re.I): raise ValueError("Only http/https URLs are allowed")
    if url and "://" not in url: url = "https://" + url
    br = _browser()
    with tempfile.TemporaryDirectory() as td:
        out = Path(td, "out.pdf"); name = (re.sub(r"\W+", "_", url.split("//")[-1])[:40] if url else stem(files[0][0])) + ".pdf"
        if not url: src = Path(td, "page.html"); src.write_bytes(files[0][1]); url = src.as_uri()
        if br:
            base = [br, "--headless", "--disable-gpu", "--disable-dev-shm-usage", "--no-pdf-header-footer", f"--virtual-time-budget={int(float(o.get('wait') or 3) * 1000)}", f"--print-to-pdf={out}", url]
            if hasattr(os, "geteuid") and os.geteuid() == 0: base.insert(2, "--no-sandbox")
            for prof in (True, False):   # own profile first (avoids attaching to an open Edge); retry without it if the browser hangs
                cmd = base[:1] + ([f"--user-data-dir={Path(td, 'prof')}"] if prof else []) + base[1:]
                try: subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
                except subprocess.TimeoutExpired: pass
                if out.exists(): break
            if not out.exists(): raise ValueError("The browser could not render the page (blocked, unreachable or too slow). Try a longer wait.")
        elif files:
            w = fitz.DocumentWriter(str(out)); st = fitz.Story(files[0][1].decode("utf-8", "ignore")); mb = fitz.paper_rect("a4"); more = 1
            while more: dev = w.begin_page(mb); more, _ = st.place(mb + (36, 36, -36, -36)); st.draw(dev); w.end_page()
            w.close()
        else: raise ValueError("Edge or Chrome is needed to convert a URL")
        if not out.exists(): raise ValueError("Conversion failed (page unreachable or blocked)")
        return [(name, out.read_bytes())], "Edge/Chrome render" if br else "Basic render (install Edge/Chrome for full fidelity)"


# ---------------- categories / groups ----------------
META = {
 "merge": ("Organize", "pdf"), "split": ("Organize", "pdf"), "remove_pages": ("Organize", "pdf"), "extract_pages": ("Organize", "pdf"), "organize": ("Organize", "pdf"), "scan_to_pdf": ("Organize", "pdf image"),
 "compress": ("Optimize", "pdf"), "repair": ("Optimize", "pdf"), "ocr": ("Optimize", "pdf"),
 "jpg_to_pdf": ("Convert to PDF", "pdf image"), "word_to_pdf": ("Convert to PDF", "pdf word"), "ppt_to_pdf": ("Convert to PDF", "pdf slides"), "excel_to_pdf": ("Convert to PDF", "pdf excel"), "html_to_pdf": ("Convert to PDF", "pdf"),
 "pdf_to_jpg": ("Convert from PDF", "pdf image"), "pdf_to_word": ("Convert from PDF", "pdf word"), "pdf_to_ppt": ("Convert from PDF", "pdf slides"), "pdf_to_excel": ("Convert from PDF", "pdf excel"), "pdf_to_pdfa": ("Convert from PDF", "pdf"), "pdf_to_markdown": ("Convert from PDF", "pdf"),
 "rotate": ("Edit", "pdf"), "page_numbers": ("Edit", "pdf"), "watermark": ("Edit", "pdf"), "crop": ("Edit", "pdf"),
 "unlock": ("Security", "pdf"), "protect": ("Security", "pdf"), "sign": ("Security", "pdf"), "redact": ("Security", "pdf"), "compare": ("Security", "pdf"),
 "word_to_jpg": ("Convert from PDF", "word"), "word_to_text": ("Convert from PDF", "word"), "word_replace": ("Edit", "word"), "word_compress": ("Optimize", "word"),
 "ppt_to_jpg": ("Convert from PDF", "slides"), "images_to_ppt": ("Convert to PDF", "slides"), "ppt_text": ("Convert from PDF", "slides"), "ppt_compress": ("Optimize", "slides"),
}
for _k, (_c, _g) in META.items():
    TOOLS[_k]["cat"], TOOLS[_k]["groups"] = _c, _g.split()
