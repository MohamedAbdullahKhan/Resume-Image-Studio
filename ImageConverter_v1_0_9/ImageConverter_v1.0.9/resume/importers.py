"""Import DOCX / text PDF / TXT into the canonical resume model with per-field confidence and an 'unmapped' list. Heuristic by nature: always reviewed by the user before saving."""
import io, re, zipfile
from . import parsers as P, schemas as S, scoring as SC, security as sec

BUL = re.compile(r"^\s*(?:[•·▪■◦●○➢➤►▶✓✔]\s*|\uf0b7\s*|\uf0a7\s*|[\-–—*>»]\s+|\d{1,2}[.)]\s+)")
COMPANY_WORDS = re.compile(r"\b(inc|ltd|llc|llp|corp|corporation|company|co\.|technologies|systems|solutions|bank|group|gmbh|plc|limited|university|institute|services|consulting|telecom|labs|insurance|trading|logistics|industries|holdings|enterprises|international|hospital|hotel|school|college|fze|fzco|pvt|private)\b", re.I)
TITLE_WORDS = re.compile(r"\b(engineer|manager|executive|analyst|officer|specialist|administrator|admin|developer|consultant|lead|director|assistant|supervisor|technician|coordinator|accountant|driver|clerk|intern|trainee|head|architect|associate|representative|agent|designer|tester|auditor|programmer|secretary|receptionist|salesman|saleswoman|sales|teacher|nurse|cashier|operator|foreman|mechanic|electrician|messenger|courier|storekeeper|president|chief|owner|founder|partner|advisor|adviser|planner|buyer|controller|helper|worker|attendant|guard|chef|cook|waiter|barista|support|scientist|researcher|lecturer|professor|trainer|instructor|handler|inspector|surveyor|estimator|strategist|translator|writer|editor|producer|pharmacist|doctor|physician|technologist|apprentice|fellow)\b", re.I)
EDU_INST = re.compile(r"\b(university|college|institute|school|academy|polytechnic|institution|campus|vidyalaya|board)\b", re.I)
LINK_LINE = re.compile(r"^(https?://)?[\w.\-]+\.[a-z]{2,6}(/\S*)?$", re.I)
LABEL = re.compile(r"^(technologies|tools|tech stack|environment|skills used|gpa|cgpa|grade|credential id|issued|expires|honou?rs|coursework)\b|^[A-Za-z ]{2,22}:\s", re.I)
DEGREE = re.compile(r"\b(ph\.?d|doctorate|master|msc|m\.sc|mba|m\.s\.|m\.?tech|m\.?e\.|bachelor|bsc|b\.sc|b\.eng|b\.?tech|b\.?e\.|b\.s\.|b\.a\.|bca|mca|b\.?com|m\.?com|diploma|associate degree|certificate in|high school|secondary school|hsc|ssc|a-levels?|o-levels?|degree)\b", re.I)
EMP_TYPES = re.compile(r"^(full[- ]time|part[- ]time|contract|internship|freelance|self[- ]employed|volunteer|permanent|temporary)$", re.I)
BARE = re.compile(r"(?<![@\w.\-/])(?:[a-z0-9][a-z0-9\-]*\.)+(?:com|io|net|org|dev|me|co|ae|in|uk|app|tech|info|ai|us|ca|au|sa|qa|pk|site|online|xyz)(?:/[^\s,;|)]*)?(?![\w@])", re.I)
LOC_TAIL = re.compile(r"^[A-Za-z][A-Za-z .'\-]{1,30}$")


def _is_head(t):
    t = (t or "").strip()
    return bool(P.canon_heading(t)) or (t.isupper() and 1 <= len(t.split()) <= 4 and len(t) >= 5 and not re.search(r"\d|@|\|", t))


def _depth0_split(t, seps=","):
    out, cur, d = [], "", 0
    for ch in t:
        if ch in "([": d += 1
        elif ch in ")]": d = max(0, d - 1)
        if ch in seps and d == 0: out.append(cur); cur = ""
        else: cur += ch
    out.append(cur); return [x.strip() for x in out if x.strip()]


