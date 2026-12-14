# Test report - v1.0.9 (executed in the build sandbox: Linux, Python 3.12, PyMuPDF, Chrome for Testing 158 as the PDF engine, LibreOffice present but NOT used for resume PDFs)

| Suite | Result |
|---|---|
| `tests/test_resume_core.py` (CRUD, versions, assets, security, 24-template registry) | **12 passed** |
| `tests/test_resume_docs.py` (exports, import, scoring; every one of the **24 templates** exported to real PDF + DOCX and inspected) | **32 passed** |
| `tests/test_resume_v109.py` (one test per bug reported on v1.0.8: link without https, QR/photo visibility on every template, skill labels, free categories, 4 export formats, PDF without LibreOffice, footer colour/text/alignment in PDF and DOCX, new-page and blank-line controls, projects "Present", import round trip on 9 single-column templates x PDF/DOCX, import loses no line) | **32 passed** |
| Playwright `tests/ui_resume.py` (v1.0.8 browser suite, adapted to the month/year drop-downs and new labels) | **73 / 73 passed** |
| Playwright `tests/ui_resume_v109.py` (real clicks: link auto-https, QR appears, photo appears/hides, skill categories follow Field, year list range, Present disables end date, footer colour reaches the preview, "start on new page" -> 2 pages, export PDF+DOCX+TXT+MD, no LibreOffice error, no console errors) | **15 / 15 passed** |

Visual check (looked at the rendered PDFs): all 24 templates render with distinct designs, band/sidebar/split layouts fill correctly, no trailing empty pages.

## Import measurement
Realistic test resume (blank lines between lines, wrapped bullets, "Category: items" skills, degree + institution + location on separate lines, bare-domain link, page footers), exported as PDF by LibreOffice:
v1.0.8 -> titles landed in the company field, companies in "unmapped", bullets cut at line wraps, a wrapped "NAC" became a bogus section, institution/degree/location mashed together, link lost.
v1.0.9 -> both jobs with title, company, location, dates, all bullets complete; education split into degree, field, institution, location and dates; skills grouped by category; link detected; languages split into items; declaration kept; 0 unmapped lines; 3% of source words not found anywhere in the result (punctuation/separators).
Round trip of this app's own PDF and DOCX: 9 single-column templates x 2 formats pass the field-level assertions. Two-column templates (sidebar, split, band) were NOT asserted: they remain weaker, as before.

## Not tested / could not be executed (be honest)
* Windows launchers (`run.bat`, `run.ps1`), Windows folder picker, and Edge itself as the PDF engine: the engine was tested with Chrome for Testing on Linux. Edge uses the same Chromium print code, but this is unverified on your machine.
* Microsoft Word's own rendering of the DOCX (only generated and parsed here); page-break-before inside the two-column DOCX templates is ignored by Word by design.
* Right-to-left shaping in the stamped PDF footer (Arabic in the footer would not be joined); body text in Arabic goes through the browser engine and is fine.
* Real-world third-party resumes at scale; OCR of a genuinely scanned resume; Firefox/Safari UI; documents over ~10 pages; concurrent users.
* The earlier v1.0.7/PDF-toolkit suites are not inside the uploaded zip, so they were not re-run.
* I could not open the Enhancv link you gave (needs a login). The 12 new designs are original layouts in the same spirit (light sidebar, right sidebar, banner, accent rules), not copies.
