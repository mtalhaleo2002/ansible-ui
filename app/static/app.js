const $ = (id) => document.getElementById(id);
const ICONS = {
  running: ["●", "good"], stopped: ["■", "off"], pending: ["◐", "warn"], stopping: ["◐", "warn"],
  success: ["✓", "good"], failed: ["✕", "off"], interrupted: ["■", "warn"], active: ["◐", "warn"],
};
const data = { hosts: [], playbooks: [], jobs: [], canRun: false, mode: "" };
let openJob = null;   // jo job khuli hai us ki id
let jobTimer = null;

// Har value text ke taur par lagti hai, taake tags ya log ka HTML chal na sake.
function el(tag, cls, ...kids) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  n.append(...kids.filter((k) => k != null));
  return n;
}
function status(name, label = name) {
  const [icon, cls] = ICONS[name] || ["○", "warn"];
  return el("span", `status ${cls}`, `${icon} ${label}`);
}
const jobStatus = (j) => (j.status === "running" ? status("active", "running") : status(j.status));
const time = (iso) => new Date(iso).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
function facts(pairs) {
  const dl = el("dl", "facts");
  for (const [k, v] of pairs) dl.append(el("dt", "", k), el("dd", "", v ?? "–"));
  return dl;
}
async function api(url, options) {
  const r = await fetch(url, options);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${r.status})`);
  return body;
}

function hostCard(h) {
  const tags = el("div", "tags");
  for (const [k, v] of Object.entries(h.tags)) if (k !== "Name") tags.append(el("span", "tag", `${k}: ${v}`));
  const last = data.jobs.find((j) => j.hosts.includes(h.name));
  let lastText = "None yet";
  if (last) {
    lastText = el("a", "back", last.name);
    lastText.href = `#job/${last.id}`;
  }
  return el("article", "glass card",
    el("div", "top", el("strong", "", h.name), status(h.status)),
    facts([["Private IP", h.private_ip], ["Public IP", h.public_ip], ["Type", h.type], ["Instance", h.id], ["Last job", lastText]]),
    tags);
}
function playbookCard(p) {
  const run = el("button", "", "Run playbook");
  run.type = "button";
  run.disabled = !data.canRun || !!p.error || !p.targets.length;
  run.addEventListener("click", () => openRun(p));
  const last = data.jobs.find((j) => j.playbook === p.file);
  return el("article", "glass card",
    el("div", "top", el("strong", "", p.error || p.name), last ? jobStatus(last) : el("span", "status soft", "Not run yet")),
    facts([["File", p.file], ["Runs on", p.targets.join(", ") || "No matching hosts"], ["Tasks", String(p.tasks)]]),
    run);
}
function jobRow(j) {
  const a = el("a", "job", jobStatus(j), el("span", "", j.name), el("span", "soft", j.hosts.join(", ")), el("span", "soft", time(j.started_at)));
  a.href = `#job/${j.id}`;
  return a;
}
function show(id, items, empty) {
  $(id).replaceChildren(...(items.length ? items : [el("p", "empty", empty)]));
}
function render() {
  show("hosts", data.hosts.map(hostCard), "No EC2 instances in this tfstate.");
  show("playbooks", data.playbooks.map(playbookCard), "No playbooks in the playbooks folder.");
  const none = "No jobs yet. Open Playbooks and run one.";
  show("jobs", data.jobs.map(jobRow), none);
  show("recent", data.jobs.slice(0, 5).map(jobRow), none);
  $("pbcount").textContent = data.playbooks.length;
}

async function load() {
  const problems = [];
  const [h, p, j] = await Promise.allSettled([api("/api/hosts"), api("/api/playbooks"), api("/api/jobs")]);
  if (h.status === "fulfilled") {
    const d = h.value;
    Object.assign(data, { hosts: d.hosts, canRun: d.can_run, mode: d.mode });
    for (const k of ["total", "running", "stopped"]) $(k).textContent = d.summary[k];
    $("checked").textContent = "Checked " + new Date(d.checked_at).toLocaleTimeString();
    $("notice").textContent = d.mode === "sample"
      ? "Sample data. These servers are not real, so playbooks cannot run."
      : "Playbooks cannot run until UI_PASSWORD is set on the server.";
    $("notice").hidden = d.can_run;
    if (d.warning) problems.push(d.warning);
  } else problems.push(h.reason.message);
  if (p.status === "fulfilled") data.playbooks = p.value.playbooks; else problems.push(p.reason.message);
  if (j.status === "fulfilled") data.jobs = j.value.jobs; else problems.push(j.reason.message);
  const active = document.activeElement?.closest?.(".card, .job");
  if (!active) render(); // keyboard se chunte waqt list na badlein
  $("error").textContent = [...new Set(problems)].join(" ");
  $("error").hidden = !problems.length;
}

