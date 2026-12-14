"""Resume -> IR -> (HTML preview | DOCX | PDF). One intermediate representation keeps all outputs consistent."""
import base64, html, io, os, re, subprocess, tempfile
from pathlib import Path
from urllib.parse import urlparse
from PIL import Image, ImageDraw, ImageFont, ImageOps
from . import parsers as P, schemas as S, templates as TPL


class RenderError(RuntimeError):
    pass


# ---------------------------------------------------------------- images
def crop_image(raw, ref, out_px=420):
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))); im = im.convert("RGBA")
    shape = (ref or {}).get("shape", "square"); aspect = 0.75 if shape == "portrait" else 1.0
    W, H = im.size; zoom = float((ref or {}).get("zoom", 1) or 1)
    cw, ch = (H * aspect, H) if W / H > aspect else (W, W / aspect); cw, ch = cw / zoom, ch / zoom
    cx = W / 2 + float((ref or {}).get("x", 0)) / 100 * (W - cw) / 2; cy = H / 2 + float((ref or {}).get("y", 0)) / 100 * (H - ch) / 2
    cx = max(cw / 2, min(W - cw / 2, cx)); cy = max(ch / 2, min(H - ch / 2, cy))
    im = im.crop((int(cx - cw / 2), int(cy - ch / 2), int(cx + cw / 2), int(cy + ch / 2)))
    w = out_px; h = int(out_px / aspect); im = im.resize((w, h), Image.LANCZOS)
    if shape == "circle":
        m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).ellipse((0, 0, w - 1, h - 1), fill=255); im.putalpha(m)
    else:
        bg = Image.new("RGB", im.size, "white"); bg.paste(im, mask=im.split()[3]); im = bg
    b = io.BytesIO(); im.save(b, "PNG", optimize=True); return b.getvalue()


def avatar_png(name, color="#1f4e79", px=300):
    ini = "".join(w[0] for w in (name or "?").split()[:2]).upper() or "?"
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0)); d = ImageDraw.Draw(im); d.ellipse((0, 0, px - 1, px - 1), fill=color)
    try: f = ImageFont.load_default(int(px * .4))
    except TypeError: f = ImageFont.load_default()
    bb = d.textbbox((0, 0), ini, font=f); d.text(((px - (bb[2] - bb[0])) / 2 - bb[0], (px - (bb[3] - bb[1])) / 2 - bb[1]), ini, fill="white", font=f)
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def qr_png(url):
    import qrcode
    q = qrcode.QRCode(box_size=6, border=1, error_correction=qrcode.constants.ERROR_CORRECT_M); q.add_data(url); q.make(fit=True)
    b = io.BytesIO(); q.make_image(fill_color="black", back_color="white").save(b, "PNG"); return b.getvalue()


def small_logo(raw, ref):
    try: return crop_image(raw, dict(ref or {}, shape="square"), 120)
    except Exception: return None


# ---------------------------------------------------------------- style + IR
def style(tpl, prefs):
    s = dict(tpl)
    if prefs.get("font"): s["font"] = prefs["font"]
    if prefs.get("font_size"): s["size"] = float(prefs["font_size"])
    if prefs.get("accent"): s["accent"] = s["sidebar_bg"] = s["band_bg"] = prefs["accent"]
    if prefs.get("line_spacing"): s["line"] = float(prefs["line_spacing"])
    if prefs.get("section_spacing"): s["sec_gap"] = float(prefs["section_spacing"])
    if prefs.get("margin_mm"): s["margin"] = float(prefs["margin_mm"])
    if prefs.get("align"): s["align"] = prefs["align"]
    return s


def _lay(e): return {"pb": bool(e.get("pb")), "sp": int(e.get("sp") or 0)}   # per-item layout controls: new page / blank lines before


def _host(u): return (urlparse(u).netloc or u).removeprefix("www.")
def _links(urls, label=None): return [{"label": label or _host(u), "url": u} for u in (urls or []) if u]


