"""Contact, date, section-heading and keyword parsers shared by import and ATS analysis."""
import re
from datetime import date

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w/])(\+?\d[\d\s().\-]{7,17}\d)(?![\w/])")
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+|(?:linkedin\.com|github\.com)/[^\s<>\"']+", re.I)
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
_M = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_D = rf"(?:{_M}\.?,?\s+\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}}-\d{{2}}|\d{{4}})"
_P = r"(?:present|current|now|till\s+date|to\s+date|ongoing|today)"
RANGE_RE = re.compile(rf"(?P<s>{_D})\s*(?:-|–|—|\bto\b|\buntil\b)\s*(?P<e>{_D}|{_P})", re.I)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


def parse_date(s):
    s = (s or "").strip().lower().rstrip(".,")
    if re.fullmatch(_P, s): return ""
    m = re.fullmatch(rf"({_M})\.?,?\s+(\d{{4}})", s)
    if m: return f"{m.group(2)}-{MONTHS[m.group(1)[:4] if m.group(1)[:4]=='sept' else m.group(1)[:3]]:02d}"
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", s)
    if m and 1 <= int(m.group(1)) <= 12: return f"{m.group(2)}-{int(m.group(1)):02d}"
    if re.fullmatch(r"\d{4}-\d{2}", s) or re.fullmatch(r"\d{4}", s): return s
    return ""


def find_range(line):
    m = RANGE_RE.search(line or "")
    if not m: return None
    e = m.group("e"); cur = bool(re.fullmatch(_P, e.strip(), re.I))
    return {"start": parse_date(m.group("s")), "end": "" if cur else parse_date(e), "current": cur, "span": m.span()}


def months_between(start, end, current=False):
    def ym(s):
        p = s.split("-"); return int(p[0]) * 12 + (int(p[1]) - 1 if len(p) > 1 else 0)
    if not start: return 0
    if current or not end: t = date.today(); e = t.year * 12 + t.month - 1
    else: e = ym(end)
    return max(0, e - ym(start))


def fmt_month(s):
    if not s: return ""
    p = s.split("-"); names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{names[int(p[1]) - 1]} {p[0]}" if len(p) > 1 and 1 <= int(p[1]) <= 12 else p[0]


def fmt_range(start, end, current):
    a, b = fmt_month(start), ("Present" if current else fmt_month(end))
    return f"{a} – {b}" if a and b else a or b


HEAD = {
    "summary": ["summary", "professional summary", "profile", "career summary", "about me", "about", "executive summary", "personal profile", "professional profile", "executive profile"],
    "objective": ["objective", "career objective", "objectives"],
    "experience": ["experience", "work experience", "professional experience", "internships and experience", "academic and professional experience", "employment history", "employment", "work history", "career history", "relevant experience", "professional background"],
    "education": ["education", "academic background", "education and training", "qualifications", "academic qualifications", "academics", "educational qualifications", "education and qualifications"],
    "skills": ["skills", "technical skills", "core skills", "key skills", "core competencies", "competencies", "skills and tools", "areas of expertise", "technologies", "it skills", "professional skills", "skills and expertise"],
    "certifications": ["certifications", "certificates", "licenses and certifications", "certifications and licenses", "professional certifications", "licenses", "certification"],
    "achievements": ["achievements", "awards", "honors", "honours", "accomplishments", "awards and achievements", "key achievements", "awards and honors", "honours and awards", "selected achievements", "achievements and awards"],
    "projects": ["projects", "key projects", "personal projects", "selected projects", "academic projects", "project experience", "technical projects", "research projects"],
    "publications": ["publications", "selected publications", "research"], "volunteer": ["volunteer", "volunteering", "volunteer experience", "community service", "volunteer work"],
    "languages": ["languages", "language skills"], "memberships": ["memberships", "professional memberships", "affiliations"], "training": ["training", "trainings", "professional development"],
    "courses": ["courses", "coursework"], "patents": ["patents"], "conferences": ["conferences", "presentations", "conferences and presentations"],
    "interests": ["interests", "hobbies", "hobbies and interests"], "references": ["references", "referees"]}
_H = {s: k for k, v in HEAD.items() for s in v}
STANDARD_FOR_ATS = {"experience", "education", "skills", "summary"}


def canon_heading(line):
    t = re.sub(r"^[\s•\-–—*#:|_=>/\d.]+|[\s:|_=\-–—]+$", "", (line or "").lower()).replace("&", "and")
    t = re.sub(r"\s+", " ", t)
    return _H.get(t) if t and len(t.split()) <= 5 else None


