const TEMPLATES = JSON.parse($("#tdata").textContent), TARGET = new URLSearchParams(location.search).get("resume"); const FAM = { ats: "ATS-first", visual: "Visual", executive: "Executive", entry: "Entry level", academic: "Academic", regional: "Regional", business: "Business / office" };
function draw() {
  const f = $("#ffam").value, r = $("#frisk").value, p = $("#fphoto").checked, g = $("#g"); g.replaceChildren();
  for (const t of TEMPLATES.filter(t => (!f || t.family === f) && (!r || t.ats === r) && (!p || t.photo))) {
    g.append(el("article", { class: "tcard" }, el("div", { class: "tprev" }, el("iframe", { src: `/resume/template-preview/${t.id}`, loading: "lazy", sandbox: "", title: t.name + " preview", tabindex: "-1" })),
      el("div", { class: "tinfo" }, el("h3", { text: t.name }), el("div", { class: "chips", style: "display:flex;gap:6px;flex-wrap:wrap" }, riskChip(t.ats), el("span", { class: "chip", text: FAM[t.family] || t.family }), t.photo ? el("span", { class: "chip", text: "Photo layout" }) : null, el("span", { class: "chip", text: t.layout === "single" ? "Single column" : t.layout === "sidebar" ? (t.sidebar_side === "right" ? "Right sidebar" : "Sidebar") : t.layout === "split" ? "Split columns" : "Header band" })),
        el("p", { text: t.desc }), el("p", {}, el("b", { text: "Best for: " }), t.use), el("p", { class: "mute", text: t.ats_note }),
        el("div", { class: "acts" }, el("button", { class: "go", onclick: () => use(t) }, TARGET ? "Apply to my resume" : "Use this template")))));
  }
  if (!g.children.length) g.append(el("div", { class: "empty", style: "grid-column:1/-1", text: "No templates match these filters." }));
}
async function use(t) {
  try {
    if (TARGET) { const r = await api("GET", `/api/resume/${TARGET}`); r.content.preferences.template_id = t.id; await api("PUT", `/api/resume/${TARGET}`, { content: r.content }); location.href = `/resume/${TARGET}/edit`; }
    else { const j = await api("POST", "/api/resume/create", { title: "New " + t.name + " resume", template_id: t.id }); location.href = `/resume/${j.id}/edit`; }
  } catch (e) { toast(e.message, true); }
}
if (TARGET) { $("#target").hidden = false; $("#target").textContent = "Applying to an existing resume (content is kept)"; }
["#ffam", "#frisk", "#fphoto"].forEach(s => $(s).addEventListener("change", draw)); draw();