def build_ir(resume, tpl, prefs=None, loader=None, sample=False):
    prefs = {**resume.get("preferences", {}), **(prefs or {})}; st = style(tpl, prefs); prof = resume["profile"]; lay = resume.get("layout", {})
    name = prof.get("full_name") or "Your Name"
    contact = []
    if prof.get("email"): contact.append({"text": prof["email"], "url": "mailto:" + prof["email"]})
    ph = " ".join(x for x in (prof.get("country_code"), prof.get("phone")) if x)
    if ph: contact.append({"text": ph})
    if prof.get("phone2"): contact.append({"text": prof["phone2"]})
    loc = ", ".join(x for x in (prof.get("city"), prof.get("region"), prof.get("country")) if x)
    if loc: contact.append({"text": loc})
    if prof.get("address"): contact.append({"text": prof["address"]})
    links = [{"label": L["label"], "url": L["url"], "text": re.sub(r"^https?://(www\.)?", "", L["url"]).rstrip("/")} for L in prof.get("links", []) if L.get("url")]
    photo = None; ref = prof.get("photo")
    if not prefs.get("photo_hide"):    # a photo that was uploaded is shown on EVERY template unless the user switches it off
        if ref and loader:
            raw = loader(ref["asset_id"])
            if raw:
                try: photo = {"png": crop_image(raw, ref), "shape": ref.get("shape", "square")}
                except Exception: photo = None
        elif sample and st["photo"]: photo = {"png": avatar_png(name, st["accent"]), "shape": "circle"}
    qr = []
    if not prefs.get("qr_hide"):       # a link with "Add QR code" ticked always gets its QR code unless QR codes are switched off
        for L in prof.get("links", []):
            if L.get("url") and L.get("qr"):
                try: qr.append({"label": L["label"], "url": L["url"], "png": qr_png(L["url"])})
                except Exception: pass
    prefs["has_photo"], prefs["has_qr"] = bool(photo), bool(qr)
    logos = not prefs.get("logos_hide")

    def logo(e):
        if logos and e.get("logo") and loader:
            raw = loader(e["logo"]["asset_id"]); return small_logo(raw, e["logo"]) if raw else None
    sections = []
    custom = {c["id"]: c for c in resume.get("custom_sections", [])}
    std_t = [x for x in st["order"] if x in S.STD_SECTIONS] + [x for x in S.STD_SECTIONS if x not in st["order"]]
    if lay.get("follow_template", True): order = std_t + [x for x in lay.get("order", []) if x in custom]
    else: order = [x for x in lay.get("order", []) if x in S.STD_SECTIONS or x in custom]
    for sid in order:
        if sid in lay.get("hidden", []): continue
        title = lay.get("titles", {}).get(sid) or st["titles"].get(sid) or (S.SECTION_TITLES.get(sid) if sid in S.SECTION_TITLES else custom[sid]["title"])
        sec = {"id": sid, "title": title, "kind": "entries", "entries": [], "text": "", "skills": [], "pb": bool(lay.get("breaks", {}).get(sid, {}).get("pb")), "sp": int(lay.get("breaks", {}).get(sid, {}).get("sp") or 0)}
        if sid in ("summary", "objective"):
            sec["kind"], sec["text"] = "text", resume.get(sid, "")
            if sid == "objective" and resume.get("target_industry"): sec["text"] += ("\n" if sec["text"] else "") + "Target industry: " + resume["target_industry"]
        elif sid == "experience":
            for e in resume["experience"]:
                if not (e["title"] or e["company"]): continue
                sub = " · ".join(x for x in (e["company"], e["type"]) if x)
                lk = _links([e["website"]], "Company") + _links(e["repos"]) + _links(e["links"])
                sec["entries"].append({**_lay(e), "head": e["title"], "sub": sub, "date": P.fmt_range(e["start"], e["end"], e["current"]), "loc": e["location"], "text": e["description"], "bullets": e["bullets"],
                                       "meta": [("Technologies", ", ".join(e["tech"]))] if e["tech"] else [], "links": lk, "logo": logo(e)})
        elif sid == "education":
            for e in resume["education"]:
                if not (e["degree"] or e["institution"]): continue
                head = e["degree"] + (f" in {e['field']}" if e["field"] and e["degree"] else e["field"])
                meta = [(k, v) for k, v in (("GPA", e["gpa"]), ("Honors", e["honors"]), ("Coursework", e["coursework"])) if v]
                sec["entries"].append({**_lay(e), "head": head, "sub": e["institution"], "date": P.fmt_range(e["start"], e["end"], e["current"]), "loc": e["location"], "text": e["description"], "bullets": [],
                                       "meta": meta, "links": _links([e["link"]], "Link"), "logo": logo(e)})
        elif sid == "skills":
            sec["kind"] = "skills"; groups = {}
            for k in resume["skills"]:
                if not k["name"]: continue
                t = k["name"] + (f" ({k['level']})" if k["level"] else "") + (f" – {k['years']:g} yrs" if k.get("years") else "")
                groups.setdefault(k["category"] or "", []).append(t)
            sec["skills"] = [{"cat": c, "items": v} for c, v in groups.items()]
        elif sid == "certifications":
            for e in resume["certifications"]:
                if not e["name"]: continue
                dt = ("Issued " + P.fmt_month(e["issued"]) if e["issued"] else "") + (" · No expiry" if e["no_expiry"] else (" · Expires " + P.fmt_month(e["expires"]) if e["expires"] else ""))
                sec["entries"].append({**_lay(e), "head": e["name"], "sub": e["issuer"], "date": dt.strip(" ·"), "loc": "", "text": "", "bullets": [], "meta": [("Credential ID", e["credential_id"])] if e["credential_id"] else [],
                                       "links": _links([e["verify_url"]], "Verify"), "logo": logo(e)})
        elif sid == "achievements":
            for e in resume["achievements"]:
                if not e["title"]: continue
                sec["entries"].append({**_lay(e), "head": e["title"], "sub": " · ".join(x for x in (e["issuer"], e["related"]) if x), "date": P.fmt_month(e["date"]), "loc": "", "text": e["description"],
                                       "bullets": [e["result"]] if e["result"] else [], "meta": [], "links": _links([e["website"]], "Website") + _links([e["repo"]], "GitHub"), "logo": None})
        elif sid == "projects":
            for e in resume["projects"]:
                if not e["title"]: continue
                lk = _links(e["repos"]) + _links([e["demo"]], "Live demo") + _links([e["docs"]], "Documentation")
                sec["entries"].append({**_lay(e), "head": e["title"], "sub": " · ".join(x for x in (e["role"], e["organization"]) if x), "date": P.fmt_range(e["start"], e["end"], e.get("current")), "loc": "",
                                       "text": e["description"], "bullets": e["responsibilities"] + e["achievements"], "meta": [("Technologies", ", ".join(e["tech"]))] if e["tech"] else [], "links": lk, "logo": logo(e)})
        elif sid in custom:
            c = custom[sid]; sec["kind"] = "entries"; sec["custom_kind"] = c["kind"]
            for e in c["items"]:
                if not (e["title"] or e["text"]): continue
                sec["entries"].append({**_lay(e), "head": e["title"], "sub": e["subtitle"], "date": e["date"], "loc": "", "text": e["text"], "bullets": e["bullets"], "meta": [], "links": _links([e["url"]], "Link"), "logo": None})
        if sec["text"].strip() or sec["entries"] or sec["skills"]: sections.append(sec)
    details = [(d["label"], d["value"]) for d in prof.get("extra_details", []) if d.get("value")] if st["details"] else []
    return {"name": name, "headline": prof.get("headline") or prof.get("designation") or prof.get("target_role") or "", "contact": contact, "links": links, "photo": photo, "qr": qr,
            "details": details, "sections": sections, "footer_name": prefs.get("footer_name", True), "footer_page": prefs.get("footer_page", True),
            "footer_extra": [x for x in ((prof.get("email") if prefs.get("footer_email") else ""), (" ".join(y for y in (prof.get("country_code"), prof.get("phone")) if y) if prefs.get("footer_phone") else ""), prefs.get("footer_text") or "") if x],
            "footer_color": prefs.get("footer_color") or "#555555", "footer_align": prefs.get("footer_align") or "center", "footer_size": float(prefs.get("footer_size") or 8), "page_size": prefs.get("page_size", "A4"), "style": st, "prefs": prefs}


def footer_text(ir, page, total):
    parts = ([ir["name"]] if ir["footer_name"] else []) + list(ir.get("footer_extra") or []) + ([f"Page {page} of {total}"] if ir["footer_page"] else [])
    return " | ".join(parts)


def has_footer(ir): return bool(ir["footer_name"] or ir["footer_page"] or ir.get("footer_extra"))


def skill_label(g, sec):
    c = (g.get("cat") or "").strip()
    return "" if not c or c.lower() == (sec.get("title") or "").strip().lower() else c   # never repeat the section title ("Skills: ...") or invent a label


def sidebar_ids(ir):
    st = ir["style"]
    return {s["id"] for s in ir["sections"] if s["id"] in st["sidebar"] or s.get("custom_kind") in st["sidebar_kinds"]} if st["layout"] in ("sidebar", "split") else set()


# ---------------------------------------------------------------- HTML
def e(s): return html.escape(str(s or ""), quote=True)
def md(s): return re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", e(s)))
def b64(png): return "data:image/png;base64," + base64.b64encode(png).decode()
FONT_STACK = {"Calibri": "Calibri,Carlito,'Segoe UI',Arial,sans-serif", "Cambria": "Cambria,Caladea,Georgia,serif", "Arial": "Arial,'Liberation Sans',Helvetica,sans-serif",
              "Times New Roman": "'Times New Roman','Liberation Serif',Times,serif", "Georgia": "Georgia,'DejaVu Serif',serif", "Courier New": "'Courier New','Liberation Mono',monospace"}
def stack(f): return FONT_STACK.get(f, f"{f},Arial,sans-serif")


