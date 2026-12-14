"""Canonical resume JSON model (template-independent), field specs (drive the editor UI) and sanitising."""
import re, uuid
from .security import norm_url

SCHEMA_VERSION = "1.0"
EMPLOYMENT = ["Full-time", "Part-time", "Contract", "Internship", "Freelance", "Self-employed", "Volunteer"]
SKILL_CATS = ["Technical", "Programming languages", "Operating systems", "Networking", "Cloud platforms", "Cybersecurity", "Databases", "Tools & applications", "Soft skills", "Languages", "Other"]
CUSTOM_KINDS = {"publications": "Publications", "volunteer": "Volunteer Work", "languages": "Languages", "memberships": "Professional Memberships", "training": "Training", "courses": "Courses",
                "patents": "Patents", "conferences": "Conferences", "interests": "Interests", "references": "References", "custom": "Custom Section"}
STD_SECTIONS = ["summary", "objective", "experience", "education", "skills", "certifications", "achievements", "projects"]
SECTION_TITLES = {"summary": "Professional Summary", "objective": "Career Objective", "experience": "Work Experience", "education": "Education", "skills": "Skills",
                  "certifications": "Certifications", "achievements": "Achievements & Awards", "projects": "Projects"}
GENERIC_CATS = ["Technical skills", "Software & tools", "Languages", "Soft skills", "Other"]
# profession -> (label, skill categories offered in the skill editor). Categories are suggestions only: any text can be typed.
SKILL_FIELDS = {
    "": ("Not set (generic categories)", GENERIC_CATS),
    "it_software": ("IT - Software / Development", ["Programming languages", "Frameworks & libraries", "Databases", "Cloud & DevOps", "Tools & platforms", "Version control", "Testing", "Methodologies", "Soft skills"]),
    "it_infra": ("IT - Systems / Network / Infrastructure", ["Operating systems", "Networking", "Servers & virtualization", "Cloud platforms", "Backup & storage", "Monitoring & tools", "Scripting", "Soft skills"]),
    "cyber": ("Cybersecurity", ["Security tools", "Endpoint (EDR / XDR)", "Network security", "Identity & access", "Cloud security", "Frameworks & compliance", "Incident response", "Scripting"]),
    "qa": ("Software Testing / QA", ["Manual testing", "Automation tools", "Programming languages", "API testing", "Performance testing", "Test management", "Databases", "Methodologies", "Soft skills"]),
    "data": ("Data / Analytics / AI", ["Programming languages", "Data analysis", "Visualization / BI", "Machine learning", "Databases", "Cloud & big data", "Tools", "Soft skills"]),
    "admin_hr": ("Administration / HR / Office", ["Office applications", "Recruitment", "Payroll & benefits", "Employee relations", "Records & documentation", "Scheduling & coordination", "HR systems", "Communication", "Soft skills"]),
    "management": ("Management / Supervision", ["Team leadership", "Planning & budgeting", "Operations management", "Performance management", "Stakeholder management", "Process improvement", "Tools & systems", "Soft skills"]),
    "accounts": ("Accounts / Finance / Audit", ["Accounting", "Auditing & compliance", "Taxation & VAT", "Financial reporting", "Accounting software", "Excel & analysis", "Banking & treasury", "Soft skills"]),
    "sales": ("Sales / Marketing / Customer Service", ["Sales", "Business development", "CRM tools", "Marketing", "Customer service", "Negotiation", "Digital marketing", "Languages", "Soft skills"]),
    "ops_logistics": ("Operations / Logistics / Supply Chain", ["Logistics & transport", "Procurement", "Supply chain", "Documentation & customs", "Safety & compliance", "Software & systems", "Soft skills"]),
    "warehouse": ("Warehouse / Store / Inventory", ["Warehouse operations", "Inventory control", "Equipment (forklift, scanner)", "Receiving & dispatch", "Safety", "Systems (WMS / ERP)", "Soft skills"]),
    "driver": ("Driver / Delivery / Messenger", ["Licences & permits", "Vehicles & equipment", "Route & navigation", "Delivery operations", "Customer handling", "Safety & compliance", "Languages", "Soft skills"]),
    "engineering": ("Engineering / Technical / Maintenance", ["Technical skills", "Design & CAD", "Equipment & tools", "Maintenance & repair", "Safety & standards", "Project management", "Software", "Soft skills"]),
    "healthcare": ("Healthcare / Medical", ["Clinical skills", "Patient care", "Medical equipment", "Documentation & records", "Compliance & safety", "Medical software", "Soft skills"]),
    "education": ("Education / Training", ["Teaching", "Curriculum & planning", "Assessment", "Classroom management", "Educational technology", "Subjects", "Soft skills"]),
    "hospitality": ("Hospitality / Retail / Food", ["Guest / customer service", "Food & beverage", "Point of sale", "Merchandising", "Food safety", "Languages", "Soft skills"]),
    "creative": ("Design / Creative / Media", ["Design tools", "Video & audio", "Photography", "Writing & content", "Social media", "UI / UX", "Soft skills"]),
    "legal": ("Legal / Compliance", ["Legal research", "Contracts", "Compliance", "Drafting", "Case management", "Software", "Soft skills"]),
    "other": ("Other", GENERIC_CATS),
}
PAGE_SIZES = ["A4", "Letter"]
FOOTER_ALIGN = ["left", "center", "right"]
SHAPES = ["square", "circle", "portrait"]
FONTS = ["", "Arial", "Calibri", "Cambria", "Times New Roman", "Georgia", "Courier New"]


