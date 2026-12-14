let TPL = {};
async function load() {
  const q = $("#q").value.trim(), sort = $("#sort").value, tpl = $("#ftpl").value;
  const { resumes } = await api("GET", `/api/resume/list?q=${encodeURIComponent(q)}&sort=${sort}&template=${tpl}`); const box = $("#list"); box.replaceChildren();
  if (!resumes.length) { box.append(el("div", { class: "empty", style: "grid-column:1/-1" }, el("p", { text: q || tpl ? "No resumes match your search." : "No resumes yet." }), q || tpl ? null : el("button", { class: "go", onclick: openNew }, "Create your first resume"))); return; }
  for (const r of resumes) box.append(card(r));
}
function card(r) {
  const t = TPL[r.template_id] || { name: r.template_id, ats: "low" };
  const act = (label, fn, cls) => el("button", { class: cls || "", onclick: fn }, label);
  return el("article", { class: "rcard" }, el("h3", { text: r.title }), el("div", { class: "meta", text: [r.candidate_name || "No name yet", r.target_role].filter(Boolean).join(" · ") }),
    el("div", { class: "meta", text: `Template: ${t.name} · Modified ${fmtDate(r.updated_at)} · v${r.version_number} · ${r.last_pages ? r.last_pages + " page" + (r.last_pages > 1 ? "s" : "") : "pages: export to count"}` }),
    el("div", { class: "chips" }, riskChip(t.ats), scoreChip(r.readability, "Readability"), scoreChip(r.job_match, "Job match")),
    el("div", { class: "acts" }, el("a", { class: "btn go", href: `/resume/${r.id}/edit` }, "Edit"), el("a", { class: "btn", href: `/resume/${r.id}/preview` }, "Preview"), el("a", { class: "btn", href: `/resume/${r.id}/score` }, "ATS check"),
      act("Duplicate", async () => { await api("POST", `/api/resume/${r.id}/duplicate`, {}); toast("Duplicated"); load(); }),
      act("Rename", async () => { const n = await askText("Rename resume", "Name", r.title, "Rename"); if (n && n.trim()) { await api("PUT", `/api/resume/${r.id}`, { title: n.trim() }); load(); } }),
      act("PDF", () => quick(r.id, "pdf")), act("DOCX", () => quick(r.id, "docx")), act("TXT", () => quick(r.id, "txt")), act("MD", () => quick(r.id, "md")), act("Versions", () => versions(r)),
      act("Delete", async () => { if (await confirmBox("Delete resume?", `"${r.title}" and all its versions, images and exports will be permanently deleted.`, "Delete")) { await api("DELETE", `/api/resume/${r.id}`); toast("Deleted"); load(); } })));
}
async function quick(id, fmt) {
  try { toast("Preparing " + fmt.toUpperCase() + "..."); const j = await api("POST", `/api/resume/${id}/export`, { formats: [fmt] }); const x = j.exports[0]; download(x.download_url, x.filename); load(); }
  catch (e) { toast(e.message, true); }
}
async function versions(r) {
  const { versions } = await api("GET", `/api/resume/${r.id}/versions`); const d = el("dialog", {}, el("h2", { text: "Versions of " + r.title }));
  const t = el("table", { class: "t" }, el("tr", {}, el("th", { text: "Version" }), el("th", { text: "Saved" }), el("th", { text: "Note" }), el("th")));
  for (const v of versions) t.append(el("tr", {}, el("td", { text: "v" + v.version_number }), el("td", { text: fmtDate(v.created_at) }), el("td", { text: v.change_note }), el("td", {}, el("button", { onclick: async () => { if (await confirmBox("Restore version?", `Restore v${v.version_number}? It becomes the newest version; nothing is lost.`, "Restore")) { await api("POST", `/api/resume/${r.id}/versions/${v.id}/restore`, {}); d.close(); toast("Restored"); load(); } } }, "Restore"))));
  d.append(t, el("div", { class: "row" }, el("button", { onclick: () => d.close() }, "Close"))); d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
}
async function openNew() {
  const { templates } = await api("GET", "/api/resume/templates"); const sel = el("select", {}, templates.map(t => el("option", { value: t.id }, `${t.name} (ATS-friendly: ${ATSF[t.ats]})`)));
  const nm = el("input", { type: "text", placeholder: "e.g. Network Engineer (Dubai)", style: "width:100%;padding:8px" }), cn = el("input", { type: "text", placeholder: "Candidate full name", style: "width:100%;padding:8px" });
  const d = el("dialog", {}, el("h2", { text: "New resume" }), el("label", { class: "fld" }, "Resume name", nm), el("label", { class: "fld" }, "Candidate name", cn), el("label", { class: "fld" }, "Template", sel),
    el("p", { class: "mute", text: "You can switch templates at any time without losing content." }),
    el("div", { class: "row" }, el("button", { onclick: () => d.close() }, "Cancel"), el("button", { class: "go", onclick: async () => { try { const j = await api("POST", "/api/resume/create", { title: nm.value || cn.value || "Untitled resume", name: cn.value, template_id: sel.value }); location.href = `/resume/${j.id}/edit`; } catch (e) { toast(e.message, true); } } }, "Create and edit")));
  d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal(); nm.focus();
}
(async () => {
  const { templates } = await api("GET", "/api/resume/templates"); templates.forEach(t => { TPL[t.id] = t; $("#ftpl").append(el("option", { value: t.id, text: t.name })); });
  $("#new").onclick = openNew; let tm; $("#q").addEventListener("input", () => { clearTimeout(tm); tm = setTimeout(load, 250); }); $("#sort").onchange = load; $("#ftpl").onchange = load;
  $("#purge").onclick = async () => { const t = await askText("Delete ALL resume data", 'Type DELETE ALL to permanently remove every resume, photo and export', "", "Delete everything"); if (t === "DELETE ALL") { await api("POST", "/api/resume/purge", { confirm: "DELETE ALL" }); toast("All resume data deleted"); load(); } else if (t !== null) toast("Confirmation text did not match", true); };
  load();
})();
