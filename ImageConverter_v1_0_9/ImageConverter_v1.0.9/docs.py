"""Visual editors backend: PDF sessions (organizer + text editor) and image helpers."""
import io, os, re, shutil, tempfile, time, unicodedata, uuid
from pathlib import Path
from flask import Blueprint, request, jsonify, send_file, abort, render_template, current_app, Response
from PIL import Image, ImageOps
from pdftools import fitz, openpdf, save, stem

bp = Blueprint("ed", __name__)
ROOT = Path(tempfile.gettempdir()) / "imgconv_sessions"; ROOT.mkdir(exist_ok=True)
MAXS, TTL = 12, 3 * 3600


def purge():
    dirs = sorted([p for p in ROOT.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime)
    for p in dirs[:max(0, len(dirs) - MAXS + 1)]: shutil.rmtree(p, ignore_errors=True)
    for p in ROOT.iterdir():
        if p.exists() and time.time() - p.stat().st_mtime > TTL: shutil.rmtree(p, ignore_errors=True)


def path_of(tok):
    p = ROOT / tok / "doc.pdf"
    if not re.fullmatch(r"[0-9a-f]{32}", tok) or not p.exists(): abort(404)
    return p


def write_dest(dest, name, data):
    dest = (dest or "").strip().strip('"')
    if not dest or not os.path.isabs(dest): return jsonify(error="Output folder must be a full path, e.g. C:\\Users\\you\\Documents"), 400
    try: os.makedirs(dest, exist_ok=True)
    except OSError as e: return jsonify(error=f"Cannot use that folder: {e}"), 400
    name = re.sub(r'[<>:"|?*\x00-\x1f\\/]', "_", os.path.basename(name)) or "file"
    base, ext = os.path.splitext(os.path.join(dest, name)); target, k = base + ext, 1
    while os.path.exists(target): k += 1; target = f"{base}_{k}{ext}"
    Path(target).write_bytes(data)
    return jsonify(saved=[target], dest=dest)


# ---------- fonts / edits ----------
FAM = {"helv": ["helv", "hebo", "heit", "hebi"], "tiro": ["tiro", "tibo", "tiit", "tibi"], "cour": ["cour", "cobo", "coit", "cobi"]}


def base14(font, flags, forced=None):
    if forced in sum(FAM.values(), []): return forced
    n = (font or "").lower(); bold = "bold" in n or "black" in n or "heavy" in n or bool(flags & 16); ital = "italic" in n or "oblique" in n or bool(flags & 2)
    mono = "courier" in n or "mono" in n or "consol" in n or bool(flags & 8)
    serif = any(k in n for k in ("times", "georgia", "garamond", "cambria", "book", "minion")) or (bool(flags & 4) and "sans" not in n)
    return FAM["cour" if mono else "tiro" if serif else "helv"][(1 if bold else 0) + (2 if ital else 0)]


def _norm(n): return re.sub(r"[^a-z0-9]", "", (n or "").split("+")[-1].lower())


def embedded(doc, page, font):
    key = _norm(font)
    for x in page.get_fonts(full=True):
        k2 = _norm(x[3])
        if key and k2 and (key in k2 or k2 in key):
            try: _, ext, _, buf = doc.extract_font(x[0])
            except Exception: return None
            return buf if buf and ext in ("ttf", "otf") else None


def bgcolor(page, r):
    try:
        pix = page.get_pixmap(clip=fitz.Rect(r) + (-1.5, -1.5, 1.5, 1.5), dpi=72)
        px = [pix.pixel(x, y)[:3] for x, y in ((0, 0), (pix.width - 1, 0), (0, pix.height - 1), (pix.width - 1, pix.height - 1))]
        return tuple(sorted(c)[len(c) // 2] / 255 for c in zip(*px))
    except Exception: return (1, 1, 1)


def apply_edits(doc, edits):
    byp = {}
    for e in edits: byp.setdefault(int(e["page"]), []).append(e)
    for pno, items in byp.items():
        page = doc[pno]
        if page.rotation and any(e["kind"] != "add" for e in items): raise ValueError(f"Page {pno + 1} is rotated: text editing is only supported on unrotated pages")
        fonts = {e.get("font"): embedded(doc, page, e.get("font")) for e in items if e["kind"] == "replace"}  # read before redaction alters resources
        for e in items:
            if e["kind"] in ("replace", "delete"): page.add_redact_annot(fitz.Rect(e["bbox"]) + (0.3, 0.3, -0.3, -0.3), fill=bgcolor(page, e["bbox"]))
        if any(e["kind"] in ("replace", "delete") for e in items):
            try: page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
            except TypeError: page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
        for e in items:
            text = e.get("text") or ""
            if e["kind"] == "delete" or not text: continue
            size = float(e.get("size") or 11); c = int(e.get("color") or 0); col = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
            if e.get("rgb"): col = tuple(float(v) for v in e["rgb"])
            org = fitz.Point(*e["origin"]); done = False
            if e["kind"] == "replace" and not e.get("fontname"):
                buf = fonts.get(e.get("font"))
                if buf:
                    try:
                        if all(fitz.Font(fontbuffer=buf).has_glyph(ord(ch)) for ch in text):
                            fn = "E%x" % (hash(buf) & 0xfffff); page.insert_font(fontname=fn, fontbuffer=buf)
                            page.insert_text(org, text, fontname=fn, fontsize=size, color=col); done = True
                    except Exception: done = False
            if not done:
                if any(ord(ch) > 255 for ch in text): raise ValueError("This text has characters the built-in fonts cannot draw (non-Latin). Use Latin text.")
                page.insert_text(org, text, fontname=base14(e.get("font"), int(e.get("flags") or 0), e.get("fontname")), fontsize=size, color=col)


def build_order(d, order, crops=None):
    out = fitz.open(); crops = crops or {}
    for o in order:
        if o.get("blank"): out.new_page(width=float(o["blank"][0]), height=float(o["blank"][1]))
        else: out.insert_pdf(d, from_page=int(o["src"]), to_page=int(o["src"]))
        pg = out[-1]; c = None if o.get("blank") else crops.get(str(o.get("src")))
        if c:
            try:
                r = fitz.Rect(*[float(v) for v in c]) * pg.derotation_matrix; r.normalize(); r = r & pg.mediabox
                if r.width < 10 or r.height < 10: raise ValueError("Crop is too small")
                pg.set_cropbox(r)
            except ValueError: raise
            except Exception: raise ValueError("Crop box is outside the page")
        if o.get("rot"): pg.set_rotation((pg.rotation + int(o["rot"])) % 360)
    if not len(out): raise ValueError("No pages left")
    return out


# ---------- routes ----------
@bp.get("/pdf-editor")
def pdf_editor(): return render_template("pdfedit.html", version=current_app.config["VERSION"])


@bp.get("/image-editor")
def image_editor(): return render_template("imgedit.html", version=current_app.config["VERSION"])


@bp.post("/api/doc/open")
def doc_open():
    f = request.files.get("file")
    if not f: return jsonify(error="No file"), 400
    try: d = openpdf(f.read(), request.form.get("password"))
    except Exception as e: return jsonify(error=str(e)), 400
    purge(); tok = uuid.uuid4().hex; (ROOT / tok).mkdir()
    (ROOT / tok / "doc.pdf").write_bytes(d.tobytes(garbage=1, deflate=True, encryption=fitz.PDF_ENCRYPT_NONE)); (ROOT / tok / "name.txt").write_text(f.filename or "document.pdf", encoding="utf-8")
    return jsonify(token=tok, name=f.filename, pages=[[round(p.rect.width, 2), round(p.rect.height, 2), p.rotation] for p in d])


@bp.get("/api/doc/<tok>/info")
def doc_info(tok):
    d = fitz.open(path_of(tok)); nm = ""
    try: nm = (path_of(tok).parent / "name.txt").read_text(encoding="utf-8")
    except OSError: pass
    return jsonify(token=tok, name=nm or "document.pdf", pages=[[round(p.rect.width, 2), round(p.rect.height, 2), p.rotation] for p in d])


@bp.post("/api/preview/thumb")
def preview_thumb():
    f = request.files.get("file")
    try:
        data = f.read(); buf = io.BytesIO()
        if (f.filename or "").lower().endswith(".pdf"):
            d = fitz.open(stream=data, filetype="pdf")
            if d.needs_pass or not len(d): return "", 204
            return Response(d[0].get_pixmap(dpi=36).tobytes("jpg", jpg_quality=70), mimetype="image/jpeg")
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))); im.thumbnail((120, 120))
        if im.mode in ("RGBA", "LA", "P"): im = im.convert("RGBA"); bg = Image.new("RGB", im.size, "white"); bg.paste(im, mask=im.split()[3]); im = bg
        im.convert("RGB").save(buf, "JPEG", quality=70); return Response(buf.getvalue(), mimetype="image/jpeg")
    except Exception: return "", 204