def F(k, label, t="text", extra=None): return (k, label, t, extra)


FIELDS = {
    "experience": [F("title", "Job title"), F("company", "Company"), F("logo", "Company logo", "image"), F("type", "Employment type", "select", EMPLOYMENT), F("location", "Location"),
                   F("start", "Start month", "month"), F("end", "End month", "month"), F("current", "I currently work here", "check"), F("description", "Responsibilities", "textarea"),
                   F("bullets", "Achievements (one per line)", "lines"), F("tech", "Technologies and skills (comma separated)", "tags"), F("website", "Company website", "url"),
                   F("repos", "Related GitHub repositories (one per line)", "urls"), F("links", "Related project links (one per line)", "urls")],
    "education": [F("degree", "Degree / qualification"), F("field", "Field of study"), F("institution", "Institution"), F("logo", "Institution logo", "image"), F("location", "Location"),
                  F("start", "Start", "month"), F("end", "End", "month"), F("current", "Currently studying", "check"), F("gpa", "GPA / grade"), F("coursework", "Coursework", "textarea"),
                  F("honors", "Honors"), F("description", "Description", "textarea"), F("link", "Supporting link", "url")],
    "skills": [F("name", "Skill"), F("category", "Category (pick or type your own)", "combo"), F("level", "Proficiency (optional)"), F("years", "Years of experience (optional)", "number")],
    "certifications": [F("name", "Certification"), F("issuer", "Issuing organization"), F("logo", "Issuer logo", "image"), F("issued", "Issue date", "month"), F("expires", "Expiry date", "month"),
                       F("no_expiry", "No expiry", "check"), F("credential_id", "Credential ID"), F("verify_url", "Credential verification URL", "url"), F("attachment", "Certificate attachment (kept private, not exported)", "file")],
    "achievements": [F("title", "Title"), F("issuer", "Issuing organization"), F("date", "Date", "month"), F("description", "Description", "textarea"), F("result", "Measurable result"),
                     F("related", "Related company or project"), F("website", "Supporting website", "url"), F("repo", "GitHub repository", "url"), F("attachment", "Supporting attachment (kept private)", "file")],
    "projects": [F("title", "Project title"), F("role", "Role / contribution"), F("organization", "Organization / client"), F("start", "Start", "month"), F("end", "End", "month"), F("current", "Ongoing (present)", "check"),
                 F("description", "Description", "textarea"), F("responsibilities", "Responsibilities (one per line)", "lines"), F("achievements", "Achievements (one per line)", "lines"),
                 F("tech", "Technologies and skills (comma separated)", "tags"), F("repos", "GitHub repositories (one per line)", "urls"), F("demo", "Live demo URL", "url"),
                 F("docs", "Documentation URL", "url"), F("image", "Project image", "image"), F("attachment", "Supporting attachment (kept private)", "file")],
    "custom": [F("title", "Title"), F("subtitle", "Subtitle / organization"), F("date", "Date"), F("text", "Description", "textarea"), F("bullets", "Bullets (one per line)", "lines"), F("url", "Link", "url")],
}
PROFILE_FIELDS = [F("full_name", "Full name (required)"), F("field", "Field / profession (decides the skill categories)", "select", list(SKILL_FIELDS)), F("preferred_name", "Preferred name"), F("headline", "Professional headline"), F("designation", "Designation"), F("target_role", "Target job role"),
                  F("email", "Email"), F("country_code", "Country code (e.g. +971)"), F("phone", "Mobile number"), F("phone2", "Secondary mobile (optional)"), F("city", "City"), F("region", "Region / state"),
                  F("country", "Country"), F("address", "Full address (optional)")]


