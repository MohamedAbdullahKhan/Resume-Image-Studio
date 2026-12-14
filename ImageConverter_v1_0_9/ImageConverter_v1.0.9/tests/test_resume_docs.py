"""Resume Studio: real PDF/DOCX output, import, ATS scoring (needs LibreOffice for export tests)."""
import io, json, re
import fitz, pytest
from docx import Document
from conftest import needs_lo
from resume import parsers as P, schemas as S, templates as T, scoring as SC, importers as IM


def mk(api, tpl="ats_classic", sample=True):
    rid = api.post("/api/resume/create", {"title": "Doc test", "name": "Alex Morgan", "template_id": tpl}).get_json()["id"]
    if sample:
        c = S.sample_resume(tpl); c["preferences"]["template_id"] = tpl; assert api.put(f"/api/resume/{rid}", {"content": c}).status_code == 200
    return rid


@needs_lo
@pytest.mark.parametrize("tpl", [t["id"] for t in T.TEMPLATES])
def test_every_template_exports_valid_pdf_and_docx(api, tpl):
    rid = mk(api, tpl); r = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf", "docx"], "page_size": "A4"}); assert r.status_code == 200, r.get_data(as_text=True)
    j = r.get_json(); by = {x["format"]: x for x in j["exports"]}; assert set(by) == {"pdf", "docx"} and j["template"] == tpl
    pdf = api.get(by["pdf"]["download_url"]).data; d = fitz.open(stream=pdf, filetype="pdf"); n = len(d); assert n >= 1 and by["pdf"]["pages"] == n
    for i, p in enumerate(d, 1):
        t = p.get_text(); assert re.search(rf"Page\s*{i}\s*of\s*{n}", t), f"footer page numbers wrong on page {i}"; assert "Morgan" in t                       # candidate name + correct numbering on EVERY page
        words = p.get_text("words"); foot = [w for w in words if w[4] == "Page"]; assert foot and foot[-1][1] > p.rect.height * 0.80, "footer not at the bottom"   # footer placement
    allt = "\n".join(p.get_text() for p in d); assert len(allt.strip()) > 600 and any(P.canon_heading(l) == "experience" for l in allt.splitlines()) and any(P.canon_heading(l) == "education" for l in allt.splitlines())   # selectable text + standard sections
    assert all(len(p.get_text().strip()) > 40 for p in d), "blank page"; assert "Northwind Systems" in allt and "CCNP" in allt and "Network Automation Toolkit" in allt
    assert d[0].rect.width == pytest.approx(595, abs=2) and by["pdf"]["validation"]["footer_all_pages"] is True
    dx = Document(io.BytesIO(api.get(by["docx"]["download_url"]).data)); txt = "\n".join(p.text for p in dx.paragraphs) + "\n" + "\n".join(c.text for tb in dx.tables for row in tb.rows for c in row.cells)
    assert "Alex Morgan" in txt.title() and "Northwind" in txt and by["docx"]["validation"]["footer_has_page_fields"] and by["docx"]["validation"]["hyperlinks"] >= 1 and by["docx"]["validation"]["page_size_ok"]
    assert len(dx.paragraphs) + sum(len(c.paragraphs) for tb in dx.tables for row in tb.rows for c in row.cells) > 15      # editable, real paragraphs (not an image)


@needs_lo
def test_letter_size_footer_and_hyperlinks_and_options(api):
    rid = mk(api, "ats_modern"); j = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf"], "page_size": "Letter", "footer": {"candidate_name": False, "page_number": True}}).get_json()
    d = fitz.open(stream=api.get(j["exports"][0]["download_url"]).data, filetype="pdf"); assert d[0].rect.width == pytest.approx(612, abs=2) and d[0].rect.height == pytest.approx(792, abs=2)
    t = d[0].get_text(); assert re.search(r"Page\s*1\s*of\s*\d", t) and "Alex Morgan |" not in t
    assert sum(len(p.get_links()) for p in d) >= 2                      # real hyperlinks (email, LinkedIn...) survive in the PDF
    j2 = api.post(f"/api/resume/{rid}/export", {"formats": ["docx"], "footer": {"candidate_name": False, "page_number": False}}).get_json(); assert j2["exports"][0]["validation"]["footer_has_page_fields"] is None
    assert api.post(f"/api/resume/{rid}/export", {"formats": ["docx", "pdf"], "filename": "../../evil name"}).get_json()["exports"][0]["filename"].startswith("evil_name")
    assert api.get("/api/resume/exports/" + "0" * 32).status_code == 404 and api.get("/api/resume/exports/zz").status_code == 404
    j3 = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf"], "dest": "/tmp/rs_export_dest"}).get_json(); j4 = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf"], "dest": "/tmp/rs_export_dest"}).get_json()
    assert j3["saved"][0] != j4["saved"][0]                              # never overwrites


