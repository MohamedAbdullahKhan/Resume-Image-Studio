"""ATS analysis. Two independent modes: (1) readability / parser readiness, (2) job-description match. Weights live in MODEL only."""
import hashlib, io, re, zipfile
from . import parsers as P

MODEL = {"version": "1.0.0",
         "weights": {"keywords": 40, "title_experience": 20, "education_certs": 10, "parser": 20, "completeness": 10},
         "credit": {"pass": 1.0, "info": 1.0, "warn": {"low": 0.75, "medium": 0.5, "high": 0.25}, "fail": 0.0},
         "labels": {"readability": [(80, "Strong document readiness"), (60, "Needs review"), (0, "Significant parsing risks")],
                    "match": [(75, "Strong alignment with this job description"), (50, "Moderate alignment"), (0, "Low alignment")]},
         "disclaimer": "This is an estimate produced by this application from the document and the text you supplied. It is not a score from any employer's applicant tracking system and it does not predict interviews or hiring decisions."}
ICON_FONTS = re.compile(r"wingdings|webdings|symbol|fontawesome|font awesome|icomoon|material.?icons|glyphicons|segoe ui symbol|segoe mdl", re.I)
ODD_CHARS = re.compile("[\ue000-\uf8ff\u2190-\u21ff\u2300-\u23ff\u25a0-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff\u2500-\u257f]")


def label_for(kind, score): return next(l for t, l in MODEL["labels"][kind] if score >= t)
def jd_hash(t): return hashlib.sha256((t or "").strip().encode()).hexdigest()[:16]


def ocr_available():
    try:
        import fitz
        return bool(fitz.get_tessdata())
    except Exception: return False


# ------------------------------------------------------------- feature extraction
def features_pdf(data):
    import fitz
    d = fitz.open(stream=data, filetype="pdf"); n = len(d); text, images, fonts, pairs, blocks_total = [], 0, set(), 0, 0
    for p in d:
        text.append(p.get_text()); images += len(p.get_images()); fonts.update(f[3] for f in p.get_fonts()); W = p.rect.width
        bl = [b for b in p.get_text("blocks") if b[6] == 0 and (b[2] - b[0]) < 0.55 * W and len(b[4].strip()) > 3]; blocks_total += len(bl)
        L = [b for b in bl if b[2] < 0.6 * W]; R = [b for b in bl if b[0] > 0.4 * W]
        for l in L:
            for r in R:
                if r[0] - l[2] > 6 and min(l[3], r[3]) - max(l[1], r[1]) > 20: pairs += 1; break
    t = "\n".join(text); chars = len(t.strip())
    return {"kind": "pdf", "pages": n, "text": t, "chars": chars, "words": len(t.split()), "images": images, "fonts": sorted(fonts), "multi_column": pairs >= 4, "col_pairs": pairs,
            "tables": None, "textboxes": None, "header_footer": "", "scanned": chars < 120 * max(1, n) and (images > 0 or chars < 60), "links": sum(len(p.get_links()) for p in d)}


def features_docx(data):
    from docx import Document
    d = Document(io.BytesIO(data)); z = zipfile.ZipFile(io.BytesIO(data)); xml = z.read("word/document.xml").decode("utf8", "ignore")
    body = [p.text for p in d.paragraphs]; tw = 0; layout_tables = 0
    for t in d.tables:
        words = sum(len(c.text.split()) for r in t.rows for c in r.cells); tw += words
        if len(t.columns) >= 2 and words > 25: layout_tables += 1
    hf = []
    for s in d.sections:
        for part in (s.header, s.footer): hf += [p.text for p in part.paragraphs if p.text.strip()]
    text = "\n".join(body) + "\n" + "\n".join(c.text for t in d.tables for r in t.rows for c in r.cells)
    fonts = set(re.findall(r'w:ascii="([^"]+)"', xml))
    return {"kind": "docx", "pages": None, "text": text, "chars": len(text.strip()), "words": len(text.split()), "images": len([n for n in z.namelist() if n.startswith("word/media/")]), "fonts": sorted(fonts),
            "multi_column": bool(re.search(r'<w:cols[^>]*w:num="[2-9]"', xml)), "tables": len(d.tables), "layout_tables": layout_tables, "table_words": tw, "textboxes": xml.count("txbxContent") // 2 + (1 if "txbxContent" in xml and xml.count("txbxContent") == 1 else 0),
            "header_footer": "\n".join(hf), "scanned": False, "links": xml.count("<w:hyperlink")}