def _id(v=None):
    v = str(v or "")
    return v if re.fullmatch(r"[0-9a-f]{8,32}", v) else uuid.uuid4().hex[:12]


def _txt(v, n=300, multiline=False):
    s = str(v if v is not None else "")
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
    if not multiline: s = re.sub(r"[\r\n\t]+", " ", s)
    return s.strip()[:n]


def _list(v, n, each):
    if isinstance(v, str): v = re.split(r"[\r\n]+", v)
    return [_txt(x, each) for x in (v or [])[:n] if _txt(x, each)]


def _tags(v):
    if isinstance(v, str): v = re.split(r"[,;\n]+", v)
    out = []
    for x in v or []:
        x = _txt(x, 60)
        if x and x.lower() not in [o.lower() for o in out]: out.append(x)
    return out[:40]


def _img(v):
    if not isinstance(v, dict) or not re.fullmatch(r"[0-9a-f]{32}", str(v.get("asset_id", ""))): return None
    def num(k, lo, hi, d):
        try: return max(lo, min(hi, float(v.get(k, d))))
        except (TypeError, ValueError): return d
    return {"asset_id": v["asset_id"], "zoom": num("zoom", 1, 4, 1), "x": num("x", -100, 100, 0), "y": num("y", -100, 100, 0), "shape": v.get("shape") if v.get("shape") in SHAPES else "square"}


def _file(v):
    if isinstance(v, dict) and re.fullmatch(r"[0-9a-f]{32}", str(v.get("asset_id", ""))): return {"asset_id": v["asset_id"], "name": _txt(v.get("name"), 120)}
    return None


def _small_int(v, hi=10):
    try: return max(0, min(hi, int(float(v or 0))))
    except (TypeError, ValueError): return 0


def _month(v):
    v = _txt(v, 10); return v if re.fullmatch(r"\d{4}(-(0[1-9]|1[0-2]))?", v) else ""


def clean_entry(spec, e, warns, where):
    e = e if isinstance(e, dict) else {}
    out = {"id": _id(e.get("id"))}
    for k, label, t, extra in spec:
        v = e.get(k)
        if t == "text": out[k] = _txt(v)
        elif t == "textarea": out[k] = _txt(v, 6000, True)
        elif t == "combo": out[k] = _txt(v, 60)
        elif t == "month": out[k] = _month(v)
        elif t == "check": out[k] = bool(v)
        elif t == "select": out[k] = _txt(v, 60) if _txt(v, 60) in (extra or []) else ""
        elif t == "tags": out[k] = _tags(v)
        elif t == "lines": out[k] = _list(v, 40, 600)
        elif t == "number":
            try: out[k] = round(max(0, min(60, float(v))), 1) if v not in (None, "") else None
            except (TypeError, ValueError): out[k] = None
        elif t == "url":
            u = norm_url(v if isinstance(v, str) else ""); out[k] = u
            if v and not u: warns.append(f"{where}: invalid URL removed ({label})")
        elif t == "urls":
            raw = _list(v, 10, 2000); good = [norm_url(x) for x in raw]; out[k] = [g for g in good if g]
            if len(out[k]) != len(raw): warns.append(f"{where}: invalid URL removed ({label})")
        elif t == "image": out[k] = _img(v)
        elif t == "file": out[k] = _file(v)
    out["pb"] = bool(e.get("pb")); out["sp"] = _small_int(e.get("sp"))   # layout controls: start this item on a new page / blank lines before it
    return out


