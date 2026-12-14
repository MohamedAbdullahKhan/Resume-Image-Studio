"""Orchestration layer between the blueprint and the domain modules."""
import hashlib, io, json, os, re, time, uuid
from pathlib import Path
from PIL import Image, ImageOps
from . import importers as IM, renderers as RD, repository as R, schemas as S, scoring as SC, security as sec, templates as TPL


class ServiceError(Exception):
    def __init__(self, msg, status=400, code="bad_request"): super().__init__(msg); self.status, self.code = status, code


def init():
    R.init(TPL.TEMPLATES)
    sec.cleanup_old(R.exports_dir(), 7 * 86400); sec.cleanup_old(R.uploads_dir() / "_staging", 86400)


def get_or_404(rid):
    r = R.get_resume(rid)
    if not r: raise ServiceError("Resume not found", 404, "not_found")
    return r


def loader(rid):
    def f(aid):
        a = R.get_asset(rid, aid)
        if not a: return None
        try: return sec.safe_join(R.uploads_dir(), rid, a["stored_name"]).read_bytes()
        except (OSError, sec.UploadError): return None
    return f


# ---------------------------------------------------------------- CRUD
def create(title, template_id="ats_classic", name="", content=None):
    if template_id not in TPL.BY_ID: template_id = "ats_classic"
    if content is None: content = S.new_resume(name, template_id)
    content, _ = S.clean_resume(content); content["preferences"]["template_id"] = template_id
    return R.create_resume((title or name or "Untitled resume").strip()[:120], content)


def save(rid, content, snapshot=False, note=""):
    get_or_404(rid)
    cleaned, warns = S.clean_resume(content)
    valid = R.asset_ids_for(rid); cleaned = S.drop_missing_assets(cleaned, valid)
    cleaned, _ = S.clean_resume(cleaned)
    if cleaned["preferences"]["template_id"] not in TPL.BY_ID: cleaned["preferences"]["template_id"] = "ats_classic"
    t = R.save_content(rid, cleaned, snapshot, note)
    return {"updated_at": t, "warnings": warns, "content": cleaned}


# ---------------------------------------------------------------- assets
def add_asset(rid, filename, data, kind="image"):
    get_or_404(rid)
    allowed = sec.IMG_KINDS | ({"pdf", "docx"} if kind == "attachment" else set())
    try: k = sec.check_upload(filename, data, allowed)
    except sec.UploadError as e: raise ServiceError(str(e), 400, "upload_rejected")
    stored = uuid.uuid4().hex; mime = "application/octet-stream"
    if k in sec.IMG_KINDS:
        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))); im.thumbnail((2000, 2000)); buf = io.BytesIO()
            if im.mode in ("RGBA", "LA", "P"): im.convert("RGBA").save(buf, "PNG", optimize=True); stored += ".png"; mime = "image/png"
            else: im.convert("RGB").save(buf, "JPEG", quality=90, optimize=True); stored += ".jpg"; mime = "image/jpeg"
        except Exception: raise ServiceError("This image could not be read", 400, "upload_rejected")
        data = buf.getvalue()
    else:
        stored += "." + k; mime = "application/pdf" if k == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    d = R.uploads_dir() / rid; d.mkdir(parents=True, exist_ok=True); (d / stored).write_bytes(data)
    aid = R.add_asset(rid, "image" if k in sec.IMG_KINDS else "attachment", sec.display_name(filename), stored, mime, len(data), hashlib.sha256(data).hexdigest())
    return {"asset_id": aid, "name": sec.display_name(filename), "mime": mime, "size": len(data), "type": "image" if k in sec.IMG_KINDS else "attachment"}


# ---------------------------------------------------------------- rendering
def _ir(rid, content, overrides=None):
    content, _ = S.clean_resume(content); tpl = TPL.get_template((overrides or {}).get("template_id") or content["preferences"]["template_id"])
    ov = {k: v for k, v in (overrides or {}).items() if k != "template_id" and v is not None}
    return RD.build_ir(content, tpl, ov, loader(rid)), tpl, content