@bp.get("/api/doc/<tok>/page/<int:n>.png")
def doc_page(tok, n):
    d = fitz.open(path_of(tok))
    if not 0 <= n < len(d): abort(404)
    return Response(d[n].get_pixmap(dpi=min(300, int(request.args.get("dpi", 144)))).tobytes("png"), mimetype="image/png")


@bp.get("/api/doc/<tok>/thumb/<int:n>.jpg")
def doc_thumb(tok, n):
    d = fitz.open(path_of(tok))
    if not 0 <= n < len(d): abort(404)
    return Response(d[n].get_pixmap(dpi=40).tobytes("jpg", jpg_quality=70), mimetype="image/jpeg", headers={"Cache-Control": "max-age=3600"})


@bp.get("/api/doc/<tok>/text/<int:n>")
def doc_text(tok, n):
    d = fitz.open(path_of(tok))
    if not 0 <= n < len(d): abort(404)
    p = d[n]
    if p.rotation: return jsonify(spans=[], note="This page is rotated; text editing works on unrotated pages. You can still add text.")
    out = []
    for bi, b in enumerate(p.get_text("dict")["blocks"]):
        if b.get("type") != 0: continue
        for li, l in enumerate(b["lines"]):
            for si, s in enumerate(l["spans"]):
                t = unicodedata.normalize("NFKC", s["text"])
                if not t.strip(): continue
                out.append(dict(id=f"{bi}-{li}-{si}", bbox=[round(v, 2) for v in s["bbox"]], origin=[round(v, 2) for v in s["origin"]], text=t, font=s["font"], size=round(s["size"], 2), color=s["color"], flags=s["flags"]))
    return jsonify(spans=out)