def default_layout(): return {"order": STD_SECTIONS[:], "hidden": [], "titles": {}, "follow_template": True}


def new_resume(name="", template_id="ats_classic"):
    return {"schema_version": SCHEMA_VERSION,
            "profile": {"full_name": name, "field": "", "preferred_name": "", "headline": "", "designation": "", "target_role": "", "email": "", "country_code": "", "phone": "", "phone2": "", "city": "", "region": "", "country": "", "address": "",
                        "links": [{"type": "linkedin", "label": "LinkedIn", "url": "", "qr": False}, {"type": "github", "label": "GitHub", "url": "", "qr": False}, {"type": "portfolio", "label": "Portfolio", "url": "", "qr": False}],
                        "photo": None, "extra_details": []},
            "summary": "", "objective": "", "target_industry": "", "target_designation": "",
            "experience": [], "education": [], "skills": [], "certifications": [], "achievements": [], "projects": [], "custom_sections": [],
            "layout": default_layout(),
            "preferences": {"template_id": template_id, "page_size": "A4", "footer_name": True, "footer_page": True, "footer_email": False, "footer_phone": False, "footer_text": "", "footer_color": "", "footer_align": "center", "footer_size": 8,
                            "photo_hide": False, "logos_hide": False, "qr_hide": False,
                            "font": "", "font_size": 0, "accent": "", "line_spacing": 0, "section_spacing": 0, "margin_mm": 0, "align": ""}}


def new_custom_section(kind="custom", title=""):
    return {"id": "cs_" + uuid.uuid4().hex[:10], "kind": kind if kind in CUSTOM_KINDS else "custom", "title": title or CUSTOM_KINDS.get(kind, "Custom Section"), "items": []}