def _entry_html(en, st):
    date = f'<span class="ed">{e(en["date"])}</span>' if en["date"] and st["date"] == "right" else ""
    sub = " · ".join(x for x in (en["sub"], en["loc"], en["date"] if st["date"] == "inline" else "") if x)
    logo = f'<img class="logo" src="{b64(en["logo"])}" alt="">' if en.get("logo") else ""
    attrs = (' data-pb="1"' if en.get("pb") else "") + (f' style="margin-top:{en["sp"] * 1.25:g}em"' if en.get("sp") else "")
    h = f'<div class="entry"{attrs}><div class="eh">{logo}<span class="et">{md(en["head"])}</span>{date}</div>'
    if sub: h += f'<div class="es">{md(sub)}</div>'
    if en["text"]: h += f'<p>{md(en["text"]).replace(chr(10), "<br>")}</p>'
    if en["bullets"]: h += "<ul>" + "".join(f"<li>{md(b)}</li>" for b in en["bullets"]) + "</ul>"
    for k, v in en["meta"]: h += f'<div class="meta"><b>{e(k)}:</b> {md(v)}</div>'
    if en["links"]: h += '<div class="lk">' + " · ".join(f'<a href="{e(l["url"])}">{e(l["label"])}</a>' for l in en["links"]) + "</div>"
    return h + "</div>"


def _section_html(sec, st):
    body = ""
    if sec["kind"] == "text": body = f'<p>{md(sec["text"]).replace(chr(10), "<br>")}</p>'
    elif sec["kind"] == "skills":
        for g in sec["skills"]:
            lab = skill_label(g, sec)
            if st["skills"] == "list": body += '<div class="sk">' + (f"<b>{e(lab)}</b>" if lab else "") + "<ul>" + "".join(f"<li>{e(i)}</li>" for i in g["items"]) + "</ul></div>"
            elif st["skills"] == "tags": body += '<div class="sk">' + (f"<b>{e(lab)}</b>" if lab else "") + "<div>" + "".join(f'<span class="tag">{e(i)}</span>' for i in g["items"]) + "</div></div>"
            else: body += '<p class="sk">' + (f"<b>{e(lab)}:</b> " if lab else "") + e(", ".join(g["items"])) + "</p>"
    else: body = "".join(_entry_html(x, st) for x in sec["entries"])
    attrs = (' data-pb="1"' if sec.get("pb") else "") + (f' style="margin-top:calc({st["sec_gap"]}pt + {sec["sp"] * 1.25:g}em)"' if sec.get("sp") else "")
    return f'<section class="sec s-{e(sec["id"])}"{attrs}><h2>{e(sec["title"])}</h2>{body}</section>'


def _contact_html(ir):
    items = [f'<a href="{e(c["url"])}">{e(c["text"])}</a>' if c.get("url") else e(c["text"]) for c in ir["contact"]]
    ls = [f'<a href="{e(l["url"])}">{e(l["text"])}</a>' for l in ir["links"]]
    return items, ls


def _qr_html(ir):
    return '<div class="qrs">' + "".join(f'<figure><img src="{b64(q["png"])}" alt="QR code for {e(q["label"])}"><figcaption>{e(q["label"])}</figcaption></figure>' for q in ir["qr"]) + "</div>" if ir["qr"] else ""


def _photo_html(ir, cls=""):
    p = ir["photo"]; return f'<img class="photo {e(p["shape"])} {cls}" src="{b64(p["png"])}" alt="Profile photo">' if p else ""