def preview_html(rid, content=None, overrides=None):
    r = get_or_404(rid); ir, tpl, _ = _ir(rid, content if content is not None else r["content"], overrides)
    return RD.render_html(ir, True), TPL.effective_risk(tpl, ir["prefs"])


def draft_html(content, overrides=None):
    ir, tpl, _ = _ir("0" * 32, content, overrides); return RD.render_html(ir, True), TPL.effective_risk(tpl, ir["prefs"])


def template_sample_html(tid):
    tpl = TPL.get_template(tid); r = S.sample_resume(tid); r["preferences"].update(photo_hide=False, qr_hide=True)
    return RD.render_html(RD.build_ir(r, tpl, sample=True), False)


def _validate_docx(data, ir):
    from docx import Document; import zipfile
    d = Document(io.BytesIO(data)); xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf8", "ignore")
    fx = zipfile.ZipFile(io.BytesIO(data)); ftxt = "".join(fx.read(n).decode("utf8", "ignore") for n in fx.namelist() if n.startswith("word/footer"))
    txt = "\n".join(p.text for p in d.paragraphs) + "\n".join(c.text for t in d.tables for r in t.rows for c in r.cells)
    urls = {c["url"] for c in ir["contact"] if c.get("url")} | {l["url"] for l in ir["links"]} | {l["url"] for s in ir["sections"] for en in s["entries"] for l in en["links"]}
    sec_ = d.sections[0]; w_mm = round(sec_.page_width.mm)
    return {"paragraphs": len(d.paragraphs), "tables": len(d.tables), "words": len(txt.split()), "images": len([n for n in fx.namelist() if n.startswith("word/media/")]), "hyperlinks": xml.count("<w:hyperlink"), "expected_links": len(urls),
            "name_found": ir["name"].split()[-1].lower() in txt.lower(), "footer_has_page_fields": ("PAGE" in ftxt and "NUMPAGES" in ftxt) if ir["footer_page"] else None, "footer_has_name": (ir["name"] in ftxt) if ir["footer_name"] else None,
            "page_width_mm": w_mm, "page_size_ok": abs(w_mm - (210 if ir["page_size"] == "A4" else 216)) <= 1, "sections_present": [s["title"] for s in ir["sections"]]}


def _prev_dir():
    d = R.exports_dir() / "_prev"; d.mkdir(exist_ok=True); sec.cleanup_old(d, 86400); return d


def exact_preview(rid, content=None, overrides=None):
    r = get_or_404(rid); ir, tpl, _ = _ir(rid, content if content is not None else r["content"], overrides)
    try: pdf, engine = RD.make_pdf(ir)
    except RD.RenderError as e: raise ServiceError(str(e), 503, "no_pdf_engine")
    h = hashlib.sha256(pdf).hexdigest()[:24]; (_prev_dir() / f"{h}.pdf").write_bytes(pdf); v = RD.validate_pdf(pdf, ir)
    return {"hash": h, "pages": v["pages"], "validation": v, "engine": engine}


def preview_page(h, n, dpi=90):
    if not re.fullmatch(r"[0-9a-f]{24}", h or ""): raise ServiceError("Bad preview id", 404, "not_found")
    p = _prev_dir() / f"{h}.pdf"
    if not p.exists(): raise ServiceError("Preview expired; render again", 404, "not_found")
    import fitz
    d = fitz.open(p)
    if not 0 <= n < len(d): raise ServiceError("No such page", 404, "not_found")
    return d[n].get_pixmap(dpi=max(40, min(200, dpi))).tobytes("png")


EXPORT_FORMATS = ("pdf", "docx", "txt", "md")


def _safe_base(content):
    p = content["profile"]; base = "_".join(x for x in (p.get("full_name") or "Resume", "Resume") if x)
    return re.sub(r"[^\w\-]+", "_", base).strip("_")[:80] or "Resume"


