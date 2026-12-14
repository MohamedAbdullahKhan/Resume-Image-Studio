# Test report - v1.0.8 (executed in the build environment: Linux, Python 3.12, LibreOffice, Tesseract, headless Chromium)

| Suite | Result |
|---|---|
| pytest `tests/test_resume_core.py` (CRUD, versions, duplicate, assets, crop maths, XSS, CSRF/Origin/Host, URL/ZIP/path safety, purge, log-leak) | **12 passed** |
| pytest `tests/test_resume_docs.py` non-template (letter size, footer options, hyperlinks, photo/logo/QR images, exact preview, import DOCX/PDF/TXT + commit, rejections, scanned PDF, XXE, readability, job match, alias/partial/years) | **8 passed** |
| pytest, all **12 templates** exported to real PDF + DOCX: footer "Name | Page i of N" on every page, name, selectable text, no blank page, footer in bottom 20%, A4 size, links, DOCX fields/paragraphs | **12 passed** |
| Playwright `tests/ui_resume.py`: hub card, dashboard (create/search/sort/filter/duplicate/rename/delete/versions/quick DOCX), editor (autosave, live preview, 2 jobs + drag reorder + duplicate + delete, quick-add skills, bold toolbar, section drag/hide/add/delete, template switch, page size, photo upload + zoom + circle, QR, font/size/accent, reset styling, undo/redo, Save version, reload persistence, version history, exact preview), export page (download PDF verified with PyMuPDF), score page (both modes, history, rejection), gallery (12 previews, filters, apply template), import wizard (PDF, bad file, mapping), mobile layout, **CSP enforced with zero violations** | **73 / 73 passed** |
| Regression (earlier suites): PDF tools, 24 added tools, PDF sessions + edit engine, Office studio; image editor, PDF editor and Document studio browser tests | **all pass, 0 failures** |
| Routes vs v1.0.7 | 26 original routes all present and unchanged; 34 added |
| Security probes | evil Origin -> 403, bad Host -> 403, missing client header -> 403, 8 hostile uploads rejected, XXE returned no file data |
| Unicode names (José Álvarez Ñuñez, Müller-Ødegård, Иван Петров, محمد عبدالله خان) | text, footer and re-import correct |

## Import round-trip quality (exported by this app, re-imported)
17 of 24 template x format combinations are recovered completely (name, contact, jobs, companies, dates, bullets, education, skills, certificates, project, achievements). Six of the eight single-column templates are complete in both DOCX and PDF. Imperfect: Technical (PDF: project grouping), Minimal Editorial (certificates, because dates sit inline), Professional Sidebar (DOCX: name; PDF: most sections, columns interleave), Modern Split (PDF) and Gulf Professional (PDF: name, project). Rule of thumb: single-column DOCX imports best; two-column PDFs import worst. The wizard always shows what was detected and what is unmapped so the user can correct it.

## Not tested / could not be executed
Windows launchers (`run.bat`/`run.ps1`) and the Windows folder-picker; Microsoft Word's own rendering of the DOCX (verified through LibreOffice only); real-world resumes at scale (only synthetic and app-generated documents); OCR on a genuinely scanned resume (only a blank image page); Firefox/Edge/Safari UI; right-to-left layout; documents over ~10 pages; concurrent users.