@needs_lo
def test_photo_logo_qr_in_real_outputs(api):
    from PIL import Image
    rid = mk(api, "professional_sidebar"); buf = io.BytesIO(); Image.new("RGB", (300, 400), "teal").save(buf, "PNG")
    a = api.upload(f"/api/resume/{rid}/assets", "p.png", buf.getvalue()).get_json()["asset_id"]; lg = api.upload(f"/api/resume/{rid}/assets", "l.png", buf.getvalue()).get_json()["asset_id"]
    c = api.get(f"/api/resume/{rid}").get_json()["content"]; c["profile"]["photo"] = {"asset_id": a, "zoom": 1.5, "x": 0, "y": 0, "shape": "circle"}; c["experience"][0]["logo"] = {"asset_id": lg, "zoom": 1, "x": 0, "y": 0, "shape": "square"}
    c["preferences"].update(photo_enabled=True, qr_enabled=True, logos_enabled=True); api.put(f"/api/resume/{rid}", {"content": c})
    j = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf", "docx"]}).get_json(); by = {x["format"]: x for x in j["exports"]}
    assert by["pdf"]["validation"]["images"] >= 3 and by["docx"]["validation"]["images"] >= 3                     # photo + logo + QR really placed
    off = api.post(f"/api/resume/{rid}/export", {"formats": ["docx"], "include_photo": False, "include_qr": False}).get_json()["exports"][0]["validation"]["images"]; assert off < by["docx"]["validation"]["images"]
    assert j["ats_risk"] == "high"


@needs_lo
def test_exact_preview_endpoint(api):
    rid = mk(api, "ats_executive"); j = api.post(f"/api/resume/{rid}/render/exact", {}).get_json(); assert j["pages"] >= 1 and j["validation"]["footer_all_pages"]
    png = api.get(f"/api/resume/preview/{j['hash']}/0.png?dpi=60"); assert png.mimetype == "image/png" and png.data[:4] == b"\x89PNG"
    assert api.get(f"/api/resume/preview/{j['hash']}/99.png").status_code == 404 and api.get("/api/resume/preview/../../x/0.png").status_code == 404


@needs_lo
def test_import_docx_pdf_txt_and_commit(api):
    rid = mk(api, "ats_classic"); ex = {x["format"]: x for x in api.post(f"/api/resume/{rid}/export", {"formats": ["pdf", "docx"]}).get_json()["exports"]}
    docx, pdf = api.get(ex["docx"]["download_url"]).data, api.get(ex["pdf"]["download_url"]).data; txt = fitz.open(stream=pdf, filetype="pdf")[0].get_text().encode()
    for name, data, src in (("r.docx", docx, "docx"), ("r.pdf", pdf, "pdf"), ("r.txt", txt, "txt")):
        j = api.upload("/api/resume/import", name, data).get_json(); assert j["source"] == src and not j["scanned"]; p = j["resume"]["profile"]
        assert p["full_name"] == "Alex Morgan" and p["email"] == "alex.morgan@example.com" and j["resume"]["experience"] and j["resume"]["experience"][0]["company"] == "Northwind Systems" and len(j["resume"]["skills"]) >= 8 and "confidence" in j and "unmapped" in j
        assert j["resume"]["experience"][0]["start"] == "2020-03" and j["resume"]["experience"][0]["current"] is True
    j = api.upload("/api/resume/import", "r.docx", docx).get_json(); assert j["readability"]["score"] > 0
    new = api.post("/api/resume/import/commit", {"import_id": j["import_id"], "title": "Imported", "template_id": "ats_modern", "mapping": {}}).get_json()["id"]
    got = api.get(f"/api/resume/{new}").get_json(); assert got["title"] == "Imported" and got["content"]["preferences"]["template_id"] == "ats_modern" and got["content"]["profile"]["full_name"] == "Alex Morgan"
    assert api.post("/api/resume/import/commit", {"import_id": j["import_id"]}).status_code in (410, 400)     # staging consumed
    from resume import repository as R
    with R.conn() as c: assert c.execute("SELECT COUNT(*) FROM resume_assets WHERE resume_id=? AND asset_type='source'", (new,)).fetchone()[0] == 1   # original kept separately


