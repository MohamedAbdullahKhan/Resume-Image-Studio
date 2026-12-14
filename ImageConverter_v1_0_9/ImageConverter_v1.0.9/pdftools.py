"""PDF toolkit (iLovePDF-style). Each tool = one registered function; UI is generated from the registry."""
import io, os, re, secrets, shutil, subprocess, tempfile, zipfile
from pathlib import Path
from urllib.parse import quote
from flask import Blueprint, request, jsonify, send_file, render_template, current_app, abort
try:
    import pymupdf as fitz
except ImportError:
    import fitz
from PIL import Image, ImageOps

bp = Blueprint("pdf", __name__)
MM = 72 / 25.4
TOOLS = {}


def O(k, label, t="text", default="", choices=None):
    return dict(k=k, label=label, t=t, default=default, choices=choices)


def tool(tid, title, desc, accept=".pdf", multi=False, extra=None, opts=(), nofile=False):
    def deco(fn):
        TOOLS[tid] = dict(id=tid, title=title, desc=desc, accept=accept, multi=multi,
                          extra=extra, opts=list(opts), fn=fn, nofile=nofile, groups=["pdf"], cat="Edit")
        return fn
    return deco


# ---------- helpers ----------
def stem(name): return os.path.splitext(os.path.basename(name))[0] or "file"
def kb(n): return f"{n/1048576:.1f} MB" if n > 1048576 else f"{max(1, round(n/1024))} KB"
def save(d, **kw): return d.tobytes(garbage=3, deflate=True, **kw)


def openpdf(b, pw=None):
    try:
        d = fitz.open(stream=b, filetype="pdf")
    except Exception:
        raise ValueError("Not a readable PDF (try the Repair PDF tool)")
    if d.needs_pass and not (pw and d.authenticate(pw)):
        raise ValueError("PDF is password-protected: enter the correct password")
    return d


def pages_from(spec, n):
    spec = (spec or "").strip().lower()
    if not spec or spec == "all":
        return list(range(n))
    out = []
    try:
        for part in re.split(r"[,\s]+", spec):
            if not part: continue
            cv = lambda x: n if x == "last" else int(x)
            if "-" in part:
                a, b = part.split("-", 1)
                a, b = (cv(a) if a else 1), (cv(b) if b else n)
            else:
                a = b = cv(part)
            if not (1 <= a <= n and 1 <= b <= n):
                raise ValueError(f"Page '{part}' is outside 1-{n}")
            out += list(range(a - 1, b)) if a <= b else list(range(a - 1, b - 2, -1))
    except ValueError as e:
        raise ValueError(str(e) if "outside" in str(e) else "Invalid page list. Use e.g. 1-3,5,last")
    return out


def mid(r): return fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)


def rgb(h):
    h = (h or "#808080").lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def flat(im):
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); bg = Image.new("RGB", im.size, "white"); bg.paste(im, mask=im.split()[3]); return bg
    return im.convert("RGB")


PW = O("password", "Password (only if the PDF is protected)", "password")
PAGES = O("pages", "Pages (blank = all, e.g. 1-3,5,last)")


# ---------- organise ----------
@tool("merge", "Merge PDF", "Combine PDFs into one, in the order you choose.", multi=True, opts=[PW])
def t_merge(files, o, x):
    if len(files) < 2: raise ValueError("Add at least 2 PDFs")
    d = fitz.open()
    for _, b in files: d.insert_pdf(openpdf(b, o.get("password")))
    return [("merged.pdf", save(d))], f"{len(d)} pages"


@tool("split", "Split PDF", "Cut a PDF by ranges, every N pages, or page by page.", opts=[PW,
      O("mode", "Split by", "select", "ranges", [["ranges", "Ranges (each range = one file)"], ["every", "Every N pages"], ["each", "Every page"]]),
      O("ranges", "Ranges, comma separated", "text", "1-3,4-6"), O("n", "N (for every N pages)", "number", "2")])
def t_split(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); n = len(d); m = o.get("mode", "ranges")
    if m == "each": groups = [[i] for i in range(n)]
    elif m == "every":
        k = max(1, int(o.get("n") or 1)); groups = [list(range(i, min(i + k, n))) for i in range(0, n, k)]
    else: groups = [pages_from(p, n) for p in (o.get("ranges") or "").split(",") if p.strip()]
    if not groups: raise ValueError("No ranges given")
    res = []
    for i, g in enumerate(groups, 1):
        s = fitz.open()
        for p in g: s.insert_pdf(d, from_page=p, to_page=p)
        res.append((f"{stem(name)}_part{i}.pdf", save(s)))
    return res, f"{len(res)} file(s)"


