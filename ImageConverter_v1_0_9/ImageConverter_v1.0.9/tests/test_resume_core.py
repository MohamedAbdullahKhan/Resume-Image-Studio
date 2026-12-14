"""Resume Studio: CRUD, versions, assets, security, templates (no LibreOffice needed)."""
import io, json
import pytest
from PIL import Image
from resume import schemas as S, security as sec, templates as T, renderers as RD, repository as R


def mk(api, title="T", name="Jane Doe", tpl="ats_classic"):
    r = api.post("/api/resume/create", {"title": title, "name": name, "template_id": tpl}); assert r.status_code == 201; return r.get_json()["id"]


def png(color="red", size=(200, 200)):
    b = io.BytesIO(); Image.new("RGB", size, color).save(b, "PNG"); return b.getvalue()


def test_pages_and_schema(api):
    for u in ("/resume", "/resume/templates", "/resume/import"): assert api.get(u).status_code == 200, u
    s = api.get("/api/resume/schema").get_json(); assert "experience" in s["fields"] and s["score_model"]["weights"]["keywords"] == 40
    t = api.get("/api/resume/templates").get_json()["templates"]; assert len(t) == 24 and len({x["id"] for x in t}) == 24


def test_home_has_resume_studio(api):
    html = api.get("/").get_data(as_text=True); assert "tools.html" in html or "Tools" in html
    assert 'href:"/resume"' in open("templates/tools.html", encoding="utf-8").read()


def test_crud_versions_duplicate_delete(api):
    rid = mk(api, "First", "Jane Doe"); r = api.get(f"/api/resume/{rid}").get_json(); assert r["content"]["profile"]["full_name"] == "Jane Doe" and r["version"] == 1
    c = r["content"]; c["summary"] = "Hello"; c["experience"] = [{"title": "Engineer", "company": "Acme", "start": "2020-01", "current": True}, {"title": "Dev", "company": "Beta", "start": "2018-01", "end": "2019-12"}]
    assert api.put(f"/api/resume/{rid}", {"content": c}).status_code == 200            # autosave
    assert api.get(f"/api/resume/{rid}").get_json()["version"] == 1
    assert api.put(f"/api/resume/{rid}", {"content": c, "snapshot": True, "note": "milestone"}).status_code == 200
    assert api.get(f"/api/resume/{rid}").get_json()["version"] == 2
    vs = api.get(f"/api/resume/{rid}/versions").get_json()["versions"]; assert [v["version_number"] for v in vs] == [2, 1] and vs[0]["is_head"] and vs[1]["change_note"] == "milestone" and vs[1]["frozen"] == 1
    c["summary"] = "Changed"; api.put(f"/api/resume/{rid}", {"content": c})                     # autosave edits only the working draft...
    v1 = [v for v in api.get(f"/api/resume/{rid}/versions").get_json()["versions"] if v["version_number"] == 1][0]
    assert R.get_resume(rid)["content"]["summary"] == "Changed"; import json as _j
    with R.conn() as cc: assert _j.loads(cc.execute("SELECT content_json FROM resume_versions WHERE id=?", (v1["id"],)).fetchone()[0])["summary"] == "Hello"   # ...never a frozen snapshot
    assert api.post(f"/api/resume/{rid}/versions/{v1['id']}/restore", {}).status_code == 200
    r2 = api.get(f"/api/resume/{rid}").get_json(); assert r2["content"]["summary"] == "Hello" and r2["version"] == 3
    assert any(v["change_note"] == "Auto-saved before restore" for v in api.get(f"/api/resume/{rid}/versions").get_json()["versions"])   # the 'Changed' draft is not lost
    d = api.post(f"/api/resume/{rid}/duplicate", {}).get_json()["id"]; assert d != rid and api.get(f"/api/resume/{d}").get_json()["title"].endswith("(copy)")
    assert len(api.get("/api/resume/list?q=first").get_json()["resumes"]) >= 2 and api.get("/api/resume/list?q=zzzzzz").get_json()["resumes"] == []
    assert api.put(f"/api/resume/{rid}", {"title": "Renamed"}).status_code == 200 and api.get(f"/api/resume/{rid}").get_json()["title"] == "Renamed"
    assert api.delete(f"/api/resume/{d}").status_code == 200 and api.get(f"/api/resume/{d}").status_code == 404


