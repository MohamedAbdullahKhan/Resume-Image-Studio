const RID = document.body.dataset.rid;
const S = { schema: null, tpls: [], res: null, title: "", sel: "profile", tab: "content", undo: [], redo: [], lastPush: 0, lastLabel: "", dirty: false, open: {}, zoom: 0, drag: null, exact: null, exPage: 0 };
const cl = (v, a, b) => Math.max(a, Math.min(b, v)), uid = () => Math.random().toString(16).slice(2, 14);
const setStatus = (t, err) => { const s = $("#status"); s.textContent = t; s.className = err ? "err" : ""; };
/* ---------------- state ---------------- */
function mutate(fn, label, rerender) {
  const before = JSON.stringify(S.res); fn(S.res); if (JSON.stringify(S.res) === before) return;
  const now = Date.now(); if (!(label && label === S.lastLabel && now - S.lastPush < 1200)) { S.undo.push(before); if (S.undo.length > 100) S.undo.shift(); }
  S.lastLabel = label || ""; S.lastPush = now; S.redo = []; changed(); if (rerender) renderSide();
}
function changed() { S.dirty = true; setStatus("Unsaved changes..."); clearTimeout(S.tSave); S.tSave = setTimeout(() => save(false), 1200); clearTimeout(S.tPrev); S.tPrev = setTimeout(refreshPreview, 450); renderNav(); syncUR(); }
function syncUR() { $("#undo").disabled = !S.undo.length; $("#redo").disabled = !S.redo.length; }
function doUndo() { if (!S.undo.length) return; S.redo.push(JSON.stringify(S.res)); S.res = JSON.parse(S.undo.pop()); S.lastLabel = ""; changed(); renderSide(); }
function doRedo() { if (!S.redo.length) return; S.undo.push(JSON.stringify(S.res)); S.res = JSON.parse(S.redo.pop()); S.lastLabel = ""; changed(); renderSide(); }
async function save(snapshot, note) {
  if (S.saving) { S.again = true; return; } S.saving = true; setStatus("Saving...");
  try { const j = await api("PUT", `/api/resume/${RID}`, { content: S.res, title: S.title, snapshot: !!snapshot, note: note || "" }); S.dirty = false; setStatus("Saved " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })); if (snapshot) toast("Version saved"); if (j.warnings && j.warnings.length) toast(j.warnings[0]); }
  catch (e) { setStatus("Save failed - will retry on next edit", true); toast(e.message, true); } finally { S.saving = false; if (S.again) { S.again = false; if (S.dirty) save(false); } }
}
/* ---------------- preview ---------------- */
async function refreshPreview() {
  try { const j = await api("POST", `/api/resume/${RID}/preview`, { content: S.res }); $("#riskChip").replaceChildren(riskChip(j.ats_risk)); $("#riskChip").title = j.ats_notes.join(" "); S.notes = j.ats_notes; $("#pf").srcdoc = j.html; } catch (e) { toast(e.message, true); }
}
function footText(i, n) {
  const p = S.res.preferences, pr = S.res.profile, nm = pr.full_name || "Your Name";
  return [p.footer_name ? nm : "", p.footer_email ? pr.email : "", p.footer_phone ? [pr.country_code, pr.phone].filter(Boolean).join(" ") : "", p.footer_text || "", p.footer_page ? `Page ${i} of ${n}` : ""].filter(Boolean).join(" | ");
}
function paginate(d, paper, ph) {   // approximate the real PDF: keep entries and headings together, honour "start on new page" and blank lines
  const mm = 96 / 25.4, body = d.body, foot = (parseFloat(body.dataset.bot) || 19) * mm, top0 = paper.getBoundingClientRect().top;
  const marg = (parseFloat(body.dataset.margin) || 15) * mm, els = [...paper.querySelectorAll(".sec > h2, .entry, [data-pb]")];
  for (const b of els) {
    const r = b.getBoundingClientRect(), top = r.top - top0, h = r.height, pg = Math.floor(top / ph), end = (pg + 1) * ph - foot; let need = 0;
    if (b.hasAttribute("data-pb")) { if (top - pg * ph > marg + 4) need = (pg + 1) * ph - top + marg; }
    else if (b.tagName === "H2") { const nx = b.nextElementSibling, nh = nx ? Math.min(nx.getBoundingClientRect().height, 70) : 20; if (top + h + nh > end && top - pg * ph > marg + 4) need = (pg + 1) * ph - top + marg; }
    else if (top + h > end && h < ph * 0.8 && top - pg * ph > marg + 4) need = (pg + 1) * ph - top + marg;
    if (need > 0) b.style.marginTop = (parseFloat(getComputedStyle(b).marginTop) || 0) + need + "px";
  }
}
function layoutFrame() {
  const f = $("#pf"), d = f.contentDocument; if (!d || !d.querySelector(".paper")) return; const paper = d.querySelector(".paper"), A4 = S.res.preferences.page_size === "A4";
  const wpx = (A4 ? 210 : 215.9) / 25.4 * 96, ph = (A4 ? 297 : 279.4) / 25.4 * 96; paper.style.minHeight = "0"; d.querySelectorAll(".mk").forEach(m => m.remove()); paginate(d, paper, ph);
  const h = paper.scrollHeight, n = Math.max(1, Math.ceil(h / ph)); paper.style.minHeight = n * ph + "px"; const p = S.res.preferences, col = p.footer_color || "#555555", al = p.footer_align || "center";
  for (let i = 1; i <= n; i++) { const m = d.createElement("div"); m.className = "mk"; m.style.top = (i * ph - 30) + "px"; m.style.borderTop = i < n ? "1px dashed #9ca3af" : "0"; m.style.paddingTop = "8px"; m.style.color = col; m.style.textAlign = al; m.style.padding = "8px 24px 0"; m.style.fontSize = (p.footer_size || 8) + "pt"; m.textContent = footText(i, n); paper.appendChild(m); }
  f.style.width = wpx + "px"; f.style.height = n * ph + "px"; const wrap = $("#pgwrap"), fit = ($("#mid").clientWidth - 34) / wpx, z = S.zoom ? S.zoom / 100 : Math.min(1.2, fit);
  wrap.style.transform = `scale(${z})`; wrap.style.width = wpx + "px"; wrap.style.height = n * ph + "px"; wrap.style.marginBottom = (n * ph * (z - 1)) + "px"; wrap.style.marginLeft = Math.max(0, ($("#mid").clientWidth - 34 - wpx * z) / 2) + "px"; $("#zoomv").textContent = S.zoom ? S.zoom + "%" : "fit";
  const tpl = S.tpls.find(t => t.id === p.template_id) || {}, last = h - (n - 1) * ph; $("#pgInfo").textContent = `${n} page${n > 1 ? "s" : ""} (estimate) · ${A4 ? "A4" : "Letter"}`;
  const w = $("#warn"); const msgs = []; if (n > 2 && tpl.family !== "academic") msgs.push(`${n} pages: most employers prefer 1-2`); if (n > 1 && last < ph * 0.1) msgs.push("last page almost empty"); w.hidden = !msgs.length; w.textContent = msgs.join(" · ");
}
$("#pf").addEventListener("load", layoutFrame); addEventListener("resize", () => { if (S.res) layoutFrame(); });
$("#zoom").oninput = e => { S.zoom = +e.target.value; layoutFrame(); }; $("#zfit").onclick = () => { S.zoom = 0; layoutFrame(); };
$("#tLive").onclick = () => { $("#live").classList.remove("off"); $("#exact").classList.remove("on"); $("#tLive").setAttribute("aria-pressed", true); $("#tExact").setAttribute("aria-pressed", false); };
$("#tExact").onclick = () => { $("#live").classList.add("off"); $("#exact").classList.add("on"); $("#tLive").setAttribute("aria-pressed", false); $("#tExact").setAttribute("aria-pressed", true); if (!S.exact) renderExact(); };
async function renderExact() {
  $("#exInfo").textContent = "Rendering the PDF..."; $("#renderExact").disabled = true; const b = $("#exBody"); b.replaceChildren();
  try {
    if (S.dirty) await save(false); const j = await api("POST", `/api/resume/${RID}/render/exact`, { content: S.res }); S.exact = j; S.exPage = 0; $("#exInfo").textContent = `${j.pages} page${j.pages > 1 ? "s" : ""} rendered from the real PDF (${j.engine === "browser" ? "Edge/Chrome engine" : "LibreOffice"}).`; drawExact();
  } catch (e) { $("#exInfo").textContent = ""; b.append(el("div", { class: "note bad", text: e.message })); } $("#renderExact").disabled = false;
}
function drawExact() {
  const j = S.exact, v = j.validation, b = $("#exBody"); b.replaceChildren(); const ok = (x, t) => el("span", { class: "chip " + (x ? "ok" : "bad"), text: (x ? "✓ " : "✗ ") + t });
  b.append(el("div", { class: "mtool" }, ok(v.footer_all_pages !== false, "Footer on every page"), ok(v.name_found, "Name found in text"), ok(v.selectable_chars > 300, "Selectable text"), ok(!v.blank_pages.length, "No blank pages"), v.sparse_last_page ? el("span", { class: "chip warn", text: "Last page nearly empty" }) : null));
  const th = el("div", { class: "thumbs" }); for (let i = 0; i < j.pages; i++) th.append(el("img", { src: `/api/resume/preview/${j.hash}/${i}.png?dpi=40`, alt: `Page ${i + 1}`, class: i === S.exPage ? "on" : "", onclick: () => { S.exPage = i; drawExact(); } }));
  b.append(th, el("div", { style: "text-align:center" }, el("img", { class: "bigpg", src: `/api/resume/preview/${j.hash}/${S.exPage}.png?dpi=110`, alt: `Page ${S.exPage + 1} of ${j.pages}` }), el("p", { class: "mute", text: `Page ${S.exPage + 1} of ${j.pages}` })));
}
$("#renderExact").onclick = renderExact;
/* ---------------- navigator ---------------- */
function secName(id) { const r = S.res; if (id === "profile") return "Profile & contact"; if (r.layout.titles[id]) return r.layout.titles[id]; const c = r.custom_sections.find(x => x.id === id); return c ? c.title : S.schema.section_titles[id]; }
function renderNav() {
  const nav = $("#nav"); nav.replaceChildren(); const L = S.res.layout; const item = (id, fixed) => {
    const hid = L.hidden.includes(id), custom = id.startsWith("cs_");
    const row = el("div", { class: "nav-i" + (S.sel === id ? " sel" : "") + (hid ? " hid" : ""), role: "button", tabindex: "0", onclick: () => { S.sel = id; S.tab = "content"; $("#app").classList.contains("v-nav") && setView("edit"); renderNav(); renderSide(); } },
      fixed ? el("span", { style: "width:14px" }) : el("span", { class: "h", title: "Drag to reorder", draggable: "true", ondragstart: e => { S.drag = { type: "nav", id }; e.dataTransfer.setData("text/plain", id); } }, "☰"), el("span", { class: "nm", text: secName(id) }));
    if (!fixed) {
      row.append(el("button", { title: hid ? "Show in resume" : "Hide from resume", "aria-label": (hid ? "Show " : "Hide ") + secName(id), onclick: e => { e.stopPropagation(); mutate(r => { r.layout.hidden = hid ? r.layout.hidden.filter(x => x !== id) : [...r.layout.hidden, id]; }, null, false); renderSide(); } }, hid ? "🚫" : "👁"));
      if (custom) row.append(el("button", { title: "Duplicate section", onclick: e => { e.stopPropagation(); dupCustom(id); } }, "⧉"), el("button", { title: "Delete section", onclick: async e => { e.stopPropagation(); if (await confirmBox("Delete section?", `"${secName(id)}" and its items will be removed from this resume.`, "Delete")) delCustom(id); } }, "✕"));
      row.ondragover = e => { if (S.drag && S.drag.type === "nav") { e.preventDefault(); row.classList.add("over"); } }; row.ondragleave = () => row.classList.remove("over");
      row.ondrop = e => { e.preventDefault(); row.classList.remove("over"); if (!S.drag || S.drag.type !== "nav" || S.drag.id === id) return; const from = S.drag.id; S.drag = null; mutate(r => { const o = r.layout.order.filter(x => x !== from); o.splice(o.indexOf(id), 0, from); r.layout.order = o; r.layout.follow_template = false; }, null, false); };
    }
    nav.append(row);
  };
  item("profile", true); L.order.forEach(id => item(id, false));
  nav.append(el("p", { class: "mute", style: "font-size:.78rem;margin:10px 4px", text: L.follow_template ? "Section order follows the template. Drag sections to set your own order." : "Custom section order in use (Style tab: reset to template order)." }), el("button", { style: "width:100%;margin-top:6px", onclick: addSectionDialog }, "+ Add section"));
}
function addSectionDialog() {
  const k = el("select", {}, Object.entries(S.schema.custom_kinds).map(([v, l]) => el("option", { value: v, text: l }))), t = el("input", { type: "text", placeholder: "Section title (optional)", style: "width:100%;padding:7px" });
  const d = el("dialog", {}, el("h2", { text: "Add a section" }), el("label", { class: "fld" }, "Type", k), el("label", { class: "fld" }, "Title", t), el("p", { class: "mute", text: "References start hidden. Standard sections (Experience, Education...) can be hidden with the eye icon." }),
    el("div", { class: "row" }, el("button", { onclick: () => d.close() }, "Cancel"), el("button", { class: "go", onclick: () => { const id = "cs_" + uid().slice(0, 10); mutate(r => { r.custom_sections.push({ id, kind: k.value, title: t.value.trim() || S.schema.custom_kinds[k.value], items: [{ id: uid(), title: "", subtitle: "", date: "", text: "", bullets: [], url: "" }] }); r.layout.order.push(id); if (k.value === "references") r.layout.hidden.push(id); }); S.sel = id; d.close(); renderNav(); renderSide(); } }, "Add")));
  d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
}
function dupCustom(id) { const nid = "cs_" + uid().slice(0, 10); mutate(r => { const c = JSON.parse(JSON.stringify(r.custom_sections.find(x => x.id === id))); c.id = nid; c.title += " (copy)"; c.items.forEach(i => i.id = uid()); r.custom_sections.push(c); r.layout.order.splice(r.layout.order.indexOf(id) + 1, 0, nid); }); S.sel = nid; renderNav(); renderSide(); }
function delCustom(id) { mutate(r => { r.custom_sections = r.custom_sections.filter(x => x.id !== id); r.layout.order = r.layout.order.filter(x => x !== id); r.layout.hidden = r.layout.hidden.filter(x => x !== id); delete r.layout.titles[id]; }); S.sel = "profile"; renderNav(); renderSide(); }
/* ---------------- field widgets ---------------- */
function mdTools(ta, commit) {
  const wrap = (m) => { const s = ta.selectionStart, e = ta.selectionEnd, v = ta.value; if (s === e) return; ta.value = v.slice(0, s) + m + v.slice(s, e) + m + v.slice(e); ta.focus(); ta.setSelectionRange(s + m.length, e + m.length); commit(); };
  return el("div", { class: "tb" }, el("button", { type: "button", title: "Bold selected text", onclick: () => wrap("**") }, el("b", { text: "B" })), el("button", { type: "button", title: "Italic selected text", onclick: () => wrap("*") }, el("i", { text: "I" })));
}
function fieldW(f, obj, after) {
  const k = f.key, t = f.type, lab = f.label, tag = "f-" + (obj.id || "p") + k, up = (fn, re) => { mutate(() => fn(), tag, re); after && after(); };
  if (t === "check") return el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: !!obj[k], onchange: e => up(() => { obj[k] = e.target.checked; }, k === "current" || k === "no_expiry") }), lab);
  if (t === "month") return monthW(f, obj, up);
  if (t === "combo") { const inp = el("input", { type: "text", maxlength: 60, list: "dl-cats", placeholder: "Choose from the list or type your own" }); inp.value = obj[k] || ""; inp.addEventListener("input", () => up(() => { obj[k] = inp.value; })); return el("label", { class: "fld" }, lab, inp, catList()); }
  if (t === "image") return imageW(obj, k, lab, f.key === "photo");
  if (t === "file") return fileW(obj, k, lab);
  if (t === "select") return el("label", { class: "fld" }, lab, el("select", { onchange: e => up(() => { obj[k] = e.target.value; }) }, el("option", { value: "", text: "—" }), (f.options || []).map(o => el("option", { value: o, text: o, selected: obj[k] === o }))));
  if (t === "textarea" || t === "lines" || t === "urls") {
    const ta = el("textarea", { rows: t === "textarea" ? 4 : 3 }); ta.value = Array.isArray(obj[k]) ? obj[k].join("\n") : (obj[k] || "");
    const commit = () => up(() => { obj[k] = t === "textarea" ? ta.value : ta.value.split("\n").map(x => x.trim()).filter(Boolean); }); ta.addEventListener("input", commit);
    if (t === "urls") ta.addEventListener("change", () => { ta.value = ta.value.split("\n").map(x => { x = x.trim(); return x && !/^[a-z][a-z0-9+.\-]*:/i.test(x) ? "https://" + x : x; }).join("\n"); commit(); });
    return el("label", { class: "fld" }, lab, t === "urls" ? null : mdTools(ta, commit), ta);
  }
  const type = t === "number" ? "number" : "text"; const inp = el("input", { type }); if (t === "number") { inp.step = "0.5"; inp.min = "0"; } if (t === "url") { inp.setAttribute("inputmode", "url"); inp.placeholder = "https://... (https:// is added for you)"; }
  inp.value = t === "tags" ? (obj[k] || []).join(", ") : (obj[k] === null || obj[k] === undefined ? "" : obj[k]);
  if (t === "url") { const chk = () => { const v = inp.value.trim(); inp.classList.toggle("bad", !!v && !/^https?:\/\/[^\s\/]+\.[^\s\/]+/.test(v)); }; inp.addEventListener("change", () => { let v = inp.value.trim(); if (v && !/^[a-z][a-z0-9+.\-]*:/i.test(v)) { v = "https://" + v.replace(/^\/\//, ""); inp.value = v; up(() => { obj[k] = v; }); } chk(); }); chk(); }
  inp.addEventListener("input", () => up(() => { obj[k] = t === "tags" ? inp.value.split(",").map(x => x.trim()).filter(Boolean) : t === "number" ? (inp.value === "" ? null : +inp.value) : inp.value; }));
  return el("label", { class: "fld" }, lab, inp);
}
function imageW(obj, k, label, isPhoto) {
  const ref = obj[k], box = el("div", { class: "box " + (ref ? ref.shape : "square") }), file = el("input", { type: "file", accept: ".jpg,.jpeg,.png,.webp,.heic,.heif", hidden: true });
  const place = () => { if (!ref) return; const img = box.querySelector("img"); if (!img) return; const z = ref.zoom; img.style.transform = `scale(${z}) translate(${-ref.x / 100 * (z - 1) / (2 * z) * 100}%, ${-ref.y / 100 * (z - 1) / (2 * z) * 100}%)`; box.className = "box " + ref.shape; };
  if (ref) { box.append(el("img", { src: `/api/resume/${RID}/assets/${ref.asset_id}`, alt: "" })); setTimeout(place, 0); }
  file.onchange = async () => {
    const f = file.files[0]; if (!f) return; const fd = new FormData(); fd.append("file", f); fd.append("kind", "image");
    try { const j = await api("POST", `/api/resume/${RID}/assets`, fd); mutate(() => { obj[k] = { asset_id: j.asset_id, zoom: 1, x: 0, y: 0, shape: isPhoto ? "square" : "square" }; if (isPhoto) S.res.preferences.photo_hide = false; else S.res.preferences.logos_hide = false; }, null, true); toast("Image added and switched on"); } catch (e) { toast(e.message, true); }
  };
  const ctl = el("div", { class: "ctl" }, el("button", { type: "button", onclick: () => file.click() }, ref ? "Replace" : "Upload image"), file);
  if (ref) {
    const rg = (lbl, key, lo, hi, st) => { const o = el("output", { text: ref[key] }); const i = el("input", { type: "range", min: lo, max: hi, step: st, value: ref[key], "aria-label": lbl }); i.oninput = () => { mutate(() => { ref[key] = +i.value; }, "img-" + key); o.textContent = i.value; place(); }; return el("label", { style: "display:block" }, lbl + " ", o, i); };
    ctl.append(el("button", { type: "button", onclick: async () => { try { await api("DELETE", `/api/resume/${RID}/assets/${ref.asset_id}`); } catch (e) { } mutate(() => { obj[k] = null; }, null, true); } }, "Remove"), el("button", { type: "button", onclick: () => { mutate(() => { ref.zoom = 1; ref.x = 0; ref.y = 0; }, null, true); } }, "Reset crop"),
      rg("Zoom", "zoom", 1, 4, 0.1), rg("Move left/right", "x", -100, 100, 1), rg("Move up/down", "y", -100, 100, 1));
    if (isPhoto) ctl.append(el("label", { style: "display:block" }, "Shape ", el("select", { onchange: e => { mutate(() => { ref.shape = e.target.value; }, null, false); place(); } }, S.schema.shapes.map(s => el("option", { value: s, text: s, selected: ref.shape === s })))));
  }
  return el("div", { class: "fld" }, label, el("div", { class: "imgw" }, box, ctl));
}
function fileW(obj, k, label) {
  const ref = obj[k], file = el("input", { type: "file", accept: ".pdf,.docx,.jpg,.jpeg,.png,.webp", hidden: true });
  file.onchange = async () => { const f = file.files[0]; if (!f) return; const fd = new FormData(); fd.append("file", f); fd.append("kind", "attachment"); try { const j = await api("POST", `/api/resume/${RID}/assets`, fd); mutate(() => { obj[k] = { asset_id: j.asset_id, name: j.name }; }, null, true); toast("Attachment stored privately"); } catch (e) { toast(e.message, true); } };
  return el("div", { class: "fld" }, label, el("div", { class: "row", style: "margin-top:4px" }, ref ? el("a", { href: `/api/resume/${RID}/assets/${ref.asset_id}`, target: "_blank", rel: "noopener" }, ref.name || "attachment") : el("span", { class: "mute", text: "none" }),
    el("button", { type: "button", onclick: () => file.click() }, ref ? "Replace" : "Attach file"), ref ? el("button", { type: "button", onclick: async () => { try { await api("DELETE", `/api/resume/${RID}/assets/${ref.asset_id}`); } catch (e) { } mutate(() => { obj[k] = null; }, null, true); } }, "Remove") : null, file));
}
/* ---------------- entries ---------------- */
const TITLES = { experience: e => [e.title, e.company].filter(Boolean).join(" · ") || "New position", education: e => [e.degree, e.institution].filter(Boolean).join(" · ") || "New education", skills: e => e.name || "New skill", certifications: e => e.name || "New certification", achievements: e => e.title || "New achievement", projects: e => e.title || "New project", custom: e => e.title || "New item" };
function entriesPanel(getArr, specKey, titleKind) {
  const spec = S.schema.fields[specKey], box = el("div"); const arr = getArr();
  arr.forEach((e, i) => {
    const open = S.open[e.id] === true, tt = el("span", { class: "tt", text: TITLES[titleKind](e) }), card = el("div", { class: "entry" + (open ? "" : " closed") });
    const head = el("div", { class: "eh", onclick: () => { S.open[e.id] = !(S.open[e.id] === true); card.classList.toggle("closed", !S.open[e.id]); } }, el("span", { class: "h", title: "Drag to reorder", draggable: "true", onclick: ev => ev.stopPropagation(), ondragstart: ev => { S.drag = { type: "entry", arr: specKey + (titleKind === "custom" ? S.sel : ""), i }; ev.dataTransfer.setData("text/plain", "e"); ev.dataTransfer.effectAllowed = "move"; setTimeout(() => box.classList.add("reordering"), 0); }, ondragend: () => { box.classList.remove("reordering"); S.drag = null; } }, "☰"), tt,
      el("button", { title: "Duplicate", onclick: ev => { ev.stopPropagation(); mutate(r => { const a = getArr(); const c = JSON.parse(JSON.stringify(a[i])); c.id = uid(); a.splice(i + 1, 0, c); S.open[c.id] = true; }, null, true); } }, "⧉"),
      el("button", { title: "Delete", onclick: async ev => { ev.stopPropagation(); if (await confirmBox("Delete entry?", `Remove "${TITLES[titleKind](e)}"? You can undo with the Undo button.`, "Delete")) mutate(r => { getArr().splice(i, 1); }, null, true); } }, "✕"));
    card.ondragover = ev => { if (S.drag && S.drag.type === "entry" && S.drag.arr === specKey + (titleKind === "custom" ? S.sel : "")) { ev.preventDefault(); card.classList.add("over"); } }; card.ondragleave = () => card.classList.remove("over");
    card.ondrop = ev => { ev.preventDefault(); card.classList.remove("over"); if (!S.drag || S.drag.type !== "entry") return; const from = S.drag.i; S.drag = null; if (from === i) return; mutate(r => { const a = getArr(); const [m] = a.splice(from, 1); a.splice(i, 0, m); }, null, true); };
    const body = el("div", { class: "eb" }); const g = el("div", { class: "g2" }), wide = [];
    spec.forEach(f => { const w = fieldW(f, e, () => { tt.textContent = TITLES[titleKind](e); }); if (["textarea", "lines", "urls", "image", "file", "tags", "url", "check"].includes(f.type)) wide.push(w); else g.append(w); });
    body.append(g, ...wide); if (titleKind !== "skills") body.append(el("details", { class: "lay" }, el("summary", { text: "Page layout for this item" }), el("div", { class: "g2" }, fieldW({ key: "sp", label: "Blank lines before this item", type: "number" }, e), fieldW({ key: "pb", label: "Start this item on a new page", type: "check" }, e)))); card.append(head, body); box.append(card);
  });
  box.append(el("button", { style: "margin-top:6px", onclick: () => { mutate(r => { const blank = { id: uid() }; spec.forEach(f => { blank[f.key] = f.type === "check" ? false : ["lines", "urls", "tags"].includes(f.type) ? [] : f.type === "number" || f.type === "image" || f.type === "file" ? null : ""; }); blank.pb = false; blank.sp = 0; getArr().push(blank); S.open[blank.id] = true; }, null, true); } }, "+ Add " + ({ experience: "position", education: "education", skills: "skill", certifications: "certification", achievements: "achievement", projects: "project", custom: "item" })[titleKind]));
  return box;
}
function setBreak(id, key, val) { mutate(r => { r.layout.breaks = r.layout.breaks || {}; const b = r.layout.breaks[id] = r.layout.breaks[id] || { pb: false, sp: 0 }; b[key] = val; }, "brk-" + id + key); }
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function monthW(f, obj, up) {
  const k = f.key, v = obj[k] || "", [yy, mm] = v.split("-"), now = new Date().getFullYear(), dis = (k === "end" && obj.current) || (k === "expires" && obj.no_expiry), ys = [];
  for (let y = now + 10; y >= 1960; y--) ys.push(y); if (yy && !ys.includes(+yy)) ys.push(+yy);
  const yr = el("select", { disabled: dis, "aria-label": f.label + " year" }, el("option", { value: "", text: "Year" }), ys.map(y => el("option", { value: String(y), text: String(y), selected: String(y) === yy })));
  const mo = el("select", { disabled: dis, "aria-label": f.label + " month" }, el("option", { value: "", text: "Month" }), MONTHS.map((n, i) => { const m = String(i + 1).padStart(2, "0"); return el("option", { value: m, text: n, selected: mm === m }); }));
  const commit = () => up(() => { obj[k] = yr.value ? (mo.value ? yr.value + "-" + mo.value : yr.value) : ""; }); yr.onchange = mo.onchange = commit;
  return el("div", { class: "fld" }, f.label + (dis ? " - Present" : ""), el("div", { class: "row", style: "gap:6px;margin-top:4px" }, mo, yr));
}
function skillCats() { const f = (S.schema.skill_fields[S.res.profile.field || ""] || S.schema.skill_fields[""]).categories; return [...new Set([...f, ...S.res.skills.map(x => x.category).filter(Boolean)])]; }
function catList() { return el("datalist", { id: "dl-cats" }, skillCats().map(c => el("option", { value: c }))); }
function sectionOptions(id) {
  const r = S.res, L = r.layout, custom = r.custom_sections.find(x => x.id === id), def = custom ? custom.title : S.schema.section_titles[id];
  const t = el("input", { type: "text", placeholder: def, value: custom ? custom.title : (L.titles[id] || "") });
  t.addEventListener("input", () => mutate(r2 => { if (custom) { r2.custom_sections.find(x => x.id === id).title = t.value || def; } else if (t.value.trim()) r2.layout.titles[id] = t.value.trim(); else delete r2.layout.titles[id]; }, "title-" + id));
  return el("div", { class: "panel", style: "padding:8px 10px" }, el("label", { class: "fld", style: "margin-top:0" }, "Section title in the resume", t), el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: !L.hidden.includes(id), onchange: e => { mutate(r2 => { r2.layout.hidden = e.target.checked ? r2.layout.hidden.filter(x => x !== id) : [...r2.layout.hidden, id]; }, null, false); renderNav(); } }), "Show this section in the resume"),
    el("div", { class: "g2" }, el("label", { class: "fld" }, "Blank lines before this section", (() => { const n = el("input", { type: "number", min: 0, max: 10, step: 1, value: (L.breaks && L.breaks[id] && L.breaks[id].sp) || 0 }); n.oninput = () => setBreak(id, "sp", Math.max(0, Math.min(10, +n.value || 0))); return n; })()), el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: !!(L.breaks && L.breaks[id] && L.breaks[id].pb), onchange: e => setBreak(id, "pb", e.target.checked) }), "Start this section on a new page")),
    id === "references" || (custom && custom.kind === "references") ? el("p", { class: "mute", text: "References are hidden by default. 'References available on request' is usually enough." }) : null);
}
/* ---------------- side panel ---------------- */
function renderSide() {
  const b = $("#sideBody"), keep = b.scrollTop; b.replaceChildren(); $("#sc").setAttribute("aria-pressed", S.tab === "content"); $("#ss").setAttribute("aria-pressed", S.tab === "style");
  if (S.tab === "style") styleTab(b); else contentTab(b); b.scrollTop = keep;
}
function contentTab(b) {
  const id = S.sel, r = S.res; b.append(el("h2", { style: "margin:0 0 6px;font-size:1.05rem", text: secName(id) }));
  if (id === "profile") return profileTab(b);
  b.append(sectionOptions(id));
  if (id === "summary" || id === "objective") {
    b.append(fieldW({ key: id, label: id === "summary" ? "Professional summary (2-4 sentences; use B / I for emphasis)" : "Career objective", type: "textarea" }, r, null));
    if (id === "objective") b.append(fieldW({ key: "target_industry", label: "Target industry", type: "text" }, r), fieldW({ key: "target_designation", label: "Target designation", type: "text" }, r));
  } else if (id === "skills") {
    const q = el("textarea", { rows: 3, placeholder: "Quick add, one group per line:\n" + skillCats().slice(0, 2).map((c, i) => c + ": " + (i ? "item 3, item 4" : "item 1, item 2")).join("\n") });
    b.append(el("div", { class: "panel", style: "padding:8px 10px" }, el("label", { class: "fld", style: "margin-top:0" }, "Quick add skills", q), el("button", { style: "margin-top:6px", onclick: () => { mutate(r2 => { q.value.split("\n").forEach(line => { if (!line.trim()) return; let cat = "", rest = line; const m = line.match(/^([^:]{2,40}):\s*(.+)$/); if (m) { cat = m[1].trim(); rest = m[2]; } rest.split(/[,;]/).map(x => x.trim()).filter(Boolean).slice(0, 60).forEach(n => r2.skills.push({ id: uid(), name: n, category: cat, level: "", years: null })); }); }, null, true); }, }, "Add skills")), entriesPanel(() => S.res.skills, "skills", "skills"));
  } else if (["experience", "education", "certifications", "achievements", "projects"].includes(id)) {
    if (id === "experience" || id === "projects" || id === "education" || id === "certifications") b.append(el("p", { class: "mute", style: "font-size:.8rem", text: "Click a card to expand it. Drag ☰ to reorder. Logos appear when 'Show logos' is enabled in the Style tab." }));
    b.append(entriesPanel(() => S.res[id], id, id));
  } else { const c = r.custom_sections.find(x => x.id === id); if (!c) return; b.append(entriesPanel(() => S.res.custom_sections.find(x => x.id === id).items, "custom", "custom")); }
}
function profileTab(b) {
  const r = S.res, p = r.profile, g = el("div", { class: "g2" });
  S.schema.profile_fields.forEach(f => { const w = f.key === "field" ? el("label", { class: "fld" }, f.label, el("select", { onchange: e => mutate(r2 => { r2.profile.field = e.target.value; }, null, true) }, Object.entries(S.schema.skill_fields).map(([v, o]) => el("option", { value: v, text: o.label, selected: (p.field || "") === v })))) : fieldW({ key: f.key, label: f.label, type: "text" }, p); (["headline", "address"].includes(f.key) ? b : g).append(w); if (f.key === "headline") b.append(g); });
  b.append(el("h2", { style: "font-size:.95rem;margin:14px 0 4px", text: "Links (LinkedIn, GitHub, portfolio, website)" }));
  p.links.forEach((L, i) => b.append(el("div", { class: "panel", style: "padding:8px" }, el("div", { class: "g2" }, fieldW({ key: "label", label: "Label", type: "text" }, L), fieldW({ key: "url", label: "URL (https://...)", type: "url" }, L)), el("div", { class: "row" }, fieldW({ key: "qr", label: "Add QR code", type: "check" }, L), el("button", { onclick: () => mutate(r2 => { r2.profile.links.splice(i, 1); }, null, true) }, "Remove link")))));
  b.append(el("button", { onclick: () => mutate(r2 => { r2.profile.links.push({ type: "other", label: "Website", url: "", qr: false }); }, null, true) }, "+ Add link"), el("p", { class: "mute", style: "font-size:.8rem", text: "https:// is added automatically. Tick 'Add QR code' on a link and the QR code appears on the resume straight away (generated on this computer). To switch all QR codes off: Style tab > Images." }));
  b.append(el("h2", { style: "font-size:.95rem;margin:14px 0 4px", text: "Profile photo (optional)" }), imageW(p, "photo", "Photo", true), p.photo ? el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: !S.res.preferences.photo_hide, onchange: e => mutate(r2 => { r2.preferences.photo_hide = !e.target.checked; }) }), "Show the photo on the resume") : null, el("p", { class: "mute", style: "font-size:.8rem", text: "The photo appears on every template. Templates marked 'Photo layout' (sidebar, split, band, Graduate, Gulf) place it best. Photos are not needed for ATS and lower ATS-friendliness a little." }));
  b.append(el("h2", { style: "font-size:.95rem;margin:14px 0 4px", text: "Extra personal details (optional)" }), el("p", { class: "mute", style: "font-size:.8rem", text: "Shown by the Gulf Professional template only. Add only what you choose to share (for example Languages or Nationality). Never add ID or passport numbers." }));
  p.extra_details.forEach((d, i) => b.append(el("div", { class: "g2" }, fieldW({ key: "label", label: "Label", type: "text" }, d), el("div", {}, fieldW({ key: "value", label: "Value", type: "text" }, d), el("button", { style: "margin-top:4px", onclick: () => mutate(r2 => { r2.profile.extra_details.splice(i, 1); }, null, true) }, "Remove")))));
  b.append(el("button", { onclick: () => mutate(r2 => { r2.profile.extra_details.push({ label: "", value: "" }); }, null, true) }, "+ Add detail"));
}
function styleTab(b) {
  const pr = S.res.preferences, L = S.res.layout, num = (key, label, lo, hi, st, hint) => { const i = el("input", { type: "number", min: lo, max: hi, step: st, placeholder: hint || "template default", value: pr[key] || "" }); i.oninput = () => mutate(r => { r.preferences[key] = i.value === "" ? 0 : +i.value; }, "pr-" + key); return el("label", { class: "fld" }, label, i); };
  const sel = (key, label, opts) => el("label", { class: "fld" }, label, el("select", { onchange: e => mutate(r => { r.preferences[key] = e.target.value; }, null, true) }, opts.map(([v, l]) => el("option", { value: v, text: l, selected: pr[key] === v }))));
  const chk = (key, label) => el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: !!pr[key], onchange: e => mutate(r => { r.preferences[key] = e.target.checked; }, null, true) }), label);
  const chkOn = (key, label) => el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: !pr[key], onchange: e => mutate(r => { r.preferences[key] = !e.target.checked; }, null, true) }), label);
  const tp = S.tpls.find(t => t.id === pr.template_id) || S.tpls[0];
  b.append(el("div", { class: "panel" }, el("h2", { text: "Template" }), el("select", { style: "width:100%;padding:7px", onchange: e => mutate(r => { r.preferences.template_id = e.target.value; }, null, true) }, S.tpls.map(t => el("option", { value: t.id, text: `${t.name} · ATS-friendly: ${ATSF[t.ats]}`, selected: t.id === pr.template_id }))),
    el("p", { class: "mute", style: "font-size:.82rem", text: tp.desc }), el("p", { class: "mute", style: "font-size:.82rem", text: "ATS note: " + tp.ats_note }), el("a", { href: `/resume/templates?resume=${RID}` }, "Browse template gallery with previews")));
  b.append(el("div", { class: "panel" }, el("h2", { text: "Page" }), sel("page_size", "Page size", [["A4", "A4"], ["Letter", "US Letter"]]), el("div", { class: "g2" }, num("margin_mm", "Margins (mm)", 8, 30, 1), sel("align", "Header alignment", [["", "Template default"], ["left", "Left"], ["center", "Centered"]])),
    el("p", { class: "mute", style: "font-size:.8rem", text: "Contact details always stay in the body of the resume as well." })));
  const ftxt = el("input", { type: "text", maxlength: 120, placeholder: "e.g. References available on request", value: pr.footer_text || "" }); ftxt.oninput = () => mutate(r => { r.preferences.footer_text = ftxt.value; }, "pr-ftext");
  b.append(el("div", { class: "panel" }, el("h2", { text: "Footer" }), chk("footer_name", "Candidate name"), chk("footer_page", "Page number (Page X of Y)"), chk("footer_email", "Email address"), chk("footer_phone", "Phone number"), el("label", { class: "fld" }, "Custom footer text (optional)", ftxt),
    el("div", { class: "g2" }, sel("footer_align", "Alignment", [["left", "Left"], ["center", "Centre"], ["right", "Right"]]), num("footer_size", "Footer text size (pt)", 6, 12, 0.5, "8")),
    el("label", { class: "fld" }, "Colour ", el("input", { type: "color", value: pr.footer_color || "#555555", oninput: e => mutate(r => { r.preferences.footer_color = e.target.value; }, "pr-fcol") }), el("button", { style: "margin-left:8px", onclick: () => mutate(r => { r.preferences.footer_color = ""; }, null, true) }, "Default grey")),
    el("p", { class: "mute", style: "font-size:.8rem", text: "The dashed line and footer in the live preview only mark where pages end; the footer in your PDF and DOCX uses exactly these settings." })));
  b.append(el("div", { class: "panel" }, el("h2", { text: "Typography and colour" }), sel("font", "Font family", [["", "Template default"], ...S.schema.fonts.map(f => [f, f])]), el("div", { class: "g2" }, num("font_size", "Font size (pt)", 8, 14, 0.5), num("line_spacing", "Line spacing", 0.9, 2, 0.05), num("section_spacing", "Section spacing (pt)", 0, 30, 1)),
    el("label", { class: "fld" }, "Accent colour ", el("input", { type: "color", value: pr.accent || "#0b6e6e", oninput: e => mutate(r => { r.preferences.accent = e.target.value; }, "pr-accent") }), el("button", { style: "margin-left:8px", onclick: () => mutate(r => { r.preferences.accent = ""; }, null, true) }, "Use template colour"))));
  b.append(el("div", { class: "panel" }, el("h2", { text: "Images" }), chkOn("photo_hide", "Show profile photo (if one is uploaded in Profile & contact)"), chkOn("logos_hide", "Show company / institution / issuer logos"), chkOn("qr_hide", "Show QR codes (for links with 'Add QR code' ticked)")));
  b.append(el("div", { class: "panel" }, el("h2", { text: "Order and reset" }), el("label", { class: "fld c" }, el("input", { type: "checkbox", checked: L.follow_template, onchange: e => mutate(r => { r.layout.follow_template = e.target.checked; }, null, true) }), "Use the template's section order"),
    el("button", { style: "margin-top:8px", onclick: async () => { if (await confirmBox("Reset styling?", "Fonts, sizes, colours, margins and spacing return to the template defaults. Your content is not changed.", "Reset")) mutate(r => { Object.assign(r.preferences, { font: "", font_size: 0, accent: "", line_spacing: 0, section_spacing: 0, margin_mm: 0, align: "", footer_color: "", footer_align: "center", footer_size: 8 }); }, null, true); } }, "Reset styling (keep content)")));
}
/* ---------------- chrome ---------------- */
function setView(v) { $("#app").className = "v-" + v; $$("#mobtabs button").forEach(x => x.setAttribute("aria-pressed", x.dataset.v === v)); }
$$("#mobtabs button").forEach(x => x.onclick = () => { setView(x.dataset.v); if (x.dataset.v === "prev") layoutFrame(); });
$("#sc").onclick = () => { S.tab = "content"; renderSide(); }; $("#ss").onclick = () => { S.tab = "style"; renderSide(); };
$("#undo").onclick = doUndo; $("#redo").onclick = doRedo; $("#saveV").onclick = async () => { clearTimeout(S.tSave); S.dirty = true; await save(true, "Saved version"); };
$("#title").addEventListener("change", e => { S.title = e.target.value.trim() || "Untitled resume"; S.dirty = true; save(false); });
$("#vers").onclick = async () => {
  const { versions } = await api("GET", `/api/resume/${RID}/versions`); const d = el("dialog", {}, el("h2", { text: "Version history" })); const t = el("table", { class: "t" }, el("tr", {}, ["Version", "Saved", "Note", ""].map(h => el("th", { text: h }))));
  versions.forEach(v => t.append(el("tr", {}, el("td", { text: "v" + v.version_number }), el("td", { text: fmtDate(v.created_at) }), el("td", { text: v.change_note }), el("td", {}, el("button", { onclick: async () => { if (await confirmBox("Restore this version?", "It becomes the newest version. Nothing is deleted.", "Restore")) { if (S.dirty) await save(false); await api("POST", `/api/resume/${RID}/versions/${v.id}/restore`, {}); S.dirty = false; location.reload(); } } }, "Restore")))));
  d.append(t, el("div", { class: "row" }, el("button", { onclick: () => d.close() }, "Close"))); d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
};
$("#lnkTpl").onclick = async e => { e.preventDefault(); if (S.dirty) await save(false); location.href = `/resume/templates?resume=${RID}`; };
$("#lnkPrev").onclick = async e => { e.preventDefault(); if (S.dirty) await save(false); location.href = `/resume/${RID}/preview`; };
$("#lnkScore").onclick = async e => { e.preventDefault(); if (S.dirty) await save(false); location.href = `/resume/${RID}/score`; };
addEventListener("keydown", e => {
  const inField = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); $("#saveV").click(); }
  else if ((e.ctrlKey || e.metaKey) && !inField && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? doRedo() : doUndo(); } else if ((e.ctrlKey || e.metaKey) && !inField && e.key.toLowerCase() === "y") { e.preventDefault(); doRedo(); }
});
addEventListener("beforeunload", e => { if (S.dirty) { e.preventDefault(); e.returnValue = ""; } });
(async () => {
  try {
    const [schema, tp, r] = await Promise.all([api("GET", "/api/resume/schema"), api("GET", "/api/resume/templates"), api("GET", `/api/resume/${RID}`)]);
    S.schema = schema; S.tpls = tp.templates; S.res = r.content; S.title = r.title; $("#title").value = r.title; document.title = r.title + " · Resume editor";
    S.schema.fields.skills = S.schema.fields.skills; renderNav(); renderSide(); syncUR(); setStatus("All changes saved"); setView("edit"); refreshPreview();
    // schema ships field options for skills categories at index 1
  } catch (e) { setStatus("Could not load resume", true); toast(e.message, true); }
})();