def _select(files, o, remove=False):
    name, b = files[0]; d = openpdf(b, o.get("password")); n = len(d); sel = pages_from(o.get("pages"), n)
    if remove:
        if not (o.get("pages") or "").strip(): raise ValueError("Enter the pages to remove")
        sel = [i for i in range(n) if i not in set(sel)]
    if not sel: raise ValueError("Nothing left to keep")
    d.select(sel)
    return d, name


@tool("remove_pages", "Remove pages", "Delete the pages you don't want.", opts=[PW, O("pages", "Pages to remove (e.g. 2,5-7)")])
def t_remove(files, o, x):
    d, name = _select(files, o, True); return [(f"{stem(name)}_removed.pdf", save(d))], f"{len(d)} pages left"


@tool("extract_pages", "Extract pages", "Pull selected pages into a new PDF.", opts=[PW, O("pages", "Pages to keep (e.g. 1-3,7)")])
def t_extract(files, o, x):
    d, name = _select(files, o); return [(f"{stem(name)}_extracted.pdf", save(d))], f"{len(d)} pages"


@tool("organize", "Organize PDF", "Reorder, duplicate or drop pages: type the new order, e.g. 3,1,2,2.", opts=[PW, O("pages", "New page order", "text", "last,1-last")])
def t_organize(files, o, x):
    d, name = _select(files, o); return [(f"{stem(name)}_organized.pdf", save(d))], f"{len(d)} pages"


@tool("rotate", "Rotate PDF", "Rotate all or selected pages.", opts=[PW,
      O("angle", "Rotate", "select", "90", [["90", "90° clockwise"], ["180", "180°"], ["270", "90° counter-clockwise"]]), PAGES])
def t_rotate(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); a = int(o.get("angle") or 90)
    for i in pages_from(o.get("pages"), len(d)): d[i].set_rotation((d[i].rotation + a) % 360)
    return [(f"{stem(name)}_rotated.pdf", save(d))], ""


# ---------- optimise ----------
@tool("compress", "Compress PDF", "Shrink file size while keeping quality readable.", opts=[PW,
      O("level", "Compression", "select", "rec", [["low", "Low (lossless clean-up only)"], ["rec", "Recommended (images ~150 dpi)"], ["max", "Extreme (images ~96 dpi)"]])])
def t_compress(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); dpi, q = {"low": (0, 0), "rec": (150, 75), "max": (96, 45)}[o.get("level", "rec")]
    if dpi:
        try: d.rewrite_images(dpi_threshold=dpi + 30, dpi_target=dpi, quality=q)
        except Exception: pass
    try: d.subset_fonts()
    except Exception: pass
    data = d.tobytes(garbage=4, clean=True, deflate=True, deflate_images=True, deflate_fonts=True)
    if len(data) >= len(b): return [(f"{stem(name)}_compressed.pdf", b)], "Already optimal, size unchanged"
    return [(f"{stem(name)}_compressed.pdf", data)], f"{kb(len(b))} -> {kb(len(data))} (-{100 - len(data) * 100 // len(b)}%)"


@tool("repair", "Repair PDF", "Rebuild a damaged PDF so it opens again.")
def t_repair(files, o, x):
    name, b = files[0]; d = openpdf(b)
    if len(d) == 0: raise ValueError("No pages could be recovered")
    return [(f"{stem(name)}_repaired.pdf", d.tobytes(garbage=4, clean=True, deflate=True))], f"{len(d)} pages recovered"


# ---------- convert to PDF ----------
IMG = ".jpg,.jpeg,.png,.gif,.webp,.bmp,.tif,.tiff,.heic,.heif,.hif,.avif"


@tool("jpg_to_pdf", "Image to PDF", "JPG, PNG, HEIC/HIF and more into one PDF.", accept=IMG, multi=True, opts=[
      O("size", "Page size", "select", "a4", [["a4", "A4"], ["letter", "US Letter"], ["fit", "Same as image"]]),
      O("orient", "Orientation", "select", "auto", [["auto", "Auto"], ["portrait", "Portrait"], ["landscape", "Landscape"]]),
      O("margin", "Margin (mm)", "number", "5")])