def test_repeatable_sections_and_custom(api):
    rid = mk(api); c = api.get(f"/api/resume/{rid}").get_json()["content"]
    c["experience"] = [{"title": f"Job {i}", "company": f"Co {i}", "bullets": ["a", "b"], "tech": ["Python", "SQL"]} for i in range(5)]
    c["education"] = [{"degree": "BSc", "institution": "U1"}, {"degree": "MSc", "institution": "U2"}]
    c["certifications"] = [{"name": "CCNP", "issuer": "Cisco", "no_expiry": True}, {"name": "AWS SAA", "issuer": "AWS"}]
    c["projects"] = [{"title": "P1", "repos": ["https://github.com/a/b", "javascript:alert(1)"]}, {"title": "P2"}]
    c["achievements"] = [{"title": "Award", "result": "+30%"}]; c["skills"] = [{"name": "Python", "category": "Programming languages", "years": 5}, {"name": "Leadership", "category": "Soft skills"}]
    c["custom_sections"] = [{"id": "cs_aaaaaaaaaa", "kind": "references", "title": "References", "items": [{"title": "Ref"}]}, {"id": "cs_bbbbbbbbbb", "kind": "custom", "title": "Hobbies", "items": [{"title": "Chess"}]}]
    out = api.put(f"/api/resume/{rid}", {"content": c}).get_json()["content"]
    assert [len(out[k]) for k in ("experience", "education", "certifications", "projects", "skills")] == [5, 2, 2, 2, 2]
    assert out["projects"][0]["repos"] == ["https://github.com/a/b"]                       # javascript: URL removed
    assert "cs_aaaaaaaaaa" in out["layout"]["hidden"] and "cs_bbbbbbbbbb" not in out["layout"]["hidden"]   # references hidden by default
    c2 = json.loads(json.dumps(out)); c2["layout"]["order"] = ["projects", "experience"] + [x for x in c2["layout"]["order"] if x not in ("projects", "experience")]; c2["layout"]["follow_template"] = False
    assert api.put(f"/api/resume/{rid}", {"content": c2}).get_json()["content"]["layout"]["order"][0] == "projects"


def test_csrf_and_origin_guards(api):
    assert api.raw.post("/api/resume/create", json={"title": "x"}).status_code == 403                    # no client header
    assert api.raw.post("/api/resume/create", json={"title": "x"}, headers={**{"X-Resume-Client": "1"}, "Origin": "http://evil.example"}).status_code == 403   # existing Origin guard
    assert api.raw.get("/resume", headers={"Host": "evil.example"}).status_code == 403
    assert api.get("/api/resume/not-an-id").status_code == 404 and api.get("/resume/../etc/passwd/edit").status_code == 404
    assert api.post("/api/resume/create", None, data="notjson", content_type="application/json").status_code == 400


def test_template_registry_is_distinct_and_all_render(api):
    ids = [t["id"] for t in T.TEMPLATES]; assert len(ids) == 24
    sig = {(t["layout"], t["font"], t["hfont"], t["head_style"], t["align"], t["name_size"], tuple(t["order"][:3])) for t in T.TEMPLATES}; assert len(sig) == 24
    for t in T.TEMPLATES:
        h = api.get(f"/resume/template-preview/{t['id']}").get_data(as_text=True); assert "Alex Morgan" in h and "<script" not in h
    assert api.get("/resume/template-preview/nope").status_code == 404
    assert {t["ats"] for t in T.TEMPLATES} == {"low", "medium", "high"}


def test_xss_is_escaped_in_preview(api):
    rid = mk(api, name="<script>alert(1)</script>"); c = api.get(f"/api/resume/{rid}").get_json()["content"]
    c["summary"] = "<img src=x onerror=alert(1)> **bold** *it*"; c["experience"] = [{"title": "<b>x</b>", "company": "A&B"}]; c["profile"]["links"][0]["url"] = "https://a.com/\"onmouseover=\"x"
    api.put(f"/api/resume/{rid}", {"content": c}); h = api.post(f"/api/resume/{rid}/preview", {}).get_json()["html"]
    assert "<script>alert" not in h and "<img src=x" not in h and "&lt;script&gt;" in h and "<strong>bold</strong>" in h and "<em>it</em>" in h and 'onmouseover="x' not in h
    r = api.raw.get("/resume/" + rid + "/edit"); assert "script-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["X-Content-Type-Options"] == "nosniff"


