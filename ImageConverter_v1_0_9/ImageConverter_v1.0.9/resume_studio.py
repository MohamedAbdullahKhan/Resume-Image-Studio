"""Resume Studio blueprint (thin). Domain logic lives in the resume/ package."""
import json, re
from flask import Blueprint, Response, abort, jsonify, make_response, render_template, request, send_file, current_app
from resume import repository as R, schemas as S, scoring as SC, security as sec, service as V, templates as TPL

bp = Blueprint("resume", __name__)
MAX_JSON = 1_500_000
CSP = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-src 'self' about:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
_ready = {"v": False}


@bp.before_request
def _gate():
    if not _ready["v"]: V.init(); _ready["v"] = True
    if request.path.startswith("/api/resume") and request.method in ("POST", "PUT", "DELETE", "PATCH") and request.headers.get("X-Resume-Client") != "1":
        return jsonify(error="Missing client header", code="csrf"), 403
    if request.content_length and request.content_length > 25 * 1024 * 1024: return jsonify(error="Request too large", code="too_large"), 413


@bp.after_request
def _headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"; resp.headers["Referrer-Policy"] = "no-referrer"
    if resp.mimetype in ("text/html",): resp.headers["Content-Security-Policy"] = CSP
    return resp


@bp.errorhandler(Exception)
def _unexpected(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException): return e
    current_app.logger.error("resume_studio error type=%s path=%s", type(e).__name__, request.path)   # never log payloads or resume content
    return jsonify(error="Something went wrong while processing this request.", code="server_error"), 500


@bp.errorhandler(V.ServiceError)
def _svc(e): return jsonify(error=str(e), code=e.code), e.status


def body():
    if request.content_length and request.content_length > MAX_JSON: raise V.ServiceError("Payload too large", 413, "too_large")
    j = request.get_json(silent=True)
    if not isinstance(j, dict): raise V.ServiceError("Expected a JSON object", 400, "bad_json")
    return j


def rid_ok(rid):
    if not R.valid_id(rid): raise V.ServiceError("Resume not found", 404, "not_found")
    return rid


def page(name, **kw): return render_template(f"resume_studio/{name}.html", version=current_app.config["VERSION"], **kw)


# ------------------------------------------------------------------ pages
@bp.get("/resume")
def p_dashboard(): return page("dashboard")
@bp.get("/resume/templates")
def p_templates(): return page("templates", templates=[TPL.public(t) for t in TPL.TEMPLATES])
@bp.get("/resume/import")
def p_import(): return page("import")
@bp.get("/resume/<rid>/edit")
def p_edit(rid): rid_ok(rid); V.get_or_404(rid); return page("editor", rid=rid)
@bp.get("/resume/<rid>/preview")
def p_preview(rid): rid_ok(rid); V.get_or_404(rid); return page("preview", rid=rid)
@bp.get("/resume/<rid>/score")
def p_score(rid): rid_ok(rid); V.get_or_404(rid); return page("score", rid=rid)


@bp.get("/resume/template-preview/<tid>")
def p_template_preview(tid):
    if tid not in TPL.BY_ID: abort(404)
    return Response(V.template_sample_html(tid), mimetype="text/html")


# ------------------------------------------------------------------ API: resumes
@bp.get("/api/resume/schema")
def a_schema():
    return jsonify(fields={k: [{"key": f[0], "label": f[1], "type": f[2], "options": f[3]} for f in v] for k, v in S.FIELDS.items()}, profile_fields=[{"key": f[0], "label": f[1], "type": f[2]} for f in S.PROFILE_FIELDS],
                   custom_kinds=S.CUSTOM_KINDS, section_titles=S.SECTION_TITLES, std_sections=S.STD_SECTIONS, fonts=[f for f in S.FONTS if f], skill_fields={k: {"label": v[0], "categories": v[1]} for k, v in S.SKILL_FIELDS.items()}, footer_align=S.FOOTER_ALIGN, page_sizes=S.PAGE_SIZES, shapes=S.SHAPES, score_model={"version": SC.MODEL["version"], "weights": SC.MODEL["weights"], "disclaimer": SC.MODEL["disclaimer"]})