def test_import_rejections_and_scanned_detection(api):
    import zipfile
    assert api.upload("/api/resume/import", "x.exe", b"MZ").status_code == 400 and api.upload("/api/resume/import", "x.docx", b"not a zip").status_code == 400 and api.upload("/api/resume/import", "x.pdf", b"%PDF-1.4 junk").status_code in (400, 500)
    assert api.upload("/api/resume/import", "x.txt", b"\x00\x01\x02" * 100).status_code == 400 and api.upload("/api/resume/import", "x.docx", b"PK\x03\x04" + b"0" * 50).status_code == 400
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z: z.writestr("[Content_Types].xml", "<x/>"); z.writestr("word/document.xml", "<?xml version='1.0'?><!DOCTYPE x [<!ENTITY e SYSTEM 'file:///etc/passwd'>]><w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'><w:body><w:p><w:r><w:t>&e;</w:t></w:r></w:p></w:body></w:document>")
    r = api.upload("/api/resume/import", "xxe.docx", b.getvalue()); assert r.status_code in (200, 400, 500) and b"root:" not in r.data                  # XXE: no file contents ever returned
    img = io.BytesIO(); from PIL import Image; Image.new("RGB", (600, 800), "white").save(img, "PNG"); d = fitz.open(); p = d.new_page(); p.insert_image(p.rect, stream=img.getvalue())
    j = api.upload("/api/resume/import", "scan.pdf", d.tobytes()).get_json(); assert j["scanned"] is True and any("scanned" in n.lower() or "selectable" in n.lower() for n in j["notes"]) and j["resume"]["profile"]["full_name"] == ""
    assert "ocr_available" in j; r2 = api.upload("/api/resume/import", "scan.pdf", d.tobytes(), ocr="1").get_json(); assert r2["scanned"] is True   # blank image: OCR finds nothing; never claims success
    assert api.upload("/api/resume/import", "ok.txt", b"Jane Roe\njane@example.org\nWork Experience\nEngineer at Acme  Jan 2020 - Present\n- built things\n").get_json()["resume"]["profile"]["email"] == "jane@example.org"


@needs_lo
def test_readability_both_sources_and_footer_warning(api):
    rid = mk(api, "ats_classic"); j = api.post(f"/api/resume/{rid}/score/readability", {}).get_json(); assert j["score"] >= 80 and j["label"] == "Strong document readiness" and j["disclaimer"] and j["model_version"]
    ids = {f["id"]: f for f in j["findings"]}; assert ids["text_extractable"]["status"] == "pass" and ids["email"]["status"] == "pass" and ids["header_footer"]["status"] == "warn" and "ignore or reorder footer" in ids["header_footer"]["detail"]
    assert all({"status", "severity", "detail", "section", "fix"} <= set(f) for f in j["findings"]) and "guarantee" not in json.dumps(j).lower().replace("does not predict", "")
    rid2 = mk(api, "professional_sidebar"); k = api.post(f"/api/resume/{rid2}/score/readability", {}).get_json(); assert k["template"]["ats_risk"] == "high" and any(f["id"] in ("columns", "reading_order") and f["status"] == "warn" for f in k["findings"]) and k["score"] < j["score"]
    assert api.get(f"/api/resume/{rid}/score/latest").get_json()["readability"]["report"]["score"] == j["score"]
    up = api.upload("/api/resume/analyze-file", "r.docx", api.get(api.post(f"/api/resume/{rid}/export", {"formats": ["docx"]}).get_json()["exports"][0]["download_url"]).data).get_json(); assert up["kind"] == "readability"
    sc = io.BytesIO(); from PIL import Image; Image.new("RGB", (300, 300), "white").save(sc, "PNG"); d = fitz.open(); d.new_page().insert_image(d.new_page().rect if False else fitz.Rect(0, 0, 300, 300), stream=sc.getvalue())
    s = api.upload("/api/resume/analyze-file", "scan.pdf", d.tobytes()).get_json(); assert {f["id"]: f for f in s["findings"]}["scanned"]["status"] == "fail" and s["label"] == "Significant parsing risks"


