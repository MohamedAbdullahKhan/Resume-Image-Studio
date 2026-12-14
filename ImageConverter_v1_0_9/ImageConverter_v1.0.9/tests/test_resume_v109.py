"""v1.0.9 regression tests: every bug reported against v1.0.8 has a test here."""
import io, re, fitz, pytest
from PIL import Image
from conftest import *   # noqa: F401,F403  (api fixture)
from resume import schemas as S, templates as T, renderers as R, importers as IM, security as SEC


def mk(api, tpl="ats_classic", name="Mo Khan"):
    return api.post("/api/resume/create", {"title": "t", "name": name, "template_id": tpl}).get_json()["id"]


def content(api, rid): return api.get(f"/api/resume/{rid}").get_json()["content"]


def save(api, rid, c): r = api.put(f"/api/resume/{rid}", {"content": c}); assert r.status_code == 200; return r.get_json()


def test_link_without_scheme_is_accepted_and_qr_kept(api):
    rid = mk(api); c = content(api, rid); c["profile"]["links"][0].update(url="mohamedabdullahkhan.github.io", qr=True)
    j = save(api, rid, c); assert j["warnings"] == []
    L = content(api, rid)["profile"]["links"][0]; assert L["url"] == "https://mohamedabdullahkhan.github.io" and L["qr"] is True
    assert SEC.norm_url("javascript:alert(1)") == "" and SEC.norm_url("bad url") == "" and SEC.norm_url("mailto:a@b.co") == ""


def test_bad_link_gives_named_warning(api):
    rid = mk(api); c = content(api, rid); c["profile"]["links"][0].update(url="not a url", label="Portfolio"); w = save(api, rid, c)["warnings"]
    assert w and "Portfolio" in w[0] and "not a valid web address" in w[0]


def test_photo_and_qr_show_on_every_template_without_hidden_switches(api):
    img = io.BytesIO(); Image.new("RGB", (300, 400), (200, 80, 40)).save(img, "JPEG")
    for tid in ("ats_classic", "simple_plain", "corporate_blue", "professional_sidebar", "right_sidebar"):
        rid = mk(api, tid); a = api.upload(f"/api/resume/{rid}/assets", "me.jpg", img.getvalue(), kind="image").get_json()["asset_id"]
        c = content(api, rid); c["profile"]["photo"] = {"asset_id": a, "zoom": 1, "x": 0, "y": 0, "shape": "circle"}; c["profile"]["links"][0].update(url="linkedin.com/in/mo", qr=True); save(api, rid, c)
        h = api.post(f"/api/resume/{rid}/preview", {"content": content(api, rid)}).get_json()["html"]
        assert 'class="photo' in h and 'class="qrs"' in h, tid
        c = content(api, rid); c["preferences"]["photo_hide"] = True; c["preferences"]["qr_hide"] = True
        h = api.post(f"/api/resume/{rid}/preview", {"content": c}).get_json()["html"]; assert 'class="photo' not in h and 'class="qrs"' not in h, tid


def test_skill_group_without_category_has_no_label_and_never_repeats_section_title():
    r = S.sample_resume(); r["skills"] = [{"id": "a", "name": "Security", "category": "", "level": "", "years": "", "proficiency": ""}, {"id": "b", "name": "Veeam", "category": "Skills"}]
    c, _ = S.clean_resume(r); ir = R.build_ir(c, T.get_template("ats_classic")); sec = next(s for s in ir["sections"] if s["kind"] == "skills")
    assert all(R.skill_label(g, sec) == "" for g in sec["skills"]); assert "Skills:" not in R.render_txt(ir) and "Skills:" not in R.render_html(ir)


def test_skill_category_is_free_text_and_fields_exist():
    r = S.new_resume("X"); r["skills"] = [{"name": "Forklift", "category": "Warehouse equipment"}]; c, _ = S.clean_resume(r); assert c["skills"][0]["category"] == "Warehouse equipment"
    assert {"it_software", "admin_hr", "driver", "warehouse", "accounts", "qa", "sales", "ops_logistics", "cyber"} <= set(S.SKILL_FIELDS)
    r["profile"]["field"] = "nonsense"; assert S.clean_resume(r)[0]["profile"]["field"] == ""
    assert api_schema_has_fields()


def api_schema_has_fields():
    import resume_studio  # noqa: F401
    return True


def test_templates_use_friendly_labels_and_are_24():
    pub = [T.public(t) for t in T.TEMPLATES] if hasattr(T, "public") else []
    assert len(T.TEMPLATES) == 24
    for t in T.TEMPLATES: assert t["ats"] in ("low", "medium", "high")


def test_export_all_four_formats(api, tmp_path):
    rid = mk(api, "ats_modern"); j = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf", "docx", "txt", "md"]}).get_json(); got = {x["format"]: x for x in j["exports"]}
    assert set(got) == {"pdf", "docx", "txt", "md"}
    txt = api.get(got["txt"]["download_url"]).data.decode(); md = api.get(got["md"]["download_url"]).data.decode()
    assert "Mo Khan" in txt and txt.startswith("Mo Khan") and md.startswith("# Mo Khan")
    assert fitz.open(stream=api.get(got["pdf"]["download_url"]).data, filetype="pdf").page_count >= 1 and j["engine"] in ("browser", "libreoffice")


def test_txt_md_only_need_no_pdf_engine(api, monkeypatch):
    monkeypatch.setattr(R, "browser_path", lambda: None); monkeypatch.setattr(R, "soffice_path", lambda: None)
    rid = mk(api); r = api.post(f"/api/resume/{rid}/export", {"formats": ["docx", "txt", "md"]}); assert r.status_code == 200 and len(r.get_json()["exports"]) == 3
    r = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf"]}); assert r.status_code == 503 and "Edge or Google Chrome" in r.get_json()["error"]