def clean_resume(data):
    """Return (cleaned, warnings). Unknown keys are dropped; every value is typed, trimmed and length-limited."""
    d = data if isinstance(data, dict) else {}; warns = []
    out = new_resume(); p = d.get("profile") if isinstance(d.get("profile"), dict) else {}
    for k, label, t, x in PROFILE_FIELDS: out["profile"][k] = _txt(p.get(k))
    if out["profile"]["field"] not in SKILL_FIELDS: out["profile"]["field"] = ""
    links = []
    for L in (p.get("links") or [])[:10]:
        if not isinstance(L, dict): continue
        u = norm_url(L.get("url") or "")
        if L.get("url") and not u: warns.append(f"Link \"{_txt(L.get('label'), 40) or 'Link'}\" was not saved: \"{_txt(L.get('url'), 60)}\" is not a valid web address")
        links.append({"type": _txt(L.get("type"), 20) or "other", "label": _txt(L.get("label"), 40) or "Link", "url": u, "qr": bool(L.get("qr")) and bool(u)})
    out["profile"]["links"] = links or out["profile"]["links"]
    out["profile"]["photo"] = _img(p.get("photo"))
    out["profile"]["extra_details"] = [{"label": _txt(x.get("label"), 40), "value": _txt(x.get("value"), 120)} for x in (p.get("extra_details") or [])[:12] if isinstance(x, dict) and _txt(x.get("label"), 40)]
    for k, n in (("summary", 3000), ("objective", 2000)): out[k] = _txt(d.get(k), n, True)
    out["target_industry"], out["target_designation"] = _txt(d.get("target_industry"), 120), _txt(d.get("target_designation"), 120)
    for sec in ("experience", "education", "skills", "certifications", "achievements", "projects"):
        items = d.get(sec) if isinstance(d.get(sec), list) else []
        out[sec] = [clean_entry(FIELDS[sec], e, warns, f"{sec} #{i + 1}") for i, e in enumerate(items[:80])]
    cs = []
    for s in (d.get("custom_sections") or [])[:20]:
        if not isinstance(s, dict): continue
        sid = str(s.get("id", ""))
        if not re.fullmatch(r"cs_[0-9a-f]{6,16}", sid): sid = "cs_" + uuid.uuid4().hex[:10]
        kind = s.get("kind") if s.get("kind") in CUSTOM_KINDS else "custom"
        cs.append({"id": sid, "kind": kind, "title": _txt(s.get("title"), 80) or CUSTOM_KINDS[kind],
                   "items": [clean_entry(FIELDS["custom"], e, warns, f"{kind} #{i + 1}") for i, e in enumerate((s.get("items") or [])[:60])]})
    out["custom_sections"] = cs
    lay = d.get("layout") if isinstance(d.get("layout"), dict) else {}
    ids = STD_SECTIONS + [c["id"] for c in cs]; order = [x for x in (lay.get("order") or []) if x in ids]
    order += [x for x in ids if x not in order]
    hidden = [x for x in (lay.get("hidden") or []) if x in ids]
    for c in cs:   # references are hidden by default the first time they appear
        if c["kind"] == "references" and c["id"] not in (lay.get("seen") or []) and c["id"] not in hidden: hidden.append(c["id"])
    br = {}
    for k, v in (lay.get("breaks") or {}).items():
        if k in ids and isinstance(v, dict) and (v.get("pb") or _small_int(v.get("sp"))): br[k] = {"pb": bool(v.get("pb")), "sp": _small_int(v.get("sp"))}
    out["layout"] = {"order": order, "hidden": hidden, "breaks": br, "titles": {k: _txt(v, 60) for k, v in (lay.get("titles") or {}).items() if k in ids and _txt(v, 60)},
                     "follow_template": bool(lay.get("follow_template", True)), "seen": [c["id"] for c in cs]}
    pr = d.get("preferences") if isinstance(d.get("preferences"), dict) else {}
    o = out["preferences"]
    o["template_id"] = _txt(pr.get("template_id"), 40) or "ats_classic"
    o["page_size"] = pr.get("page_size") if pr.get("page_size") in PAGE_SIZES else "A4"
    for k in ("footer_name", "footer_page"): o[k] = bool(pr.get(k, True))
    for k in ("photo_hide", "logos_hide", "qr_hide", "footer_email", "footer_phone"): o[k] = bool(pr.get(k, False))
    o["footer_text"] = _txt(pr.get("footer_text"), 120)
    o["footer_color"] = pr.get("footer_color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(pr.get("footer_color") or "")) else ""
    o["footer_align"] = pr.get("footer_align") if pr.get("footer_align") in FOOTER_ALIGN else "center"
    try: o["footer_size"] = max(6, min(12, float(pr.get("footer_size") or 8)))
    except (TypeError, ValueError): o["footer_size"] = 8
    o["font"] = pr.get("font") if pr.get("font") in FONTS else ""
    def num(k, lo, hi):
        try: v = float(pr.get(k) or 0)
        except (TypeError, ValueError): v = 0
        return 0 if v == 0 else max(lo, min(hi, v))
    o["font_size"], o["line_spacing"], o["section_spacing"], o["margin_mm"] = num("font_size", 8, 14), num("line_spacing", 0.9, 2.0), num("section_spacing", 0, 30), num("margin_mm", 8, 30)
    o["accent"] = pr.get("accent") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(pr.get("accent") or "")) else ""
    o["align"] = pr.get("align") if pr.get("align") in ("left", "center") else ""
    return out, warns


def asset_ids(content):
    found = set()
    def walk(x):
        if isinstance(x, dict):
            if re.fullmatch(r"[0-9a-f]{32}", str(x.get("asset_id", ""))): found.add(x["asset_id"])
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(content); return found


def remap_assets(content, mapping):
    if isinstance(content, dict):
        return {k: (mapping.get(v, v) if k == "asset_id" else remap_assets(v, mapping)) for k, v in content.items()}
    if isinstance(content, list): return [remap_assets(v, mapping) for v in content]
    return content


def drop_missing_assets(content, valid):
    if isinstance(content, dict):
        if "asset_id" in content and content["asset_id"] not in valid: return None
        return {k: drop_missing_assets(v, valid) for k, v in content.items()}
    if isinstance(content, list): return [drop_missing_assets(v, valid) for v in content]
    return content