JD = """Senior Network Security Engineer
Requirements:
- 5+ years of experience with Cisco, Palo Alto firewalls, BGP and OSPF
- Strong knowledge of SIEM (Splunk) and incident response
- Python or Bash scripting for automation
- CCNP or equivalent; Bachelor's degree
Nice to have: AWS, Terraform, Kubernetes"""


@needs_lo
def test_job_match_scoring_evidence_and_no_mutation(api):
    rid = mk(api, "ats_classic"); before = api.get(f"/api/resume/{rid}").get_json()["content"]
    j = api.post(f"/api/resume/{rid}/score/job-match", {"job_description": JD, "title": "Senior Network Security Engineer", "company": "ACME", "save_job": True}).get_json()
    assert j["status"] == "ok" and set(j["categories"]) == {"keywords", "title_experience", "education_certs", "parser", "completeness"} and {k: v["max"] for k, v in j["categories"].items()} == SC.MODEL["weights"]
    assert abs(sum(v["points"] for v in j["categories"].values()) - j["score"]) < 0.2 and 0 <= j["score"] <= 100 and j["label"] and j["disclaimer"] and all(v["explain"] for v in j["categories"].values())
    assert "cisco" in j["matched"] and "bgp" in j["matched"] and "splunk" in j["missing"] and "terraform" in j["missing"] and "aws" in j["matched"]
    cisco = [t for t in j["terms"] if t["term"] == "cisco"][0]; assert cisco["evidence"] and "experience" in cisco["sections"] or "skills" in cisco["sections"]
    miss = [s["text"] for s in j["suggestions"] if s.get("term") == "splunk"][0]; assert "genuinely" in miss and "leave it out" in miss.lower()          # truthful wording
    assert api.get(f"/api/resume/{rid}").get_json()["content"] == before                                                                             # never modifies the resume
    assert api.get(f"/api/resume/{rid}/score/latest").get_json()["job_match"]["report"]["score"] == j["score"]
    assert api.post(f"/api/resume/{rid}/score/job-match", {"job_description": "too short"}).status_code == 400
    thin = api.post(f"/api/resume/{rid}/score/job-match", {"job_description": "We are a friendly team that likes coffee and long walks on the beach every single weekend."}).get_json(); assert thin["status"] == "insufficient" and "score" not in thin
    c = api.get(f"/api/resume/{rid}").get_json()["content"]; c["summary"] = "cisco " * 40; c["skills"] += [{"name": f"Skill{i}", "category": "Other"} for i in range(50)]; api.put(f"/api/resume/{rid}", {"content": c})
    st = api.post(f"/api/resume/{rid}/score/job-match", {"job_description": JD}).get_json(); assert "cisco" in st["stuffed"] and st["score"] < j["score"] and any(s["type"] == "stuffing" for s in st["suggestions"])


def test_scoring_alias_partial_and_years(api):
    r = S.sample_resume(); rd = {"score": 100, "label": "x", "findings": []}
    r["skills"].append({"id": "k", "name": "k8s", "category": "Cloud platforms", "level": "", "years": None})
    m = SC.job_match(r, rd, "Requirements:\n- Kubernetes\n- Cisco\n- Palo Alto firewalls\n- BGP and OSPF\n- 12+ years of experience\n- Wireshark", "Network Engineer")
    k = [t for t in m["terms"] if t["term"] == "kubernetes"][0]; assert k["status"] == "matched" and k["alias"] == "k8s"
    assert m["years"]["required"] == 12 and m["years"]["resume"] < 12 and any(s["type"] == "experience" for s in m["suggestions"]) and "never extend" in " ".join(s["text"] for s in m["suggestions"]).lower()
    assert [t for t in m["terms"] if t["term"] == "wireshark"][0]["status"] == "missing"
    r2 = S.sample_resume(); r2["skills"] = []; r2["experience"] = []; r2["summary"] = "Experienced with splunk dashboards and cisco networks."
    m2 = SC.job_match(r2, rd, "Requirements:\n- Splunk\n- Cisco\n- Python\n- BGP", ""); sp = [t for t in m2["terms"] if t["term"] == "splunk"][0]; assert sp["status"] == "partial" and sp["summary_only"]
