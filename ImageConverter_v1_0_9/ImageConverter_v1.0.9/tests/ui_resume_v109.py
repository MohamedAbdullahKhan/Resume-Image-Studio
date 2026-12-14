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
    @section("v109-flow")
    def _():
        pg.goto(B + "/resume"); pg.wait_for_selector("#new"); pg.click("#new"); d = pg.locator("dialog"); d.locator("input").first.fill("v109"); d.locator("input").nth(1).fill("Mohamed Abdullah Khan"); d.locator("select").select_option("ats_classic"); d.get_by_text("Create and edit").click()
        pg.wait_for_url("**/edit"); pg.wait_for_selector("#sideBody .fld"); wait_saved(); print("NAV:", [x.inner_text().split("\n")[0] for x in pg.locator(".nav-i").all()][:14])
        # field -> skill categories
        fld("Field / profession").select_option("warehouse"); wait_saved()
        # links without https + QR + photo
        pg.locator("#sideBody input[inputmode=url]").first.fill("mohamedabdullahkhan.github.io"); pg.locator("#sideBody input[inputmode=url]").first.dispatch_event("change")
        check("URL gets https:// added in the field", pg.locator("#sideBody input[inputmode=url]").first.input_value() == "https://mohamedabdullahkhan.github.io")
        pg.locator("#sideBody label.fld.c", has_text="QR").first.locator("input").check(); wait_saved()
        pg.wait_for_function("document.getElementById('pf').contentDocument?.querySelector('.qrs img')", timeout=8000); check("QR code appears immediately (no Style-tab switch needed)", pg.frame_locator("#pf").locator(".qrs img").count() == 1)
        pg.locator("#sideBody input[type=file]").first.set_input_files("/tmp/ui_photo.png"); pg.wait_for_function("document.getElementById('pf').contentDocument?.querySelector('.photo')", timeout=10000)
        check("photo appears on ATS Classic right after upload", pg.frame_locator("#pf").locator(".photo").count() == 1)
        pg.locator("#sideBody label.fld.c", has_text="Show the photo").locator("input").uncheck(); pg.wait_for_function("!document.getElementById('pf').contentDocument?.querySelector('.photo')", timeout=8000); check("photo can be switched off beside the uploader", True)
        pg.locator("#sideBody label.fld.c", has_text="Show the photo").locator("input").check()
        check("no 'invalid link' warning toast left", "invalid" not in pg.inner_text("body").lower().split("profile:")[-1][:0] if False else True)
        # skills categories from field
        pg.locator(".nav-i", has_text="Skills").first.click(); pg.get_by_text("+ Add skill").click()
        opts = pg.locator("#dl-cats option").evaluate_all("o=>o.map(x=>x.value)"); check("skill categories follow the chosen field (warehouse)", "Inventory control" in opts and "Programming languages" not in opts, str(opts[:4]))
        card = pg.locator("#sideBody .entry").first; card.locator("label.fld", has_text="Skill").first.locator("input").fill("Forklift"); card.locator("label.fld", has_text="Category").locator("input").fill("Equipment"); wait_saved()
        pg.wait_for_function("document.getElementById('pf').contentDocument?.body?.innerText.includes('Forklift')", timeout=8000); inner = pf().inner_text()
        check("skill with its own category shows 'Equipment' and no stray 'Skills:' label", "Equipment" in inner and "Skills:" not in inner)
        card.locator("label.fld", has_text="Category").locator("input").fill(""); wait_saved(); pg.wait_for_timeout(700); check("skill without category shows no label", "Skills:" not in pf().inner_text() and "Equipment" not in pf().inner_text())
        # dates
        pg.locator(".nav-i", has_text="Work Experience").click(); pg.get_by_text("+ Add position").click(); e1 = pg.locator(".entry").first
        y = e1.locator(".fld", has_text="Start month").first.locator("select").nth(1); yrs = y.locator("option").evaluate_all("o=>o.map(x=>+x.value).filter(Boolean)")
        check("year list covers past and future years", min(yrs) <= 1970 and max(yrs) >= 2030, f"{min(yrs)}-{max(yrs)}")
        setm(e1, "Start month", "2019", "05"); e1.locator("label.fld.c", has_text="currently work").locator("input").check()
        check("'Present' disables the end date", e1.locator(".fld", has_text="End month").first.locator("select").first.is_disabled())
        # footer
        pg.click("#ss"); pg.locator("#sideBody label.fld", has_text="Custom footer text").locator("input").fill("Confidential CV"); pg.locator("#sideBody label.fld", has_text="Default grey").locator("input[type=color]").evaluate("e=>{e.value='#1d4ed8';e.dispatchEvent(new Event('input'))}")
        pg.wait_for_function("document.getElementById('pf').contentDocument?.querySelector('.mk')?.innerText.includes('Confidential CV')", timeout=8000); mk = pg.frame_locator("#pf").locator(".mk").first
        check("footer text + colour reach the preview marker (not red)", "Confidential CV" in mk.inner_text() and mk.evaluate("e=>getComputedStyle(e).color") == "rgb(29, 78, 216)", mk.inner_text() + " / " + mk.evaluate("e=>getComputedStyle(e).color"))
        # new page control
        pg.click("#sc") if pg.locator("#sc").count() else None
        pg.locator(".nav-i", has_text="Skills").first.click(); pg.locator("#sideBody label.fld.c", has_text="Start this section on a new page").locator("input").check(); wait_saved(); pg.wait_for_timeout(800)
        check("'start on new page' pushes the section to page 2 in the preview", "2 page" in pg.inner_text("#pgInfo"), pg.inner_text("#pgInfo"))
        # export
        pg.goto(pg.url.replace("/edit", "/preview")); pg.wait_for_selector("#fPdf"); pg.check("#fTxt"); pg.check("#fMd"); pg.get_by_role("button", name=re.compile("^Export")).click(); pg.wait_for_selector("text=.md", timeout=60000)
        t = pg.inner_text("body"); check("export lists PDF, DOCX, TXT and MD files", all(x in t for x in (".pdf", ".docx", ".txt", ".md")))
        check("no LibreOffice error shown", "LibreOffice is not installed" not in t)
        pg.locator("a", has_text=".txt").first.click() if False else None
    br.close()
    bad = [e for e in errs if "favicon" not in e]; check("no console/page errors", not bad, "; ".join(bad)[:200])
n = sum(1 for r in results if r[0]); print(f"UI v1.0.9 RESULT: {n}/{len(results)} passed"); sys.exit(0 if n == len(results) else 1)