def unwrap(lines, reflow=True):
    """Blank lines are dropped (kept as a 'gap' flag) and, for PDF/TXT, wrapped lines are joined back into the logical line / bullet they belong to."""
    texts = sorted(len(l["text"]) for l in lines if l["text"]); ref = max(40, texts[int(len(texts) * 0.9)] if texts else 80); out = []; gap = False
    for l in lines:
        t = l["text"].strip()
        if not t: gap = True; continue
        prev = out[-1] if out else None; join = False
        if reflow and prev and not gap and not l["bullet"] and not _is_head(t) and not _is_head(prev["text"]):
            pt = prev["text"]; unbalanced = pt.count("(") > pt.count(")"); term = pt.rstrip().endswith((".", "!", "?", ":")); near = len(re.sub(r"\s{2,}", " ", pt)) >= 0.72 * ref; para = prev["bullet"] or len(pt.split()) >= 6
            if re.match(r"^[A-Z][\w &/+\-]{1,40}:\s+\S", t) and ":" in pt: join = False   # next "Category: items" line of a skills block
            elif unbalanced: join = True
            elif _anchor(t) or _anchor(pt): join = False
            elif re.search(r"[,;&/|\-–—]$", pt) or re.search(r"\b(and|or|with|for|to|of|in|the|a|an|on|at|by)$", pt, re.I): join = para or pt.endswith("|")
            elif near and para and (not term or t[:1].islower()): join = True
        if join: prev["text"] = (prev["text"] + ("" if prev["text"].endswith("-") and t[:1].islower() else " ") + t).strip()
        else: out.append({"text": t, "bullet": l["bullet"], "style": l.get("style", ""), "gap": gap})
        gap = False
    return out


def extract_lines(kind, data, ocr=False):
    notes, urls, scanned = [], [], False
    if kind == "docx":
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        d = Document(io.BytesIO(data)); lines = []
        def add(par):
            t = par.text.strip(); sn = par.style.name if par.style is not None else ""
            lines.append({"text": t, "bullet": bool(BUL.match(par.text)) or "List" in sn or par._p.pPr is not None and par._p.pPr.numPr is not None, "style": sn})
        for el in d.element.body.iterchildren():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "p": add(Paragraph(el, d))
            elif tag == "tbl":
                for row in Table(el, d).rows:
                    seen = set()
                    for c in row.cells:
                        if id(c._tc) in seen: continue
                        seen.add(id(c._tc))
                        for par in c.paragraphs: add(par)
        for rel in d.part.rels.values():
            if "hyperlink" in rel.reltype and rel.is_external: urls.append(rel.target_ref)
        return unwrap(lines, reflow=False), urls, notes, False
    if kind == "pdf":
        import fitz
        doc = fitz.open(stream=data, filetype="pdf"); text = []
        for p in doc: text.append(p.get_text("text", sort=True)); urls += [l["uri"] for l in p.get_links() if l.get("uri")]
        t = "\n".join(text); n = max(1, len(doc))
        if len(t.strip()) < 120 * n:
            scanned = True
            if ocr and SC.ocr_available():
                td = fitz.get_tessdata(); out = []
                for p in doc: out.append(fitz.open("pdf", p.get_pixmap(dpi=200).pdfocr_tobytes(language="eng", tessdata=td))[0].get_text())
                t = "\n".join(out); notes.append("OCR was applied (English). Review every field carefully: OCR can misread characters.")
            else: notes.append("This PDF contains little or no selectable text (it looks scanned). " + ("Tick 'Run OCR' to extract it." if SC.ocr_available() else "OCR (Tesseract) is not installed, so nothing could be extracted."))
    else:
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try: t = data.decode(enc); break
            except UnicodeDecodeError: continue
    lines = []
    for l in t.splitlines():
        s = l.rstrip()
        if re.match(r"^\s*(.{0,60}\|\s*)?page\s+\d+\s*(of|/)\s*\d+\s*$", s, re.I): continue   # page footers repeated on every page
        lines.append({"text": s.strip(), "bullet": bool(BUL.match(s)), "style": ""})
    return unwrap(lines), urls, notes, scanned


def _clean(l): return BUL.sub("", l["text"]).strip()


