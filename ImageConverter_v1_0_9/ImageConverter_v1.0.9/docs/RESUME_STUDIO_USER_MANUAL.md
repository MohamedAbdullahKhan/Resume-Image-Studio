# Resume Studio user manual - v1.0.9

## Dashboard (`/resume`)
Every resume is a card: name, candidate, role, template, last modified, version, pages (after the first export) and the latest **Readability** and **Job match** results. Actions: **Edit, Preview, ATS check, Duplicate** (use it for job-specific versions), **Rename, PDF, DOCX** (one-click export), **Versions** (restore any earlier version), **Delete** (asks for confirmation). Search by name/role, sort, filter by template.

## Creating a resume
**+ New resume** (name, candidate, template), **Import existing resume**, or **Template gallery > Use this template**. Switching templates later never changes your content.

## The editor
* **Left: sections.** Click to edit. Drag the handle to reorder. The eye hides/shows a section in the resume. **+ Add section** adds Publications, Languages, Volunteer, Memberships, Training, Courses, Patents, Conferences, Interests, References or a custom section (References start hidden). Custom sections can be duplicated and deleted.
* **Centre: preview.** *Live preview* updates as you type (approximate pagination, page-break lines and a footer marker, page estimate and warnings such as "3 pages" or "last page almost empty"). *Exact preview* renders the real PDF with Edge/Chrome (no LibreOffice needed) with page thumbnails, footer check and zoom.
* **Right: properties.** *Content* tab edits the selected section. *Style* tab: template, page size (A4/Letter), margins, header alignment, footer name/page number, font, size, line and section spacing, accent colour, photo/logo/QR switches, "use the template's section order", **Reset styling (keeps content)**.
* **Entries** (jobs, education, certifications, achievements, projects, skills, custom items): click a card to expand; drag its handle to reorder; duplicate; delete. Select text in a long field and press **B** or **I** for bold/italic.
* **Photos, logos, project images:** Upload, then Zoom, move left/right, move up/down, choose shape (square, circle, portrait), Reset crop, Replace, Remove. Photos only show when enabled in Style **and** the template supports them (Professional Sidebar, Modern Split, Graduate, Gulf Professional). Photos are optional and never needed for ATS.
* **QR codes:** add a link, tick *Add QR code*, switch QR codes on in Style. Generated locally, only for URLs you typed (http/https).
* **Attachments** (certificate PDFs etc.) are stored privately and never exported.
* **Autosave** runs ~1 s after you stop typing (status shows Saving / Saved). **Save version** (Ctrl+S) freezes a named version; autosave never alters frozen versions. **Undo/Redo** buttons (Ctrl+Z / Ctrl+Y outside text fields).

## Preview & export (`/resume/<id>/preview`)
Choose PDF, DOCX or both, template, page size, photo, QR, footer name/page number, file name and (optionally) a folder. **Update preview** shows the real PDF. **Export** validates the output (page count, footer on every page, selectable text, blank pages, links, images; for DOCX: paragraphs, hyperlinks, page-number fields, page size). Files are never overwritten: a name clash gets a suffix.

## ATS check (`/resume/<id>/score`)
Two independent modes (never combined into one hidden number):
1. **Readability / parser readiness**: no job description needed. 19-21 checks (depending on file type), each with status, severity, what was found, where, and how to fix.
2. **Job description match**: paste a posting (nothing is fetched online). You get a 100-point score from five categories (keywords 40, title/experience 20, education/certifications 10, parser readiness 20, completeness 10), matched/partial/missing keywords with evidence and sections, and truthful suggestions. The app never edits your resume.
Both are **estimates by this application**, not an employer's ATS score; they do not promise interviews or acceptance. Labels: *Strong document readiness / Needs review / Significant parsing risks* (readability) and *Strong / Moderate / Low alignment* (match).

## Import (`/resume/import`)
DOCX, text-based PDF or TXT (10 MB). Steps: choose file > review what was detected with confidence per field > decide what to do with unmapped lines > preview the reconstructed resume > confirm. The original file is kept separately. Scanned PDFs: the app says so and offers OCR if Tesseract is installed; it never pretends text was read. Multi-column PDFs import less reliably than single-column files.

## Choosing a template
For online application portals use the **ATS-first** templates (Classic, Modern, Compact, Executive, Technical): single column, standard headings, selectable text. Use the visual templates (Sidebar, Split, Editorial, Leadership, Graduate, Gulf) for direct sends, referrals and print, and keep a plain version for portals.

## Privacy
Everything stays on your computer. No analytics, no external services. Delete all data: dashboard > Privacy and data.


## New in v1.0.9 (what changed and how to use it)
* **Links and QR codes.** Type a link the way you normally would (`github.com/me`); `https://` is added for you. A link that really is invalid is reported by name ("Link 'GitHub' was not saved...") instead of silently disappearing. Tick **Add QR code** on a link and the QR appears on the resume immediately. Switch every QR off in Style > Images.
* **Photo.** Upload it in *Profile & contact*; it appears on every template at once. A checkbox beside the uploader hides it again. Templates marked *Photo layout* place it best.
* **Skills.** Pick your **Field / profession** in *Profile & contact* (IT, cybersecurity, QA, admin/HR, accounts/audit, sales, operations/logistics, warehouse, driver/delivery, engineering, healthcare, education, hospitality, creative, legal, other). The skill **Category** box then suggests categories for that field. You can always type your own. A skill with no category shows no label, and the section title is never repeated as "Skills:".
* **Dates.** Month and Year drop-downs: years 1960 to 10 years ahead. Tick **I currently work here / Currently studying / Ongoing** and the end date becomes "Present".
* **Template labels.** "ATS-friendly: High / Medium / Low". High = single column, plain headings, safest for online portals. Low = columns, bands or sidebars that some systems read out of order: fine for direct sends and print.
* **24 templates** (12 new: Corporate Blue, Clean Left Bar, Sales & Business, Operations & Logistics, Admin & HR, Elegant Serif, Simple Plain, Fresh Sidebar, Right Sidebar, Dark Tech Sidebar, Bold Band, Creative Split).
* **Footer.** Style > Footer: candidate name, page number, email, phone, custom text, alignment, size and colour. Applied to PDF and DOCX. The dashed line and grey/coloured text in the live preview only mark where pages end.
* **Space and page breaks.** Each section (section options) and each item (card > *Page layout for this item*) has **Blank lines before** and **Start on a new page**. Use it when a heading would otherwise sit on the last lines of a page. In the two-column DOCX templates Word ignores page breaks inside columns; use blank lines there. The PDF honours both everywhere.
* **Export formats: PDF, Word (.docx), Text (.txt), Markdown (.md).** Pick any combination on the export page; the dashboard cards have one-click PDF / DOCX / TXT / MD. PDF is made by Edge or Chrome already on your PC (LibreOffice is only a fallback). DOCX, TXT and MD need nothing extra.
* **Import.** Wrapped lines are rejoined, titles/companies/locations/dates are separated, degree / field / institution / location are split, bare domains like `name.github.io` become links, page footers are ignored, and **no line is dropped**: anything not placed is kept in *Additional Information* unless you choose Discard.
