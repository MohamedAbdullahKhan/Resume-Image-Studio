const RID = document.body.dataset.rid; let RES = null, X = null, pg = 0;
const opts = () => ({ template_id: $("#oTpl").value, page_size: $("#oSize").value, photo_enabled: $("#oPhoto").checked, qr_enabled: $("#oQr").checked, footer_name: $("#oFName").checked, footer_page: $("#oFPage").checked });
const say = (t, e) => { $("#msg").textContent = t; $("#msg").style.color = e ? "var(--err)" : ""; };
function fname() { const b = ($("#oName").value.trim() || ($("#oName").placeholder)).replace(/[^\w\-.]+/g, "_"); $("#fnPrev").textContent = "Files: " + [$("#fPdf").checked ? b + ".pdf" : "", $("#fDocx").checked ? b + ".docx" : "", $("#fTxt").checked ? b + ".txt" : "", $("#fMd").checked ? b + ".md" : ""].filter(Boolean).join(", "); }
async function render() {
  say("Rendering the real PDF..."); $("#pmsg").replaceChildren(); $("#gen").disabled = true;
  try { X = await api("POST", `/api/resume/${RID}/render/exact`, { overrides: opts() }); pg = 0; say(""); draw(); }
  catch (e) { say(""); $("#pmsg").replaceChildren(el("div", { class: "note bad", text: e.message + (e.code === "no_pdf_engine" ? " DOCX, TXT and Markdown export still work." : "") })); }
  $("#gen").disabled = false;
}
function draw() {
  const v = X.validation, ok = (x, t) => el("span", { class: "chip " + (x ? "ok" : "bad"), text: (x ? "✓ " : "✗ ") + t }); $("#pgs").textContent = `${X.pages} page${X.pages > 1 ? "s" : ""}`;
  $("#checks").replaceChildren(ok(v.footer_all_pages !== false, "Footer on every page"), ok(v.name_found, "Name found"), ok(v.selectable_chars > 300, "Selectable text (" + v.selectable_chars + " chars)"), ok(!v.blank_pages.length, "No blank pages"), v.sparse_last_page ? el("span", { class: "chip warn", text: "Last page nearly empty" }) : null, el("span", { class: "chip info", text: `${v.links} link(s) · ${v.images} image(s)` }));
  const th = $("#thumbs"); th.replaceChildren(); for (let i = 0; i < X.pages; i++) th.append(el("img", { src: `/api/resume/preview/${X.hash}/${i}.png?dpi=40`, alt: "Page " + (i + 1), class: i === pg ? "on" : "", onclick: () => { pg = i; draw(); } }));
  const b = $("#big"); b.hidden = false; b.src = `/api/resume/preview/${X.hash}/${pg}.png?dpi=110`; b.alt = `Page ${pg + 1} of ${X.pages}`; $("#cap").textContent = `Page ${pg + 1} of ${X.pages}`;
}
async function exportNow() {
  if (![...$$("#fPdf,#fDocx,#fTxt,#fMd")].some(x => x.checked)) { say("Choose at least one format.", true); return; } $("#exp").disabled = true; say("Exporting and validating...");
  const body = { formats: [$("#fPdf").checked ? "pdf" : null, $("#fDocx").checked ? "docx" : null, $("#fTxt").checked ? "txt" : null, $("#fMd").checked ? "md" : null].filter(Boolean), template_id: $("#oTpl").value, page_size: $("#oSize").value, include_photo: $("#oPhoto").checked, include_qr: $("#oQr").checked, footer: { candidate_name: $("#oFName").checked, page_number: $("#oFPage").checked }, filename: $("#oName").value.trim() };
  const d = $("#oDest").value.trim(); if (d) body.dest = d;
  try {
    const j = await api("POST", `/api/resume/${RID}/export`, body); say(j.saved ? "Saved to: " + j.saved.join(", ") : "Export ready."); const r = $("#results"); r.replaceChildren();
    if (j.note) r.append(el("div", { class: "note warn", text: j.note }));
    j.exports.forEach(x => { const v = x.validation, chips = x.format === "pdf" ? [`${v.pages} page(s)`, v.footer_all_pages === false ? "footer MISSING on a page" : "footer on every page", v.selectable_chars > 300 ? "selectable text" : "text issue", v.blank_pages.length ? "blank page!" : "no blank pages"] : x.format === "txt" || x.format === "md" ? [`${v.words} words`, `${v.lines} lines`] : [`${v.paragraphs} paragraphs`, `${v.hyperlinks}/${v.expected_links} links`, v.footer_has_page_fields === false ? "page fields MISSING" : "page-number fields", v.page_size_ok ? "page size OK" : "page size?"];
      r.append(el("div", { style: "margin-bottom:10px" }, el("b", { text: x.filename }), ` (${Math.round(x.size / 1024)} KB) `, el("a", { class: "btn go", href: x.download_url, download: x.filename, style: "padding:3px 10px" }, "Download"), el("div", { class: "chips", style: "display:flex;gap:6px;flex-wrap:wrap;margin-top:4px" }, chips.map(c => el("span", { class: "chip info", text: c }))))); });
    if (j.preview_hash) { X = { hash: j.preview_hash, pages: j.pages, validation: j.exports.find(e => e.format === "pdf") ? j.exports.find(e => e.format === "pdf").validation : X && X.validation }; if (X.validation) draw(); }
    hist();
  } catch (e) { say(e.message, true); } $("#exp").disabled = false;
}
async function hist() { try { const { exports } = await api("GET", `/api/resume/${RID}/export-history`); const h = $("#hist"); h.replaceChildren(); if (!exports.length) { h.textContent = "No exports yet."; return; } exports.slice(0, 8).forEach(x => h.append(el("div", {}, el("a", { href: `/api/resume/exports/${x.id}`, download: x.filename }, x.filename), ` · ${x.page_size} · ${fmtDate(x.created_at)}`))); } catch (e) { } }
function riskNow() { api("POST", `/api/resume/${RID}/preview`, { overrides: opts() }).then(j => { $("#risk").replaceChildren(riskChip(j.ats_risk), ...j.ats_notes.map(n => el("p", { text: n, style: "margin:4px 0" }))); }).catch(() => { }); }
(async () => {
  const [{ templates }, r] = await Promise.all([api("GET", "/api/resume/templates"), api("GET", `/api/resume/${RID}`)]); RES = r.content; const p = RES.preferences;
  templates.forEach(t => $("#oTpl").append(el("option", { value: t.id, text: `${t.name} (ATS-friendly: ${ATSF[t.ats]})`, selected: t.id === p.template_id }))); $("#oSize").value = p.page_size; $("#oPhoto").checked = p.photo_enabled; $("#oQr").checked = p.qr_enabled; $("#oFName").checked = p.footer_name; $("#oFPage").checked = p.footer_page;
  $("#oName").placeholder = ((RES.profile.full_name || "Resume").replace(/[^\w\-]+/g, "_") + "_Resume"); try { $("#oDest").value = localStorage.getItem("dest") || ""; } catch (e) { }
  ["#fPdf", "#fDocx", "#fTxt", "#fMd", "#oName"].forEach(s => $(s).addEventListener("input", fname)); fname(); ["#oTpl", "#oSize", "#oPhoto", "#oQr", "#oFName", "#oFPage"].forEach(s => $(s).addEventListener("change", () => { riskNow(); }));
  $("#gen").onclick = render; $("#exp").onclick = () => { try { localStorage.setItem("dest", $("#oDest").value); } catch (e) { } exportNow(); };
  $("#browse").onclick = async () => { say("Pick a folder in the dialog (it may open behind this window)..."); try { const rr = await fetch("/api/pick-folder", { method: "POST" }), j = await rr.json(); if (!rr.ok) throw new Error(j.error); if (j.path) $("#oDest").value = j.path; say(""); } catch (e) { say(e.message, true); } };
  riskNow(); hist(); render();
})();
