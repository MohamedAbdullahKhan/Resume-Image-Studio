"""Template registry: 12 genuinely different designs (layout, typography, heading style, section order, photo handling)."""
BASE = dict(layout="single", font="Calibri", hfont="", size=10.5, name_size=24, name_bold=True, accent="#1f4e79", text="#111111", muted="#555555", head_style="rule", head_size=11.5, align="left", date="right",
            margin=18, line=1.12, sec_gap=10, photo=False, photo_pos="right", sidebar=[], sidebar_kinds=[], sidebar_w=32, sidebar_side="left", sidebar_bg="#1f3a5f", sidebar_fg="#ffffff", band_bg="#1f3a5f", band_fg="#ffffff",
            order=["summary", "objective", "experience", "education", "skills", "certifications", "achievements", "projects"], skills="inline", titles={}, caps_name=False, letter=0, details=False, family="ats",
            ats="low", ats_note="Single-column, standard headings, selectable text.", desc="", use="")


def T(**k):
    t = dict(BASE); t.update(k); return t


TEMPLATES = [
    T(id="ats_classic", name="ATS Classic", family="ats", font="Times New Roman", size=11, name_size=20, align="center", accent="#000000", head_style="rule", margin=20, date="right",
      desc="Centered header, serif body, ruled capital headings. The safest choice for online application systems.", use="Any role, any industry, applications through online portals."),
    T(id="ats_modern", name="ATS Modern", family="ats", font="Calibri", size=10.5, name_size=26, accent="#0b6e6e", head_style="accent", head_size=12.5, margin=18, skills="inline",
      desc="Left-aligned name, teal colour headings, clean sans-serif body. Modern but fully parser friendly.", use="Technology, operations, engineering and corporate roles."),
    T(id="ats_compact", name="ATS Compact", family="ats", font="Arial", size=9.5, name_size=18, accent="#333333", head_style="rule", head_size=10, margin=13, line=1.05, sec_gap=6,
      desc="Tight spacing and small type to fit long careers on two pages while staying single-column.", use="Candidates with many roles who must stay within two pages."),
    T(id="ats_executive", name="ATS Executive", family="ats", font="Cambria", size=11, name_size=26, align="center", caps_name=True, letter=1.5, accent="#2b2b2b", head_style="double", margin=20, sec_gap=12,
      order=["summary", "experience", "achievements", "education", "skills", "certifications", "projects", "objective"], titles={"summary": "Executive Summary", "achievements": "Key Achievements"},
      desc="Spaced capital name, double-ruled headings and an achievements-first order for senior roles.", use="Directors, heads of department and senior managers."),
    T(id="professional_sidebar", name="Professional Sidebar", family="visual", layout="sidebar", font="Calibri", size=10, name_size=24, accent="#1f3a5f", head_style="accent", sidebar=["skills", "certifications"],
      sidebar_kinds=["languages", "interests", "memberships"], sidebar_w=33, sidebar_bg="#1f3a5f", photo=True, photo_pos="sidebar", margin=12, skills="list", ats="high",
      ats_note="Two columns inside a table: many ATS read the sidebar out of order. Use for networking, referrals and direct sends.",
      desc="Dark left sidebar with photo, contact, skills and certifications; experience and education in the main column.", use="Direct applications, recruiters and referrals where visual polish matters."),
    T(id="modern_split", name="Modern Split", family="visual", layout="split", font="Arial", size=10, name_size=26, accent="#0b6e6e", band_bg="#0b6e6e", head_style="bar", head_size=10,
      sidebar=["skills", "education", "certifications", "achievements"], sidebar_kinds=["languages", "interests"], sidebar_w=34, photo=True, photo_pos="band", margin=12, skills="tags", ats="high",
      ats_note="Colour header band and two columns in a table: higher parsing risk.", desc="Full-width colour header with photo, then a wide main column and a narrow right column.", use="Creative, marketing, design and customer-facing roles."),
    T(id="minimal_editorial", name="Minimal Editorial", family="visual", font="Calibri", hfont="Cambria", size=10.5, name_size=32, name_bold=False, accent="#444444", head_style="caps", head_size=9.5, letter=1.2,
      margin=24, line=1.25, sec_gap=16, date="inline", ats="low",
      desc="Large light name, widely spaced small-capital headings and generous whitespace.", use="Consulting, writing, design and editorial roles; short, selective resumes."),
    T(id="technical_it", name="Technical / IT Specialist", family="ats", font="Calibri", hfont="Courier New", size=10, name_size=22, accent="#0a7d3b", head_style="mono", head_size=10.5, margin=16, skills="list",
      order=["summary", "skills", "experience", "projects", "certifications", "education", "achievements", "objective"], titles={"skills": "Technical Skills", "projects": "Technical Projects"},
      desc="Skills-first layout with monospaced section markers and grouped technical skills; projects before education.", use="Network, systems, cybersecurity, cloud, DevOps and software engineers."),
    T(id="executive_leadership", name="Executive Leadership", family="executive", layout="band", font="Cambria", size=10.5, name_size=28, accent="#1a1f36", band_bg="#1a1f36", head_style="rule", margin=16, ats="medium",
      ats_note="Header band is a shaded table cell; body stays single-column.", order=["summary", "achievements", "experience", "education", "certifications", "skills", "projects", "objective"],
      titles={"summary": "Executive Profile", "achievements": "Selected Achievements"}, desc="Dark header band, profile-first, with a strong achievements section ahead of experience.", use="C-suite, VP and director applications and executive search firms."),
    T(id="graduate", name="Graduate / Entry Level", family="entry", font="Calibri", size=10.5, name_size=24, accent="#2b6cb0", head_style="accent", head_size=12, photo=True, photo_pos="right", margin=18,
      order=["summary", "objective", "education", "projects", "experience", "skills", "certifications", "achievements"], titles={"experience": "Internships & Experience", "summary": "Profile"},
      desc="Education and projects lead; optional photo at the right of the header.", use="Graduates, interns and career changers with limited work history."),
    T(id="academic_cv", name="Academic CV", family="academic", font="Times New Roman", size=11, name_size=18, accent="#222222", head_style="smallcaps", head_size=11, margin=25, line=1.15, sec_gap=12,
      order=["education", "experience", "projects", "achievements", "certifications", "skills", "summary", "objective"],
      titles={"experience": "Academic & Professional Experience", "projects": "Research Projects", "achievements": "Honours & Awards", "education": "Education"},
      desc="Education first, serif type, roomy margins and unlimited length for publications and research.", use="Research, teaching, scientific and postgraduate applications."),
    T(id="gulf_professional", name="Gulf Professional", family="regional", font="Arial", size=10, name_size=22, accent="#7a1f2b", head_style="bar", head_size=10, photo=True, photo_pos="right", details=True, margin=15,
      order=["summary", "experience", "education", "certifications", "skills", "projects", "achievements", "objective"], ats="medium",
      ats_note="Header uses a table (details block + photo); shaded headings. Only fill the personal details you choose to share.",
      desc="Structured header with optional photo and a personal-details block you control, shaded section bars.", use="Applications in the Gulf region where a photo and basic details are customary. Fill only what you want to share."),
]
TEMPLATES += [
    T(id="corporate_blue", name="Corporate Blue", family="business", font="Calibri", size=10.5, name_size=27, accent="#1d4ed8", head_style="accent_rule", head_size=12, margin=18, sec_gap=11,
      desc="Left-aligned blue name, coloured headings with a fine rule. Clean corporate look that still parses as plain single-column text.", use="Corporate, banking, insurance, consulting and general office roles."),
    T(id="left_bar", name="Clean Left Bar", family="business", font="Arial", size=10, name_size=24, accent="#b91c1c", head_style="leftbar", head_size=11, margin=17, sec_gap=11,
      desc="Section headings marked by a bold coloured bar at the left edge; compact and easy to scan.", use="Operations, administration, engineering and technical support roles."),
    T(id="sales_business", name="Sales & Business", family="business", font="Calibri", hfont="Cambria", size=10.5, name_size=28, accent="#15803d", head_style="accent_rule", head_size=12.5, margin=18, skills="tags", sec_gap=11,
      order=["summary", "achievements", "experience", "skills", "education", "certifications", "projects", "objective"], titles={"achievements": "Key Results", "summary": "Profile"},
      desc="Results-first layout: profile, key results, then experience. Skills shown as compact tags.", use="Sales, business development, marketing, account management and customer-facing roles."),
    T(id="ops_logistics", name="Operations & Logistics", family="business", font="Arial", size=10, name_size=22, accent="#475569", head_style="bar", head_size=10, margin=15, line=1.08, sec_gap=8,
      order=["summary", "skills", "experience", "certifications", "education", "achievements", "projects", "objective"], titles={"skills": "Key Skills"},
      desc="Slate shaded section bars, skills first, tight spacing. Built for practical, hands-on careers.", use="Logistics, warehouse, supply chain, drivers, supervisors, operations and store roles."),
    T(id="admin_hr", name="Admin & HR", family="business", font="Calibri", size=10.5, name_size=26, accent="#7c3aed", head_style="accent_rule", head_size=12, margin=18, date="right", skills="inline",
      desc="Friendly violet headings, plenty of white space and a clear skills block.", use="Administration, HR, office management, reception, accounts support and secretarial roles."),
    T(id="elegant_serif", name="Elegant Serif", family="visual", font="Georgia", size=10.5, name_size=28, name_bold=False, align="center", accent="#92400e", head_style="caps", head_size=10, letter=2, margin=22, line=1.2, sec_gap=14, date="inline",
      desc="Centred serif name, widely spaced small-capital headings in warm brown. Quiet and refined.", use="Legal, finance, hospitality management, luxury retail and senior professional roles."),
    T(id="simple_plain", name="Simple Plain (maximum ATS)", family="ats", font="Arial", size=10.5, name_size=20, accent="#000000", head_style="rule", head_size=11, margin=18, sec_gap=10,
      desc="Black and white, left-aligned, no decoration. The plainest layout in the app.", use="Any online application portal, government and large-company systems."),
    T(id="fresh_sidebar", name="Fresh Sidebar (light)", family="visual", layout="sidebar", font="Calibri", size=10, name_size=25, accent="#0f766e", head_style="accent", sidebar=["skills", "certifications"], sidebar_kinds=["languages", "interests", "memberships"],
      sidebar_w=33, sidebar_bg="#e6f2ef", sidebar_fg="#1f2937", photo=True, photo_pos="sidebar", margin=12, skills="list", ats="high",
      ats_note="Two columns inside a table: many ATS read the sidebar out of order. Use for direct sends, referrals and print.",
      desc="Light mint sidebar with photo, contact, skills and certifications; experience and education in the main column.", use="Direct applications, recruiters, creative and customer-facing roles."),
    T(id="right_sidebar", name="Right Sidebar", family="visual", layout="sidebar", sidebar_side="right", font="Calibri", size=10, name_size=26, accent="#2563eb", head_style="accent_rule", sidebar=["skills", "education", "certifications"], sidebar_kinds=["languages", "interests"],
      sidebar_w=31, sidebar_bg="#f1f5f9", sidebar_fg="#0f172a", photo=True, photo_pos="sidebar", margin=12, skills="list", ats="high",
      ats_note="Two columns inside a table; text order can be mixed by some ATS parsers.",
      desc="Main story on the left, a light information column on the right with photo, skills, education and certificates.", use="Direct applications and portfolios where visual balance matters."),
    T(id="dark_tech_sidebar", name="Dark Tech Sidebar", family="visual", layout="sidebar", font="Calibri", size=10, name_size=23, hfont="Calibri", accent="#10b981", head_style="accent", sidebar=["skills", "certifications", "education"], sidebar_kinds=["languages", "interests"],
      sidebar_w=34, sidebar_bg="#111827", sidebar_fg="#e5e7eb", photo=True, photo_pos="sidebar", margin=12, skills="tags", ats="high",
      ats_note="Dark sidebar in a table: higher parsing risk; keep a plain version for portals.",
      desc="Charcoal sidebar with green accents and tag-style skills.", use="Developers, engineers, analysts and IT specialists applying directly."),
    T(id="bold_band", name="Bold Band", family="visual", layout="band", font="Calibri", size=10.5, name_size=32, accent="#be123c", band_bg="#be123c", head_style="accent_rule", head_size=12, photo=True, photo_pos="band", margin=16, ats="medium",
      ats_note="Header band is a shaded table cell; the body stays single-column.", desc="Full-width crimson header band with a large name and optional photo, clean single-column body.", use="Marketing, hospitality, sales leadership and customer-facing managers."),
    T(id="creative_split", name="Creative Split", family="visual", layout="split", font="Arial", size=10, name_size=27, accent="#6d28d9", band_bg="#6d28d9", head_style="bar", head_size=10, sidebar=["skills", "certifications", "education"], sidebar_kinds=["languages", "interests"],
      sidebar_w=33, photo=True, photo_pos="band", margin=12, skills="tags", ats="high", ats_note="Colour header band and two columns in a table: higher parsing risk.",
      desc="Violet header band, wide main column and a light side column with tag-style skills.", use="Design, media, marketing and creative applications."),
]
BY_ID = {t["id"]: t for t in TEMPLATES}


def get_template(tid): return BY_ID.get(tid) or BY_ID["ats_classic"]


def effective_risk(tpl, prefs):
    lvl = {"low": 0, "medium": 1, "high": 2}[tpl["ats"]]; notes = [tpl["ats_note"]]
    if prefs.get("has_photo") and not prefs.get("photo_hide"): lvl = max(lvl, 1); notes.append("A profile photo adds an image to the document; harmless to most parsers but unnecessary for ATS.")
    if prefs.get("has_qr") and not prefs.get("qr_hide"): lvl = max(lvl, 1); notes.append("QR codes are images; the plain-text URLs are kept as well.")
    return ["low", "medium", "high"][lvl], notes


def public(tpl):
    d = {k: tpl[k] for k in ("id", "name", "family", "layout", "desc", "use", "ats", "ats_note", "photo", "font", "accent", "head_style", "order", "sidebar_side")}
    d["friendly"] = {"low": "high", "medium": "medium", "high": "low"}[tpl["ats"]]   # ats = parsing RISK; friendly = how ATS-friendly (what the UI shows)
    return d