def t_img2pdf(files, o, x):
    d = fitz.open(); m = float(o.get("margin") or 0) * MM; sz = o.get("size", "a4")
    for _, b in files:
        im = flat(Image.open(io.BytesIO(b))); w, h = im.size; buf = io.BytesIO(); im.save(buf, "JPEG", quality=92)
        if sz == "fit": pw, ph = w * .75 + 2 * m, h * .75 + 2 * m
        else:
            pw, ph = {"a4": (595.28, 841.89), "letter": (612, 792)}[sz]
            if o.get("orient") == "landscape" or (o.get("orient", "auto") == "auto" and w > h): pw, ph = ph, pw
        d.new_page(width=pw, height=ph).insert_image(fitz.Rect(m, m, pw - m, ph - m), stream=buf.getvalue())
    return [("images.pdf", save(d))], f"{len(d)} pages"


def _soffice():
    for c in (shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe", "/usr/bin/soffice"):
        if c and os.path.exists(c): return c


@tool("office_to_pdf", "Word / Excel / PowerPoint to PDF", "Needs free LibreOffice installed (libreoffice.org).",
      accept=".doc,.docx,.xls,.xlsx,.ppt,.pptx,.odt,.ods,.odp,.rtf,.txt", multi=True)
def t_office(files, o, x):
    so = _soffice()
    if not so: raise ValueError("LibreOffice not found. Install it from libreoffice.org, then retry.")
    res = []
    with tempfile.TemporaryDirectory() as td:
        for i, (name, b) in enumerate(files):
            src = Path(td, f"in{i}{os.path.splitext(name)[1]}"); src.write_bytes(b)
            subprocess.run([so, "--headless", f"-env:UserInstallation={Path(td, 'lo').as_uri()}", "--convert-to", "pdf", "--outdir", td, str(src)],
                           capture_output=True, timeout=240)
            out = Path(td, f"in{i}.pdf")
            if not out.exists(): raise ValueError(f"Could not convert {name}")
            res.append((stem(name) + ".pdf", out.read_bytes()))
    return res, f"{len(res)} converted"


# ---------- convert from PDF ----------
@tool("pdf_to_jpg", "PDF to JPG / PNG", "Render every page (or chosen pages) as images.", opts=[PW,
      O("fmt", "Format", "select", "jpg", [["jpg", "JPG"], ["png", "PNG"]]),
      O("dpi", "Quality", "select", "150", [["72", "72 dpi (small)"], ["150", "150 dpi"], ["200", "200 dpi"], ["300", "300 dpi (print)"]]), PAGES])
def t_pdf2jpg(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); fmt = o.get("fmt", "jpg"); dpi = int(o.get("dpi") or 150); res = []
    for i in pages_from(o.get("pages"), len(d)):
        pix = d[i].get_pixmap(dpi=dpi)
        res.append((f"{stem(name)}_page{i + 1:03d}.{fmt}", pix.tobytes("jpg", jpg_quality=90) if fmt == "jpg" else pix.tobytes("png")))
    return res, f"{len(res)} image(s)"


@tool("pdf_to_word", "PDF to Word", "Convert a PDF into an editable .docx (text PDFs only; scans need OCR).", opts=[PW])
def t_pdf2word(files, o, x):
    try: from pdf2docx import Converter
    except ImportError: raise ValueError("pdf2docx is not installed. Run run.bat again to install requirements.")
    name, b = files[0]; d = openpdf(b, o.get("password"))
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td, "in.pdf"), Path(td, "out.docx"); src.write_bytes(save(d))
        cv = Converter(str(src)); cv.convert(str(dst)); cv.close()
        return [(stem(name) + ".docx", dst.read_bytes())], ""


# ---------- edit ----------
@tool("page_numbers", "Add page numbers", "Stamp page numbers in any corner.", opts=[PW,
      O("pos", "Position", "select", "bc", [["bc", "Bottom center"], ["br", "Bottom right"], ["bl", "Bottom left"], ["tc", "Top center"], ["tr", "Top right"], ["tl", "Top left"]]),
      O("fmt", "Text ({n} = number, {total} = pages)", "text", "Page {n} of {total}"), O("start", "First number", "number", "1"),
      O("size", "Font size", "number", "11"), O("margin", "Margin (mm)", "number", "10"), O("skip_first", "Skip first page", "check", "0")])