@bp.post("/api/doc/<tok>/edit-preview")
def edit_preview(tok):
    j = request.get_json(force=True); n = int(j["page"]); d = fitz.open(path_of(tok))
    try: apply_edits(d, [e for e in j.get("edits", []) if int(e["page"]) == n])
    except Exception as e: return jsonify(error=str(e)), 400
    return Response(d[n].get_pixmap(dpi=144).tobytes("png"), mimetype="image/png")


@bp.post("/api/doc/<tok>/save")
def doc_save(tok):
    j = request.get_json(force=True); d = fitz.open(path_of(tok))
    try:
        apply_edits(d, j.get("edits", [])); order = j.get("order")
        if order is None and j.get("crops"): order = [{"src": i} for i in range(len(d))]
        out = build_order(d, order, j.get("crops")) if order is not None else d
        try: out.subset_fonts()
        except Exception: pass
        data = save(out)
    except Exception as e: return jsonify(error=str(e)), 400
    name = stem(j.get("name") or "document") + "_edited.pdf"
    if (j.get("dest") or "").strip(): return write_dest(j["dest"], name, data)
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name, mimetype="application/pdf")


@bp.post("/api/image/open")
def image_open():
    f = request.files.get("file")
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(f.read()))); im.thumbnail((12000, 12000)); buf = io.BytesIO()
        if im.mode in ("RGBA", "LA", "P"): im.convert("RGBA").save(buf, "PNG"); mt = "image/png"
        else: im.convert("RGB").save(buf, "JPEG", quality=95); mt = "image/jpeg"
    except Exception as e: return jsonify(error=f"Cannot read this image: {e}"), 400
    return Response(buf.getvalue(), mimetype=mt)


@bp.post("/api/save-file")
def save_file():
    f = request.files.get("file")
    if not f: return jsonify(error="No file"), 400
    return write_dest(request.form.get("dest"), request.form.get("name") or f.filename, f.read())