def sample_resume(template_id="ats_classic"):
    r = new_resume("Alex Morgan", template_id)
    p = r["profile"]; p.update(headline="Senior Network & Security Engineer", designation="Senior Network Engineer", target_role="Network Security Lead", email="alex.morgan@example.com",
                               country_code="+1", phone="555 010 2030", city="Austin", region="TX", country="USA")
    p["links"] = [{"type": "linkedin", "label": "LinkedIn", "url": "https://www.linkedin.com/in/alex-morgan-example", "qr": True}, {"type": "github", "label": "GitHub", "url": "https://github.com/alex-morgan-example", "qr": False}]
    p["extra_details"] = [{"label": "Languages", "value": "English, Spanish"}]
    r["summary"] = "Network and security engineer with 9 years of experience designing resilient enterprise networks. Reduced incident response time by 38% through automation and **clear runbooks**."
    r["experience"] = [
        {"id": "e1", "title": "Senior Network Engineer", "company": "Northwind Systems", "type": "Full-time", "location": "Austin, TX", "start": "2020-03", "end": "", "current": True,
         "description": "Own the design and operation of a 40-site enterprise WAN.", "bullets": ["Cut average incident resolution time by 38% with automated diagnostics", "Led migration of 12 sites to SD-WAN with zero unplanned downtime", "Mentored 4 junior engineers"], "tech": ["Cisco", "Palo Alto", "Python", "Ansible"]},
        {"id": "e2", "title": "Network Engineer", "company": "Contoso Telecom", "type": "Full-time", "location": "Dallas, TX", "start": "2016-06", "end": "2020-02", "current": False,
         "description": "Operated carrier-grade routing and switching.", "bullets": ["Maintained 99.98% availability across 3 data centers", "Introduced configuration backup and change review"], "tech": ["BGP", "OSPF", "Juniper"]}]
    r["education"] = [{"id": "d1", "degree": "B.Sc.", "field": "Computer Networks", "institution": "University of Texas", "location": "Austin, TX", "start": "2012-09", "end": "2016-05", "gpa": "3.7/4.0", "honors": "Dean's List"}]
    cats = {"Networking": ["Routing & switching", "SD-WAN", "Firewalls", "VPN"], "Cybersecurity": ["SIEM", "Incident response", "Zero trust"], "Programming languages": ["Python", "Bash"], "Cloud platforms": ["AWS", "Azure"]}
    r["skills"] = [{"id": f"s{i}", "name": n, "category": c, "level": "", "years": None} for i, (c, ns) in enumerate(cats.items()) for n in ns]
    r["certifications"] = [{"id": "c1", "name": "CCNP Enterprise", "issuer": "Cisco", "issued": "2021-04", "expires": "2024-04", "credential_id": "CSCO-123456"}, {"id": "c2", "name": "AWS Certified Solutions Architect", "issuer": "Amazon Web Services", "issued": "2022-09", "no_expiry": True}]
    r["achievements"] = [{"id": "a1", "title": "Engineer of the Year", "issuer": "Northwind Systems", "date": "2022-12", "description": "Recognised for the SD-WAN programme.", "result": "Saved $210k annually in circuit costs"}]
    r["projects"] = [{"id": "p1", "title": "Network Automation Toolkit", "role": "Creator", "start": "2021-01", "end": "2022-06", "description": "Open-source toolkit for config audits.", "responsibilities": ["Designed the audit rules engine"], "achievements": ["Adopted by 3 internal teams"], "tech": ["Python", "Jinja2"], "repos": ["https://github.com/alex-morgan-example/netkit"]}]
    r["custom_sections"] = [{"id": "cs_a1b2c3d4e5", "kind": "languages", "title": "Languages", "items": [{"id": "l1", "title": "English", "subtitle": "Native"}, {"id": "l2", "title": "Spanish", "subtitle": "Professional"}]}]
    r["layout"]["seen"] = ["cs_a1b2c3d4e5"]; r["layout"]["order"] = STD_SECTIONS + ["cs_a1b2c3d4e5"]
    return clean_resume(r)[0]
