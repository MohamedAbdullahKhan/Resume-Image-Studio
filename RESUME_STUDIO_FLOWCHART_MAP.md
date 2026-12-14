# Resume Studio v1.0.9 - flowchart and control map

Built from the code (resume_studio.py, resume/*.py, static/resume/js/*.js). Render the diagrams with any Mermaid viewer (GitHub, VS Code "Markdown Preview Mermaid", mermaid.live).

## 1. Page map

```mermaid
flowchart TD
  H[Home hub /] -->|Resume Studio card| D[/resume Dashboard/]
  D -->|+ New resume| N{{Dialog: name, candidate, template}} --> E
  D -->|Edit| E[/resume/id/edit Editor/]
  D -->|Preview| P[/resume/id/preview Export page/]
  D -->|ATS check| S[/resume/id/score ATS check/]
  D -->|Template gallery| G[/resume/templates Gallery/]
  D -->|Import existing resume| I[/resume/import Import wizard/]
  G -->|Use this template| N
  I -->|Confirm| E
  E -->|Preview / Export| P
  E -->|ATS| S
  D -->|PDF DOCX TXT MD one-click| X[(download)]
  P -->|Export| X
```

## 2. Editor data flow (every keystroke)

```mermaid
flowchart LR
  U[User edits a field] --> M[mutate fn label rerender]
  M --> UD[push undo snapshot] --> CH[changed: status 'Unsaved'] 
  CH -->|700 ms debounce| SV[save: PUT /api/resume/id]
  CH -->|debounce| RP[refreshPreview: POST /api/resume/id/preview]
  SV --> CL[schemas.clean_resume: validates, normalises URLs, drops junk, returns warnings]
  CL --> DB[(SQLite: unfrozen draft row updated)]
  CL -->|warnings| TO[toast shown]
  RP --> BI[renderers.build_ir] --> RH[render_html preview] --> IF[iframe srcdoc]
  IF --> LF[layoutFrame: paginate + footer markers + page estimate]
  M -->|rerender true| RS[renderSide rebuilds right panel]
```

## 3. Export / PDF engine

```mermaid
flowchart TD
  X[POST /api/resume/id/export formats pdf docx txt md] --> IR[build_ir from saved content + overrides]
  IR --> F{each format}
  F -->|docx| DX[render_docx python-docx] --> VD[validate docx]
  F -->|txt| TX[render_txt]
  F -->|md| MD[render_md]
  F -->|pdf| MP[make_pdf]
  MP --> B{browser_path found? Edge / Chrome}
  B -->|yes| HP[render_html print mode -> headless browser --print-to-pdf] --> DT[drop_empty_tail] --> SF[stamp_footer name/contact/text/Page i of N, colour, size, align] --> VP[validate_pdf]
  B -->|no| L{LibreOffice found?}
  L -->|yes| LO[docx -> pdf via soffice] --> VP
  L -->|no| ER[503 no_pdf_engine - other formats still delivered]
  VP --> FS[(files in exports dir, history row, download URL)]
  DX --> FS
  TX --> FS
  MD --> FS
```

## 4. Import wizard

```mermaid
flowchart TD
  A[Choose file DOCX / PDF / TXT <= 10 MB] --> B[POST /api/resume/import]
  B --> C[extract_lines: docx paragraphs+tables / PDF sorted text / txt]
  C --> D[unwrap: drop blanks, rejoin wrapped lines, strip page footers]
  D --> E[split sections by heading dictionary or ALL-CAPS heading >= 5 letters]
  E --> F[header: name, headline, email, phone, location, links incl. bare domains]
  E --> G[experience: date-anchored entries, title/company/type/location, bullets]
  E --> H[education: degree, field, institution, location, dates, GPA]
  E --> J[skills: Category: items, free categories]
  E --> K[certs, achievements, projects, languages, other = custom sections]
  F & G & H & J & K --> U[unmapped lines list]
  U --> W[Wizard: per line choose Keep in Additional Information (default) / Summary / Skills / Discard]
  W --> CM[POST /api/resume/import/commit] --> R[(new resume, original file kept separately)] --> ED[Editor]
```

## 5. Dashboard controls

| Control | What it does |
|---|---|
| + New resume | Dialog (name, candidate, template) -> `POST /api/resume/create` -> opens editor |
| Import existing resume | Goes to the import wizard |
| Template gallery | Goes to gallery |
| Search / Sort / Template filter | Client-side filtering of the card list |
| Card: Edit / Preview / ATS check | Opens the editor / export page / ATS page |
| Duplicate | `POST /duplicate` (use for job-specific versions) |
| Rename | Changes the resume name (not the candidate) |
| PDF / DOCX / TXT / MD | One-click export with current settings (`quick()` -> `/export`), then download |
| Versions | Lists frozen versions; Restore freezes the draft and creates a new draft from the chosen one |
| Delete | Confirmation, then `DELETE /api/resume/id` |
| Delete ALL resume data... | Typed confirmation, `POST /api/resume/purge` |

## 6. Editor controls

**Top bar:** Undo / Redo (Ctrl+Z / Ctrl+Y outside text fields) - Save version (Ctrl+S, freezes a named version) - Versions (history + restore) - status text (Saving / Saved) - Preview / ATS links.

**Left (Sections):** click = edit that section; drag handle = reorder; eye = hide/show in the resume; **+ Add section** (Publications, Languages, Volunteer, Memberships, Training, Courses, Patents, Conferences, Interests, References, custom); duplicate/delete for custom sections.

**Centre:** Live preview (instant, close approximation: pagination, page-break dashed lines, footer marker in your footer colour, page estimate, warnings) / Exact preview (PDF) with **Render exact preview** (real engine output, thumbnails, zoom) / Fit / zoom.

**Right, Content tab (per section):**
- Section title, *Show this section in the resume*.
- **New:** *Blank lines before this section*, *Start this section on a new page*.
- Entry cards (jobs, education, certificates, achievements, projects, skills, custom items): click to expand, drag to reorder, duplicate, delete. Fields use Month/Year selects; ticking *I currently work here / Currently studying / Ongoing* turns End into Present. **New:** *Page layout for this item* (blank lines before, start on a new page). Long text fields have **B** / **I** for bold/italic.
- Skills: *Quick add* (`Category: a, b` per line, any category) + *Add skill*; Category box suggests categories for the profile's Field and lets you type your own.
- Attachments (certificate PDFs) are stored privately and never exported.

**Right, Profile & contact:** name, **Field / profession (new)**, headline, email, phone, location, links (https:// auto-added, *Add QR code* tick), photo (Upload / Zoom / Left-Right / Up-Down / Shape / Reset crop / Replace / Remove, **Show the photo** tick), personal details block for Gulf template.

**Right, Style tab:** Template (shows ATS-friendly level), page size, margins, header alignment, **Footer panel (new)**: name, page number, email, phone, custom text, alignment, size, colour; typography (font, size, line and section spacing, accent colour); *Images* switches (photo / logos / QR - on by default); *Use the template's section order*; **Reset styling (keeps content)**.

## 7. Export page controls
Formats: PDF, Word (.docx), Text (.txt), Markdown (.md). Template, page size, include photo, include QR, footer name / page number, file name, optional folder (Browse...). **Update preview** renders the real PDF. **Export** runs the engine chain above, validates (PDF: pages, footer on each page, selectable text, blank pages, links, images; DOCX: paragraphs, hyperlinks, page-number fields, page size; TXT/MD: words, lines). Files are never overwritten (name clash gets a suffix).

## 8. ATS page
Two independent modes: **Readability / parser readiness** (19-21 checks, needs no job description) and **Job description match** (paste the posting; nothing fetched online; 100-point score, matched/partial/missing keywords with evidence). Both are estimates, not an employer's ATS score.

## 9. API summary
GET `/api/resume/schema`, `/list`, `/templates`, `/<id>`, `/<id>/versions`, `/<id>/assets/<aid>`, `/<id>/export-history`, `/exports/<eid>`, `/preview/<hash>/<n>.png`, `/<id>/score/latest` - POST `/create`, `/<id>/duplicate`, `/<id>/versions/<vid>/restore`, `/<id>/assets`, `/import`, `/import/commit`, `/analyze-file`, `/<id>/preview`, `/preview-draft`, `/<id>/render/exact`, `/<id>/export`, `/<id>/score/readability`, `/<id>/score/job-match`, `/purge` - PUT `/<id>` - DELETE `/<id>`, `/<id>/assets/<aid>`. All writes need header `X-Resume-Client: 1` plus same-origin Origin/Host checks (CSRF).