def export(rid, opts):
    r = get_or_404(rid); content = r["content"]; opts = opts or {}
    fmts = [f for f in dict.fromkeys(opts.get("formats") or ["pdf", "docx"]) if f in EXPORT_FORMATS] or ["pdf"]
    ov = {"page_size": opts.get("page_size") if opts.get("page_size") in S.PAGE_SIZES else None, "template_id": opts.get("template_id") if opts.get("template_id") in TPL.BY_ID else None,
          "photo_hide": (not opts["include_photo"]) if opts.get("include_photo") is not None else None, "qr_hide": (not opts["include_qr"]) if opts.get("include_qr") is not None else None,
          "footer_name": (opts.get("footer") or {}).get("candidate_name"), "footer_page": (opts.get("footer") or {}).get("page_number")}
    ir, tpl, c = _ir(rid, content, ov); vid = R.active_version_id(rid); out = []; pdf = None; note = None; docx = None; engine = None
    base = re.sub(r"[^\w\-.]+", "_", (opts.get("filename") or "").strip())[:80].strip("._") or _safe_base(c)
    if "docx" in fmts or "pdf" in fmts: docx = RD.render_docx(ir)
    if "pdf" in fmts:
        try: pdf, engine = RD.make_pdf(ir, docx)
        except RD.RenderError as e:
            if len(fmts) == 1: raise ServiceError(str(e), 503, "no_pdf_engine")
            note = str(e)
    pv = None; h = None
    if pdf:
        h = hashlib.sha256(pdf).hexdigest()[:24]; (_prev_dir() / f"{h}.pdf").write_bytes(pdf); pv = RD.validate_pdf(pdf, ir); R.set_pages(rid, pv["pages"])
    for f in fmts:
        if f == "pdf" and not pdf: continue
        if f == "pdf": data, val = pdf, pv
        elif f == "docx": data, val = docx, _validate_docx(docx, ir)
        else:
            txt = RD.render_txt(ir) if f == "txt" else RD.render_md(ir); data = txt.encode("utf-8"); val = {"characters": len(txt), "lines": txt.count("\n"), "words": len(txt.split())}
        stored = uuid.uuid4().hex + "." + f
        (R.exports_dir() / stored).write_bytes(data)
        eid = R.add_export(rid, vid, f, tpl["id"], ir["page_size"], f"{base}.{f}", stored, len(data), (pv or {}).get("pages"), val)
        out.append({"export_id": eid, "format": f, "filename": f"{base}.{f}", "size": len(data), "pages": (pv or {}).get("pages"), "validation": val, "download_url": f"/api/resume/exports/{eid}"})
    risk, notes = TPL.effective_risk(tpl, ir["prefs"])
    return {"exports": out, "engine": engine, "preview_hash": h if pdf else None, "pages": (pv or {}).get("pages"), "note": note, "template": tpl["id"], "ats_risk": risk, "ats_notes": notes, "page_size": ir["page_size"]}


def export_file(eid):
    e = R.get_export(eid)
    if not e: raise ServiceError("Export not found", 404, "not_found")
    p = sec.safe_join(R.exports_dir(), e["stored_name"])
    if not p.exists(): raise ServiceError("Export file has been cleaned up; export again", 410, "gone")
    return p, e


# ---------------------------------------------------------------- ATS
def readability(rid, content=None, store=True):
    r = get_or_404(rid); content = content if content is not None else r["content"]; ir, tpl, c = _ir(rid, content); docx = RD.render_docx(ir); fd = SC.features_docx(docx); note = None
    try: pdf, _eng = RD.make_pdf(ir, docx); feat = SC.features_pdf(pdf)
    except RD.RenderError as e: feat = fd; note = str(e) + " Analysed the DOCX only; PDF-specific checks were skipped."
    else:
        for k in ("tables", "textboxes", "layout_tables", "table_words", "header_footer"): feat[k] = fd.get(k)
    ctx = {"name": c["profile"]["full_name"], "experience_count": len([e for e in c["experience"] if e["title"] or e["company"]]), "family": tpl["family"], "section_titles": [s["title"] for s in ir["sections"]]}
    rep = SC.readability(feat, ctx); risk, notes = TPL.effective_risk(tpl, ir["prefs"])
    rep["template"] = {"id": tpl["id"], "name": tpl["name"], "ats_risk": risk, "notes": notes}; rep["note"] = note; rep["source"] = "Generated from your current resume content and template (exported PDF + DOCX)."
    if store: rep["id"] = R.add_score(rid, R.active_version_id(rid), "readability", None, SC.MODEL["version"], rep["score"], rep["label"], rep)
    return rep


