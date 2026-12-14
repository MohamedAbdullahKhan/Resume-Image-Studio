"""Playwright UI test for Resume Studio. Usage: python tests/ui_resume.py <port>  (server must run with RESUME_DATA_DIR set)"""
import io, re, sys, json
import fitz
from PIL import Image
from playwright.sync_api import sync_playwright
PORT = sys.argv[1]; B = f"http://127.0.0.1:{PORT}"; results = []; errs = []
def check(name, cond, extra=""): results.append((bool(cond), name, extra)); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
def section(name):
    def deco(fn):
        try: fn()
        except Exception as e:
            import traceback; tb = [l for l in traceback.format_exc().splitlines() if "ui_resume.py" in l]; check(name + " (exception)", False, (tb[-1].strip() if tb else "") + " :: " + repr(e)[:120])
        return fn
    return deco
Image.new("RGB", (400, 500), (30, 120, 160)).save("/tmp/ui_photo.png")
with sync_playwright() as p:
    br = p.chromium.launch(); ctx = br.new_context(accept_downloads=True, viewport={"width": 1500, "height": 950}, bypass_csp=True); pg = ctx.new_page()
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e))); pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    fld = lambda t, tag="input,textarea,select": pg.locator("#sideBody label.fld").filter(has_text=t).first.locator(tag).first
    pf = lambda: pg.frame_locator("#pf").locator("body")
    def setm(entry, label, y, m):
        l = entry.locator(".fld", has_text=label).first; l.locator("select").nth(0).select_option(m); l.locator("select").nth(1).select_option(y)
    def wait_saved(): pg.wait_for_function("document.getElementById('status').textContent.startsWith('Saved')||document.getElementById('status').textContent.startsWith('All changes')", timeout=8000)
    @section("hub")
    def _():
        pg.goto(B + "/"); pg.wait_for_selector(".card"); c = pg.locator(".card.feature"); check("home shows prominent Resume Studio card", c.count() == 1 and "Resume Studio" in c.inner_text())
        pg.click("#gtabs button:text-is('Resume Studio')"); check("Resume Studio group lists its cards", pg.locator(".card").count() == 3)
        pg.locator(".card.feature").click(); pg.wait_for_url("**/resume"); check("card opens /resume", True)
    @section("dashboard-new")
    def _():
        pg.goto(B + "/resume"); pg.wait_for_selector("#new"); check("empty state shown", pg.locator(".empty").count() == 1)
        pg.click("#new"); d = pg.locator("dialog"); d.locator("input").first.fill("Network Engineer (Dubai)"); d.locator("input").nth(1).fill("Alex Morgan"); d.locator("select").select_option("ats_modern"); d.get_by_text("Create and edit").click()
        pg.wait_for_url("**/edit"); check("create opens editor", "/edit" in pg.url)
    @section("editor-profile")
    def _():
        pg.wait_for_selector("#sideBody .fld"); wait_saved(); check("three panes visible", pg.locator("#nav").is_visible() and pg.locator("#mid").is_visible() and pg.locator("#side").is_visible())
        check("name preloaded", fld("Full name").input_value() == "Alex Morgan")
        fld("Email").fill("alex.morgan@example.com"); fld("Mobile number").fill("555 010 2030"); fld("Country code").fill("+1"); fld("Professional headline").fill("Senior Network Engineer"); fld("City").fill("Austin"); fld("Country").fill("USA")
        pg.wait_for_function("document.getElementById('status').textContent.startsWith('Saved')", timeout=8000); check("autosave indicator shows Saved", pg.inner_text("#status").startswith("Saved"))
        pg.wait_for_function("document.getElementById('pf').contentDocument?.body?.innerText.includes('Senior Network Engineer')", timeout=8000); check("live preview reflects typing", "alex.morgan@example.com" in pf().inner_text())
        check("footer marker + page estimate shown", "Page 1 of" in pg.frame_locator("#pf").locator(".mk").first.inner_text() and "page" in pg.inner_text("#pgInfo"))
    @section("experience")
    def _():
        pg.locator(".nav-i", has_text="Work Experience").click(); pg.get_by_text("+ Add position").click(); pg.get_by_text("+ Add position").click(); check("two entries", pg.locator(".entry").count() == 2)
        e1 = pg.locator(".entry").nth(0); e1.locator("label.fld", has_text="Job title").locator("input").fill("Network Engineer"); e1.locator("label.fld", has_text="Company").first.locator("input").fill("Contoso")
        setm(e1, "Start month", "2016", "06"); setm(e1, "End month", "2020", "02")
        e2 = pg.locator(".entry").nth(1); e2.locator("label.fld", has_text="Job title").locator("input").fill("Senior Network Engineer"); e2.locator("label.fld", has_text="Company").first.locator("input").fill("Northwind"); setm(e2, "Start month", "2020", "03"); e2.locator("label.fld", has_text="I currently work here").locator("input").check()
        e2.locator("label.fld", has_text="Achievements").locator("textarea").fill("Cut incident time by 38%\nLed SD-WAN rollout"); e2.locator("label.fld", has_text="Technologies").locator("input").fill("Cisco, Python")
        check("header text updates live", "Senior Network Engineer" in pg.locator(".entry .tt").nth(1).inner_text())
        h = pg.locator(".entry .eh .h").nth(1); h.scroll_into_view_if_needed(); bb = h.bounding_box(); cx, cy = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 8, cy + 8, steps=3); pg.wait_for_timeout(200); tb_ = pg.locator(".entry .eh").nth(0).bounding_box(); pg.mouse.move(tb_["x"] + tb_["width"] / 2, tb_["y"] + tb_["height"] / 2, steps=12); pg.mouse.up(); pg.wait_for_timeout(400); check("drag reorder entries", "Senior Network Engineer" in pg.locator(".entry .tt").nth(0).inner_text() and "Network Engineer" == pg.locator(".entry .tt").nth(1).inner_text().split(" · ")[0])
        pg.wait_for_function("document.getElementById('pf').contentDocument?.body?.innerText.includes('Northwind')", timeout=8000); t = pf().inner_text(); check("preview has both jobs in new order", t.index("Northwind") < t.index("Contoso") and "Present" in t and "Cut incident time by 38%" in t)
        pg.locator(".entry .eh button[title=Duplicate]").first.click(); check("duplicate entry", pg.locator(".entry").count() == 3)
        pg.locator(".entry .eh button[title=Delete]").first.click(); pg.locator("dialog").get_by_role("button", name="Delete", exact=True).click(); pg.wait_for_timeout(300); check("delete entry with confirmation", pg.locator(".entry").count() == 2)
    @section("other-sections")
    def _():
        pg.locator(".nav-i", has_text="Skills").click(); pg.locator("#sideBody textarea").first.fill("Networking: BGP, OSPF\nProgramming languages: Python"); pg.get_by_role("button", name="Add skills", exact=True).click(); check("quick-add skills", pg.locator(".entry").count() == 3)
        pg.locator(".nav-i", has_text="Education").click(); pg.get_by_text("+ Add education").click(); pg.locator(".entry").first.locator("label.fld", has_text="Degree").locator("input").fill("B.Sc."); pg.locator(".entry").first.locator("label.fld", has_text="Institution").first.locator("input").fill("University of Texas")
        pg.locator(".nav-i", has_text="Certifications").click(); pg.get_by_text("+ Add certification").click(); pg.locator(".entry").first.locator("label.fld", has_text="Certification").first.locator("input").fill("CCNP Enterprise")
        pg.locator(".nav-i", has_text="Projects").click(); pg.get_by_text("+ Add project").click(); pg.locator(".entry").first.locator("label.fld", has_text="Project title").locator("input").fill("Automation Toolkit")
        pg.locator(".nav-i", has_text="Achievements").click(); pg.get_by_text("+ Add achievement").click(); pg.locator(".entry").first.locator("label.fld", has_text="Title").first.locator("input").fill("Engineer of the Year")
        pg.locator(".nav-i", has_text="Professional Summary").click(); ta = pg.locator("#sideBody textarea").first; ta.fill("Network engineer with nine years of experience."); ta.evaluate("e=>e.setSelectionRange(0,7)"); pg.locator(".tb button[title^=Bold]").click(); check("bold toolbar wraps selection", ta.input_value().startswith("**Network**"))
        pg.wait_for_function("document.getElementById('pf').contentDocument?.body?.innerHTML.includes('<strong>Network</strong>')", timeout=8000); inner = pf().inner_text(); check("all sections reach the preview", all(x in inner for x in ("University of Texas", "CCNP Enterprise", "Automation Toolkit", "Engineer of the Year", "BGP")))
    @section("nav-controls")
    def _():
        names = lambda: [x.strip() for x in pg.locator(".nav-i .nm").all_inner_texts()]
        pg.locator(".nav-i", has_text="Projects").locator(".h").drag_to(pg.locator(".nav-i", has_text="Education")); pg.wait_for_timeout(300); n = names(); check("section drag reorder", n.index("Projects") < n.index("Education"), str(n))
        pg.locator(".nav-i", has_text="Achievements & Awards").locator("button[title^=Hide]").click(); pg.wait_for_function("!!document.getElementById('pf').contentDocument?.body && !document.getElementById('pf').contentDocument.body.innerText.includes('Engineer of the Year')", timeout=8000); check("hide section removes it from preview", "Engineer of the Year" not in pf().inner_text())
        pg.get_by_text("+ Add section").click(); d = pg.locator("dialog"); d.locator("select").select_option("languages"); d.get_by_text("Add", exact=True).click(); check("add custom section", "Languages" in names())
        pg.locator("#sideBody .entry .eh").first.click(); pg.locator("#sideBody .entry").first.locator("label.fld", has_text="Title").first.locator("input").fill("English"); pg.locator(".nav-i", has_text="Languages").locator("button[title^=Delete]").click(); pg.locator("dialog").get_by_role("button", name="Delete", exact=True).click(); pg.wait_for_timeout(300); check("delete custom section", "Languages" not in names())
        pg.get_by_text("+ Add section").click(); pg.locator("dialog select").select_option("references"); pg.locator("dialog").get_by_text("Add", exact=True).click(); check("references section starts hidden", pg.locator(".nav-i.hid", has_text="References").count() == 1)
    @section("style-template-images")
    def _():
        pg.click("#ss"); sel = pg.locator("#sideBody select").first; sel.select_option("professional_sidebar"); pg.wait_for_function("document.getElementById('pf').contentDocument?.querySelector('aside')", timeout=8000)
        check("template switch keeps content and changes layout", "Alex Morgan" in pf().inner_text() and "Northwind" in pf().inner_text()); check("ATS risk chip updates", "ATS-friendly: Low" in pg.inner_text("#riskChip"))
        pg.locator("#sideBody select").nth(1).select_option("Letter"); pg.wait_for_function("document.getElementById('pgInfo').textContent.includes('Letter')", timeout=8000); check("page size switch", True)
        pg.locator("#sideBody label.fld.c", has_text="Show profile photo").locator("input").check(); pg.locator("#sideBody label.fld.c", has_text="QR codes").locator("input").check()
        pg.click("#sc"); pg.locator(".nav-i", has_text="Profile").click(); pg.locator("#sideBody input[type=file]").first.set_input_files("/tmp/ui_photo.png"); pg.wait_for_selector(".imgw .box img"); check("photo uploaded + preview thumbnail", True)
        pg.locator("#sideBody input[aria-label=Zoom]").evaluate("e=>{e.value=2;e.dispatchEvent(new Event('input'))}"); pg.locator("#sideBody .imgw select").select_option("circle")
        pg.locator("#sideBody .panel", has_text="Label").first.locator("input[inputmode=url]").fill("https://www.linkedin.com/in/alex-morgan-example"); pg.locator("#sideBody label.fld.c", has_text="Add QR code").first.locator("input").check()
        pg.wait_for_function("document.getElementById('pf').contentDocument?.querySelector('img.photo.circle')&&document.getElementById('pf').contentDocument?.querySelector('.qrs img')", timeout=10000); check("photo (circle, zoomed) + QR in preview", True)
        pg.click("#ss"); pg.locator("#sideBody label.fld.c", has_text="Show profile photo").locator("input").uncheck(); pg.wait_for_function("!document.getElementById('pf').contentDocument?.querySelector('img.photo') && !!document.getElementById('pf').contentDocument?.body", timeout=8000); check("photo can be switched off", True)
        pg.locator("#sideBody label.fld", has_text="Font family").locator("select").select_option("Georgia"); pg.locator("#sideBody label.fld", has_text="Font size").locator("input").fill("11"); pg.locator("#sideBody label.fld", has_text="Accent colour").locator("input").evaluate("e=>{e.value='#aa2222';e.dispatchEvent(new Event('input'))}")
        pg.wait_for_function("document.getElementById('pf').contentDocument?.documentElement?.innerHTML.includes('Georgia')", timeout=8000); check("font/size/accent controls apply", True)
        pg.get_by_text("Reset styling (keep content)").click(); pg.locator("dialog").get_by_role("button", name="Reset", exact=True).click(); pg.wait_for_timeout(500); check("reset styling keeps content", pg.locator("#sideBody label.fld", has_text="Font family").locator("select").input_value() == "" and "Northwind" in pf().inner_text())
    @section("undo-redo-autosave")
    def _():
        pg.click("#sc"); pg.locator(".nav-i", has_text="Professional Summary").click(); ta = pg.locator("#sideBody textarea").first; before = ta.input_value(); ta.fill(before + " EXTRA"); pg.wait_for_timeout(100)
        pg.click("#undo"); pg.wait_for_timeout(200); check("undo restores previous text", "EXTRA" not in pg.locator("#sideBody textarea").first.input_value()); pg.click("#redo"); pg.wait_for_timeout(200); check("redo re-applies", "EXTRA" in pg.locator("#sideBody textarea").first.input_value())
        pg.click("#saveV"); pg.wait_for_selector(".toast:has-text('Version saved')"); pg.reload(); pg.wait_for_selector("#sideBody .fld"); pg.locator(".nav-i", has_text="Professional Summary").click(); check("content persists after reload", "EXTRA" in pg.locator("#sideBody textarea").first.input_value())
        pg.click("#vers"); pg.wait_for_selector("dialog table"); check("version history lists snapshot", "Saved version" in pg.locator("dialog").inner_text()); pg.locator("dialog").get_by_text("Close").click()
    @section("exact-preview")
    def _():
        pg.click("#tExact"); pg.wait_for_selector("#exBody img.bigpg", timeout=60000); check("exact preview renders real PDF page", pg.locator("#exBody img.bigpg").evaluate("e=>e.naturalWidth>300")); check("exact preview footer check chip", "Footer on every page" in pg.inner_text("#exBody"))
        pg.click("#tLive"); check("switch back to live", pg.locator("#live").is_visible())
    rid = re.search(r"/resume/([0-9a-f]{32})/edit", pg.url).group(1)
    @section("export-page")
    def _():
        pg.goto(f"{B}/resume/{rid}/preview"); pg.wait_for_selector("#big:not([hidden])", timeout=60000); check("export page shows exact preview + checks", "Footer on every page" in pg.inner_text("#checks"))
        pg.select_option("#oTpl", "ats_classic"); pg.select_option("#oSize", "A4"); pg.uncheck("#oPhoto"); pg.uncheck("#oQr"); pg.fill("#oName", "Alex_Morgan_Network"); check("filename preview", "Alex_Morgan_Network.pdf" in pg.inner_text("#fnPrev") and "Alex_Morgan_Network.docx" in pg.inner_text("#fnPrev"))
        pg.click("#exp"); pg.wait_for_selector("#results a.btn", timeout=60000); check("export validation chips shown", "footer on every page" in pg.inner_text("#results"))
        with pg.expect_download() as d: pg.locator("#results a.btn").first.click()
        d.value.save_as("/tmp/ui_resume_out.pdf"); doc = fitz.open("/tmp/ui_resume_out.pdf"); t0 = doc[0].get_text(); check("downloaded PDF has name, text, footer", "Alex Morgan" in t0 and "Northwind" in t0 and re.search(rf"Page\s*1\s*of\s*{len(doc)}", t0) is not None and d.value.suggested_filename == "Alex_Morgan_Network.pdf", d.value.suggested_filename)
        check("history lists exports", pg.locator("#hist a").count() >= 2)
    @section("score-page")
    def _():
        pg.goto(f"{B}/resume/{rid}/score"); pg.wait_for_selector("#runR"); pg.click("#runR"); pg.wait_for_selector("#rOut .score b", timeout=60000); sc = int(pg.inner_text("#rOut .score b")); check("readability score + label + findings", 0 < sc <= 100 and pg.locator("#rOut table tr").count() > 10 and "estimate" in pg.inner_text("#disc").lower())
        pg.click("#tJ"); pg.fill("#jTitle", "Senior Network Security Engineer"); pg.fill("#jd", "Requirements:\n- 5+ years of experience with Cisco, Palo Alto firewalls, BGP and OSPF\n- Strong knowledge of SIEM (Splunk) and incident response\n- Python or Bash scripting\n- CCNP or equivalent; Bachelor's degree\nNice to have: AWS, Terraform, Kubernetes"); pg.click("#runJ"); pg.wait_for_selector("#jOut .score b", timeout=60000)
        check("job match: score, breakdown, matched/missing, suggestions", int(pg.inner_text("#jOut .score b")) >= 0 and "Keyword and skill coverage" in pg.inner_text("#jOut") and "Missing" in pg.inner_text("#jOut") and "genuinely" in pg.inner_text("#jOut"))
        pg.click("#runJ"); pg.wait_for_function("document.querySelector('#h-job_match')", timeout=60000); check("score history appears after second run", True)
        pg.fill("#jd", "too short"); pg.click("#runJ"); pg.wait_for_selector(".toast.err"); check("short JD rejected with message", True)
    @section("gallery")
    def _():
        pg.goto(B + "/resume/templates"); pg.wait_for_selector(".tcard"); check("24 template cards with distinct previews", pg.locator(".tcard").count() == 24 and pg.locator(".tprev iframe").count() == 24)
        pg.select_option("#frisk", "low"); n = pg.locator(".tcard").count(); check("ATS-friendly level filter", 0 < n < 24, str(n)); pg.select_option("#frisk", ""); pg.check("#fphoto"); check("photo-support filter", 0 < pg.locator(".tcard").count() < 24); pg.uncheck("#fphoto")
        pg.locator(".tcard", has_text="Academic CV").get_by_text("Use this template").click(); pg.wait_for_url("**/edit"); pg.wait_for_selector("#sideBody"); pg.click("#ss"); check("use template creates resume with it", pg.locator("#sideBody select").first.input_value() == "academic_cv")
        pg.goto(f"{B}/resume/templates?resume={rid}"); pg.wait_for_selector(".tcard"); pg.locator(".tcard", has_text="ATS Executive").get_by_text("Apply to my resume").click(); pg.wait_for_url(f"**/{rid}/edit"); pg.wait_for_selector("#sideBody"); pg.locator(".nav-i", has_text="Work Experience").click(); check("apply template keeps content", pg.locator(".entry").count() == 2)
    @section("import")
    def _():
        pg.goto(B + "/resume/import"); pg.wait_for_selector("#pick"); pg.set_input_files("#fi", "/tmp/ui_resume_out.pdf"); pg.wait_for_selector("#s2 table", timeout=30000); tx = pg.inner_text("#s2"); check("wizard shows extraction + confidence", "Alex Morgan" in tx and "Confidence" in tx and "ATS readability of the original file" in tx)
        pg.wait_for_selector("#s2 iframe"); pg.click("#commit"); pg.wait_for_url("**/edit", timeout=30000); pg.wait_for_selector("#sideBody"); pg.locator(".nav-i", has_text="Work Experience").click(); check("import creates editable resume", pg.locator(".entry").count() >= 2)
        pg.goto(B + "/resume/import"); pg.set_input_files("#fi", {"name": "bad.exe", "mimeType": "application/octet-stream", "buffer": b"MZ"}); pg.wait_for_selector(".toast.err"); check("bad upload rejected in UI", "not allowed" in pg.inner_text(".toast.err").lower())
        pg.goto(B + "/resume/import"); pg.set_input_files("#fi", {"name": "r.txt", "mimeType": "text/plain", "buffer": b"Jane Roe\njane@example.org\nSkills\nPython, SQL, Linux\nSome stray line that fits nowhere\n"}); pg.wait_for_selector("#s2 table"); check("unmapped lines can be mapped", pg.locator("#s2 select").count() >= 1)
    @section("dashboard")
    def _():
        pg.goto(B + "/resume"); pg.wait_for_selector(".rcard"); n = pg.locator(".rcard").count(); check("dashboard lists resumes with chips", n >= 3 and pg.locator(".rcard .chip").count() >= n * 3)
        pg.fill("#q", "Dubai"); pg.wait_for_timeout(500); check("search filters", pg.locator(".rcard").count() == 1); pg.fill("#q", ""); pg.wait_for_timeout(500)
        pg.select_option("#sort", "name"); pg.wait_for_timeout(300); pg.select_option("#ftpl", "academic_cv"); pg.wait_for_timeout(300); check("template filter", pg.locator(".rcard").count() == 1); pg.select_option("#ftpl", ""); pg.wait_for_timeout(300)
        c = pg.locator(".rcard", has_text="Dubai").first; c.get_by_text("Duplicate").click(); pg.wait_for_selector(".rcard:has-text('(copy)')"); check("duplicate", True)
        cp = pg.locator(".rcard", has_text="(copy)").first; cp.get_by_text("Rename").click(); pg.locator("dialog input").fill("Renamed copy"); pg.locator("dialog").get_by_text("Rename").last.click(); pg.wait_for_selector(".rcard:has-text('Renamed copy')"); check("rename", True)
        with pg.expect_download() as d: pg.locator(".rcard", has_text="Dubai").first.get_by_text("DOCX", exact=True).click()
        check("quick DOCX export", d.value.suggested_filename.endswith(".docx"))
        r2 = pg.locator(".rcard", has_text="Renamed copy").first; r2.get_by_text("Versions").click(); pg.wait_for_selector("dialog table"); check("versions dialog", True); pg.locator("dialog").get_by_text("Close").click()
        pg.locator(".rcard", has_text="Renamed copy").first.get_by_text("Delete").click(); pg.locator("dialog").get_by_role("button", name="Delete", exact=True).click(); pg.wait_for_timeout(600); check("delete with confirmation", pg.locator(".rcard:has-text('Renamed copy')").count() == 0)
    @section("mobile")
    def _():
        m = br.new_context(viewport={"width": 390, "height": 800}); mp = m.new_page(); mp.goto(f"{B}/resume/{rid}/edit"); mp.wait_for_selector("#mobtabs"); check("mobile tabs shown, desktop panes collapsed", mp.locator("#mobtabs").is_visible() and mp.locator("#nav").is_hidden() and mp.locator("#side").is_visible())
        mp.click("#mobtabs button[data-v=nav]"); check("sections drawer", mp.locator("#nav").is_visible() and mp.locator("#side").is_hidden()); mp.click("#mobtabs button[data-v=prev]"); mp.wait_for_selector("#pf"); check("preview tab", mp.locator("#mid").is_visible())
        check("no horizontal overflow on mobile", mp.evaluate("document.documentElement.scrollWidth<=window.innerWidth+2"), str(mp.evaluate("document.documentElement.scrollWidth"))); m.close()
    @section("csp")
    def _():
        c2 = br.new_context(viewport={"width": 1300, "height": 900}); q = c2.new_page(); cspe = []; q.on("console", lambda m: cspe.append(m.text) if m.type == "error" else None); q.on("pageerror", lambda e: cspe.append(str(e)))
        for u in ("/resume", "/resume/templates", "/resume/import", f"/resume/{rid}/edit", f"/resume/{rid}/preview", f"/resume/{rid}/score"):
            q.goto(B + u); q.wait_for_load_state("networkidle"); q.wait_for_timeout(700)
        q.goto(f"{B}/resume/{rid}/edit"); q.wait_for_selector("#sideBody .fld"); q.locator("#sideBody .fld input").first.fill("Alex Morgan"); q.wait_for_timeout(1500); q.wait_for_selector("#pf")
        hdr = q.request.get(f"{B}/resume/{rid}/edit").headers; check("CSP + nosniff headers on pages", "script-src 'self'" in hdr.get("content-security-policy", "") and hdr.get("x-content-type-options") == "nosniff")
        bad = [e for e in cspe if "Content Security Policy" in e or "Refused" in e]; check("no CSP violations with CSP ENFORCED (all pages + editor typing/preview)", not bad, str(bad[:2])); check("live preview iframe renders under CSP", q.frame_locator("#pf").locator(".paper").count() == 1)
        c2.close()
    other = [e for e in errs if "Content Security Policy" not in e and "Refused" not in e and "favicon" not in e and "503" not in e and "Failed to load resource" not in e]; check("no JavaScript errors", not other, str(other[:3]))
    br.close()
bad = [r for r in results if not r[0]]; print(f"\nUI RESULT: {len(results) - len(bad)}/{len(results)} passed"); sys.exit(1 if bad else 0)
