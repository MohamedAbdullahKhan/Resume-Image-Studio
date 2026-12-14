# Resume Studio architecture and API - v1.0.9

## Module map
| File | Responsibility |
|---|---|
| `resume_studio.py` | Thin Flask blueprint: pages, JSON API, CSRF header gate, CSP headers, generic error handler |
| `resume/service.py` | Orchestration: create/save, assets, preview, export, ATS runs, import staging/commit |
| `resume/repository.py` | SQLite (7 tables), versions, assets, scores, exports, purge, integrity |
| `resume/schemas.py` | Canonical JSON model, field specs (drive the editor UI), sanitising `clean_resume`, sample resume |
| `resume/templates.py` | Registry of 24 templates as data (layout, fonts, heading style, order, photo, ATS risk) |
| `resume/renderers.py` | Resume -> IR -> HTML preview / DOCX (python-docx) / PDF (LibreOffice) + PDF validation |
| `resume/scoring.py` | Versioned scoring model: readability (mode 1) and job match (mode 2) |
| `resume/parsers.py` | Dates, headings, contact regexes, keyword lexicon, requirement extraction |
| `resume/importers.py` | DOCX/PDF/TXT -> resume model with confidence + unmapped lines |
| `resume/security.py` | Upload validation, ZIP safety, URL validation, safe paths, cleanup |
| `templates/resume_studio/*.html`, `static/resume/{css,js}` | Pages and external scripts (CSP forbids inline scripts) |
| `tests/` | pytest (`test_resume_core.py`, `test_resume_docs.py`), Playwright (`ui_resume.py`) |
Deviation from the suggested layout: flat modules instead of sub-packages; templates are data in one registry rendered by one engine (24 distinct designs, not 12 code files).

## Data model (`content_json`)
`schema_version, profile{full_name, preferred_name, headline, designation, target_role, email, country_code, phone, phone2, city, region, country, address, links[{type,label,url,qr}], photo{asset_id,zoom,x,y,shape}|null, extra_details[{label,value}]}, summary, objective, target_industry, target_designation, experience[], education[], skills[], certifications[], achievements[], projects[], custom_sections[{id:'cs_…',kind,title,items[]}], layout{order[], hidden[], titles{}, follow_template, seen[]}, preferences{template_id, page_size, footer_name, footer_page, photo_enabled, logos_enabled, qr_enabled, font, font_size, accent, line_spacing, section_spacing, margin_mm, align}`. Entry fields are defined in `schemas.FIELDS` and served at `GET /api/resume/schema`. Content never contains template markup, so template changes cannot lose content.

## Database
`resumes(id, title, candidate_name, target_role, template_id, active_version_id, last_pages, created_at, updated_at)` · `resume_versions(id, resume_id, version_number, content_json, change_note, frozen, created_at)` · `resume_assets(id, resume_id, asset_type image|attachment|source, original_name, stored_name, mime_type, size, checksum, created_at)` · `resume_score_reports(id, resume_id, version_id, kind readability|job_match, jd_hash, model_version, score, label, report_json, created_at)` · `resume_templates` (seeded from the registry) · `resume_jobs` (saved job descriptions, opt-in) · `resume_export_history`. Foreign keys cascade. **Version semantics:** the active row is the working draft; autosave updates only an unfrozen draft; *Save version* freezes it with a note and starts a new draft; restore freezes the current draft ("Auto-saved before restore") then creates a new draft from the chosen version. Nothing is ever lost or silently rewritten.