def _split_title_company(parts):
    parts = [p.strip(" ,|–-—@") for p in parts if p.strip(" ,|–-—@")]
    if not parts: return "", ""
    if len(parts) == 1:
        m = re.split(r"\s+(?:at|@)\s+|\s+[|–—]\s+|\s+-\s+", parts[0], maxsplit=1)
        if len(m) == 2: return (m[0], m[1]) if not (COMPANY_WORDS.search(m[0]) and TITLE_WORDS.search(m[1])) else (m[1], m[0])
        return parts[0], ""
    a, b = parts[0], parts[1]
    if (TITLE_WORDS.search(b) and not TITLE_WORDS.search(a)) or (COMPANY_WORDS.search(a) and not COMPANY_WORDS.search(b) and not TITLE_WORDS.search(a)): a, b = b, a
    return a, b


def _company_loc(seg):
    """'Orient Insurance, Dubai, UAE' -> ('Orient Insurance', 'Dubai, UAE'); 'Acme, Inc.' stays whole."""
    parts = _depth0_split(seg)
    if len(parts) >= 2 and len(parts) - 1 <= 2 and not re.fullmatch(r"(inc|llc|ltd|co|corp|llp|plc)\.?", parts[1], re.I) and all(LOC_TAIL.match(x) and len(x.split()) <= 4 for x in parts[1:]):
        return parts[0], ", ".join(parts[1:])
    return seg, ""


def _anchor(t):
    """A line is an entry anchor when its date range sits at an edge or after a separator (not in the middle of a sentence)."""
    rg = P.find_range(t)
    if not rg or len(t.split()) > 30: return None
    a, b = rg["span"]
    return rg if (b >= len(t.rstrip()) - 2 or a <= 2 or t[:a].rstrip().endswith(("|", "·", "(", "-", "–", "—", ","))) else None


def group_dated(lines):
    """Entries are anchored on lines that carry a date range; up to two short non-bullet lines above the anchor are its heading lines."""
    idx = [i for i, l in enumerate(lines) if l["text"] and not l["bullet"] and _anchor(l["text"])]
    starts = []
    for k, i in enumerate(idx):
        h, j = 0, i - 1
        lo = idx[k - 1] + 1 if k else 0
        while j >= lo and h < 2 and lines[j]["text"] and not lines[j]["bullet"] and len(lines[j]["text"].split()) <= 14 and not lines[j]["text"].rstrip().endswith(".") and not LABEL.match(lines[j]["text"]): h += 1; j -= 1
        starts.append(i - h)
    out = []
    for k, i in enumerate(idx):
        end = starts[k + 1] if k + 1 < len(idx) else len(lines)
        rg = P.find_range(lines[i]["text"]); head = [lines[x]["text"] for x in range(starts[k], i)]
        rest = (lines[i]["text"][:rg["span"][0]] + " " + lines[i]["text"][rg["span"][1]:]).strip(" ,|–-—()·")
        if rest: head.append(rest)
        out.append({"head": head, "range": rg, "body": lines[i + 1:end], "line_idx": (starts[k], end)})
    lead = lines[:starts[0]] if idx else lines
    return out, lead


def exp_head(head):
    """Title / company / type / location from the heading lines of a job, whatever order they come in."""
    segs = [x.strip() for h in head for x in re.split(r"\s+[|·•]\s+|\s{3,}", h) if x.strip(" ,|–-—")]
    typ = ""; rest = []
    for x in segs:
        if EMP_TYPES.match(x.strip()): typ = next((t for t in S.EMPLOYMENT if t.lower().replace("-", " ") == x.strip().lower().replace("-", " ")), "")
        else: rest.append(x)
    title = company = loc = ""
    ti = next((i for i, x in enumerate(rest) if TITLE_WORDS.search(x) and not (COMPANY_WORDS.search(x) and not TITLE_WORDS.search(x))), None)
    if ti is not None:
        title = rest.pop(ti)
        if rest:
            ci = next((i for i, x in enumerate(rest) if COMPANY_WORDS.search(x)), 0); company, loc = _company_loc(rest.pop(ci))
            for x in rest:
                if not loc and re.match(r"^[A-Z][A-Za-z .'\-]+,\s*[A-Z]", x): loc = x
    else:
        title, company = _split_title_company(rest[:2]); 
        if company: company, loc = _company_loc(company)
        for x in rest[2:]:
            if not loc and "," in x: loc = x
    return title.strip(" ,|–-—"), company.strip(" ,|–-—"), typ, loc


