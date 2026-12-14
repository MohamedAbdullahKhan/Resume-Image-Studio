# Security and privacy - Resume Studio v1.0.8

| Area | Control | Verified by |
|---|---|---|
| Network exposure | Server binds 127.0.0.1 only; Host header must be 127.0.0.1/localhost (DNS-rebinding defence); cross-site POSTs rejected by the Origin check (pre-existing guard, unchanged) | pytest `test_csrf_and_origin_guards` |
| CSRF | Every state-changing `/api/resume` call needs header `X-Resume-Client: 1` (cannot be set by a cross-site form) plus the Origin check. No cookies/sessions exist to ride. | pytest |
| XSS | All text HTML-escaped in preview; only `**bold**`/`*italic*` markup is converted after escaping; URLs limited to http/https and escaped; no inline scripts anywhere; CSP `script-src 'self'` on all pages; `nosniff`; frames limited to same origin | pytest `test_xss_is_escaped_in_preview`; browser test with CSP enforced: zero violations |
| Uploads | Extension allow-list, **content signature must match the extension**, size limits (images 8 MB, documents 10 MB), empty files rejected, stored under random UUID names, original names kept only as display text, images re-encoded (strips metadata/payloads) | pytest `test_assets_upload_validation_and_cleanup`, import rejection tests |
| ZIP / DOCX | Rejects traversal names, >3000 parts, >150 MB expansion, extreme compression ratio, missing `word/document.xml` before any parser runs; python-docx/lxml do not resolve external entities (XXE test returns no file content) | pytest `test_security_helpers`, `test_import_rejections...` |
| Paths | All file access through `safe_join`; asset/export ids must be 32-hex; no public upload directory (assets are served by a route that validates the resume id, asset id and ownership) | pytest |
| Subprocesses | LibreOffice invoked with argument list (no shell), private profile directory, 120 s timeout | code review |
| Data | SQLite with foreign keys and transactions; integrity check; deleting a resume removes its files and exports; purge endpoint requires typing DELETE ALL | pytest |
| Logging | Server logs request lines only; unexpected errors log exception type and path, never payloads; error responses are generic | pytest `test_unexpected_error_does_not_leak` |
| Privacy | No telemetry, analytics, third-party calls or external AI. Job descriptions are stored only if you tick "Save this job description". Job URLs are never fetched. QR codes generated locally. | code review (no network code in `resume/`) |
| Retention | Exports deleted after 7 days; import staging after 1 day; exact-preview cache after 1 day | code |

## Known limits
* No user accounts or encryption at rest: anyone with access to your Windows profile/folder can read `data\`. Use disk encryption (BitLocker) for sensitive use.
* The protections assume the single-user, localhost design. **Hosting this on a public server needs a separate hardening pass** (authentication, rate limits, HTTPS, quotas, non-root containers).
* Imported PDFs are parsed by PyMuPDF; keep dependencies updated.