def test_assets_upload_validation_and_cleanup(api):
    rid = mk(api); ok = api.upload(f"/api/resume/{rid}/assets", "me.png", png()); assert ok.status_code == 201; aid = ok.get_json()["asset_id"]
    assert api.get(f"/api/resume/{rid}/assets/{aid}").mimetype == "image/jpeg"
    jp = io.BytesIO(); Image.new("RGB", (50, 50), "blue").save(jp, "JPEG"); assert api.upload(f"/api/resume/{rid}/assets", "a.jpg", jp.getvalue()).status_code == 201
    import pillow_heif; hb = io.BytesIO(); Image.new("RGB", (60, 60), "green").save(hb, "HEIF"); assert api.upload(f"/api/resume/{rid}/assets", "a.heic", hb.getvalue()).status_code == 201
    bad = [("evil.exe", b"MZ\x90\x00"), ("x.jpg", png()), ("x.png", b"notanimage" * 10), ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * (9 * 1024 * 1024)), ("empty.png", b""), ("x.svg", b"<svg onload=alert(1)>"), ("../../etc/passwd.png", b"x"), ("a.php.png", b"<?php ?>")]
    for n, d in bad: r = api.upload(f"/api/resume/{rid}/assets", n, d); assert r.status_code in (400, 413), (n, r.status_code)
    assert api.upload(f"/api/resume/{rid}/assets", "d.pdf", b"%PDF-1.4 x", kind="attachment").status_code in (201, 400)
    c = api.get(f"/api/resume/{rid}").get_json()["content"]; c["profile"]["photo"] = {"asset_id": aid, "zoom": 2, "x": 10, "y": -10, "shape": "circle"}; c["profile"]["links"][0].update(url="https://linkedin.com/in/x", qr=True)
    saved = api.put(f"/api/resume/{rid}", {"content": c}).get_json()["content"]; assert saved["profile"]["photo"]["asset_id"] == aid
    c["profile"]["photo"]["asset_id"] = "0" * 32; assert api.put(f"/api/resume/{rid}", {"content": c}).get_json()["content"]["profile"]["photo"] is None     # foreign/unknown asset dropped
    saved["preferences"].update(template_id="graduate", photo_enabled=True, qr_enabled=True); api.put(f"/api/resume/{rid}", {"content": saved})
    h = api.post(f"/api/resume/{rid}/preview", {}).get_json()["html"]; assert 'class="photo circle' in h and "QR code for LinkedIn" in h
    d = api.post(f"/api/resume/{rid}/duplicate", {}).get_json()["id"]; dc = api.get(f"/api/resume/{d}").get_json()["content"]; na = dc["profile"]["photo"]["asset_id"]; assert na != aid and api.get(f"/api/resume/{d}/assets/{na}").status_code == 200
    assert api.delete(f"/api/resume/{rid}/assets/{aid}").status_code == 200 and api.get(f"/api/resume/{rid}/assets/{aid}").status_code == 404 and api.get(f"/api/resume/{d}/assets/{na}").status_code == 200
    api.delete(f"/api/resume/{d}"); assert not (R.uploads_dir() / d).exists()                  # files removed with the resume


def test_crop_image_math():
    im = Image.new("RGB", (400, 200), "white"); b = io.BytesIO(); im.save(b, "PNG")
    sq = Image.open(io.BytesIO(RD.crop_image(b.getvalue(), {"shape": "square", "zoom": 1}))); assert sq.size == (420, 420)
    po = Image.open(io.BytesIO(RD.crop_image(b.getvalue(), {"shape": "portrait", "zoom": 2, "x": 100, "y": 0}))); assert po.size == (420, 560)
    ci = Image.open(io.BytesIO(RD.crop_image(b.getvalue(), {"shape": "circle"}))); assert ci.mode == "RGBA" and ci.getpixel((0, 0))[3] == 0


def test_security_helpers():
    assert sec.valid_url("https://example.com/a?b=1") and not sec.valid_url("javascript:alert(1)") and not sec.valid_url("http://a b.com") and not sec.valid_url("https://x")
    with pytest.raises(sec.UploadError): sec.safe_join("/tmp/base", "..", "x")
    import zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z: z.writestr("../evil.txt", "x"); z.writestr("word/document.xml", "<x/>")
    with pytest.raises(sec.UploadError): sec.zip_check(b.getvalue())
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z: z.writestr("word/document.xml", b"0" * 5_000_000)
    with pytest.raises(sec.UploadError): sec.zip_check(b.getvalue())
    with pytest.raises(sec.UploadError): sec.check_upload("a.docx", b"PK\x03\x04junk", {"docx"})


def test_db_integrity_and_purge(api):
    assert R.integrity() == "ok"; mk(api, "ToPurge")
    assert api.post("/api/resume/purge", {"confirm": "nope"}).status_code == 400
    assert api.post("/api/resume/purge", {"confirm": "DELETE ALL"}).status_code == 200 and api.get("/api/resume/list").get_json()["resumes"] == [] and R.integrity() == "ok"


def test_unexpected_error_does_not_leak(api, caplog, monkeypatch):
    import resume.service as V
    rid = mk(api, name="SECRET PERSON NAME"); monkeypatch.setattr(V, "preview_html", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom SECRET PERSON NAME")))
    with caplog.at_level("ERROR"):
        r = api.post(f"/api/resume/{rid}/preview", {})
    assert r.status_code == 500 and "SECRET" not in r.get_data(as_text=True) and "SECRET" not in caplog.text
