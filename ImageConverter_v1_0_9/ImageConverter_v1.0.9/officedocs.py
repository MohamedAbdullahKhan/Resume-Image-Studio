"""Document Studio backend: visual preview + native reorder for Word / PowerPoint / Excel."""
import io, os, re, subprocess, tempfile, uuid
from pathlib import Path
from flask import Blueprint, request, jsonify, send_file, render_template, current_app
from docs import ROOT, purge, path_of, write_dest
from pdftools import fitz, stem, _soffice

bp = Blueprint("off", __name__)
KINDS = {"word": (".doc", ".docx", ".odt", ".rtf", ".txt"), "slides": (".ppt", ".pptx", ".odp"), "sheet": (".xls", ".xlsx", ".ods", ".csv")}


def convert(name, b, target):
    so = _soffice()
    if not so: raise ValueError("LibreOffice not found. Install it free from libreoffice.org, then retry.")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td, "in" + os.path.splitext(name)[1].lower()); src.write_bytes(b)
        subprocess.run([so, "--headless", f"-env:UserInstallation={Path(td, 'lo').as_uri()}", "--convert-to", target, "--outdir", td, str(src)], capture_output=True, timeout=300)
        out = Path(td, "in." + target.split(":")[0])
        if not out.exists(): raise ValueError(f"Could not convert {name}")
        return out.read_bytes()


def cell(v):
    if v is None: return ""
    s = v.isoformat() if hasattr(v, "isoformat") else str(v)
    return s if len(s) < 41 else s[:40] + "…"


@bp.get("/doc-studio")
def page(): return render_template("docstudio.html", version=current_app.config["VERSION"])


@bp.post("/api/office/open")
def office_open():
    f = request.files.get("file")
    if not f: return jsonify(error="No file"), 400
    name = f.filename or "file"; ext = os.path.splitext(name)[1].lower(); kind = next((k for k, v in KINDS.items() if ext in v), None)
    if not kind: return jsonify(error="Supported: Word (.docx .doc .odt .rtf .txt), PowerPoint (.pptx .ppt .odp), Excel (.xlsx .xls .ods .csv)"), 400
    data, note = f.read(), ""
    try:
        if kind == "slides" and ext != ".pptx": data, ext, note = convert(name, data, "pptx"), ".pptx", "Converted to .pptx so slides can be reordered natively."
        if kind == "sheet" and ext != ".xlsx": data, ext, note = convert(name, data, "xlsx"), ".xlsx", "Converted to .xlsx so sheets can be reordered natively."
        pdf = convert("in" + ext, data, "pdf"); d = fitz.open(stream=pdf, filetype="pdf")
    except Exception as e: return jsonify(error=str(e)), 400
    purge(); tok = uuid.uuid4().hex; base = ROOT / tok; base.mkdir()
    (base / "doc.pdf").write_bytes(pdf); (base / ("orig" + ext)).write_bytes(data); (base / "name.txt").write_text(name, encoding="utf-8")
    meta = dict(token=tok, kind=kind, name=name, note=note, pages=[[round(p.rect.width, 2), round(p.rect.height, 2), p.rotation] for p in d])
    try:
        if kind == "slides":
            from pptx import Presentation
            prs = Presentation(io.BytesIO(data)); sl, pm = [], 0
            for i, s in enumerate(prs.slides):
                hid = s._element.get("show") == "0"; t = ""
                try: t = s.shapes.title.text if s.shapes.title is not None else ""
                except Exception: pass
                if not t.strip():
                    for sh in s.shapes:
                        if sh.has_text_frame and sh.text_frame.text.strip(): t = sh.text_frame.text; break
                sl.append(dict(idx=i, title=t.strip()[:80], hidden=hid, page=None if hid else pm)); pm += 0 if hid else 1
            meta["slides"] = sl
            if pm != len(d): meta["note"] += " Slide thumbnails may not line up exactly (renderer produced a different page count)."
        elif kind == "sheet":
            import zipfile
            from openpyxl import load_workbook
            z = zipfile.ZipFile(io.BytesIO(data)).namelist(); meta["warn"] = ("Charts" if any(n.startswith("xl/charts/") for n in z) else "") + (" and images" if any(n.startswith("xl/media/") for n in z) else "")
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True); sh = []
            for i, ws in enumerate(wb.worksheets):
                rows = [[cell(v) for v in r] for r in ws.iter_rows(min_row=1, max_row=15, max_col=10, values_only=True)]
                w = max((i + 1 for r in rows for i, v in enumerate(r) if v != ""), default=0); rows = [r[:w] for r in rows]
                sh.append(dict(src=i, name=ws.title, hidden=ws.sheet_state != "visible", rows=ws.max_row or 0, cols=ws.max_column or 0, preview=rows))
            meta["sheets"] = sh
        elif ext == ".docx":
            from docx import Document
            doc = Document(io.BytesIO(data)); meta["outline"] = [dict(level=int(p.style.name.split()[-1]) if p.style.name.split()[-1].isdigit() else 1, text=p.text.strip()[:90]) for p in doc.paragraphs if p.style is not None and (p.style.name.startswith("Heading") or p.style.name == "Title") and p.text.strip()]
            meta["words"] = sum(len(p.text.split()) for p in doc.paragraphs)
    except Exception as e: meta["note"] += f" Preview details unavailable: {e}"
    return jsonify(meta)