# ------------------------------------------------------------- Mode 1: readability
def _f(fid, title, status, sev, detail, section, fix, weight): return {"id": fid, "title": title, "status": status, "severity": sev, "detail": detail, "section": section, "fix": fix, "weight": weight}


def readability(feat, ctx=None):
    ctx = ctx or {}; t = feat["text"]; lines = [l.strip() for l in t.splitlines() if l.strip()]; pdf = feat["kind"] == "pdf"; out = []; words = max(1, feat["words"])
    heads = {}
    for l in lines:
        c = P.canon_heading(l)
        if c: heads.setdefault(c, l)
    body_lines = lines
    out.append(_f("structure", "Document opens without errors", "pass", "low", f"The {feat['kind'].upper()} file was parsed successfully.", "Document", "", 2))
    if feat["chars"] >= 300: out.append(_f("text_extractable", "Text can be extracted", "pass", "low", f"{feat['words']} words of text were extracted.", "Document", "", 10))
    else: out.append(_f("text_extractable", "Text can be extracted", "fail", "high", f"Only {feat['chars']} characters of text were extracted.", "Document", "Use a text-based DOCX or PDF, not an image or scan. Re-export from the original word processor.", 10))
    if pdf:
        if feat["scanned"]:
            oc = ocr_available(); out.append(_f("scanned", "PDF is not a scan", "fail", "high", "This PDF looks like a scanned image: it has little or no selectable text. OCR " + ("is available on this computer; run it from the import wizard." if oc else "is not installed (Tesseract), so scanned text cannot be read."), "Document", "Export a text-based PDF from the original document, or run OCR.", 6))
        else: out.append(_f("scanned", "PDF is not a scan", "pass", "low", "The PDF contains selectable text.", "Document", "", 6))
        out.append(_f("selectable_pdf", "PDF text is selectable", "pass" if feat["chars"] > 0 else "fail", "low" if feat["chars"] > 0 else "high", "Selectable text found." if feat["chars"] else "No selectable text.", "Document", "", 4))
    name = ctx.get("name") or ""; first = " ".join(lines[:6])
    nm_ok = bool(name) and name.split()[-1].lower() in first.lower() if name else bool(re.search(r"^[A-Z][a-z]+(?: [A-Z][a-z.\-']+){1,3}$", lines[0] if lines else ""))
    out.append(_f("name", "Candidate name detected at the top", "pass" if nm_ok else "warn", "low" if nm_ok else "medium", "Your name appears in the first lines." if nm_ok else "The name was not found in the first lines of extracted text.", "Contact", "Put your full name as the first line of the document body.", 6))
    em = P.EMAIL_RE.search(t); ph = [m for m in P.PHONE_RE.finditer(t) if sum(c.isdigit() for c in m.group(1)) >= 8]
    out.append(_f("email", "Email address detected", "pass" if em else "fail", "low" if em else "high", f"Found {em.group(0)}." if em else "No email address was found in the text.", "Contact", "Add a plain-text email address in the document body.", 5))
    out.append(_f("phone", "Phone number detected", "pass" if ph else "warn", "low" if ph else "medium", "A phone number was found." if ph else "No phone number was found.", "Contact", "Add a phone number with country code in the body.", 5))
    found = [s for s in ("experience", "education", "skills") if s in heads]; miss = [s for s in ("experience", "education", "skills") if s not in heads]
    st = "pass" if not miss else ("warn" if len(found) >= 2 else "fail")
    out.append(_f("sections", "Standard section headings detected", st, "low" if st == "pass" else ("medium" if st == "warn" else "high"), "Found: " + (", ".join(found) or "none") + (". Missing or unrecognised: " + ", ".join(miss) if miss else "."), "Structure", "Use conventional headings such as Work Experience, Education and Skills.", 10))
    odd = [l for l in lines if l.isupper() and 1 <= len(l.split()) <= 4 and not P.canon_heading(l) and not re.search(r"\d|@", l) and len(l) < 40]
    custom_titles = [x for x in (ctx.get("section_titles") or []) if not P.canon_heading(x)]
    nonstd = bool(custom_titles) if ctx.get("section_titles") is not None else len(odd) >= 4
    out.append(_f("heading_names", "Section headings use common names", "warn" if nonstd else "pass", "low", ("Unusual headings: " + ", ".join((custom_titles or odd)[:5]) + ". Some systems only recognise common names.") if nonstd else "Headings use common names.", "Structure", "Rename unusual headings to common equivalents (e.g. 'Work Experience').", 4))
    ranges = [l for l in lines if P.find_range(l)]; exp_n = ctx.get("experience_count")
    need = exp_n if exp_n else 1
    dt = "pass" if len(ranges) >= need else ("warn" if ranges else "fail")
    out.append(_f("dates", "Employment dates are structured", dt, "low" if dt == "pass" else "medium", f"{len(ranges)} date range(s) detected" + (f" for {exp_n} role(s)." if exp_n else "."), "Experience", "Write dates like 'Jan 2020 – Mar 2023' on each role.", 6))
    if pdf: ro = "warn" if feat["multi_column"] else "pass"
    else: ro = "warn" if (feat["multi_column"] or feat.get("layout_tables")) else "pass"
    out.append(_f("reading_order", "Reading order is linear", ro, "medium", "Text appears in a single flow." if ro == "pass" else "Content is arranged in columns or table cells; an ATS may read the columns interleaved or out of order.", "Layout", "Use a single-column template (ATS Classic/Modern/Compact/Executive/Technical) for online applications.", 5))
    PUA_BUL = set("\uf0b7\uf0a7\uf0d8\uf076\uf0fc\uf0a8\uf0be"); sym_bul = sum(1 for c in t if c in PUA_BUL)
    odd_chars = [c for c in ODD_CHARS.findall(t) if c not in PUA_BUL]; oc = len(odd_chars)
    if oc == 0 and sym_bul: out.append(_f("symbols", "No unusual symbols or icons", "warn", "low", f"{sym_bul} bullet(s) use a symbol font and extract as private-use characters; some parsers show them as '?'.", "Document", "Use a plain bullet character or the word processor's standard bullets with a normal font.", 4))
    else: out.append(_f("symbols", "No unusual symbols or icons", "pass" if oc == 0 else ("warn" if oc <= 5 else "fail"), "low" if oc <= 5 else "medium", "Only standard characters found." if oc == 0 else f"{oc} decorative or private-use characters found (icons, arrows, emoji).", "Document", "Replace icon glyphs with plain words (Email, Phone) and use simple bullets.", 4))
    spaced = [l for l in lines if re.fullmatch(r"(?:[A-Za-z&] ){4,}[A-Za-z&]", l)]
    out.append(_f("spaced_letters", "Headings are extracted as whole words", "warn" if spaced else "pass", "medium", ("Letter-spaced text is extracted as separate letters: " + ", ".join(spaced[:3]) + ". An ATS will not recognise those headings.") if spaced else "No letter-spaced headings.", "Structure", "Reduce character spacing on headings or choose a template without tracking.", 3))
    icf = [f for f in feat["fonts"] if ICON_FONTS.search(f) and not (sym_bul == 0 and "opensymbol" in f.lower())]
    out.append(_f("icon_fonts", "No icon or symbol fonts", "warn" if icf else "pass", "medium", ("Icon/symbol fonts in use: " + ", ".join(icf[:3])) if icf else "No icon fonts detected.", "Document", "Avoid Wingdings/Symbol/FontAwesome glyphs; some parsers drop them.", 3))
    if feat["images"]: out.append(_f("images", "Images do not carry text", "warn" if feat["scanned"] else "info", "low" if not feat["scanned"] else "high", f"{feat['images']} image(s) (photo, logo or QR). Text inside images cannot be read by an ATS; the plain-text contact details and URLs remain in the body.", "Layout", "Keep all important text as real text; photos and QR codes are optional.", 4))
    else: out.append(_f("images", "Images do not carry text", "pass", "low", "No images in the document.", "Layout", "", 4))
    mc = feat["multi_column"] or bool(feat.get("layout_tables"))
    out.append(_f("columns", "Single-column layout", "warn" if mc else "pass", "high" if mc else "low", "Multi-column or sidebar layout detected." if mc else "Single column.", "Layout", "Prefer a single-column template when applying through an online portal.", 6))
    if feat["tables"] is not None:
        share = feat.get("table_words", 0) / words; ts = "pass" if not feat["tables"] else ("warn" if share > 0.25 else "info")
        out.append(_f("tables", "Tables are not used for layout", ts, "medium", f"{feat['tables']} table(s), holding {share:.0%} of the text." if feat["tables"] else "No tables.", "Layout", "Avoid tables for layout; use paragraphs and simple bullets.", 4))
        out.append(_f("textboxes", "No floating text boxes", "fail" if feat["textboxes"] else "pass", "high" if feat["textboxes"] else "low", f"{feat['textboxes']} text box(es) found; many parsers skip text boxes." if feat["textboxes"] else "No text boxes.", "Layout", "Move text-box content into normal paragraphs.", 4))
    hf = feat.get("header_footer", "")
    if feat["kind"] == "docx":
        contact_in_hf = bool(P.EMAIL_RE.search(hf)) and not P.EMAIL_RE.search("\n".join(lines))
        if contact_in_hf: out.append(_f("header_footer", "Contact details are in the document body", "fail", "high", "Your email appears only in the header/footer; many systems ignore headers and footers.", "Contact", "Move contact details into the main body.", 4))
        elif hf.strip(): out.append(_f("header_footer", "Contact details are in the document body", "warn", "low", "A footer is present (name / page numbers). Some ATS parsers ignore or reorder footer text; your contact details are in the body, so nothing essential depends on it.", "Footer", "Keep contact details in the body (they are).", 4))
        else: out.append(_f("header_footer", "Contact details are in the document body", "pass", "low", "No header/footer dependency.", "Contact", "", 4))
    else:
        pages = max(1, feat["pages"]); foot = any(re.search(r"page\s*\d+\s*of\s*\d+", l, re.I) for l in lines)
        out.append(_f("header_footer", "Contact details are in the document body", "warn" if foot else "pass", "low", "A footer with page numbers was detected. Some ATS parsers ignore or reorder footer text; essential details should stay in the body." if foot else "No footer dependency.", "Footer", "", 4))
    pg = feat["pages"] or max(1, round(words / 500)); acad = ctx.get("family") == "academic"
    out.append(_f("page_count", "Length is reasonable", "pass" if pg <= 2 or acad else "warn", "low" if pg <= 3 else "medium", f"{pg} page(s)" + (" (academic CV: longer is normal)." if acad and pg > 2 else "."), "Length", "Most resumes work best at 1–2 pages.", 3))
    wpp = words / max(1, pg); dn = "pass" if 150 <= wpp <= 800 else "warn"
    out.append(_f("density", "Content density is reasonable", dn, "low", f"About {wpp:.0f} words per page." + ("" if dn == "pass" else (" Sparse." if wpp < 150 else " Very dense.")), "Length", "Aim for roughly 300–650 words per page.", 3))
    cr = MODEL["credit"]; num = den = 0.0
    for f in out:
        c = cr["warn"][f["severity"]] if f["status"] == "warn" else cr[f["status"]]; f["earned"] = round(f["weight"] * c, 2); num += f["earned"]; den += f["weight"]
    score = round(100 * num / den, 1) if den else 0; hi_fail = any(f["status"] == "fail" and f["severity"] == "high" for f in out)
    lab = label_for("readability", score) if not hi_fail else MODEL["labels"]["readability"][2][1]
    return {"kind": "readability", "model_version": MODEL["version"], "score": score, "label": lab, "applicable_weight": den, "findings": out,
            "summary": {k: sum(1 for f in out if f["status"] == k) for k in ("pass", "info", "warn", "fail")}, "features": {k: feat[k] for k in ("kind", "pages", "words", "images", "fonts", "multi_column", "tables", "textboxes", "scanned", "links")},
            "sections_found": sorted(heads), "ocr_available": ocr_available(), "disclaimer": MODEL["disclaimer"]}


