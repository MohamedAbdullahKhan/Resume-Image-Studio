let R = null; const setStep = n => $$("#steps span").forEach((s, i) => s.classList.toggle("on", i === n));
$("#pick").onclick = () => $("#fi").click(); $("#fi").onchange = e => { if (e.target.files[0]) go(e.target.files[0]); e.target.value = ""; };
const dz = $("#drop"); ["dragenter", "dragover"].forEach(t => dz.addEventListener(t, e => { e.preventDefault(); dz.classList.add("over"); })); ["dragleave", "drop"].forEach(t => dz.addEventListener(t, e => { e.preventDefault(); dz.classList.remove("over"); }));
dz.addEventListener("drop", e => { if (e.dataTransfer.files[0]) go(e.dataTransfer.files[0]); });
async function go(f) {
  $("#msg").textContent = "Reading file..."; const fd = new FormData(); fd.append("file", f); if ($("#ocr").checked) fd.append("ocr", "1");
  try { R = await api("POST", "/api/resume/import", fd); R.fileName = f.name; $("#msg").textContent = ""; review(); } catch (e) { $("#msg").textContent = ""; toast(e.message, true); }
}
const CONF = { high: "ok", medium: "warn", low: "bad" };
function review() {
  setStep(1); $("#s1").hidden = true; const s = $("#s2"); s.hidden = false; s.replaceChildren(); const c = R.resume, p = c.profile;
  s.append(el("div", { class: "panel" }, el("h2", { text: `Extraction from ${R.fileName} (${R.source.toUpperCase()})` }), ...R.notes.map(n => el("div", { class: "note" + (R.scanned ? " warn" : ""), text: n })),
    R.scanned && !R.ocr_used ? el("div", { class: "note bad", text: "No text was extracted, so nothing can be imported from this file automatically. " + (R.ocr_available ? "Go back and tick 'Run OCR'." : "Install Tesseract OCR or use a text-based file.") }) : null));
  const rows = [["Name", p.full_name, R.confidence.name], ["Email", p.email, R.confidence.email], ["Phone", (p.country_code + " " + p.phone).trim(), R.confidence.phone], ["Headline", p.headline, R.confidence.headline], ["Location", [p.city, p.region, p.country].filter(Boolean).join(", "), R.confidence.location], ["Links", p.links.filter(l => l.url).map(l => l.url).join(", "), R.confidence.links],
    ["Experience entries", c.experience.length, R.confidence.experience], ["Education entries", c.education.length, R.confidence.education], ["Skills", c.skills.length, R.confidence.skills], ["Certifications", c.certifications.length, R.confidence.certifications], ["Projects", c.projects.length, R.confidence.projects], ["Achievements", c.achievements.length, R.confidence.achievements], ["Other sections", c.custom_sections.map(x => x.title).join(", ") || 0, null]];
  const t = el("table", { class: "t" }, el("tr", {}, ["Field", "Detected", "Confidence"].map(h => el("th", { text: h }))));
  rows.forEach(([k, v, cf]) => t.append(el("tr", {}, el("td", { text: k }), el("td", { text: String(v || "—") }), el("td", {}, cf ? el("span", { class: "chip " + CONF[cf], text: cf }) : "—"))));
  s.append(el("div", { class: "panel" }, el("h2", { text: "What was detected" }), t));
  if (R.readability) { const rd = R.readability; s.append(el("div", { class: "panel" }, el("h2", { text: "ATS readability of the original file" }), el("div", { class: "score" }, el("b", { text: Math.round(rd.score) }), el("span", { text: "/100 · " + rd.label })), el("p", { class: "mute", text: "Estimate by this app, not an employer ATS. " + rd.findings.filter(f => f.status === "warn" || f.status === "fail").slice(0, 4).map(f => f.title).join("; ") }))); }
  const mp = {}; const un = R.unmapped;
  if (un.length) {
    const tb = el("table", { class: "t" }, el("tr", {}, el("th", { text: "Unmapped text" }), el("th", { text: "Put it in" })));
    un.forEach(u => { const sel = el("select", {}, [["additional", "Keep in 'Additional Information' (default)"], ["summary", "Add to Summary"], ["skills", "Add to Skills"], ["ignore", "Discard"]].map(([v, l]) => el("option", { value: v, text: l }))); sel.onchange = () => { mp[u.idx] = sel.value; }; mp[u.idx] = "additional"; tb.append(el("tr", {}, el("td", { text: u.text }), el("td", {}, sel))); });
    s.append(el("div", { class: "panel" }, el("h2", { text: `${un.length} line(s) could not be placed. Nothing is discarded unless you choose Discard.` }), tb));
  } else s.append(el("div", { class: "panel" }, el("h2", { text: "Unmapped content" }), el("p", { class: "mute", text: "Every line was assigned to a section." })));
  const title = el("input", { type: "text", value: p.full_name ? p.full_name + " (imported)" : "Imported resume", style: "width:100%;padding:7px" });
  const tsel = el("select", {}); api("GET", "/api/resume/templates").then(({ templates }) => templates.forEach(x => tsel.append(el("option", { value: x.id, text: x.name }))));
  const pv = el("iframe", { style: "width:100%;height:520px;border:1px solid var(--line);background:#fff", title: "Reconstructed resume preview" });
  const refresh = async () => { try { const j = await api("POST", "/api/resume/preview-draft", { content: R.resume, overrides: { template_id: tsel.value } }); pv.srcdoc = j.html; } catch (e) { } };
  tsel.onchange = refresh; setTimeout(refresh, 400); setStep(3);
  s.append(el("div", { class: "panel" }, el("h2", { text: "Preview of the reconstructed resume" }), el("p", { class: "mute", text: "Approximate preview. You can fix any detail in the editor after importing." }), pv),
    el("div", { class: "panel" }, el("div", { class: "cols2" }, el("label", { class: "fld" }, "Resume name", title), el("label", { class: "fld" }, "Template", tsel)),
      el("div", { class: "row", style: "margin-top:14px" }, el("button", { onclick: () => location.reload() }, "Start over"), el("button", { class: "go", id: "commit", onclick: async () => { $("#commit").disabled = true; try { const j = await api("POST", "/api/resume/import/commit", { import_id: R.import_id, mapping: mp, title: title.value, template_id: tsel.value, resume: R.resume }); location.href = `/resume/${j.id}/edit`; } catch (e) { toast(e.message, true); $("#commit").disabled = false; } } }, "Confirm import and open editor"))));
}