@bp.get("/api/office/<tok>/pdf")
def office_pdf(tok):
    p = path_of(tok); nm = (p.parent / "name.txt").read_text(encoding="utf-8")
    return send_file(p, as_attachment=True, download_name=stem(nm) + ".pdf", mimetype="application/pdf")


@bp.post("/api/office/<tok>/save")
def office_save(tok):
    base = path_of(tok).parent; orig = next((x for x in base.glob("orig.*")), None); j = request.get_json(force=True); nm = (base / "name.txt").read_text(encoding="utf-8")
    if not orig: return jsonify(error="Original file missing"), 404
    try:
        if orig.suffix == ".pptx":
            from pptx import Presentation
            prs = Presentation(str(orig)); lst = prs.slides._sldIdLst; items = list(lst); order = [int(i) for i in j.get("order", [])]
            if not order or len(set(order)) != len(order) or any(i < 0 or i >= len(items) for i in order): raise ValueError("Invalid slide order (keep at least one slide, no duplicates)")
            for el in items: lst.remove(el)
            for i, el in enumerate(items):
                if i not in order: prs.part.drop_rel(el.rId)
            for i in order: lst.append(items[i])
            buf = io.BytesIO(); prs.save(buf); out, fn = buf.getvalue(), stem(nm) + "_reordered.pptx"
        elif orig.suffix == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(str(orig)); sheets = list(wb._sheets); spec = j.get("sheets") or []
            if not spec: raise ValueError("Keep at least one sheet")
            names = [re.sub(r"[\\/*?:\[\]]", "_", (s.get("name") or "").strip())[:31] or sheets[int(s["src"])].title for s in spec]
            if len({n.lower() for n in names}) != len(names): raise ValueError("Sheet names must be unique")
            if all(s.get("hidden") for s in spec): raise ValueError("At least one sheet must stay visible")
            new = [sheets[int(s["src"])] for s in spec]
            for k, ws in enumerate(new): ws.title = f"__tmp{k}"
            for k, (ws, s) in enumerate(zip(new, spec)): ws.title = names[k]; ws.sheet_state = "hidden" if s.get("hidden") else "visible"
            for ws in sheets:
                if ws not in new: wb.remove(ws)
            wb._sheets = new; wb.active = next(i for i, s in enumerate(spec) if not s.get("hidden"))
            buf = io.BytesIO(); wb.save(buf); out, fn = buf.getvalue(), stem(nm) + "_organized.xlsx"
        else: raise ValueError("Native reordering is for PowerPoint and Excel. Use the PDF editor for Word pages.")
    except Exception as e: return jsonify(error=str(e)), 400
    if (j.get("dest") or "").strip(): return write_dest(j["dest"], fn, out)
    return send_file(io.BytesIO(out), as_attachment=True, download_name=fn)