function openRun(p) {
  $("run-title").textContent = p.name;
  $("run").dataset.playbook = p.file;
  $("run-error").hidden = true;
  $("run-hosts").replaceChildren(...p.targets.map((name) => {
    const state = data.hosts.find((h) => h.name === name)?.status || "unknown";
    const box = el("input");
    Object.assign(box, { type: "checkbox", value: name, checked: state === "running", disabled: state !== "running" });
    return el("label", "pick", box, name, status(state));
  }));
  checkPicked();
  $("run").showModal();
}
const picked = () => [...$("run-hosts").querySelectorAll("input:checked")].map((i) => i.value);
function checkPicked() {
  const n = picked().length;
  $("run-go").disabled = !n;
  $("run-go").textContent = n ? `Run on ${n} host${n > 1 ? "s" : ""}` : "Choose a host";
}
$("run-hosts").addEventListener("change", checkPicked);
$("run-cancel").addEventListener("click", () => $("run").close());
$("run").querySelector("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("run-go").disabled = true;
  try {
    const job = await api("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Ansible-UI": "1" },
      body: JSON.stringify({ playbook: $("run").dataset.playbook, hosts: picked() }),
    });
    $("run").close();
    location.hash = `job/${job.id}`;
  } catch (err) {
    $("run-error").textContent = err.message;
    $("run-error").hidden = false;
    checkPicked();
  }
});

function logLine(line) {
  if (/^(PLAY|TASK|RUNNING HANDLER)/.test(line)) return el("b", "", line.replace(/ \*+$/, "") + "\n");
  const cls = /^ok:/.test(line) ? "good" : /^changed:/.test(line) ? "warn" : /^(fatal|failed|\[ERROR)|UNREACHABLE/.test(line) ? "off" : "";
  return el("span", cls, line + "\n");
}
async function showJob(id) {
  let job;
  try {
    job = await api(`/api/jobs/${id}`);
  } catch (err) {
    if (openJob !== id) return;
    $("job-name").textContent = err.message;
    for (const k of ["job-status", "job-meta", "job-results", "job-log"]) $(k).replaceChildren();
    return;
  }
  if (openJob !== id) return;
  $("job-name").textContent = job.name;
  $("job-status").replaceChildren(jobStatus(job));
  const secs = job.finished_at ? Math.max(1, Math.round((new Date(job.finished_at) - new Date(job.started_at)) / 1000)) : null;
  $("job-meta").textContent = `${job.playbook} on ${job.hosts.join(", ")}. Started ${time(job.started_at)}${secs ? `, took ${secs} seconds.` : "."}`;
  $("job-results").replaceChildren(...Object.entries(job.results).map(([host, r]) =>
    el("article", "glass card",
      el("div", "top", el("strong", "", host), status(r.failed || r.unreachable ? "failed" : "success")),
      el("span", "soft", `${r.ok} ok, ${r.changed} changed, ${r.failed} failed` + (r.unreachable ? ", unreachable" : "")))));
  const log = $("job-log");
  const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.replaceChildren(...(job.log ? job.log.trimEnd().split("\n").map(logLine) : [job.status === "running" ? "Starting…" : "No output."]));
  if (atEnd && job.status === "running") log.scrollTop = log.scrollHeight;
  if (job.status === "running") jobTimer = setTimeout(() => showJob(id), 1500);
  else load();
}

function route() {
  clearTimeout(jobTimer);
  const [view, id] = (location.hash.slice(1) || "dashboard").split("/");
  const name = $(`view-${view}`) ? view : "dashboard";
  openJob = name === "job" ? id : null;
  for (const s of document.querySelectorAll("main > section")) s.hidden = s.id !== `view-${name}`;
  for (const a of document.querySelectorAll("nav a")) {
    if (a.hash === `#${name}` || (name === "job" && a.hash === "#jobs")) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  if (openJob) { $("job-log").replaceChildren("Loading…"); showJob(openJob); } else render();
}
window.addEventListener("hashchange", route);
route();
load();
setInterval(load, 15000);