@bp.get("/api/resume/list")
def a_list(): return jsonify(resumes=R.list_resumes((request.args.get("q") or "")[:80], request.args.get("sort", "updated"), request.args.get("template", "")[:40]))


@bp.post("/api/resume/create")
def a_create():
    j = body(); rid = V.create((j.get("title") or "")[:120], j.get("template_id", "ats_classic"), (j.get("name") or "")[:120]); return jsonify(id=rid), 201


@bp.get("/api/resume/templates")
def a_templates(): return jsonify(templates=[TPL.public(t) for t in TPL.TEMPLATES])


@bp.get("/api/resume/<rid>")
def a_get(rid):
    r = V.get_or_404(rid_ok(rid)); return jsonify(id=rid, title=r["title"], version=r["version_number"], updated_at=r["updated_at"], content=r["content"], last_pages=r["last_pages"])


@bp.put("/api/resume/<rid>")
def a_put(rid):
    j = body(); rid_ok(rid)
    if isinstance(j.get("title"), str) and j["title"].strip(): R.rename(rid, j["title"].strip())
    if "content" not in j: return jsonify(ok=True)
    out = V.save(rid, j["content"], bool(j.get("snapshot")), str(j.get("note") or "")[:120]); return jsonify(ok=True, updated_at=out["updated_at"], warnings=out["warnings"], content=out["content"])


@bp.post("/api/resume/<rid>/duplicate")
def a_dup(rid):
    V.get_or_404(rid_ok(rid)); nid = R.duplicate(rid, (request.get_json(silent=True) or {}).get("title")); return jsonify(id=nid), 201


@bp.delete("/api/resume/<rid>")
def a_delete(rid): V.get_or_404(rid_ok(rid)); R.delete_resume(rid); return jsonify(ok=True)


@bp.get("/api/resume/<rid>/versions")
def a_versions(rid): V.get_or_404(rid_ok(rid)); return jsonify(versions=R.versions(rid))


@bp.post("/api/resume/<rid>/versions/<int:vid>/restore")
def a_restore(rid, vid):
    V.get_or_404(rid_ok(rid)); n = R.restore(rid, vid)
    if not n: raise V.ServiceError("Version not found", 404, "not_found")
    return jsonify(ok=True, version=n)


# ------------------------------------------------------------------ assets
@bp.post("/api/resume/<rid>/assets")
def a_asset_add(rid):
    rid_ok(rid); f = request.files.get("file")
    if not f: raise V.ServiceError("No file received", 400)
    kind = request.form.get("kind", "image"); kind = kind if kind in ("image", "attachment") else "image"
    return jsonify(V.add_asset(rid, f.filename or "file", f.read(), kind)), 201


@bp.get("/api/resume/<rid>/assets/<aid>")
def a_asset_get(rid, aid):
    rid_ok(rid)
    if not R.valid_id(aid): abort(404)
    a = R.get_asset(rid, aid)
    if not a: abort(404)
    p = sec.safe_join(R.uploads_dir(), rid, a["stored_name"])
    if not p.exists(): abort(404)
    inline = a["mime_type"] in ("image/jpeg", "image/png", "application/pdf")
    return send_file(p, mimetype=a["mime_type"], as_attachment=not inline, download_name=a["original_name"] or "file", max_age=3600)


@bp.delete("/api/resume/<rid>/assets/<aid>")
def a_asset_del(rid, aid):
    rid_ok(rid)
    if not R.valid_id(aid) or not R.delete_asset(rid, aid): raise V.ServiceError("Asset not found", 404, "not_found")
    return jsonify(ok=True)