# ------------------------------------------------------------- Mode 2: job-description match
SEC_PRIORITY = ["skills", "experience", "projects", "certifications", "education", "achievements", "custom", "summary"]


def _pieces(resume):
    P_ = {k: [] for k in SEC_PRIORITY}; pr = resume["profile"]
    P_["summary"] += [x for x in (pr.get("headline"), pr.get("designation"), pr.get("target_role"), resume.get("summary"), resume.get("objective")) if x]
    P_["skills"] += [f"{s['name']} {s['category']}" for s in resume["skills"] if s["name"]]
    for e in resume["experience"]: P_["experience"] += [x for x in [e["title"], e["company"], e["description"]] + e["bullets"] + [", ".join(e["tech"])] if x]
    for e in resume["projects"]: P_["projects"] += [x for x in [e["title"], e["role"], e["description"]] + e["responsibilities"] + e["achievements"] + [", ".join(e["tech"])] if x]
    for e in resume["certifications"]: P_["certifications"] += [x for x in (e["name"], e["issuer"]) if x]
    for e in resume["education"]: P_["education"] += [x for x in (e["degree"], e["field"], e["institution"], e["coursework"], e["description"]) if x]
    for e in resume["achievements"]: P_["achievements"] += [x for x in (e["title"], e["description"], e["result"]) if x]
    for c in resume["custom_sections"]:
        for e in c["items"]: P_["custom"] += [x for x in [e["title"], e["subtitle"], e["text"]] + e["bullets"] if x]
    return P_