def body_split(body, tech_lines=True):
    """Bullets stay bullets; plain lines become the description (or bullets when there is no bullet at all). Nothing is thrown away."""
    bl = [_clean(l) for l in body if l["bullet"] and l["text"]]; plain = [l["text"] for l in body if not l["bullet"] and l["text"]]
    if bl: return bl, "\n".join(plain)
    if len(plain) >= 2: return plain, ""
    return [], "\n".join(plain)


def _tech_split(body):
    tech, rest = [], []
    for l in body:
        m = re.match(r"^(technologies|tools|tech stack|environment|skills used)\s*[:\-]\s*(.+)$", l["text"], re.I)
        if m: tech += [x.strip() for x in re.split(r"[,;|]", m.group(2)) if x.strip()]
        else: rest.append(l)
    return tech, rest


def parse(lines, urls, source):
    r = S.new_resume(); conf = {}; unm = []; stats = {}
    texts = [l["text"] for l in lines]; first_head = next((i for i, l in enumerate(lines) if l["text"] and P.canon_heading(l["text"]) and not l["bullet"]), len(lines))
    head = [(i, lines[i]["text"]) for i in range(first_head) if lines[i]["text"]]; used = set(); prof = r["profile"]
    full = "\n".join(texts); em = P.EMAIL_RE.search("\n".join(t for _, t in head) or full)
    if em: prof["email"] = em.group(0); conf["email"] = "high"
    else:
        em = P.EMAIL_RE.search(full)
        if em: prof["email"] = em.group(0); conf["email"] = "medium"
    for i, t in head:
        for m in P.PHONE_RE.finditer(t):
            digits = re.sub(r"\D", "", m.group(1))
            if 9 <= len(digits) <= 15 and not prof["phone"]:
                g = m.group(1).strip()
                if g.startswith("+"):
                    sp = g.split(None, 1); prof["country_code"], prof["phone"] = (sp[0], sp[1]) if len(sp) == 2 else ("", g)
                else: prof["phone"] = g
                conf["phone"] = "high"
    allurls = list(dict.fromkeys([u for u in urls if u.startswith("http")] + [m.group(0).rstrip(".,);") for m in P.URL_RE.finditer(full)] + [m.group(0).rstrip(".,);") for m in BARE.finditer("\n".join(t for _, t in head))]))
    links = []
    for u in allurls:
        u2 = sec.norm_url(u)
        if not u2 or u2.startswith("mailto") or any(u2.rstrip("/").lower() == x["url"].rstrip("/").lower() for x in links): continue
        ty = "linkedin" if "linkedin.com" in u2 else "github" if "github.com" in u2 else "portfolio"
        links.append({"type": ty, "label": {"linkedin": "LinkedIn", "github": "GitHub"}.get(ty, "Portfolio"), "url": u2, "qr": False})
    if links: prof["links"] = links[:6]; conf["links"] = "high"
    name = None
    for i, t in head:
        w = t.split()
        if 2 <= len(w) <= 5 and "@" not in t and not re.search(r"\d|https?:|www\.", t) and all(re.match(r"^[^\W\d_][\w.'\-]*$", x) for x in w) and not P.canon_heading(t): name = (i, t); break
    if name: prof["full_name"] = name[1].title() if name[1].isupper() else name[1]; used.add(name[0]); conf["name"] = "high" if name[0] == head[0][0] else "medium"
    else: conf["name"] = "low"
    if name:
        for i, t in head:
            if i > name[0] and len(t.split()) <= 14 and "@" not in t and not re.search(r"\d{4}|https?:|www\.", t) and not P.PHONE_RE.search(t) and not re.match(r"^[A-Z][\w .'-]+,\s*[A-Z]", t): prof["headline"] = t; used.add(i); conf["headline"] = "medium"; break
    LOC = re.compile(r"^[A-Z][A-Za-z .'\-]+,\s*[A-Z][A-Za-z .'\-]+(,\s*[A-Z][A-Za-z .'\-]+)?$")
    for i, t in head:
        segs = [x.strip() for x in re.split(r"\s*[|•·;]\s*|\s{3,}", t) if x.strip()]; ok = 0
        for sg in segs:
            if P.EMAIL_RE.fullmatch(sg) or P.PHONE_RE.fullmatch(sg) or BARE.fullmatch(sg) or re.match(r"^(https?://|www\.|linkedin|github)", sg, re.I): ok += 1
            elif LOC.match(sg) and not re.search(r"\d", sg) and len(sg.split()) <= 6:
                parts = [x.strip() for x in sg.split(",")]
                if not prof["city"]: prof["city"] = parts[0]; prof["country"] = parts[-1] if len(parts) > 1 else ""; prof["region"] = parts[1] if len(parts) == 3 else ""; conf["location"] = "medium"
                ok += 1
        if segs and ok == len(segs): used.add(i)
        elif i not in used and (P.EMAIL_RE.search(t) or P.URL_RE.search(t)) and len(t.split()) <= 8: used.add(i)
    for i, t in head:
        if i not in used: unm.append({"idx": i, "text": t, "from": "header"})
    # sections
    secs = []; cur = None
    for i in range(first_head, len(lines)):
        l = lines[i]; h = P.canon_heading(l["text"]) if l["text"] and not l["bullet"] else None
        if not h and l["text"] and not l["bullet"] and l["text"].isupper() and 1 <= len(l["text"].split()) <= 4 and not re.search(r"\d|@", l["text"]) and 5 <= len(l["text"]) < 40: h = "custom:" + l["text"].title()
        if h: cur = {"id": h, "title": l["text"], "lines": [], "start": i}; secs.append(cur)
        elif cur is not None: cur["lines"].append((i, l))
    def custom(kind, title, items):
        c = S.new_custom_section(kind if kind in S.CUSTOM_KINDS else "custom", title.title() if title.isupper() else title)
        if c["kind"] in ("languages", "interests", "memberships"): items = [y for x in items for y in _depth0_split(x, ",;•|")]
        c["items"] = [{"id": S._id(), "title": x[:300], "subtitle": "", "date": "", "text": "", "bullets": [], "url": ""} for x in items[:60]]; r["custom_sections"].append(c)
    for sc in secs:
        sid = sc["id"]; ls = [l for _, l in sc["lines"]]; tx = [l["text"] for l in ls if l["text"]]
        if sid in ("summary", "objective"): r[sid] = "\n".join(_clean(l) for l in ls if l["text"]).strip(); conf[sid] = "high"
        elif sid == "experience":
            ents, lead = group_dated(ls)
            for l in lead:
                if l["text"]: unm.append({"idx": next(i for i, x in sc["lines"] if x is l), "text": l["text"], "from": "experience"})
            for en in ents:
                tech, body = _tech_split(en["body"]); rg = en["range"]; tt, co, typ, loc = exp_head(en["head"])
                fb = next((l for l in body if l["text"]), None)
                if (not co or not tt) and fb and not fb["bullet"] and len(fb["text"].split()) <= 14 and not fb["text"].rstrip().endswith(".") and not LABEL.match(fb["text"]):   # "Company · Full-time · City" line under the title
                    seg = [x.strip() for x in re.split(r"\s+[·|–—]\s+|\s{2,}", fb["text"]) if x.strip()]; body = [l for l in body if l is not fb]
                    if not tt and not TITLE_WORDS.search(seg[0]) is None: tt = seg.pop(0)
                    elif seg: co, l0 = _company_loc(seg.pop(0)); loc = loc or l0
                    for x in seg:
                        if EMP_TYPES.match(x): typ = next((t for t in S.EMPLOYMENT if t.lower().replace("-", " ") == x.lower().replace("-", " ")), typ)
                        elif "," in x and not re.search(r"\d{3,}", x): loc = loc or x
                bl, desc = body_split(body)
                e = S.clean_entry(S.FIELDS["experience"], {"title": tt, "company": co, "start": rg["start"], "end": rg["end"], "current": rg["current"], "description": desc, "bullets": bl, "tech": tech, "type": typ, "location": loc}, [], "")
                r["experience"].append(e); stats.setdefault("experience_conf", []).append("high" if tt and co else "medium" if tt or co else "low")
            conf["experience"] = ("high" if ents and all(c == "high" for c in stats["experience_conf"]) else "medium") if ents else "low"
        elif sid == "education":
            ents, lead = group_dated(ls)
            if not ents:   # no date ranges: group by degree/institution keyword lines
                cur_e = None; ents = []
                for l in ls:
                    if not l["text"]: continue
                    if DEGREE.search(l["text"]) or EDU_INST.search(l["text"]):
                        if cur_e is None or (cur_e["has_deg"] and DEGREE.search(l["text"])) or (cur_e["has_inst"] and EDU_INST.search(l["text"]) and not DEGREE.search(l["text"]) and False): cur_e = {"head": [], "range": None, "body": [], "has_deg": False, "has_inst": False}; ents.append(cur_e)
                        cur_e["head"].append(l["text"]); cur_e["has_deg"] |= bool(DEGREE.search(l["text"])); cur_e["has_inst"] |= bool(EDU_INST.search(l["text"]))
                    elif cur_e: cur_e["body"].append(l)
                    else: unm.append({"idx": next(i for i, x in sc["lines"] if x is l), "text": l["text"], "from": "education"})
            for en in ents:
                deg = inst = field = eloc = ""; extra = []
                segs = [x.strip() for h in en["head"] for x in re.split(r"\s+[|·•]\s+|;", h) if x.strip(" ,|–-—")]
                fb = next((l for l in en["body"] if l["text"]), None)
                if fb and not inst and EDU_INST.search(fb["text"]) and not any(EDU_INST.search(x) for x in segs): segs.append(fb["text"]); en["body"] = [l for l in en["body"] if l is not fb]
                for sg in segs:
                    both = DEGREE.search(sg) and EDU_INST.search(sg)
                    pieces = _depth0_split(sg) if both or EDU_INST.search(sg) else [sg]
                    if both:
                        for pc in pieces:
                            if DEGREE.search(pc) and not deg: deg = pc
                            elif EDU_INST.search(pc) and not inst: inst = pc
                            else: eloc = (eloc + ", " + pc).strip(", ")
                    elif EDU_INST.search(sg) and not inst: inst = pieces[0]; eloc = (eloc + ", " + ", ".join(pieces[1:])).strip(", ")
                    elif DEGREE.search(sg) and not deg: deg = sg
                    else: extra.append(sg)
                if not deg and extra: deg = extra.pop(0)
                if not inst and extra: inst = extra.pop(0)
                if extra and not eloc: eloc = ", ".join(extra); extra = []
                dm = re.match(r"^(.*?)\s+[–—-]\s+(.+)$", deg) or re.match(r"^(.*?)\s+in\s+(.+)$", deg, re.I) or re.match(r"^([^()]+?)\s*\((.+)\)$", deg)
                if dm and DEGREE.search(dm.group(1)) and not DEGREE.fullmatch(dm.group(2).strip()): deg, field = dm.group(1).strip(" ,-–"), dm.group(2).strip(" ,.")
                gpa = next((re.search(r"(?:gpa|cgpa|grade|percentage)[:\s]*([\d./]+\w*)", l["text"], re.I).group(1) for l in en["body"] if re.search(r"(?:gpa|cgpa|grade|percentage)[:\s]*[\d./]+", l["text"], re.I)), "")
                rg = en["range"]; yr = P.YEAR_RE.findall(" ".join(en["head"]))
                e = S.clean_entry(S.FIELDS["education"], {"degree": deg, "field": field, "institution": inst, "start": rg["start"] if rg else "", "end": (rg["end"] if rg else (yr[-1] if yr else "")), "current": bool(rg and rg["current"]), "gpa": gpa, "location": eloc.strip(" .,"),
                                                         "description": "\n".join(l["text"] for l in en["body"] if l["text"] and not re.search(r"gpa|cgpa", l["text"], re.I))}, [], "")
                r["education"].append(e)
            conf["education"] = "high" if r["education"] and all(e["institution"] and e["degree"] for e in r["education"]) else "medium" if r["education"] else "low"
        elif sid == "skills":
            n = 0
            for l in ls:
                t = _clean(l)
                if not t: continue
                m = re.match(r"^([^:]{2,45}):\s*(.+)$", t); cat = ""
                if m: cat, t = m.group(1).strip(), m.group(2)
                for x in _depth0_split(t, ",;•|·")[:80]:
                    if len(x) <= 70 and n < 200: r["skills"].append(S.clean_entry(S.FIELDS["skills"], {"name": x.rstrip("."), "category": cat}, [], "")); n += 1
                    else: unm.append({"idx": next(i for i, y in sc["lines"] if y is l), "text": x, "from": "skills"})
            conf["skills"] = "high" if n >= 3 else "medium" if n else "low"
        elif sid == "certifications":
            cur_c = None
            for l in ls:
                t = _clean(l)
                if not t: continue
                m = re.match(r"^credential id\s*[:#]?\s*(.+)$", t, re.I)
                if m and cur_c is not None: cur_c["credential_id"] = m.group(1).strip(); continue
                cols = [x.strip() for x in re.split(r"\s{2,}|\t", t) if x.strip()]; datepart = cols[1] if len(cols) > 1 else ""
                has_date = bool(re.search(r"\b(issued|expires|no expiry)\b|\b(19|20)\d{2}\b", t, re.I)); name = cols[0]
                if cur_c is not None and not cur_c.get("issuer") and not cur_c.get("issued") and has_date and re.search(r"\b(issued|expires|no expiry)\b", t, re.I) and not re.search(r"certif|licen", re.split(r"\s+[·|]\s+", t)[0], re.I):
                    segs = [x.strip() for x in re.split(r"\s+[·|]\s+", t) if x.strip()]; ds = re.findall(P._D, t, re.I)   # "Issuer · Issued Apr 2021 · Expires Apr 2024" under the certificate name
                    cur_c["issuer"] = "" if re.match(r"(issued|expires|no expiry)", segs[0], re.I) else segs[0][:300]; cur_c["issued"] = P.parse_date(ds[0]) if ds else ""; cur_c["expires"] = P.parse_date(ds[1]) if len(ds) > 1 else ""; cur_c["no_expiry"] = bool(re.search(r"no expiry|does not expire", t, re.I)); continue
                if has_date or cur_c is None or re.search(r"certif|licen|ccn|cissp|pmp|itil|comptia|az-|aws|azure", name, re.I) and cur_c.get("issuer"):
                    nm = re.sub(r"\s*[(\[]?(issued|expires|valid)[^)\]]*[)\]]?$", "", name, flags=re.I).strip(" ,-–·")
                    yrs = P.YEAR_RE.findall(datepart or t); iss = ""
                    parts = [x.strip() for x in re.split(r"\s+[|–—]\s+|\s+-\s+", nm) if x.strip()]
                    if len(parts) >= 2: nm, iss = parts[0], parts[1]
                    cur_c = {"name": nm, "issuer": iss, "issued": (P.parse_date(re.search(P._D, datepart or t, re.I).group(0)) if re.search(P._D, datepart or t, re.I) else ""), "no_expiry": bool(re.search(r"no expiry|does not expire", t, re.I)),
                             "expires": (P.parse_date(re.findall(P._D, datepart or t, re.I)[-1]) if len(re.findall(P._D, datepart or t, re.I)) > 1 else "")}
                    r["certifications"].append(S.clean_entry(S.FIELDS["certifications"], cur_c, [], "")); cur_c = r["certifications"][-1]
                elif not cur_c.get("issuer") and len(t.split()) <= 8: cur_c["issuer"] = t[:300]
                else: unm.append({"idx": next(i for i, x in sc["lines"] if x is l), "text": l["text"], "from": "certifications"})
            conf["certifications"] = "medium" if r["certifications"] else "low"
        elif sid in ("achievements", "projects"):
            blocks, curb = [], []
            for l in ls:
                if l.get("gap") and curb: blocks.append(curb); curb = []
                if not l["text"]: continue
                elif not l["bullet"] and curb and any(x["bullet"] for x in curb) and not LABEL.match(l["text"]) and not P.URL_RE.search(l["text"]) and not LINK_LINE.match(l["text"]): blocks.append(curb); curb = [l]
                else: curb.append(l)
            if curb: blocks.append(curb)
            for b in blocks:
                tl = _clean(b[0]); cols = [x.strip() for x in re.split(r"\s{2,}|\t", tl) if x.strip()]; rgp = P.find_range(tl); title = cols[0] if len(cols) > 1 else (tl[:rgp["span"][0]].strip(" ,|–-—(") if rgp else tl); rest = b[1:]; bl = [_clean(x) for x in rest if x["bullet"]]; desc = " ".join(x["text"] for x in rest if not x["bullet"])
                tech, _ = _tech_split(b)
                if sid == "projects": r["projects"].append(S.clean_entry(S.FIELDS["projects"], {"title": title, "start": rgp["start"] if rgp else "", "end": rgp["end"] if rgp else "", "description": desc, "responsibilities": bl, "tech": tech}, [], ""))
                else: r["achievements"].append(S.clean_entry(S.FIELDS["achievements"], {"title": title, "description": desc + (" " + " ".join(bl) if bl else "")}, [], ""))
            conf[sid] = "medium" if blocks else "low"
        elif sid.startswith("custom:"): custom("custom", sc["title"], [_clean(l) for l in ls if l["text"]]); conf[sc["title"]] = "low"
        else: custom(sid, S.CUSTOM_KINDS.get(sid, sc["title"]), [_clean(l) for l in ls if l["text"]]); conf[sid] = "medium"
    r["layout"]["order"] = S.STD_SECTIONS + [c["id"] for c in r["custom_sections"]]; r["layout"]["seen"] = [c["id"] for c in r["custom_sections"]]
    r, w = S.clean_resume(r)
    return r, conf, unm, {"warnings": w, "sections_detected": [s["id"] for s in secs], "counts": {k: len(r[k]) for k in ("experience", "education", "skills", "certifications", "projects", "achievements")}}