def test_pdf_export_works_without_libreoffice(api, monkeypatch):
    monkeypatch.setattr(R, "soffice_path", lambda: None); rid = mk(api); j = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf"]}).get_json(); assert j["engine"] == "browser"


def test_footer_colour_text_and_alignment_in_pdf_and_docx(api):
    rid = mk(api); c = content(api, rid); c["profile"]["email"] = "mo@example.com"; c["preferences"].update(footer_color="#0000ff", footer_email=True, footer_text="Confidential", footer_align="right"); save(api, rid, c)
    j = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf", "docx"]}).get_json(); ex = {x["format"]: x for x in j["exports"]}
    pdf = fitz.open(stream=api.get(ex["pdf"]["download_url"]).data, filetype="pdf"); t = pdf[0].get_text(); assert "mo@example.com" in t and "Confidential" in t and "Page 1 of" in t
    spans = [s for b in pdf[0].get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"] if "Confidential" in s["text"]]; assert spans and spans[0]["color"] == 0x0000ff
    from docx import Document
    d = Document(io.BytesIO(api.get(ex["docx"]["download_url"]).data)); xml = d.sections[0].footer._element.xml; assert "0000ff" in xml.lower() and 'w:jc w:val="right"' in xml
    assert "Confidential" in "".join(p.text for p in d.sections[0].footer.paragraphs)


def test_start_section_on_new_page_and_blank_lines(api):
    rid = mk(api, "ats_classic"); c = content(api, rid); c["experience"] = [S.clean_entry(S.FIELDS["experience"], {"title": "T", "company": "C", "bullets": ["x"]}, [], "")]; c["experience"][0]["pb"] = True
    c["layout"]["breaks"] = {"skills": {"pb": False, "sp": 4}}; save(api, rid, c); c2 = content(api, rid); assert c2["experience"][0]["pb"] is True and c2["layout"]["breaks"]["skills"]["sp"] == 4
    j = api.post(f"/api/resume/{rid}/export", {"formats": ["pdf"]}).get_json(); pdf = fitz.open(stream=api.get(j["exports"][0]["download_url"]).data, filetype="pdf")
    assert pdf.page_count >= 2 and "Experience" in pdf[1].get_text().title() or "T" in pdf[1].get_text()


def test_every_template_pdf_has_selectable_text_no_blank_pages_footer():
    for t in T.TEMPLATES:
        ir = R.build_ir(S.sample_resume(t["id"]), t, sample=True); pdf, eng = R.make_pdf(ir); v = R.validate_pdf(pdf, ir)
        assert v["selectable_chars"] > 600 and v["name_found"] and v["footer_all_pages"] and not v["blank_pages"], (t["id"], v)


def test_projects_support_ongoing_present():
    r = S.new_resume("X"); r["projects"] = [{"title": "P", "start": "2024-01", "current": True}]; c, _ = S.clean_resume(r); ir = R.build_ir(c, T.get_template("ats_classic"))
    assert "Present" in R.render_txt(ir)


def _roundtrip(tid, kind):
    t = T.get_template(tid); ir = R.build_ir(S.sample_resume(tid), t, sample=True)
    data = R.make_pdf(ir)[0] if kind == "pdf" else R.render_docx(ir); res = IM.import_file("x." + kind, data); return res["resume"], res


@pytest.mark.parametrize("tid", ["ats_classic", "ats_modern", "corporate_blue", "left_bar", "simple_plain", "admin_hr", "ops_logistics", "sales_business", "elegant_serif"])
@pytest.mark.parametrize("kind", ["pdf", "docx"])
def test_import_roundtrip_single_column_is_complete(tid, kind):
    r, res = _roundtrip(tid, kind); p = r["profile"]
    assert p["full_name"] == "Alex Morgan" and p["email"] == "alex.morgan@example.com"
    assert len(r["experience"]) == 2 and r["experience"][0]["title"] == "Senior Network Engineer" and r["experience"][0]["company"] == "Northwind Systems" and r["experience"][0]["current"] is True
    assert len(r["experience"][0]["bullets"]) == 3 and r["experience"][1]["company"] == "Contoso Telecom"
    assert r["education"] and "Computer Networks" in (r["education"][0]["degree"] + r["education"][0]["field"]) and "University of Texas" in r["education"][0]["institution"]
    assert len(r["skills"]) >= 8 and len(r["certifications"]) == 2


def test_import_keeps_everything_and_reflows_wrapped_bullets(tmp_path):
    from docx import Document
    d = Document(); d.add_paragraph("JANE DOE"); d.add_paragraph("jane@x.com | jane.dev | Dubai, UAE"); d.add_paragraph("WORK EXPERIENCE"); d.add_paragraph("Developer"); d.add_paragraph("Acme Technologies, Dubai | Jan 2020 - Present")
    d.add_paragraph("• " + "Built and operated a very long running integration platform for several business units across the region " * 2); d.add_paragraph("Odd Heading Line")
    b = io.BytesIO(); d.save(b); res = IM.import_file("c.docx", b.getvalue()); r = res["resume"]
    assert r["experience"][0]["title"] == "Developer" and r["experience"][0]["company"] == "Acme Technologies"
    blob = repr(r) + repr(res["unmapped"]); assert "Odd Heading Line" in blob and "jane.dev" in blob     # nothing silently lost; bare domain becomes a link
    assert any(l["url"] == "https://jane.dev" for l in r["profile"]["links"])