# ---------------- keywords ----------------
LEXICON = """python java javascript typescript c++ c# golang rust php ruby kotlin swift sql nosql bash powershell perl r scala matlab html css react angular vue node.js django flask spring .net
aws azure gcp google cloud docker kubernetes terraform ansible jenkins git github gitlab ci/cd devops linux windows server unix macos vmware hyper-v virtualization active directory
cisco juniper palo alto fortinet checkpoint f5 arista meraki routing switching bgp ospf eigrp mpls vlan vpn sd-wan wan lan wireless tcp/ip dns dhcp firewall load balancer network security
network automation wireshark nmap splunk siem soc incident response threat hunting penetration testing vulnerability management nessus qualys iso 27001 nist soc 2 pci dss gdpr zero trust iam
endpoint security edr crowdstrike sentinel owasp cryptography pki mysql postgresql oracle mongodb redis elasticsearch kafka rabbitmq spark hadoop snowflake etl data warehouse power bi tableau excel
machine learning deep learning tensorflow pytorch nlp data analysis statistics itil service management servicenow jira confluence agile scrum kanban project management pmp prince2 stakeholder management
budgeting vendor management risk management compliance audit governance disaster recovery business continuity monitoring nagios zabbix prometheus grafana backup veeam microsoft 365 office 365 exchange sharepoint
sap erp crm salesforce customer service sales marketing seo content accounting financial reporting forecasting leadership mentoring communication problem solving teamwork troubleshooting documentation
rest api microservices graphql testing selenium pytest unit testing code review ux design figma photoshop autocad solidworks supply chain logistics procurement quality assurance lean six sigma""".split("\n")
MULTI = ["active directory", "palo alto", "google cloud", "network security", "network automation", "incident response", "threat hunting", "penetration testing", "vulnerability management", "iso 27001",
         "soc 2", "pci dss", "zero trust", "endpoint security", "data warehouse", "machine learning", "deep learning", "data analysis", "service management", "project management", "stakeholder management",
         "vendor management", "risk management", "disaster recovery", "business continuity", "microsoft 365", "office 365", "customer service", "financial reporting", "problem solving", "load balancer",
         "unit testing", "code review", "supply chain", "quality assurance", "lean six sigma", "power bi", "load balancing", "sd-wan", "ci/cd", "tcp/ip", "hyper-v", "node.js", "c++", "c#", ".net"]
_txt = " ".join(LEXICON)
for _m in sorted(MULTI, key=len, reverse=True): _txt = _txt.replace(_m, " ")
LEX = {t for t in _txt.split() if len(t) > 1}
ALIASES = {"javascript": ["js", "ecmascript"], "kubernetes": ["k8s"], "amazon web services": ["aws"], "aws": ["amazon web services"], "google cloud": ["gcp", "google cloud platform"], "gcp": ["google cloud"],
           "postgresql": ["postgres"], "ci/cd": ["cicd", "continuous integration", "continuous delivery"], "machine learning": ["ml"], "natural language processing": ["nlp"], "nlp": ["natural language processing"],
           "active directory": ["ad", "azure ad", "entra id"], "sd-wan": ["sdwan", "software-defined wan"], "siem": ["security information and event management"], "iam": ["identity and access management"],
           "microsoft 365": ["office 365", "m365", "o365"], "office 365": ["microsoft 365", "m365"], "tcp/ip": ["tcpip"], "pci dss": ["pci-dss", "pci"], "incident response": ["incident handling"],
           "penetration testing": ["pentest", "pen testing", "pen-testing"], "vulnerability management": ["vulnerability assessment"], "node.js": ["nodejs", "node"], "c++": ["cpp"], "c#": ["csharp"],
           ".net": ["dotnet", "dot net"], "project management": ["project manager"], "troubleshooting": ["trouble-shooting", "problem solving"], "routing switching": ["routing and switching"],
           "network security": ["cybersecurity", "information security"], "ui/ux": ["ux design"], "devops": ["dev ops"], "linux": ["gnu/linux"], "windows server": ["windows servers"]}
STOP = set("a an the and or of to in for with on at by from as is are be this that will our your you we they their it its etc must should can may have has had not no per via within into using use used also more than other such any all each both new able ability strong good great excellent plus preferred required requirements responsibilities experience years year work working skills knowledge understanding familiarity proficiency role team company job position candidate looking seeking including include includes related relevant minimum degree bachelor master equivalent".split())
EXP_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:to\s*\d{1,2}\s*)?(?:\+)?\s*years?", re.I)
DEGREES = [("phd", ["ph.d", "phd", "doctorate", "doctoral"], 5), ("master", ["master", "msc", "m.sc", "mba", "m.s.", "m.eng", "ms in"], 4), ("bachelor", ["bachelor", "bsc", "b.sc", "b.eng", "b.tech", "b.s.", "undergraduate degree", "bs in", "ba in"], 3),
           ("associate", ["associate degree", "diploma", "higher national"], 2)]