## API (all JSON; errors `{error, code}`; state-changing calls need header `X-Resume-Client: 1`)
| Method + path | Purpose |
|---|---|
| GET `/api/resume/list?q=&sort=&template=` | Dashboard list with latest scores |
| POST `/api/resume/create` `{title,name,template_id}` | Create (201 `{id}`) |
| GET/PUT/DELETE `/api/resume/<id>` | Read; save `{content, title?, snapshot?, note?}`; delete |
| POST `/api/resume/<id>/duplicate` | Copy incl. assets (ids remapped) |
| GET `/api/resume/<id>/versions`; POST `…/versions/<vid>/restore` | History |
| GET `/api/resume/templates`, `/api/resume/schema` | Registry, field specs, score model |
| POST `/api/resume/<id>/assets` (multipart `file`, `kind=image|attachment`); GET/DELETE `…/assets/<aid>` | Photos, logos, attachments |
| POST `/api/resume/<id>/preview` `{content?, overrides?}` -> `{html, ats_risk, ats_notes}` | Live preview HTML |
| POST `/api/resume/preview-draft` `{content, overrides}` | Preview without a saved resume (import wizard) |
| POST `/api/resume/<id>/render/exact` -> `{hash, pages, validation}`; GET `/api/resume/preview/<hash>/<n>.png?dpi=` | Real PDF pages |
| POST `/api/resume/<id>/export` `{formats[pdf,docx], template_id, page_size, include_photo, include_qr, footer{candidate_name,page_number}, filename, dest?}` -> `{exports[{export_id,format,filename,size,pages,validation,download_url}], preview_hash, ats_risk, saved?}`; GET `/api/resume/exports/<id>`; GET `…/<id>/export-history` | Export + validation + download |
| POST `/api/resume/import` (multipart `file`, `ocr=1`) -> `{resume, confidence, unmapped[{idx,text,from}], notes, scanned, ocr_available, readability, import_id}`; POST `/api/resume/import/commit` `{import_id, mapping{idx:summary|skills|additional|ignore}, title, template_id, resume?}` | Import wizard |
| POST `/api/resume/<id>/score/readability` | Mode 1 report |
| POST `/api/resume/<id>/score/job-match` `{job_description, title, company, location, job_url?, save_job?}` | Mode 2 report (`status:"insufficient"` if too few terms) |
| GET `/api/resume/<id>/score/latest` | Latest of each kind + history |
| POST `/api/resume/analyze-file` (multipart) | Readability of any DOCX/PDF without importing |
| POST `/api/resume/purge` `{confirm:"DELETE ALL"}` | Delete all data |
Pages: `/resume`, `/resume/templates`, `/resume/import`, `/resume/<id>/edit|preview|score`, `/resume/template-preview/<tid>`.

## Rendering pipeline
`build_ir(resume, template, overrides, asset_loader)` normalises everything (order, hidden sections, titles, dates, links, QR, cropped photo) into one IR. `render_html` (preview) and `render_docx` consume the same IR; PDF = LibreOffice conversion of the DOCX (never rasterised). `validate_pdf` checks per-page footer text "Name | Page i of N", name, selectable text, blank/sparse pages, links, images. Lessons baked in: no keep-with-next inside table cells (LibreOffice moves the whole row), plain "•" bullets (no Symbol font), no wide letter-spacing (extraction splits letters), no decorative heading prefixes, `fldSimple` PAGE/NUMPAGES footer fields, no inline scripts (CSP) so page markers are added by `editor.js`.

## Scoring model v1.0.0 (`scoring.MODEL`, single source of weights)
Job match = keywords 40 (required terms weight 2, preferred 1, matched 1.0 / partial 0.5, 10% penalty per repeated term, max 30%) + title/experience 20 (10 title overlap, 10 years vs requirement) + education/certs 10 + parser readiness 20 (readability score x 0.2) + completeness 10 (10 one-point checks). Readability = weighted checks, credit pass/info 1, warn 0.75/0.5/0.25 by severity, fail 0; normalised over applicable weights; any high-severity fail forces *Significant parsing risks*. Labels, weights and the disclaimer come from the model and are returned with every report.

## v1.0.9 delta
* PDF engine chain in `renderers.make_pdf` (browser print -> LibreOffice -> error), `stamp_footer`, `drop_empty_tail`, `render_txt`, `render_md`; export formats `pdf, docx, txt, md`; error code `no_pdf_engine` (503); `/render/exact` and `/export` responses carry `engine`.
* Schema additions: `profile.field`, `preferences.{footer_email,footer_phone,footer_text,footer_color,footer_align,footer_size,photo_hide,qr_hide,logos_hide}`, `layout.breaks{sid:{pb,sp}}`, entry `pb`/`sp`, projects `current`, skill `category` free text, `/api/resume/schema` adds `skill_fields`, `footer_align`.
* Removed prefs: `photo_enabled`, `qr_enabled`, `logos_enabled` (ignored on load).
* Template registry: 24 templates, `sidebar_side`, heading styles `leftbar` / `accent_rule`, `friendly` level in the public template JSON.
* Env vars: `RESUME_BROWSER` (path to Edge/Chrome), `RESUME_PDF_ENGINE` (auto|browser|libreoffice), `RESUME_DATA_DIR`.