def import_file(filename, data, ocr=False):
    kind = sec.check_upload(filename, data, {"docx", "pdf", "txt"})
    lines, urls, notes, scanned = extract_lines(kind, data, ocr)
    if scanned and not any(l["text"] for l in lines):
        return {"resume": S.new_resume(), "confidence": {}, "unmapped": [], "source": kind, "scanned": True, "ocr_available": SC.ocr_available(), "notes": notes, "stats": {}, "lines": [], "ocr_used": False}
    r, conf, unm, stats = parse(lines, urls, kind)
    notes.append("Import is heuristic. Review every section: formatting-heavy or unusual documents may not map perfectly.")
    return {"resume": r, "confidence": conf, "unmapped": unm, "source": kind, "scanned": scanned, "ocr_available": SC.ocr_available(), "notes": notes, "stats": stats, "lines": [l["text"] for l in lines], "ocr_used": bool(ocr and scanned and SC.ocr_available())}


def apply_mapping(resume, unmapped, mapping):
    """mapping: {idx: 'summary'|'skills'|'additional'|'ignore'} -> modifies resume; returns it."""
    add = []
    for u in unmapped:
        tgt = mapping.get(str(u["idx"]), "additional"); t = u["text"].strip()
        if tgt == "summary": resume["summary"] = (resume.get("summary", "") + "\n" + t).strip()
        elif tgt == "skills":
            for x in [y.strip() for y in re.split(r"[,;•|]", t) if y.strip()][:30]: resume["skills"].append(S.clean_entry(S.FIELDS["skills"], {"name": x}, [], ""))
        elif tgt == "additional": add.append(t)
    if add:
        c = S.new_custom_section("custom", "Additional Information"); c["items"] = [{"id": S._id(), "title": x[:300], "subtitle": "", "date": "", "text": "", "bullets": [], "url": ""} for x in add]; resume["custom_sections"].append(c)
        resume["layout"]["order"].append(c["id"])
    return S.clean_resume(resume)[0]