def render_html(ir, preview=True):
    """preview=True: screen page used by the live preview / gallery. preview=False: print page handed to the PDF engine (real page margins, page breaks, repeated padding)."""
    st = ir["style"]; ps = ir["page_size"]; pw, ph = (210, 297) if ps == "A4" else (215.9, 279.4); lay = st["layout"]; side = sidebar_ids(ir); right = st.get("sidebar_side") == "right"
    main = "".join(_section_html(s, st) for s in ir["sections"] if s["id"] not in side); aside = "".join(_section_html(s, st) for s in ir["sections"] if s["id"] in side)
    items, ls = _contact_html(ir); sep = " &nbsp;|&nbsp; "
    name = e(ir["name"]).upper() if st["caps_name"] else e(ir["name"])
    head = f'<h1>{name}</h1>' + (f'<div class="hl">{e(ir["headline"])}</div>' if ir["headline"] else "")
    contact = f'<div class="ct">{sep.join(items)}</div>' if items else ""; links = f'<div class="ct">{sep.join(ls)}</div>' if ls else ""
    det = ""
    if ir["details"]: det = '<table class="det">' + "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in ir["details"]) + "</table>"
    qr = _qr_html(ir)
    if lay == "sidebar":
        side_top = (_photo_html(ir) if ir["photo"] else "") + "<h3>Contact</h3>" + "".join(f"<div>{i}</div>" for i in items) + "".join(f"<div>{l}</div>" for l in ls) + qr
        a_ = f'<aside>{side_top}{aside}</aside>'; m_ = f'<div class="mainc">{head}{main}</div>'
        body = f'<div class="grid{" rt" if right else ""}">{(m_ + a_) if right else (a_ + m_)}</div>'
    elif lay in ("band", "split"):
        band = f'<header class="band"><div>{head}{contact}{links}</div><div class="bandr">{_photo_html(ir) if ir["photo"] else ""}{qr}</div></header>'
        if lay == "band": body = band + f'<div class="mainc">{main}</div>'
        else: body = band + f'<div class="cols"><div class="mainc">{main}</div><aside>{aside}</aside></div>'
    else:
        ph_ = _photo_html(ir, "r") if ir["photo"] else ""
        right_ = (det + ph_) if st["details"] else ph_
        body = f'<header class="top"><div class="hd">{head}{contact}{links}{qr}</div>{f"<div class=hr>{right_}</div>" if right_ else ""}</header><div class="mainc">{main}</div>'
    a = st["accent"]; hs = st["head_style"]
    head_css = {"rule": f"h2{{text-transform:uppercase;font-weight:700;border-bottom:1px solid {a};padding-bottom:2px;letter-spacing:.5px}}",
                "accent": f"h2{{color:{a};font-weight:700}}", "double": f"h2{{text-transform:uppercase;font-weight:700;border-bottom:3px double {a};padding-bottom:2px;letter-spacing:1px}}",
                "caps": f"h2{{text-transform:uppercase;font-weight:400;letter-spacing:{st['letter']}px;color:{a}}}",
                "smallcaps": f"h2{{font-variant:small-caps;font-weight:700;letter-spacing:1px;border-bottom:1px solid {a};padding-bottom:1px}}",
                "mono": f"h2{{font-family:{stack('Courier New')};color:{a};font-weight:700;text-transform:uppercase}}h2::before{{content:'> '}}",
                "bar": f"h2{{background:{a};color:#fff;padding:2px 8px;text-transform:uppercase;font-weight:700;letter-spacing:.5px}}",
                "leftbar": f"h2{{border-left:4px solid {a};padding:1px 0 1px 8px;text-transform:uppercase;font-weight:700;letter-spacing:.5px}}",
                "accent_rule": f"h2{{color:{a};font-weight:700;border-bottom:1px solid {a}66;padding-bottom:2px}}"}[hs]
    hf = stack(st["hfont"] or st["font"]); side_w = st["sidebar_w"]; margin = st["margin"]; bot = max(margin, 15) + 4
    css = f"""*{{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}}body{{margin:0;background:#e5e7eb;font-family:{stack(st['font'])};color:{st['text']};font-size:{st['size']}pt;line-height:{st['line']}}}
.paper{{width:{pw}mm;min-height:{ph}mm;margin:0 auto;background:#fff;position:relative;{'padding:'+str(margin)+'mm' if lay in ('single',) else ''}}}
.mainc{{{'padding:'+str(margin)+'mm' if lay!='single' else ''}}}h1{{margin:0;font-family:{hf};font-size:{st['name_size']}pt;font-weight:{700 if st['name_bold'] else 300};letter-spacing:{st['letter']}px;line-height:1.1;color:{a if lay!='single' else st['text']}}}
.hl{{font-size:{st['size']+2}pt;color:{st['muted']};margin:2px 0 4px}}.ct{{font-size:{st['size']-.5}pt;color:{st['muted']}}}a{{color:inherit;text-decoration:none}}
header.top{{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;text-align:{st['align']}}}header.top .hd{{flex:1}}.hr{{text-align:right}}
.photo{{width:{32 if lay=='single' else 34}mm;height:auto;object-fit:cover;display:block;margin-left:auto}}.photo.circle{{border-radius:50%}}.photo.r{{margin-left:auto}}
.sec{{margin-top:{st['sec_gap']}pt}}h2{{{('font-family:'+hf+';') if hs in ('mono',) else ''}font-size:{st['head_size']}pt;margin:0 0 5pt;break-after:avoid;{'font-family:'+hf+';' if st['hfont'] else ''}}}{head_css}
.entry{{margin-bottom:6pt;break-inside:avoid}}.eh{{display:flex;justify-content:space-between;gap:10px;align-items:baseline}}.et{{font-weight:700;font-size:{st['size']+.5}pt}}.ed{{white-space:nowrap;color:{st['muted']};font-size:{st['size']-.5}pt}}
.es{{color:{st['muted']};font-style:italic}}p{{margin:2px 0}}ul{{margin:2px 0 2px 4px;padding:0;list-style:none}}li{{margin:1px 0;padding-left:12px;position:relative}}li::before{{content:"\u2022";position:absolute;left:0}}.meta,.lk{{font-size:{st['size']-.5}pt;color:{st['muted']}}}.lk a{{text-decoration:underline}}
.tag{{display:inline-block;border:1px solid {a};border-radius:3px;padding:0 5px;margin:1px 3px 1px 0;font-size:{st['size']-.5}pt}}.sk{{margin:2px 0}}.logo{{height:18px;margin-right:6px;align-self:center}}
.qrs{{display:flex;gap:8px;margin-top:6px}}.qrs figure{{margin:0;text-align:center;font-size:7pt}}.qrs img{{width:17mm;height:17mm;background:#fff}}
.det{{border-collapse:collapse;font-size:{st['size']-1}pt;margin-bottom:6px;margin-left:auto}}.det th{{text-align:left;padding:1px 8px 1px 0;color:{st['muted']}}}
.grid{{display:grid;grid-template-columns:{side_w}% 1fr;min-height:{ph}mm}}.grid.rt{{grid-template-columns:1fr {side_w}%}}aside{{background:{st['sidebar_bg']};color:{st['sidebar_fg']};padding:{margin}mm {margin*0.7}mm}}
aside .eh{{display:block}}aside .ed{{display:block}}aside h2{{color:{st['sidebar_fg']};border:0;border-bottom:1px solid {st['sidebar_fg']}99;background:none;padding:0}}aside h3{{margin:10px 0 4px;font-size:{st['size']}pt;text-transform:uppercase;letter-spacing:1px}}aside .es,aside .meta,aside .ed{{color:{st['sidebar_fg']}cc}}aside a{{color:{st['sidebar_fg']}}}aside .tag{{border-color:{st['sidebar_fg']}88}}
.band{{background:{st['band_bg']};color:{st['band_fg']};padding:{margin}mm;display:flex;justify-content:space-between;align-items:center;gap:12px}}.band h1,.band .hl,.band .ct{{color:{st['band_fg']}}}.bandr{{display:flex;gap:8px;align-items:center}}.bandr .qrs{{margin:0}}.bandr .qrs figcaption{{display:none}}
.cols{{display:grid;grid-template-columns:1fr {side_w}%;}}.cols aside{{background:#f3f4f6;color:{st['text']}}}.cols aside h2{{color:#fff;background:{a};padding:2px 8px;border:0}}.cols aside .es,.cols aside .meta,.cols aside .ed{{color:{st['muted']}}}.cols aside a{{color:inherit}}
.mk{{position:absolute;left:0;right:0;border-top:1px dashed #9ca3af;font:7.5pt Arial;color:#6b7280;text-align:center;padding-top:2px;background:transparent;pointer-events:none}}"""
    if preview:
        css = f"@page{{size:{pw}mm {ph}mm;margin:0}}" + css
        cls = ""
    else:   # print page for the PDF engine: real @page margins (bottom margin leaves room for the footer that is stamped afterwards)
        if lay == "single": pg = f"@page{{size:{pw}mm {ph}mm;margin:{margin}mm {margin}mm {bot}mm}}.paper{{width:auto;min-height:0;margin:0;padding:0}}"
        else: pg = (f"@page{{size:{pw}mm {ph}mm;margin:0}}.paper{{width:auto;min-height:0;margin:0;padding:0}}.grid{{min-height:{ph - 1}mm}}"
                    f".mainc,aside{{padding-bottom:{bot}mm;-webkit-box-decoration-break:clone;box-decoration-break:clone}}.cols{{min-height:{ph - 62}mm}}")
        css = css + pg + "body{background:#fff}[data-pb]{break-before:page}h2{letter-spacing:.3px!important}"   # wide tracking makes PDF text extract as 'L A NGUA GES': ATS safety wins in the print file
        cls = " print"
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(ir["name"])} - resume{" preview" if preview else ""}</title><style>{css}</style></head>'
            f'<body class="{cls.strip()}" data-name="{e(ir["name"])}" data-pg="{int(ir["footer_page"])}" data-nm="{int(ir["footer_name"])}" data-margin="{margin:g}" data-bot="{bot:g}"><div class="paper lay-{e(lay)}">{body}</div></body></html>')


