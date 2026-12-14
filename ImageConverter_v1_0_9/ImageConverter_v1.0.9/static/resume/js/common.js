const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else if (k === "checked") e.checked = !!v; else e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
async function api(method, url, body, raw) {
  const h = { "X-Resume-Client": "1" }; let b;
  if (body instanceof FormData) b = body; else if (body !== undefined) { h["Content-Type"] = "application/json"; b = JSON.stringify(body); }
  const r = await fetch(url, { method, headers: h, body: b }); const ct = r.headers.get("content-type") || ""; const j = ct.includes("json") ? await r.json() : null;
  if (!r.ok) { const e = new Error((j && j.error) || `Request failed (${r.status})`); e.status = r.status; e.code = j && j.code; throw e; }
  return raw ? r : j;
}
function toast(msg, err) { const t = el("div", { class: "toast" + (err ? " err" : ""), role: "status", text: msg }); document.body.append(t); setTimeout(() => t.remove(), err ? 6000 : 2800); }
function fmtDate(iso) { try { return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); } catch (e) { return iso || ""; } }
function download(url, name) { const a = el("a", { href: url, download: name || "" }); document.body.append(a); a.click(); a.remove(); }
function askText(title, label, value, ok) {
  return new Promise(res => {
    const inp = el("input", { type: "text", value: value || "", style: "width:100%;padding:8px" });
    const d = el("dialog", {}, el("h2", { text: title }), el("label", { class: "fld" }, label, inp), el("div", { class: "row" }, el("button", { onclick: () => { d.close(); res(null); } }, "Cancel"), el("button", { class: "go", onclick: () => { d.close(); res(inp.value); } }, ok || "OK")));
    d.addEventListener("close", () => { d.remove(); }); document.body.append(d); d.showModal(); inp.focus(); inp.select();
    inp.addEventListener("keydown", e => { if (e.key === "Enter") { d.close(); res(inp.value); } });
  });
}
function confirmBox(title, text, ok) {
  return new Promise(res => {
    const d = el("dialog", {}, el("h2", { text: title }), el("p", { text }), el("div", { class: "row" }, el("button", { onclick: () => { d.close(); res(false); } }, "Cancel"), el("button", { class: "go", onclick: () => { d.close(); res(true); } }, ok || "Confirm")));
    d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
  });
}
const ATSF = { low: "High", medium: "Medium", high: "Low" };   // template "ats" field = parsing RISK; the UI shows how ATS-FRIENDLY it is
const RISK = { low: ["ATS-friendly: High", "ok"], medium: ["ATS-friendly: Medium", "warn"], high: ["ATS-friendly: Low", "bad"] };
function riskChip(r) { const [t, c] = RISK[r] || ["", "info"]; return el("span", { class: "chip " + c, text: t }); }
function scoreChip(s, kind) { if (!s) return el("span", { class: "chip", text: kind + ": not run" }); const c = s.score >= 80 ? "ok" : s.score >= 60 ? "warn" : "bad"; return el("span", { class: "chip " + c, title: s.label, text: `${kind}: ${Math.round(s.score)}/100` }); }