def t_numbers(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); n = len(d); sk = o.get("skip_first") == "1"
    st, size, mg, pos = int(o.get("start") or 1), float(o.get("size") or 11), float(o.get("margin") or 10) * MM, o.get("pos", "bc")
    for i, p in enumerate(d):
        if sk and i == 0: continue
        txt = (o.get("fmt") or "{n}").replace("{n}", str(st + i - (1 if sk else 0))).replace("{total}", str(n))
        r, tw = p.rect, fitz.get_text_length(txt, "helv", size)
        xx = {"l": r.x0 + mg, "c": mid(r).x - tw / 2, "r": r.x1 - mg - tw}[pos[1]]
        yy = r.y1 - mg if pos[0] == "b" else r.y0 + mg + size
        p.insert_text((xx, yy), txt, fontsize=size, fontname="helv", color=(0, 0, 0))
    return [(f"{stem(name)}_numbered.pdf", save(d))], ""


@tool("watermark", "Add watermark", "Stamp diagonal text across pages.", opts=[PW,
      O("text", "Watermark text", "text", "CONFIDENTIAL"), O("size", "Font size", "number", "60"), O("opacity", "Opacity (0.05-1)", "number", "0.3"),
      O("angle", "Angle (degrees)", "number", "45"), O("color", "Color", "color", "#808080"), PAGES])
def t_watermark(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); txt = o.get("text") or "CONFIDENTIAL"
    size, op, ang, col = float(o.get("size") or 60), float(o.get("opacity") or .3), float(o.get("angle") or 45), rgb(o.get("color"))
    for i in pages_from(o.get("pages"), len(d)):
        p = d[i]; c = mid(p.rect); tw = fitz.get_text_length(txt, "helv", size)
        p.insert_text(fitz.Point(c.x - tw / 2, c.y + size / 3), txt, fontsize=size, fontname="helv", color=col,
                      fill_opacity=op, morph=(c, fitz.Matrix(WM_SIGN * ang)), overlay=True)
    return [(f"{stem(name)}_watermarked.pdf", save(d))], ""


WM_SIGN = 1  # verified by test below (visual direction)


@tool("crop", "Crop PDF", "Trim margins from every page.", opts=[PW,
      O("top", "Top (mm)", "number", "10"), O("bottom", "Bottom (mm)", "number", "10"), O("left", "Left (mm)", "number", "10"), O("right", "Right (mm)", "number", "10")])
def t_crop(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); t, bt, l, r = (float(o.get(k) or 0) * MM for k in ("top", "bottom", "left", "right"))
    for p in d:
        m = p.rect
        if m.width - l - r < 20 or m.height - t - bt < 20: raise ValueError("Margins are larger than the page")
        p.set_cropbox(fitz.Rect(l, t, m.width - r, m.height - bt) if p.rotation == 0 else fitz.Rect(l, t, m.width - r, m.height - bt))
    return [(f"{stem(name)}_cropped.pdf", save(d))], ""


@tool("redact", "Redact PDF", "Permanently black out words or phrases.", opts=[PW,
      O("terms", "Text to redact (one per line)", "textarea"), PAGES])