# ---------------------------------------------------------------- DOCX
def render_docx(ir):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Emu, Mm, Pt, RGBColor
    from docx.table import _Cell
    st = ir["style"]; lay = st["layout"]; side = sidebar_ids(ir)
    doc = Document(); sec = doc.sections[0]; pw, ph = (210, 297) if ir["page_size"] == "A4" else (215.9, 279.4)
    sec.page_width, sec.page_height = Mm(pw), Mm(ph); m = Mm(st["margin"]); sec.left_margin = sec.right_margin = m; sec.top_margin = m; sec.bottom_margin = Mm(max(st["margin"], 15) + 4); sec.footer_distance = Mm(8)
    content_w = pw - 2 * st["margin"]
    def rgb(h): h = h.lstrip("#"); return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    def fonts(run, name):
        run.font.name = name; rPr = run._r.get_or_add_rPr(); rf = rPr.find(qn("w:rFonts"))
        if rf is None: rf = OxmlElement("w:rFonts"); rPr.insert(0, rf)
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"): rf.set(qn(a), name)
    try:   # replace Word's Symbol-font bullet with a plain Unicode bullet: extracts as a real character in PDF/ATS
        for lvl in doc.part.numbering_part.element.iter(qn("w:lvl")):
            nf = lvl.find(qn("w:numFmt"))
            if nf is not None and nf.get(qn("w:val")) == "bullet":
                lt = lvl.find(qn("w:lvlText")); lt.set(qn("w:val"), "\u2022")
                rpr = lvl.find(qn("w:rPr"))
                if rpr is not None:
                    rf = rpr.find(qn("w:rFonts"))
                    if rf is not None:
                        for k in list(rf.attrib): del rf.attrib[k]
                        for k in ("w:ascii", "w:hAnsi", "w:cs"): rf.set(qn(k), st["font"])
    except Exception: pass
    n = doc.styles["Normal"]; n.font.name = st["font"]; n.font.size = Pt(st["size"]); n.element.rPr.rFonts.set(qn("w:eastAsia"), st["font"])
    n.paragraph_format.space_after = Pt(0); n.paragraph_format.line_spacing = st["line"]
    for sn in ("List Bullet",):
        s = doc.styles[sn]; s.font.name = st["font"]; s.font.size = Pt(st["size"]); s.paragraph_format.space_after = Pt(0)

    class Box:
        def __init__(self, c, w, fg=None): self.c, self.w, self.fg, self.first = c, w, fg, isinstance(c, _Cell)
        def p(self, style=None):
            if self.first and style is None: self.first = False; return self.c.paragraphs[0]
            self.first = False; return self.c.add_paragraph(style=style) if style else self.c.add_paragraph()

    def runs(p, text, size, color, bold=False, italic=False, font=None, caps=False, spacing=0):
        for part in re.split(r"(\*\*.+?\*\*|(?<!\*)\*(?!\*).+?(?<!\*)\*(?!\*))", text or ""):
            if not part: continue
            b, i = bold, italic
            if part.startswith("**") and part.endswith("**") and len(part) > 4: part, b = part[2:-2], True
            elif part.startswith("*") and part.endswith("*") and len(part) > 2: part, i = part[1:-1], True
            r = p.add_run(part); r.font.size = Pt(size); r.font.bold = b; r.font.italic = i; r.font.color.rgb = rgb(color); fonts(r, font or st["font"])
            if caps: r.font.all_caps = True
            if spacing: rp = r._r.get_or_add_rPr(); sp = OxmlElement("w:spacing"); sp.set(qn("w:val"), str(int(spacing * 20))); rp.append(sp)
        return p

    def link(p, url, text, size, color):
        rid = p.part.relate_to(url, RT.HYPERLINK, is_external=True); h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid); r = OxmlElement("w:r"); rp = OxmlElement("w:rPr")
        for tag, attrs in (("w:rFonts", {"w:ascii": st["font"], "w:hAnsi": st["font"]}), ("w:color", {"w:val": color.lstrip("#")}), ("w:sz", {"w:val": str(int(size * 2))}), ("w:u", {"w:val": "single"})):
            el = OxmlElement(tag); [el.set(qn(k), v) for k, v in attrs.items()]; rp.append(el)
        r.append(rp); t = OxmlElement("w:t"); t.text = text; t.set(qn("xml:space"), "preserve"); r.append(t); h.append(r); p._p.append(h)

    def border(p, color, kind="single", sz=6, side="bottom"):
        pPr = p._p.get_or_add_pPr(); b = OxmlElement("w:pBdr"); bt = OxmlElement("w:" + side); bt.set(qn("w:val"), kind); bt.set(qn("w:sz"), str(sz)); bt.set(qn("w:space"), "4" if side == "left" else "1"); bt.set(qn("w:color"), color.lstrip("#")); b.append(bt); pPr.append(b)

    def shade(el_pr, fill):
        sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill.lstrip("#")); el_pr.append(sh)

    def fmt(p, before=0, after=0, keep=False, align=None):
        pf = p.paragraph_format; pf.space_before, pf.space_after = Pt(before), Pt(after)
        pf.keep_with_next = keep and p._p.getparent().tag != qn("w:tc")   # keep-with-next chains inside table cells make LibreOffice move the whole row to the next page
        if align == "center": p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def table(rows, cols, widths_mm):
        t = doc.add_table(rows=rows, cols=cols); t.autofit = False
        for i, w in enumerate(widths_mm):
            t.columns[i].width = Mm(w)
            for c in t.columns[i].cells: c.width = Mm(w)
        return t

    def cell_pad(cell, top=0, left=0, bottom=0, right=0):
        tcPr = cell._tc.get_or_add_tcPr(); mar = OxmlElement("w:tcMar")
        for k, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
            el = OxmlElement(f"w:{k}"); el.set(qn("w:w"), str(int(v * 56.7))); el.set(qn("w:type"), "dxa"); mar.append(el)
        tcPr.append(mar)

    def heading(box, title, fg=None, first=False, pb=False, sp=0):
        p = box.p(); col = fg or st["text"]; hs = st["head_style"]; hf = st["hfont"] or None; size = st["head_size"]
        fmt(p, 0 if first else st["sec_gap"] + sp * st["size"] * 1.25, 3, True)
        if pb and not isinstance(box.c, _Cell): p.paragraph_format.page_break_before = True   # Word ignores page breaks inside table cells (two-column templates): use blank lines there
        if hs == "rule": runs(p, title, size, col, True, font=hf, caps=True, spacing=0.5); border(p, fg or st["accent"])
        elif hs == "double": runs(p, title, size, col, True, font=hf, caps=True, spacing=1); border(p, fg or st["accent"], "double", 6)
        elif hs == "accent": runs(p, title, size, fg or st["accent"], True, font=hf)
        elif hs == "caps": runs(p, title, size, fg or st["accent"], False, font=hf, caps=True, spacing=st["letter"])
        elif hs == "smallcaps": runs(p, title, size, col, True, font=hf, caps=True, spacing=1); border(p, fg or st["accent"], "single", 4)
        elif hs == "mono": runs(p, title.upper(), size, fg or st["accent"], True, font="Courier New")
        elif hs == "bar": runs(p, " " + title, size, "#ffffff", True, font=hf, caps=True, spacing=0.5); shade(p._p.get_or_add_pPr(), st["accent"] if not fg else st["accent"])
        elif hs == "leftbar": runs(p, title, size, col, True, font=hf, caps=True, spacing=0.5); border(p, fg or st["accent"], "single", 24, "left"); p.paragraph_format.left_indent = Mm(2)
        elif hs == "accent_rule": runs(p, title, size, fg or st["accent"], True, font=hf); border(p, fg or st["accent"], "single", 4)
        return p

    def entry(box, en, fg=None, muted=None):
        col = fg or st["text"]; mu = muted or st["muted"]; width = Mm(box.w)
        p = box.p(); fmt(p, 3 + en.get("sp", 0) * st["size"] * 1.25, 0, True); p.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
        if en.get("pb") and not isinstance(box.c, _Cell): p.paragraph_format.page_break_before = True
        if en.get("logo"):
            try: p.add_run().add_picture(io.BytesIO(en["logo"]), height=Mm(5)); p.add_run(" ")
            except Exception: pass
        runs(p, en["head"], st["size"] + 0.5, col, True)
        if en["date"] and st["date"] == "right": runs(p, "\t" + en["date"], st["size"] - 0.5, mu)
        sub = " · ".join(x for x in (en["sub"], en["loc"], en["date"] if st["date"] == "inline" else "") if x)
        if sub: q = box.p(); fmt(q, 0, 0, bool(en["text"] or en["bullets"])); runs(q, sub, st["size"], mu, italic=True)
        if en["text"]:
            for ln in en["text"].split("\n"): q = box.p(); fmt(q, 1, 0); runs(q, ln, st["size"], col)
        for b in en["bullets"]:
            q = box.p("List Bullet"); fmt(q, 0, 0); q.paragraph_format.left_indent = Mm(4.5); q.paragraph_format.first_line_indent = Mm(-4); runs(q, b, st["size"], col)
        for k, v in en["meta"]: q = box.p(); fmt(q, 1, 0); runs(q, k + ": ", st["size"] - 0.5, mu, True); runs(q, v, st["size"] - 0.5, mu)
        if en["links"]:
            q = box.p(); fmt(q, 1, 0)
            for i, l in enumerate(en["links"]):
                if i: runs(q, " · ", st["size"] - 0.5, mu)
                link(q, l["url"], l["label"], st["size"] - 0.5, fg or "#0563c1")

    def section(box, s, fg=None, muted=None, first=False):
        heading(box, s["title"], fg, first, s.get("pb"), s.get("sp", 0)); col = fg or st["text"]
        if s["kind"] == "text":
            for ln in s["text"].split("\n"): q = box.p(); fmt(q, 0, 2); runs(q, ln, st["size"], col)
        elif s["kind"] == "skills":
            for g in s["skills"]:
                lab = skill_label(g, s)
                if st["skills"] == "list" or box.w < 80:
                    if lab: q = box.p(); fmt(q, 2, 0, True); runs(q, lab, st["size"], col, True)
                    for it in g["items"]: b = box.p("List Bullet"); fmt(b, 0, 0); b.paragraph_format.left_indent = Mm(4.5); b.paragraph_format.first_line_indent = Mm(-4); runs(b, it, st["size"], col)
                else:
                    q = box.p(); fmt(q, 1, 1)
                    if lab: runs(q, lab + ": ", st["size"], col, True)
                    runs(q, (" • " if st["skills"] == "tags" else ", ").join(g["items"]), st["size"], col)
        else:
            for en in s["entries"]: entry(box, en, fg, muted)

    def header(box, inverse=False, align=None):
        fg = st["band_fg"] if inverse else st["text"]; mu = st["band_fg"] if inverse else st["muted"]; al = align or st["align"]
        p = box.p(); fmt(p, 0, 1, False, al); runs(p, ir["name"].upper() if st["caps_name"] else ir["name"], st["name_size"], fg if (inverse or lay == "single") else st["accent"], st["name_bold"], font=st["hfont"] or None, spacing=st["letter"])
        if ir["headline"]: q = box.p(); fmt(q, 0, 2, False, al); runs(q, ir["headline"], st["size"] + 2, mu)
        if ir["contact"]:
            q = box.p(); fmt(q, 0, 0, False, al)
            for i, c in enumerate(ir["contact"]):
                if i: runs(q, "  |  ", st["size"] - 0.5, mu)
                if c.get("url"): link(q, c["url"], c["text"], st["size"] - 0.5, fg if inverse else "#0563c1")
                else: runs(q, c["text"], st["size"] - 0.5, mu)
        if ir["links"]:
            q = box.p(); fmt(q, 0, 0, False, al)
            for i, l in enumerate(ir["links"]):
                if i: runs(q, "  |  ", st["size"] - 0.5, mu)
                link(q, l["url"], l["text"], st["size"] - 0.5, fg if inverse else "#0563c1")

    def qr_row(box, fg=None):
        if not ir["qr"]: return
        p = box.p(); fmt(p, 4, 0)
        for q in ir["qr"]: p.add_run().add_picture(io.BytesIO(q["png"]), width=Mm(16)); p.add_run("  ")
        c = box.p(); fmt(c, 0, 0); runs(c, "QR: " + " · ".join(q["label"] for q in ir["qr"]), 7, fg or st["muted"])

    def photo(p_or_run_par, w_mm=30):
        if ir["photo"]: p_or_run_par.add_run().add_picture(io.BytesIO(ir["photo"]["png"]), width=Mm(w_mm))

    main_secs = [s for s in ir["sections"] if s["id"] not in side]; side_secs = [s for s in ir["sections"] if s["id"] in side]
    if lay == "single":
        if ir["photo"] or (st["details"] and ir["details"]):
            t = table(1, 2, [content_w - 42, 42]); L, R = t.cell(0, 0), t.cell(0, 1); header(Box(L, content_w - 42)); qr_row(Box(L, content_w - 42))
            rb = Box(R, 42); 
            if ir["details"]:
                for k, v in ir["details"]: q = rb.p(); fmt(q, 0, 0); q.alignment = WD_ALIGN_PARAGRAPH.RIGHT; runs(q, k + ": ", st["size"] - 1, st["muted"], True); runs(q, v, st["size"] - 1, st["muted"])
            if ir["photo"]: q = rb.p(); q.alignment = WD_ALIGN_PARAGRAPH.RIGHT; photo(q, 28)
            if st["details"] and ir["details"] or ir["photo"]: pass
        else:
            box = Box(doc, content_w); header(box); qr_row(box)
        box = Box(doc, content_w)
        for i, s in enumerate(main_secs): section(box, s)
    elif lay == "sidebar":
        sw = round(content_w * st["sidebar_w"] / 100, 1); rt = st.get("sidebar_side") == "right"
        t = table(1, 2, [round(content_w - sw, 1), sw] if rt else [sw, round(content_w - sw, 1)]); S_, M_ = (t.cell(0, 1), t.cell(0, 0)) if rt else (t.cell(0, 0), t.cell(0, 1))
        shade(S_._tc.get_or_add_tcPr(), st["sidebar_bg"]); cell_pad(S_, 6, 4, 6, 4); cell_pad(M_, 0, 0, 0, 7) if rt else cell_pad(M_, 0, 7, 0, 0); sb = Box(S_, sw - 8, st["sidebar_fg"]); fg = st["sidebar_fg"]
        if ir["photo"]: q = sb.p(); q.alignment = WD_ALIGN_PARAGRAPH.CENTER; photo(q, 30)
        q = sb.p(); fmt(q, 6, 2); runs(q, "CONTACT", st["size"], fg, True, caps=True, spacing=1)
        for c in ir["contact"]:
            q = sb.p(); fmt(q, 0, 1)
            if c.get("url"): link(q, c["url"], c["text"], st["size"] - 0.5, fg)
            else: runs(q, c["text"], st["size"] - 0.5, fg)
        for l in ir["links"]: q = sb.p(); fmt(q, 0, 1); link(q, l["url"], l["text"], st["size"] - 0.5, fg)
        qr_row(sb, fg)
        for s in side_secs: section(sb, s, fg, fg)
        mb = Box(M_, content_w - sw - 8); header(mb)
        for s in main_secs: section(mb, s)
    elif lay in ("band", "split"):
        t = table(1, 2 if ir["photo"] else 1, [content_w - 40, 40] if ir["photo"] else [content_w]); C = t.cell(0, 0); shade(C._tc.get_or_add_tcPr(), st["band_bg"]); cell_pad(C, 6, 6, 6, 4)
        header(Box(C, content_w - 46), inverse=True)
        if ir["photo"]:
            R = t.cell(0, 1); shade(R._tc.get_or_add_tcPr(), st["band_bg"]); cell_pad(R, 6, 0, 6, 6); q = Box(R, 34).p(); q.alignment = WD_ALIGN_PARAGRAPH.RIGHT; photo(q, 28)
        sp = doc.add_paragraph(); fmt(sp, 0, 4)
        if lay == "band":
            box = Box(doc, content_w)
            for i, s in enumerate(main_secs): section(box, s, first=(i == 0))
            qr_row(box)
        else:
            sw = round(content_w * st["sidebar_w"] / 100, 1); t2 = table(1, 2, [round(content_w - sw, 1), sw]); Mc, Sc = t2.cell(0, 0), t2.cell(0, 1)
            shade(Sc._tc.get_or_add_tcPr(), "f3f4f6"); cell_pad(Sc, 4, 4, 4, 4); cell_pad(Mc, 0, 0, 0, 6)
            mb, sb = Box(Mc, content_w - sw - 6), Box(Sc, sw - 8)
            for i, s in enumerate(main_secs): section(mb, s, first=(i == 0))
            for i, s in enumerate(side_secs): section(sb, s, first=(i == 0))
            qr_row(sb)
    if has_footer(ir):
        fp = sec.footer.paragraphs[0]; fp.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "right": WD_ALIGN_PARAGRAPH.RIGHT}.get(ir["footer_align"], WD_ALIGN_PARAGRAPH.CENTER); fc, fs = ir["footer_color"], ir["footer_size"]
        def fld(instr):
            f = OxmlElement("w:fldSimple"); f.set(qn("w:instr"), instr); r = OxmlElement("w:r"); rp = OxmlElement("w:rPr"); co = OxmlElement("w:color"); co.set(qn("w:val"), fc.lstrip("#")); rp.append(co)
            sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(int(fs * 2))); rp.append(sz); r.append(rp)
            t = OxmlElement("w:t"); t.text = "1"; r.append(t); f.append(r); fp._p.append(f)
        lead = ([ir["name"]] if ir["footer_name"] else []) + list(ir.get("footer_extra") or [])
        if lead: runs(fp, " | ".join(lead), fs, fc)
        if lead and ir["footer_page"]: runs(fp, " | ", fs, fc)
        if ir["footer_page"]: runs(fp, "Page ", fs, fc); fld("PAGE"); runs(fp, " of ", fs, fc); fld("NUMPAGES")
    doc.core_properties.author = ir["name"]; doc.core_properties.title = f"{ir['name']} - Resume"
    b = io.BytesIO(); doc.save(b); return b.getvalue()


