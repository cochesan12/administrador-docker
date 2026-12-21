"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const bytes = (n) => {
  if (!n) return "0 B";
  const i = Math.min(4, Math.floor(Math.log(n) / Math.log(1024)));
  return (n / 1024 ** i).toFixed(i ? 1 : 0) + " " + ["B", "KB", "MB", "GB", "TB"][i];
};
const ago = (iso) => (iso ? new Date(iso).toLocaleString("es-MX") : "—");

let token = sessionStorage.getItem("dockdash_token") || "";
let containers = [], stats = {}, logId = null, logTimer = null;

function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.classList.remove("show"), 3500);
}

async function api(path, options = {}) {
  const res = await fetch("/api" + path, { ...options, headers: { Authorization: "Bearer " + token } });
  if (res.status === 401) { if (!$("auth").open) $("auth").showModal(); throw new Error("Se requiere el token de acceso"); }
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `Error ${res.status}`);
  return res.json();
}

const meter = (pct, label) => `<div class="meter"><i class="${pct > 85 ? "hot" : ""}" style="width:${Math.min(100, pct)}%"></i></div><small>${esc(label)}</small>`;

function rowHtml(c) {
  const s = stats[c.id], running = c.status === "running";
  return `<tr data-id="${esc(c.id)}" data-name="${esc(c.name)}">
    <td><b>${esc(c.name)}</b><small class="mono">${esc(c.image)}</small></td>
    <td><span class="badge ${esc(c.status)}">${esc(c.status)}</span>${c.health ? `<small>${esc(c.health)}</small>` : ""}</td>
    <td>${running && s ? meter(s.cpu_percent, s.cpu_percent.toFixed(1) + " %") : "—"}</td>
    <td>${running && s ? meter(s.mem_percent, `${bytes(s.mem_usage)} / ${bytes(s.mem_limit)}`) : "—"}</td>
    <td class="mono">${c.ports.map(esc).join("<br>") || "—"}</td>
    <td class="acts">${running ? `<button data-act="stop">Detener</button><button data-act="restart">Reiniciar</button>` : `<button data-act="start">Iniciar</button>`}<button data-act="logs">Logs</button></td></tr>`;
}

function renderContainers() {
  const q = $("filter").value.trim().toLowerCase();
  const shown = containers.filter((c) => !q || `${c.name} ${c.image}`.toLowerCase().includes(q));
  $("c-rows").innerHTML = shown.map(rowHtml).join("");
  $("c-empty").hidden = shown.length > 0;
}

let busy = false;
async function refresh() {
  if (busy) return; busy = true;
  try {
    const [list, info] = await Promise.all([api(`/containers?all=${$("all").checked}`), api("/info")]);
    containers = list; renderContainers();
    $("info").textContent = `Docker ${info.docker_version} · ${info.containers} contenedores (${info.running} en ejecución) · ${info.images} imágenes`;
  } catch (err) { $("info").textContent = err.message; } finally { busy = false; }
}

async function refreshStats() {
  try { stats = await api("/stats"); renderContainers(); } catch (_) { /* se reintenta en el siguiente ciclo */ }
}

async function loadImages() {
  try {
    const images = await api("/images");
    $("i-rows").innerHTML = images.map((i) => `<tr><td class="mono">${i.tags.map(esc).join("<br>")}</td><td class="mono">${esc(i.id.slice(0, 12))}</td><td class="num">${bytes(i.size)}</td><td>${esc(ago(i.created))}</td></tr>`).join("");
  } catch (err) { toast(err.message); }
}

async function loadLogs() {
  try {
    const { logs } = await api(`/containers/${logId}/logs?tail=300`);
    const pre = $("logs-body"), atBottom = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 24;
    pre.textContent = logs || "(sin registros)";
    if (atBottom) pre.scrollTop = pre.scrollHeight;
  } catch (err) { $("logs-body").textContent = err.message; }
}

$("c-rows").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-act]"); if (!btn) return;
  const row = btn.closest("tr"), act = btn.dataset.act;
  if (act === "logs") {
    logId = row.dataset.id; $("logs-title").textContent = row.dataset.name; $("logs-body").textContent = "Cargando…";
    $("logs").showModal(); loadLogs(); logTimer = setInterval(loadLogs, 2000); return;
  }
  if (act === "stop" && !confirm(`¿Detener ${row.dataset.name}?`)) return;
  btn.disabled = true;
  try {
    await api(`/containers/${row.dataset.id}/${act}`, { method: "POST" });
    toast(`${row.dataset.name}: ${{ start: "iniciado", stop: "detenido", restart: "reiniciado" }[act]}`);
    await refresh(); refreshStats();
  } catch (err) { toast(err.message); btn.disabled = false; }
});

$("logs").addEventListener("close", () => clearInterval(logTimer));
$("logs-close").addEventListener("click", () => $("logs").close());
$("auth-form").addEventListener("submit", () => { token = $("token").value; sessionStorage.setItem("dockdash_token", token); refresh(); refreshStats(); });
$("filter").addEventListener("input", renderContainers);
$("all").addEventListener("change", refresh);
document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
  for (const id of ["containers", "images"]) $(id).hidden = id !== tab.dataset.tab;
  if (tab.dataset.tab === "images") loadImages();
}));

refresh(); refreshStats();
setInterval(refresh, 4000); setInterval(refreshStats, 6000);