def total_years(resume):
    iv = []
    for e in resume["experience"]:
        if not e["start"]: continue
        def ym(s): p = s.split("-"); return int(p[0]) * 12 + (int(p[1]) - 1 if len(p) > 1 else 0)
        from datetime import date
        t = date.today(); end = (t.year * 12 + t.month - 1) if (e["current"] or not e["end"]) else ym(e["end"]); iv.append((ym(e["start"]), max(end, ym(e["start"]))))
    iv.sort(); merged = []
    for a, b in iv:
        if merged and a <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], b)
        else: merged.append([a, b])
    return round(sum(b - a for a, b in merged) / 12, 1)


def job_match(resume, readability_report, jd, title="", company="", location="", url=""):
    reqs = P.extract_requirements(jd)
    if len(reqs) < 3: return {"kind": "job_match", "status": "insufficient", "message": "Too few recognisable skills or requirements were found in the job description. Paste the full text of the posting (responsibilities and requirements).", "disclaimer": MODEL["disclaimer"]}
    pcs = _pieces(resume); norm_pcs = {k: [P.norm(x) for x in v] for k, v in pcs.items()}; alltext = " ".join(P.norm(x) for v in pcs.values() for x in v); nwords = max(1, len(alltext.split()))
    terms = []; W = MODEL["weights"]
    for r in reqs:
        term = r["term"]; where = []; snippet = ""; via = ""; status = "missing"
        for sec in SEC_PRIORITY:
            for raw, nm in zip(pcs[sec], norm_pcs[sec]):
                v = P.term_in(nm, term)
                if v:
                    where.append(sec); snippet = snippet or raw[:160]; via = via or (v if v != P.norm(term) else ""); break
        strong = [s for s in where if s != "summary"]
        if strong: status = "matched"
        elif where: status = "partial"; via = via or ""
        else:
            toks = [w for w in P.norm(term).split() if w not in P.STOP]
            if len(toks) > 1:
                hit = [w for w in toks if re.search(r"(?<![\w+#])" + re.escape(w) + r"(?![\w+#])", alltext)]
                if hit and len(hit) < len(toks): status = "partial"; snippet = f"Only part of the phrase found: {', '.join(hit)}"
        cnt = sum(len(re.findall(r"(?<![\w+#])" + re.escape(v) + r"(?![\w+#])", alltext)) for v in P.term_variants(term))
        terms.append({"term": term, "kind": r["kind"], "status": status, "sections": sorted(set(where), key=SEC_PRIORITY.index), "evidence": snippet, "alias": via, "occurrences": cnt,
                      "summary_only": status == "partial" and where == ["summary"], "stuffed": cnt >= 8 or cnt / nwords > 0.04})
    wsum = sum(2 if t["kind"] == "required" else 1 for t in terms); got = sum((2 if t["kind"] == "required" else 1) * (1 if t["status"] == "matched" else 0.5 if t["status"] == "partial" else 0) for t in terms)
    stuffed = [t["term"] for t in terms if t["stuffed"]]; many_skills = len([s for s in resume["skills"] if s["name"]]) > 45
    penalty = min(0.3, 0.1 * len(stuffed) + (0.1 if many_skills else 0)); kw_pts = round(W["keywords"] * (got / wsum) * (1 - penalty), 1)
    # title + experience
    pr = resume["profile"]; own = " ".join(P.norm(x) for x in [pr.get("headline", ""), pr.get("designation", ""), pr.get("target_role", "")] + [e["title"] for e in resume["experience"]])
    tgt = title.strip() or next((l for l in (jd or "").splitlines() if l.strip() and len(l.split()) <= 10), "")
    gen = {"senior", "junior", "lead", "principal", "staff", "manager", "engineer", "specialist", "associate", "i", "ii", "iii", "the", "and", "of"}
    tt = [w for w in P.norm(tgt).split() if w not in P.STOP]; core = [w for w in tt if w not in gen] or tt
    title_ratio = (sum(1 for w in core if re.search(r"\b" + re.escape(w.rstrip("s")), own)) / len(core)) if core else None
    t_pts = round(10 * title_ratio, 1) if title_ratio is not None else 5.0
    yrs = total_years(resume); need = P.required_years(jd)
    y_pts = round(10 * min(1, yrs / need), 1) if need else (10.0 if yrs >= 1 else 5.0)
    # education / certs
    dreq = P.required_degree(jd); have_lvl = P.degree_level(" ".join(f"{e['degree']} {e['field']}" for e in resume["education"]))
    certs_req = sorted({P.norm(m.group(0)) for m in P.CERT_RE.finditer(jd or "")}); cert_text = " ".join(P.norm(x) for x in pcs["certifications"] + pcs["skills"] + pcs["summary"] + pcs["education"])
    cert_hit = [c for c in certs_req if P.term_in(cert_text, c)]
    parts = []
    if dreq: parts.append(("degree", 1.0 if have_lvl >= dreq[1] else 0.5 if have_lvl else 0.0))
    if certs_req: parts.append(("certs", len(cert_hit) / len(certs_req)))
    e_pts = round(W["education_certs"] * (sum(v for _, v in parts) / len(parts)), 1) if parts else float(W["education_certs"])
    p_pts = round(W["parser"] * (readability_report["score"] / 100), 1) if readability_report else 0.0
    checks = {"name": bool(pr.get("full_name")), "email": bool(pr.get("email")), "phone": bool(pr.get("phone")), "location": bool(pr.get("city") or pr.get("country")), "headline": bool(pr.get("headline") or pr.get("target_role")),
              "summary": len((resume.get("summary") or "").split()) >= 25, "experience_dates": any(e["start"] for e in resume["experience"]), "education": bool(resume["education"]),
              "skills": len([s for s in resume["skills"] if s["name"]]) >= 5, "link": any(L["url"] for L in pr["links"])}
    c_pts = float(sum(checks.values())); total = round(kw_pts + t_pts + y_pts + e_pts + p_pts + c_pts, 1)
    cats = {"keywords": {"points": kw_pts, "max": W["keywords"], "explain": f"{sum(1 for t in terms if t['status']=='matched')} matched, {sum(1 for t in terms if t['status']=='partial')} partial, {sum(1 for t in terms if t['status']=='missing')} missing of {len(terms)} terms (required terms count double, partial counts half)." + (f" Repetition penalty {int(penalty*100)}% for: {', '.join(stuffed)}." if penalty else "")},
            "title_experience": {"points": round(t_pts + y_pts, 1), "max": W["title_experience"], "explain": f"Title relevance {t_pts}/10 (target '{tgt or 'not given'}'). Experience {y_pts}/10: about {yrs} years of dated experience" + (f" versus {need}+ requested." if need else "; no minimum stated.")},
            "education_certs": {"points": e_pts, "max": W["education_certs"], "explain": ("Degree requirement: " + (dreq[0] + (" met" if have_lvl >= dreq[1] else " not shown") if dreq else "none stated") + ". Certifications requested: " + (", ".join(certs_req) + f" ({len(cert_hit)} found)" if certs_req else "none stated") + ".")},
            "parser": {"points": p_pts, "max": W["parser"], "explain": f"Readability score {readability_report['score'] if readability_report else 'n/a'} of 100 scaled to {W['parser']} points."},
            "completeness": {"points": c_pts, "max": W["completeness"], "explain": "Present: " + ", ".join(k for k, v in checks.items() if v) + (". Missing: " + ", ".join(k for k, v in checks.items() if not v) if not all(checks.values()) else ".")}}
    sug = []
    for t in terms:
        if t["status"] == "missing" and t["kind"] == "required": sug.append({"type": "missing_required", "term": t["term"], "text": f"The posting lists '{t['term']}' as required and it is not in your resume. If you genuinely have this experience, add it where it fits (Skills, or a bullet under the relevant job). If you do not, leave it out."})
        elif t["status"] == "partial": sug.append({"type": "partial", "term": t["term"], "text": (f"'{t['term']}' appears only in your summary. If true, support it with evidence in an Experience or Project bullet." if t["summary_only"] else f"'{t['term']}' is only partly covered ({t['evidence']}). Use the posting's exact wording if it accurately describes your experience.")})
    sug += [{"type": "preferred_missing", "term": t["term"], "text": f"Preferred: '{t['term']}'. Add only if you have it."} for t in terms if t["status"] == "missing" and t["kind"] == "preferred"][:4]
    if stuffed: sug.append({"type": "stuffing", "text": f"Terms repeated many times ({', '.join(stuffed)}). Repetition does not help; mention each skill naturally once or twice."})
    if many_skills: sug.append({"type": "stuffing", "text": "More than 45 skills listed. Keep the skills most relevant to this job."})
    if title_ratio is not None and title_ratio < 0.5: sug.append({"type": "title", "text": f"Your headline and job titles share little with '{tgt}'. If it accurately describes your role you may use it in your headline; do not rename real past job titles."})
    if need and yrs < need: sug.append({"type": "experience", "text": f"The posting asks for {need}+ years; your dated experience adds up to about {yrs}. Check that every relevant role and date is included. Never extend dates."})
    if dreq and have_lvl < dreq[1]: sug.append({"type": "education", "text": f"The posting mentions a {dreq[0]}'s level qualification that is not shown in your Education section."})
    for c in certs_req:
        if c not in cert_hit: sug.append({"type": "cert", "text": f"The posting mentions '{c}'. List it only if you hold it."})
    for f in (readability_report or {}).get("findings", []):
        if f["status"] in ("fail", "warn") and f["severity"] in ("high", "medium"): sug.append({"type": "readability", "text": f"{f['title']}: {f['fix'] or f['detail']}"})
    if not sug: sug.append({"type": "ok", "text": "No gaps detected against this posting. Re-read it once more to check tone and priorities."})
    rq = [t for t in terms if t["kind"] == "required"]; pf = [t for t in terms if t["kind"] == "preferred"]
    return {"kind": "job_match", "status": "ok", "model_version": MODEL["version"], "score": total, "label": label_for("match", total), "categories": cats, "terms": terms,
            "matched": [t["term"] for t in terms if t["status"] == "matched"], "partial": [t["term"] for t in terms if t["status"] == "partial"], "missing": [t["term"] for t in terms if t["status"] == "missing"],
            "required_qualifications": rq, "preferred_qualifications": pf, "suggestions": sug, "stuffed": stuffed, "years": {"resume": yrs, "required": need},
            "inputs": {"title": title, "company": company, "location": location, "url": url, "jd_hash": jd_hash(jd), "terms_found": len(terms)}, "disclaimer": MODEL["disclaimer"]}