# ---------------------------------------------------------------- PDF
def soffice_path():
    from pdftools import _soffice
    return _soffice()


def docx_to_pdf(data, timeout=120):
    so = soffice_path()
    if not so: raise RenderError("LibreOffice is not installed.")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td, "resume.docx"); src.write_bytes(data)
        try: subprocess.run([so, "--headless", f"-env:UserInstallation={Path(td, 'lo').as_uri()}", "--convert-to", "pdf", "--outdir", td, str(src)], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired: raise RenderError("PDF conversion timed out")
        out = Path(td, "resume.pdf")
        if not out.exists(): raise RenderError("PDF conversion failed")
        return out.read_bytes()


NO_ENGINE = ("PDF export needs a browser engine (Microsoft Edge or Google Chrome, already installed on almost every Windows PC) or LibreOffice, and none was found. "
             "DOCX, TXT and Markdown export work without them. To point the app at a browser, set the environment variable RESUME_BROWSER to its .exe path.")


def browser_path():
    """Chromium-family browser used for printing the resume to PDF. Order: RESUME_BROWSER env var, Edge/Chrome on Windows, Chrome/Chromium on macOS/Linux, Playwright's Chromium."""
    env = os.environ.get("RESUME_BROWSER", "").strip()
    if env and Path(env).exists(): return env
    cands = []
    for root in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if root: cands += [Path(root, "Microsoft", "Edge", "Application", "msedge.exe"), Path(root, "Google", "Chrome", "Application", "chrome.exe"), Path(root, "Chromium", "Application", "chrome.exe")]
    cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"), Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"), Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    for c in cands:
        if c.exists(): return str(c)
    import shutil
    for n in ("msedge", "microsoft-edge", "google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser"):
        w = shutil.which(n)
        if w: return w
    try:   # developer machines / the test build: Playwright's bundled Chromium
        import glob
        for pat in (os.path.expanduser("~/AppData/Local/ms-playwright/chromium-*/chrome-win/chrome.exe"), os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome"), "/opt/pw-browsers/chromium-*/chrome-linux*/chrome"):
            g = sorted(glob.glob(pat))
            if g: return g[-1]
    except Exception: pass
    return None


def html_to_pdf(page_html, timeout=90):
    exe = browser_path()
    if not exe: raise RenderError(NO_ENGINE)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td, "resume.html"); src.write_text(page_html, encoding="utf-8"); out = Path(td, "resume.pdf")
        cmd = [exe, "--headless", "--disable-gpu", "--no-pdf-header-footer", "--print-to-pdf-no-header", "--hide-scrollbars", "--disable-extensions", "--no-first-run", "--disable-background-networking",
               f"--user-data-dir={Path(td, 'profile')}", f"--print-to-pdf={out}", src.as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0: cmd.insert(2, "--no-sandbox")      # Chromium refuses to start as root otherwise (Linux containers only)
        try: subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired: raise RenderError("The browser engine timed out while creating the PDF")
        if not out.exists() or out.stat().st_size < 500: raise RenderError("The browser engine did not produce a PDF")
        return out.read_bytes()


def _unicode_font():
    for p in (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "/Library/Fonts/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"):
        if os.path.exists(p): return p
    return None


def stamp_footer(pdf, ir):
    """The browser engine prints no footer, so the footer (name, contact, custom text, 'Page i of N') is written on every page here: it is real selectable text, colour/size/alignment come from the Style tab."""
    import fitz as _f
    d = _f.open(stream=pdf, filetype="pdf"); n = len(d); col = tuple(int(ir["footer_color"].lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)); mm = 72 / 25.4
    d.set_metadata({"title": f"{ir['name']} - Resume", "author": ir["name"], "producer": "Resume Studio"})
    for i, pg in enumerate(d, 1):
        t = footer_text(ir, i, n)
        if not t: continue
        W, H = pg.rect.width, pg.rect.height; size = ir["footer_size"]; lm = max(10, ir["style"]["margin"]) * mm
        rect = _f.Rect(lm, H - 14 * mm, W - lm, H - 5 * mm); al = {"left": 0, "center": 1, "right": 2}.get(ir["footer_align"], 1)
        fontname, fontfile = "helv", None
        try: t.encode("cp1252")
        except UnicodeEncodeError:
            fontfile = _unicode_font()
            if fontfile: fontname = "rsfoot"; pg.insert_font(fontname="rsfoot", fontfile=fontfile)
            else: t = t.encode("ascii", "replace").decode()
        while size >= 5:
            if pg.insert_textbox(rect, t, fontsize=size, fontname=fontname, color=col, align=al) >= 0: break
            size -= 0.5
    out = d.tobytes(deflate=True, garbage=3); d.close(); return out


def drop_empty_tail(pdf):
    """Padding at the end of a column layout can spill onto a page that holds only background colour; remove such trailing pages."""
    import fitz as _f
    d = _f.open(stream=pdf, filetype="pdf")
    while len(d) > 1 and not d[len(d) - 1].get_text().strip() and not d[len(d) - 1].get_images() and not d[len(d) - 1].get_links(): d.delete_page(len(d) - 1)
    out = d.tobytes(deflate=True); d.close(); return out


def make_pdf(ir, docx=None):
    """Returns (pdf_bytes, engine). Browser engine first (renders the same HTML as the preview), LibreOffice (from the DOCX) as fallback, a clear error if neither exists."""
    pref = os.environ.get("RESUME_PDF_ENGINE", "auto").lower(); err = None
    if pref in ("auto", "browser") and browser_path():
        try:
            pdf = drop_empty_tail(html_to_pdf(render_html(ir, False)))
            return (stamp_footer(pdf, ir) if has_footer(ir) else pdf), "browser"
        except RenderError as e: err = e
    if pref in ("auto", "libreoffice") and soffice_path():
        try: return docx_to_pdf(docx if docx is not None else render_docx(ir)), "libreoffice"
        except RenderError as e: err = e
    raise err or RenderError(NO_ENGINE)


def pdf_pngs(pdf, dpi=80):
    import fitz as _f
    d = _f.open(stream=pdf, filetype="pdf"); return [p.get_pixmap(dpi=dpi).tobytes("png") for p in d]


def _norm(s): return re.sub(r"\s+", "", (s or "")).lower()


def validate_pdf(pdf, ir):
    import fitz as _f
    d = _f.open(stream=pdf, filetype="pdf"); n = len(d); res = {"pages": n, "selectable_chars": 0, "name_found": False, "footer_ok": [], "blank_pages": [], "links": 0, "images": 0}
    last = ir["name"].split()[-1].lower() if ir["name"].split() else ""
    for i, p in enumerate(d, 1):
        t = p.get_text(); res["selectable_chars"] += len(t.strip()); res["links"] += len(p.get_links()); res["images"] += len(p.get_images())
        if last and last in t.lower(): res["name_found"] = True
        if len(t.strip()) < 40 and not p.get_images(): res["blank_pages"].append(i)
        if has_footer(ir): res["footer_ok"].append(_norm(footer_text(ir, i, n)) in _norm(t))
    res["footer_all_pages"] = all(res["footer_ok"]) if res["footer_ok"] else None
    foot = len(ir["name"]) + 20; lastlen = len(d[n - 1].get_text().strip()) if n else 0
    res["sparse_last_page"] = n > 1 and lastlen < foot + 90        # last page holds almost nothing besides the footer
    return res


# ---------------------------------------------------------------- TXT / Markdown
def _plain(s): return re.sub(r"\*\*(.+?)\*\*", r"\1", re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", s or ""))


def render_txt(ir):
    L = [ir["name"].upper() if ir["style"]["caps_name"] else ir["name"]]
    if ir["headline"]: L.append(ir["headline"])
    if ir["contact"]: L.append("  |  ".join(c["text"] for c in ir["contact"]))
    if ir["links"]: L.append("  |  ".join(l["url"] for l in ir["links"]))
    for s in ir["sections"]:
        L += ["", s["title"].upper(), "-" * min(60, max(8, len(s["title"])))]
        if s["kind"] == "text": L.append(_plain(s["text"]))
        elif s["kind"] == "skills":
            for g in s["skills"]:
                lab = skill_label(g, s); L.append((lab + ": " if lab else "") + ", ".join(g["items"]))
        else:
            for en in s["entries"]:
                first = _plain(en["head"]); right = "  |  ".join(x for x in (en["date"], en["loc"]) if x)
                L.append(first + (f"  ({right})" if right else ""))
                if en["sub"]: L.append(_plain(en["sub"]))
                if en["text"]: L.append(_plain(en["text"]))
                L += [f"  - {_plain(b)}" for b in en["bullets"]]
                L += [f"  {k}: {_plain(v)}" for k, v in en["meta"]]
                if en["links"]: L.append("  " + "  ".join(f"{l['label']}: {l['url']}" for l in en["links"]))
                L.append("")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(L)).strip() + "\n"


def render_md(ir):
    L = [f"# {ir['name']}"]
    if ir["headline"]: L += ["", f"**{ir['headline']}**"]
    c = [f"[{x['text']}]({x['url']})" if x.get("url") else x["text"] for x in ir["contact"]] + [f"[{x['label']}]({x['url']})" for x in ir["links"]]
    if c: L += ["", " · ".join(c)]
    for s in ir["sections"]:
        L += ["", f"## {s['title']}", ""]
        if s["kind"] == "text": L.append(s["text"].replace("\n", "  \n"))
        elif s["kind"] == "skills":
            for g in s["skills"]:
                lab = skill_label(g, s); L.append(("**" + lab + ":** " if lab else "") + ", ".join(g["items"]) + "  ")
        else:
            for en in s["entries"]:
                L.append(f"### {en['head']}" + (f" — {en['sub']}" if en["sub"] else ""))
                meta = " · ".join(x for x in (en["date"], en["loc"]) if x)
                if meta: L.append(f"*{meta}*")
                if en["text"]: L += ["", en["text"].replace("\n", "  \n")]
                if en["bullets"]: L += [""] + [f"- {b}" for b in en["bullets"]]
                L += ["", *[f"**{k}:** {v}  " for k, v in en["meta"]]] if en["meta"] else []
                if en["links"]: L += ["", " · ".join(f"[{l['label']}]({l['url']})" for l in en["links"])]
                L.append("")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(L)).strip() + "\n"