CERT_RE = re.compile(r"\b(ccna|ccnp|ccie|cissp|cism|cisa|ceh|oscp|comptia\s+(?:a\+|network\+|security\+|cysa\+|casp\+)|security\+|network\+|pmp|prince2|itil(?:\s+v?\d)?|csm|aws\s+certified[\w\s\-]{0,40}|azure\s+[a-z]+-\d{3}|az-\d{3}|rhce|rhcsa|mcsa|mcse|ccsp|gsec|giac|six\s+sigma(?:\s+\w+\s+belt)?|cpa|cfa|acca)\b", re.I)


def norm(s): return re.sub(r"\s+", " ", re.sub(r"[^\w+#./\- ]", " ", (s or "").lower())).strip()


def term_variants(term):
    t = norm(term); v = {t, t.replace("-", " "), t.replace(" ", "-")}
    if len(t) > 3 and not t.endswith("s"): v.add(t + "s")
    if len(t) > 4 and t.endswith("s"): v.add(t[:-1])
    for a in ALIASES.get(t, []): v.add(norm(a))
    return {x for x in v if x}


def term_in(text, term):
    for v in term_variants(term):
        if re.search(r"(?<![\w+#])" + re.escape(v) + r"(?![\w+#])", text): return v
    return None


def extract_requirements(jd):
    """Return ordered list of {term, kind: required|preferred, count} from a pasted job description."""
    lines = [l.strip() for l in re.split(r"[\r\n]+", jd or "") if l.strip()]; mode = "required"; found = {}
    for l in lines:
        low = l.lower()
        if re.search(r"\b(preferred|nice to have|nice-to-have|desirable|bonus|a plus|is a plus|advantage|desired)\b", low): mode_line = "preferred"
        else: mode_line = mode
        if len(l) < 60 and re.search(r"(preferred|nice to have|desirable|bonus|desired)", low) and not re.search(r"[,.;]", l[-1:] or ""): mode = "preferred"
        elif len(l) < 60 and re.search(r"(required|requirements|qualifications|must have|essential|responsibilities|what you.ll)", low): mode = "required"
        text = norm(l)
        for m in MULTI:
            if term_in(text, m): _add(found, m, mode_line)
        for tok in set(text.split()):
            t1 = tok if tok in LEX else (tok[:-1] if tok.endswith('s') and tok[:-1] in LEX else None)
            if t1 and t1 not in STOP: _add(found, t1, mode_line)
        for a in re.findall(r"\b[A-Z][A-Z0-9+#/.\-]{1,9}\b", l):
            if a.lower() not in STOP and a not in ("US", "UK", "UAE", "AND", "THE", "FOR", "OR", "ASAP", "KPI", "CV", "EEO", "AM", "PM") and not a.isdigit(): _add(found, a.lower(), mode_line)
        for m in CERT_RE.finditer(l): _add(found, norm(m.group(0)), mode_line)
        if len(l.split()) <= 14 and re.search(r"[,;/•]|\band\b", l):      # short skill-list lines: "Splunk, QRadar, Wireshark"
            for part in re.split(r"[,;/•|]|\band\b", l):
                p = norm(re.sub(r"^[\W\d_]+|\(.*?\)", "", part))
                if 1 < len(p) <= 28 and len(p.split()) <= 3 and p not in STOP and not any(w in STOP for w in p.split()[:1]) and (p in LEX or any(w in LEX for w in p.split())): _add(found, p, mode_line)
    # collapse single words contained in a found multiword term of equal kind (e.g. "network" inside "network security")
    terms = list(found.items()); multi = [t for t, _ in terms if " " in t]
    out = []
    for t, v in terms:
        if " " not in t and any(re.search(r"\b" + re.escape(t) + r"\b", m) for m in multi) and t in ("network", "security", "management", "data", "cloud", "project", "service", "server"): continue
        out.append({"term": t, "kind": "required" if v["required"] else "preferred", "count": v["n"]})
    return sorted(out, key=lambda x: (x["kind"] != "required", -x["count"], x["term"]))


def _add(found, term, kind):
    d = found.setdefault(term, {"required": False, "n": 0}); d["n"] += 1
    if kind == "required": d["required"] = True


def required_years(jd):
    ys = [int(m.group(1)) for m in EXP_RE.finditer(jd or "") if 0 < int(m.group(1)) <= 30]
    return max(ys) if ys else None


def required_degree(jd):
    low = (jd or "").lower(); best = None
    for name, keys, lvl in DEGREES:
        if any(k in low for k in keys): best = (name, lvl) if (best is None or lvl < best[1]) else best   # lowest degree mentioned = minimum requirement
    return best


def degree_level(text):
    low = (text or "").lower(); lv = 0
    for name, keys, l in DEGREES:
        if any(k in low for k in keys): lv = max(lv, l)
    return lv