def job_match(rid, p, content=None):
    jd = (p.get("job_description") or "").strip()
    if len(jd) < 40: raise ServiceError("Paste the job description text (at least a few sentences).", 400, "bad_request")
    if len(jd) > 20000: raise ServiceError("Job description is too long (maximum 20,000 characters).", 400, "bad_request")
    r = get_or_404(rid); content = content if content is not None else r["content"]; rd = readability(rid, content, store=False)
    url = sec.valid_url(p.get("job_url") or "") if p.get("job_url") else ""
    rep = SC.job_match(S.clean_resume(content)[0], rd, jd, (p.get("title") or "")[:120], (p.get("company") or "")[:120], (p.get("location") or "")[:120], url)
    rep["readability_used"] = {"score": rd["score"], "label": rd["label"]}
    if rep.get("status") == "ok":
        rep["id"] = R.add_score(rid, R.active_version_id(rid), "job_match", SC.jd_hash(jd), SC.MODEL["version"], rep["score"], rep["label"], rep)
        if p.get("save_job"): R.add_job(rid, p.get("title") or "", p.get("company") or "", p.get("location") or "", url, jd)
    return rep


def analyze_upload(filename, data):
    kind = sec.check_upload(filename, data, {"docx", "pdf"})
    feat = SC.features_pdf(data) if kind == "pdf" else SC.features_docx(data)
    rep = SC.readability(feat, {"name": ""}); rep["source"] = f"Analysis of the uploaded {kind.upper()} file."; return rep


# ---------------------------------------------------------------- import
def import_stage(filename, data, ocr=False):
    try: res = IM.import_file(filename, data, ocr)
    except sec.UploadError as e: raise ServiceError(str(e), 400, "upload_rejected")
    iid = uuid.uuid4().hex; d = R.uploads_dir() / "_staging" / iid; d.mkdir(parents=True, exist_ok=True)
    ext = os.path.splitext(filename)[1].lower(); (d / f"orig{ext}").write_bytes(data)
    (d / "result.json").write_text(json.dumps({"resume": res["resume"], "unmapped": res["unmapped"], "name": sec.display_name(filename)}), encoding="utf-8")
    res["import_id"] = iid
    try:
        if res["source"] in ("docx", "pdf") and not res["scanned"]: res["readability"] = analyze_upload(filename, data)
    except Exception: res["readability"] = None
    return res


def import_commit(p):
    iid = str(p.get("import_id", ""))
    if not R.valid_id(iid): raise ServiceError("Bad import id", 400)
    d = sec.safe_join(R.uploads_dir(), "_staging", iid); f = d / "result.json"
    if not f.exists(): raise ServiceError("Import session expired; import the file again", 410, "gone")
    st = json.loads(f.read_text(encoding="utf-8")); content = p.get("resume") or st["resume"]
    content = IM.apply_mapping(S.clean_resume(content)[0], st["unmapped"], {str(k): v for k, v in (p.get("mapping") or {}).items()})
    tid = p.get("template_id") if p.get("template_id") in TPL.BY_ID else "ats_classic"; content["preferences"]["template_id"] = tid
    rid = R.create_resume((p.get("title") or content["profile"]["full_name"] or "Imported resume")[:120], content, "Imported from " + st["name"])
    orig = next(d.glob("orig.*"), None)
    if orig:
        ext = orig.suffix; stored = uuid.uuid4().hex + ext; (R.uploads_dir() / rid).mkdir(parents=True, exist_ok=True); (R.uploads_dir() / rid / stored).write_bytes(orig.read_bytes())
        R.add_asset(rid, "source", st["name"], stored, "application/octet-stream", orig.stat().st_size, hashlib.sha256(orig.read_bytes()).hexdigest())
    import shutil; shutil.rmtree(d, ignore_errors=True)
    return rid