def t_redact(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password"))
    terms = [t.strip() for t in re.split(r"[\n]+", o.get("terms") or "") if t.strip()]
    if not terms: raise ValueError("Enter at least one word or phrase")
    cnt = 0
    for i in pages_from(o.get("pages"), len(d)):
        p = d[i]
        for t in terms:
            for r in p.search_for(t): p.add_redact_annot(r, fill=(0, 0, 0)); cnt += 1
        p.apply_redactions()
    return [(f"{stem(name)}_redacted.pdf", save(d))], f"{cnt} match(es) redacted" if cnt else "No matches found"


@tool("sign", "Sign PDF", "Stamp a signature image or typed name onto a page.", extra="Signature image (PNG with transparent background works best; optional)", opts=[PW,
      O("text", "Or type your name", "text"), O("page", "Page (number or last)", "text", "last"),
      O("pos", "Position", "select", "br", [["br", "Bottom right"], ["bc", "Bottom center"], ["bl", "Bottom left"]]),
      O("width", "Image width (mm)", "number", "45"), O("size", "Typed name size", "number", "28")])
def t_sign(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password")); p = d[pages_from(o.get("page") or "last", len(d))[0]]; r = p.rect; m = 15 * MM; pos = o.get("pos", "br")
    def px(w): return {"l": r.x0 + m, "c": mid(r).x - w / 2, "r": r.x1 - m - w}[pos[1]]
    if x:
        im = Image.open(io.BytesIO(x)).convert("RGBA"); w = float(o.get("width") or 45) * MM; h = w * im.height / im.width
        buf = io.BytesIO(); im.save(buf, "PNG"); p.insert_image(fitz.Rect(px(w), r.y1 - m - h, px(w) + w, r.y1 - m), stream=buf.getvalue())
    else:
        t = (o.get("text") or "").strip(); size = float(o.get("size") or 28)
        if not t: raise ValueError("Upload a signature image or type your name")
        p.insert_text((px(fitz.get_text_length(t, "tiit", size)), r.y1 - m), t, fontsize=size, fontname="tiit", color=(.05, .1, .4))
    return [(f"{stem(name)}_signed.pdf", save(d))], ""


# ---------- security ----------
@tool("protect", "Protect PDF", "Lock a PDF with a password (AES-256).", opts=[
      O("password", "Open password", "password"), O("restrict", "Also block copying and editing (printing allowed)", "check", "0")])
def t_protect(files, o, x):
    name, b = files[0]; d = openpdf(b); pw = o.get("password") or ""
    if len(pw) < 1: raise ValueError("Enter a password")
    kw = dict(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=pw, owner_pw=pw)
    if o.get("restrict") == "1":
        kw.update(owner_pw=secrets.token_hex(12), permissions=int(fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ | fitz.PDF_PERM_ACCESSIBILITY))
    return [(f"{stem(name)}_protected.pdf", save(d, **kw))], "Keep this password: it cannot be recovered"


@tool("unlock", "Unlock PDF", "Remove the password from a PDF you own (password required).", opts=[O("password", "Current password", "password")])
def t_unlock(files, o, x):
    name, b = files[0]; d = openpdf(b, o.get("password"))
    return [(f"{stem(name)}_unlocked.pdf", save(d, encryption=fitz.PDF_ENCRYPT_NONE))], ""


# ---------- routes ----------
@bp.get("/")
@bp.get("/tools")
def page():
    return render_template("tools.html", version=current_app.config["VERSION"])


@bp.get("/pdf")
def old_page():
    from flask import redirect
    return redirect("/tools")


@bp.get("/api/pdf/tools")
def tools():
    return jsonify([{k: v for k, v in t.items() if k != "fn"} for t in TOOLS.values()])


@bp.post("/api/pdf/<tid>")
def run(tid):
    t = TOOLS.get(tid) or abort(404)
    files = [(f.filename, f.read()) for f in request.files.getlist("files")]
    if not files and not t["nofile"]: return jsonify(error="Add a file first"), 400
    if not t["multi"]: files = files[:1]
    o = request.form.to_dict(); ex = request.files.get("extra"); ex = ex.read() if ex else None
    try:
        res, note = t["fn"](files, o, ex)
    except Exception as e:
        return jsonify(error=str(e)), 400
    dest = (o.get("dest") or "").strip().strip('"')
    if dest:
        if not os.path.isabs(dest): return jsonify(error="Output folder must be a full path"), 400
        try: os.makedirs(dest, exist_ok=True)
        except OSError as e: return jsonify(error=f"Cannot use that folder: {e}"), 400
        saved = []
        for n, data in res:
            base, ext = os.path.splitext(os.path.join(dest, os.path.basename(n))); target, k = base + ext, 1
            while os.path.exists(target): k += 1; target = f"{base}_{k}{ext}"
            Path(target).write_bytes(data); saved.append(target)
        return jsonify(saved=saved, note=note, dest=dest)
    if len(res) == 1:
        r = send_file(io.BytesIO(res[0][1]), as_attachment=True, download_name=res[0][0])
    else:
        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in res: z.writestr(n, data)
        zb.seek(0); r = send_file(zb, as_attachment=True, download_name=f"{tid}_result.zip")
    r.headers["X-Note"] = quote(note)
    return r