# ------------------------------------------------------------------ import
@bp.post("/api/resume/import")
def a_import():
    f = request.files.get("file")
    if not f: raise V.ServiceError("No file received", 400)
    res = V.import_stage(f.filename or "resume", f.read(), request.form.get("ocr") == "1")
    return jsonify(res)


@bp.post("/api/resume/import/commit")
def a_import_commit(): rid = V.import_commit(body()); return jsonify(id=rid), 201


@bp.post("/api/resume/analyze-file")
def a_analyze_file():
    f = request.files.get("file")
    if not f: raise V.ServiceError("No file received", 400)
    try: return jsonify(V.analyze_upload(f.filename or "x", f.read()))
    except sec.UploadError as e: raise V.ServiceError(str(e), 400, "upload_rejected")


# ------------------------------------------------------------------ preview / export / ATS
@bp.post("/api/resume/<rid>/preview")
def a_preview(rid):
    j = request.get_json(silent=True) or {}; rid_ok(rid)
    html, (risk, notes) = V.preview_html(rid, j.get("content"), j.get("overrides"))
    return jsonify(html=html, ats_risk=risk, ats_notes=notes)


@bp.post("/api/resume/preview-draft")
def a_preview_draft():
    j = body(); html, (risk, notes) = V.draft_html(j.get("content"), j.get("overrides")); return jsonify(html=html, ats_risk=risk, ats_notes=notes)


@bp.post("/api/resume/<rid>/render/exact")
def a_exact(rid): j = request.get_json(silent=True) or {}; return jsonify(V.exact_preview(rid_ok(rid), j.get("content"), j.get("overrides")))


@bp.get("/api/resume/preview/<h>/<int:n>.png")
def a_prev_png(h, n): return Response(V.preview_page(h, n, int(request.args.get("dpi", 90))), mimetype="image/png", headers={"Cache-Control": "max-age=300"})


@bp.post("/api/resume/<rid>/export")
def a_export(rid):
    j = body(); res = V.export(rid_ok(rid), j); d = (j.get("dest") or "").strip()
    if d:
        from docs import write_dest
        saved = []
        for x in res["exports"]:
            p, e = V.export_file(x["export_id"]); r = write_dest(d, e["filename"], p.read_bytes())
            if r[1] != 200 if isinstance(r, tuple) else False: return r
            saved += r.get_json()["saved"]
        res["saved"] = saved
    return jsonify(res)


@bp.get("/api/resume/exports/<eid>")
def a_export_dl(eid):
    p, e = V.export_file(eid); mt = {"pdf": "application/pdf", "txt": "text/plain; charset=utf-8", "md": "text/markdown; charset=utf-8"}.get(e["fmt"], "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    return send_file(p, mimetype=mt, as_attachment=True, download_name=e["filename"])


@bp.get("/api/resume/<rid>/export-history")
def a_export_hist(rid): V.get_or_404(rid_ok(rid)); return jsonify(exports=R.export_history(rid))


@bp.post("/api/resume/<rid>/score/readability")
def a_s_read(rid): j = request.get_json(silent=True) or {}; return jsonify(V.readability(rid_ok(rid), j.get("content")))


@bp.post("/api/resume/<rid>/score/job-match")
def a_s_job(rid): return jsonify(V.job_match(rid_ok(rid), body()))


@bp.get("/api/resume/<rid>/score/latest")
def a_s_latest(rid):
    V.get_or_404(rid_ok(rid)); out = {}
    for k in ("readability", "job_match"):
        s = R.latest_score(rid, k); out[k] = {"report": s["report"], "created_at": s["created_at"], "history": R.score_history(rid, k, 10)} if s else None
    return jsonify(out)


@bp.post("/api/resume/purge")
def a_purge():
    if body().get("confirm") != "DELETE ALL": raise V.ServiceError('Type "DELETE ALL" to confirm', 400)
    R.purge_all(); return jsonify(ok=True)
