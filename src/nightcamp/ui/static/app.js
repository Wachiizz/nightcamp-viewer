/* Nightcamp Assistant — multi-box Dashboard (vanilla JS, manual controls only). */
"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const TOKEN_KEY = "nightcamp.token";
const FOCUS_KEY = "nightcamp.focused";
const EMPTY_ACTIVITY_NOTE = "ยังไม่มีกิจกรรม — เพิ่มบัญชีและกดเริ่มเพื่อเปิดหน้าจอ";
const QUICK_KEYS = ["Q", "W", "E", "R", "1", "2", "3", "4", "A", "S", "D", "Space", "Shift", "Tab", "X"];
const CAPTURE_KEYS = new Set(QUICK_KEYS);
const LIFECYCLE_LABELS = { active: "ทำงาน", throttled: "ประหยัด CPU", frozen: "พักหน้าจอ", offline: "ปิดอยู่" };

const state = {
  token: sessionStorage.getItem(TOKEN_KEY) || "",
  authMeta: null,
  ws: null,
  wsAuthed: false,
  wsAttempt: 0,
  wsReconnectTimer: null,
  wsPingTimer: null,
  snapshot: null,
  accounts: new Map(),
  cards: new Map(),
  sidebarItems: new Map(),
  focusedId: sessionStorage.getItem(FOCUS_KEY) || null,
  primaryId: localStorage.getItem("nightcamp.primary") || null,
  layout: localStorage.getItem("nightcamp.layout") === "flex" ? "flex" : "grid",
  fps: clamp(Number(localStorage.getItem("nightcamp.fps") || 5), 2, 10),
  liveEnabled: localStorage.getItem("nightcamp.live") !== "0",
  captureEnabled: localStorage.getItem("nightcamp.capture") !== "0",
  enlargedId: null,
  activeTab: "activity",
  visibleIds: new Set(),
  desiredViews: new Map(),
  observer: null,
  logs: [],
  logIds: new Set(),
  logsLoaded: false,
  logsLoading: false,
  quickMacroSig: null,
  editingAccountId: null,
  updateDismissed: sessionStorage.getItem("nightcamp.updateDismissed") || "",
  lastBroadcast: null,
};

class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function clamp(value, low, high) {
  const number = Number(value);
  return Math.min(high, Math.max(low, Number.isFinite(number) ? number : low));
}

function el(tag, className = "", text = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== null && text !== undefined) node.textContent = String(text);
  return node;
}

function setText(node, value) {
  if (node) node.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
}

function fmtMb(value) {
  const mb = Number(value) || 0;
  if (mb >= 1024) return `${(mb / 1024).toFixed(1)} GB`;
  return `${mb >= 10 ? Math.round(mb) : mb.toFixed(mb > 0 ? 1 : 0)} MB`;
}

function fmtTime(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString("th-TH", { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function fmtDateTime(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("th-TH", { hour12: false, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

function toast(message, kind = "info") {
  const stack = $("#toast-stack");
  if (!stack) return;
  const node = el("div", `toast ${kind}`, message);
  stack.appendChild(node);
  window.setTimeout(() => {
    node.classList.add("out");
    window.setTimeout(() => node.remove(), 260);
  }, 4400);
  while (stack.children.length > 5) stack.firstElementChild.remove();
}

/* ------------------------------------------------------------------ API / auth / websocket */

async function apiFetch(path, { method = "GET", body = null } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (body !== null) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body !== null ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
  } catch (_) {
    throw new ApiError("เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ — ตรวจว่า Worker/Hub ยังทำงานอยู่", 0);
  }
  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("json")) {
    try { data = await response.json(); } catch (_) { data = null; }
  }
  if (!response.ok) {
    const detail = data && typeof data === "object" ? (data.detail ?? data.error) : null;
    const message = typeof detail === "string" && detail ? detail : `HTTP ${response.status}`;
    throw new ApiError(message, response.status);
  }
  return data;
}

async function fireCommand(action, { accountId = null, workerId = null, payload = {}, silent = false } = {}) {
  try {
    const data = await apiFetch("/api/command", {
      method: "POST",
      body: { action, account_id: accountId, worker_id: workerId, payload },
    });
    return data && typeof data === "object" ? data : { ok: true, data };
  } catch (error) {
    if (!silent) toast(error.message || "คำสั่งล้มเหลว", "error");
    return { ok: false, error: error.message || "คำสั่งล้มเหลว", status: error.status || 0 };
  }
}

function showAuth(message = "") {
  stopSocket();
  $("#app").hidden = true;
  $("#auth-screen").hidden = false;
  const error = $("#auth-error");
  error.hidden = !message;
  error.textContent = message;
  window.setTimeout(() => $("#token-input").focus(), 30);
}

function setAuthLoading(loading) {
  $("#auth-form").classList.toggle("loading", loading);
  $("#auth-submit").disabled = loading;
}

function invalidateSession(message) {
  state.token = "";
  sessionStorage.removeItem(TOKEN_KEY);
  showAuth(message);
}

function stopSocket() {
  window.clearTimeout(state.wsReconnectTimer);
  state.wsReconnectTimer = null;
  window.clearInterval(state.wsPingTimer);
  state.wsPingTimer = null;
  if (state.ws) {
    const ws = state.ws;
    state.ws = null;
    ws.onclose = null;
    try { ws.close(); } catch (_) {}
  }
  state.wsAuthed = false;
  state.desiredViews.clear();
  setConnection("offline");
}

function setConnection(status) {
  const box = $(".conn");
  const dot = $("#conn-dot");
  const text = $("#conn-text");
  if (!box || !text) return;
  box.dataset.state = status;
  if (dot) dot.dataset.state = status;
  text.textContent = status === "online" ? "เชื่อมต่อแล้ว" : status === "connecting" ? "กำลังเชื่อมต่อ…" : "ขาดการเชื่อมต่อ";
}

function scheduleReconnect() {
  window.clearTimeout(state.wsReconnectTimer);
  const delay = Math.min(1000 * 2 ** state.wsAttempt, 8000) + Math.random() * 350;
  state.wsAttempt = Math.min(state.wsAttempt + 1, 6);
  state.wsReconnectTimer = window.setTimeout(() => {
    if (state.token && !state.ws) connectSocket();
  }, delay);
}

function connectSocket() {
  window.clearTimeout(state.wsReconnectTimer);
  if (!state.token) return;
  if (state.ws) {
    const old = state.ws;
    state.ws = null;
    old.onclose = null;
    try { old.close(); } catch (_) {}
  }
  setConnection("connecting");
  let ws;
  try {
    const protocol = window.location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${protocol}://${window.location.host}/ws/ui`);
  } catch (_) {
    scheduleReconnect();
    return;
  }
  ws.binaryType = "arraybuffer";
  state.ws = ws;
  state.wsAuthed = false;
  ws.onopen = () => {
    if (state.ws !== ws) return;
    ws.send(JSON.stringify({ type: "auth", token: state.token }));
  };
  ws.onmessage = (event) => {
    if (state.ws === ws) handleSocketMessage(event);
  };
  ws.onerror = () => {};
  ws.onclose = (event) => {
    if (state.ws !== ws) return;
    state.ws = null;
    state.wsAuthed = false;
    state.desiredViews.clear();
    setConnection("offline");
    if (event.code === 4401) {
      invalidateSession("Token ไม่ถูกต้องหรือหมดสิทธิ์");
      return;
    }
    scheduleReconnect();
  };
}

function sendSocket(message) {
  if (!state.ws || state.ws.readyState !== WebSocket.OPEN || !state.wsAuthed) return false;
  try {
    state.ws.send(JSON.stringify(message));
    return true;
  } catch (_) {
    return false;
  }
}

function handleSocketMessage(event) {
  if (event.data instanceof ArrayBuffer) {
    handleBinaryFrame(event.data);
    return;
  }
  if (typeof event.data !== "string") return;
  let message;
  try { message = JSON.parse(event.data); } catch (_) { return; }
  if (!message || typeof message !== "object") return;
  switch (message.type) {
    case "auth_ok":
      state.wsAuthed = true;
      state.wsAttempt = 0;
      setConnection("online");
      resetLogsCache();
      sendSocket({ type: "request_snapshot" });
      ensureLogs();
      syncViews();
      break;
    case "snapshot":
      if (message.data) applySnapshot(message.data);
      break;
    case "log":
      addLogEntry(message.data);
      break;
    case "broadcast":
      handleBroadcastEvent(message.data);
      break;
    case "error": {
      const text = String(message.error || "เกิดข้อผิดพลาดจากเซิร์ฟเวอร์");
      if (text.toLowerCase() === "unauthorized") invalidateSession("Token ไม่ถูกต้อง");
      else toast(text, "error");
      break;
    }
    case "pong":
      break;
    default:
      break;
  }
}

async function requestSnapshot() {
  if (sendSocket({ type: "request_snapshot" })) return;
  try {
    applySnapshot(await apiFetch("/api/snapshot"));
  } catch (error) {
    if (error.status === 401) invalidateSession("Token ไม่ถูกต้องหรือหมดสิทธิ์");
    else toast(error.message, "error");
  }
}

/* ------------------------------------------------------------------ snapshot and global UI */

function applySnapshot(data) {
  if (!data || !Array.isArray(data.accounts)) return;
  state.snapshot = data;
  state.accounts = new Map(data.accounts.filter((a) => a && a.id).map((a) => [a.id, a]));
  const maxFps = clamp(Number(data.limits?.max_view_fps) || 10, 2, 10);
  state.fps = clamp(state.fps, 2, maxFps);
  onSnapshotPreserveSelections(data);
  const accounts = data.accounts;

  const mode = data.mode || "standalone";
  const modeChip = $("#mode-chip");
  modeChip.textContent = mode === "hub" ? "HUB · MAIN PC" : mode === "worker" ? "WORKER · AGENT" : "LOCAL WORKER";
  modeChip.dataset.mode = mode;
  setText($("#node-name"), data.node?.name || "—");
  $("#version-label").textContent = `v${data.version || "?"}`;
  $("#account-count").textContent = String(accounts.length);
  const online = accounts.filter((a) => a.online).length;
  const totalCpu = accounts.reduce((sum, a) => sum + (Number(a.cpu_percent) || 0), 0);
  const totalRam = accounts.reduce((sum, a) => sum + (Number(a.memory_mb) || 0), 0);
  const workerText = mode === "hub"
    ? ` · ${(data.workers || []).filter((w) => w.online).length}/${(data.workers || []).length} worker`
    : "";
  setText($("#workspace-subtitle"), `${online}/${accounts.length} บัญชีออนไลน์${workerText} · รวม CPU ${Math.round(totalCpu)}% · RAM ${fmtMb(totalRam)} · Live View ตามการ์ดที่มองเห็น`);
  $("#inspector-summary").textContent = `${accounts.length} บัญชี · ${online} ออนไลน์ · ${state.snapshot?.quick_macros?.length || 0} quick macros`;

  reconcileSidebar(accounts);
  reconcileStage(accounts);
  refreshFocusClasses();
  refreshFocusedLabel();
  refreshUpdateStrip();
  refreshQuickMacros();
  refreshInspectorVisibility();
  syncViews();
  if (!state.logsLoaded && !state.logsLoading) ensureLogs();
  for (const [id, card] of state.cards) {
    const account = state.accounts.get(id);
    if (!account) { clearFrame(id, false); continue; }
    if (card.hasFrame && (Number(account.viewers) === 0 || account.worker_online === false || account.lifecycle === "offline")) {
      clearFrame(id, true);
    }
  }
  window.requestAnimationFrame(() => {
    refreshTargetOptions();
    refreshFocusedLabel();
  });
}

function onSnapshotPreserveSelections(data) {
  const accounts = data.accounts;
  const findMain = () => accounts.find((a) => a.role === "main") || accounts[0] || null;
  if (!state.primaryId || !state.accounts.has(state.primaryId)) {
    state.primaryId = findMain()?.id || null;
    if (state.primaryId) localStorage.setItem("nightcamp.primary", state.primaryId);
  }
  if (!state.focusedId || !state.accounts.has(state.focusedId)) {
    const main = accounts.find((a) => a.id === state.primaryId) || findMain();
    state.focusedId = main?.id || null;
    if (state.focusedId) sessionStorage.setItem(FOCUS_KEY, state.focusedId);
  }
  if (state.enlargedId && !state.accounts.has(state.enlargedId)) state.enlargedId = null;
  refreshCollapseButton();
}

function refreshUpdateStrip() {
  const strip = $("#update-strip");
  const info = state.snapshot?.update || {};
  const version = info.latest_version || "";
  if (!info.available || !version || version === state.updateDismissed) {
    strip.hidden = true;
    return;
  }
  strip.hidden = false;
  const downloaded = !!info.downloaded;
  $("#update-title").textContent = downloaded ? `อัปเดต v${version} พร้อมติดตั้ง` : `มีอัปเดตใหม่ v${version}`;
  const notes = info.error ? `⚠ ${info.error}` : (info.notes || `ปัจจุบัน v${info.current_version || "?"} · ${info.published_at ? fmtDateTime(info.published_at) : "พร้อมอัปเดต"}`);
  $("#update-notes").textContent = notes;
  const downloadBtn = $("#update-download");
  const applyBtn = $("#update-apply");
  downloadBtn.hidden = downloaded;
  downloadBtn.disabled = info.state === "downloading" || info.state === "checking";
  downloadBtn.textContent = info.state === "downloading" ? "กำลังดาวน์โหลด…" : "ดาวน์โหลด";
  applyBtn.hidden = !downloaded;
  applyBtn.disabled = info.state === "downloading" || info.state === "checking";
}

function updateActionName(kind) {
  return `${state.snapshot?.mode === "hub" ? "hub_" : ""}${kind}_update`;
}

async function runBannerUpdate(kind) {
  const button = kind === "download" ? $("#update-download") : $("#update-apply");
  if (kind === "apply") {
    const version = state.snapshot?.update?.latest_version || "";
    const confirmed = window.confirm(`ติดตั้งอัปเดต v${version} และรีสตาร์ตระบบ?\n\nไฟล์เดิมจะถูกสำรองไว้และ rollback อัตโนมัติถ้าเวอร์ชันใหม่ไม่ผ่าน health check`);
    if (!confirmed) return;
  }
  if (button) button.disabled = true;
  const response = await fireCommand(updateActionName(kind));
  if (button) button.disabled = false;
  if (response?.ok) {
    toast(kind === "download" ? "ดาวน์โหลดและตรวจ SHA-256 เรียบร้อย" : "ระบบกำลังติดตั้งอัปเดตและรีสตาร์ต…", "success");
    if (kind === "apply") setConnection("connecting");
    window.setTimeout(() => { if (state.wsAuthed) sendSocket({ type: "request_snapshot" }); }, 900);
  }
  refreshUpdateStrip();
}

/* ------------------------------------------------------------------ sidebar */

function avatarText(account) {
  if (account.role === "main") return "MN";
  const digits = String(account.id).replace(/\D/g, "");
  return digits ? digits.slice(-2).padStart(2, "0") : String(account.id).slice(0, 2).toUpperCase();
}

function reconcileSidebar(accounts) {
  const list = $("#account-list");
  const ids = new Set(accounts.map((account) => account.id));
  for (const [id, item] of state.sidebarItems) {
    if (!ids.has(id)) {
      item.remove();
      state.sidebarItems.delete(id);
    }
  }
  for (const account of accounts) {
    let item = state.sidebarItems.get(account.id);
    if (!item) {
      const fragment = $("#sidebar-item-template").content.cloneNode(true);
      item = fragment.firstElementChild;
      item.dataset.accountId = account.id;
      item.addEventListener("click", () => focusAccount(account.id, { scroll: true }));
      state.sidebarItems.set(account.id, item);
    }
    const stateValue = account.state || "OFFLINE";
    item.dataset.state = stateValue;
    item.classList.toggle("selected", account.id === state.focusedId);
    item.setAttribute("aria-pressed", account.id === state.focusedId ? "true" : "false");
    setText($("[data-role='name']", item), account.name || account.id);
    setText($("[data-role='avatar']", item), avatarText(account));
    const offline = account.worker_online === false;
    setText($("[data-role='status-label']", item), offline ? "worker ออฟไลน์" : (account.state_label || stateValue));
    setText($("[data-role='message']", item), offline ? "ขาดการเชื่อมต่อจาก worker" : (account.message || "—"));
    setText($("[data-role='cpu']", item), `CPU ${Math.round(Number(account.cpu_percent) || 0)}%`);
    setText($("[data-role='ram']", item), `RAM ${fmtMb(account.memory_mb)}`);
    setText($("[data-role='tags']", item), (account.tags || []).length ? `• ${account.tags.join(" · ")}` : "");
    item.title = `${account.name || account.id} — ${offline ? "worker ออฟไลน์" : (account.state_label || stateValue)}`;
    list.appendChild(item);
  }
}

/* ------------------------------------------------------------------ stage, cards, focus, enlarge */

function placeholderCopy(account) {
  if (account.worker_online === false) return ["WORKER OFFLINE", "ไม่มีการเชื่อมต่อกับเครื่องนี้"];
  if (account.state === "OFFLINE") return ["ยังไม่เริ่มบัญชี", "กดเริ่ม หรือเพิ่มบัญชีใหม่จากแถบด้านซ้าย"];
  if (account.state === "ERROR" && account.lifecycle === "offline") return ["เปิดบัญชีไม่สำเร็จ", "กดเริ่มใหม่หลังตรวจข้อความ/Live View"];
  if (account.state === "ERROR") return ["ต้องแก้ไข — ดูข้อความด้านล่าง", "แก้ไขแล้วกดเริ่ม/รีสตาร์ต"];
  if (account.state === "STARTING" || account.state === "LOGGING_IN") return ["กำลังเตรียมหน้าจอ…", account.message || "รอ Chromium/login queue"];
  if (!state.liveEnabled) return ["Live View ปิดอยู่", "เปิดสวิตช์ Live View เพื่อรับภาพสด"];
  if (!(state.enlargedId ? state.enlargedId === account.id : state.visibleIds.has(account.id))) {
    return ["เลื่อนการ์ดนี้เข้ามาในหน้าจอ", "ระบบสตรีมเฉพาะภาพที่มองเห็นเท่านั้น"];
  }
  return ["กำลังขอภาพสด…", "รอ CDP screencast ส่งเฟรมแรก"];
}

function updatePlaceholder(card, account) {
  if (card.hasFrame) return;
  const [title, subtitle] = placeholderCopy(account);
  setText(card.refs["placeholder-title"], title);
  setText(card.refs["placeholder-sub"], subtitle);
}

function createCard(accountId) {
  const fragment = $("#account-card-template").content.cloneNode(true);
  const node = fragment.firstElementChild;
  node.dataset.accountId = accountId;
  const refs = {};
  for (const roleNode of $$("[data-role]", node)) refs[roleNode.dataset.role] = roleNode;
  const card = { node, refs, accountId, hasFrame: false, frameUrl: null };
  for (const button of $$("[data-action]", node)) {
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      void handleCardAction(accountId, button.dataset.action);
    });
  }
  refs.screen.addEventListener("click", (event) => {
    if (event.detail > 1) return; // second click of a double-click belongs to dblclick enlargement
    focusAccount(accountId);
    if (!event.altKey) return;
    event.preventDefault();
    const rect = refs.screen.getBoundingClientRect();
    const x = clamp((event.clientX - rect.left) / Math.max(1, rect.width), 0, 1);
    const y = clamp((event.clientY - rect.top) / Math.max(1, rect.height), 0, 1);
    void sendBroadcast({ kind: "click", x, y, button: "left" }, `คลิก (${x.toFixed(3)}, ${y.toFixed(3)})`);
  });
  refs.screen.addEventListener("dblclick", (event) => {
    event.preventDefault();
    focusAccount(accountId);
    setEnlarged(state.enlargedId === accountId ? null : accountId);
  });
  state.cards.set(accountId, card);
  if (state.observer) state.observer.observe(node);
  return card;
}

function setStageShell(layout) {
  const stage = $("#stage");
  if (layout === "flex") {
    if (!stage.querySelector(".flex-shell")) {
      stage.replaceChildren();
      const shell = el("div", "flex-shell");
      shell.append(el("div", "flex-main"), el("div", "flex-rail"));
      stage.appendChild(shell);
    }
    stage.classList.remove("layout-grid");
    stage.classList.add("layout-flex");
  } else {
    if (stage.querySelector(".flex-shell")) stage.replaceChildren();
    stage.classList.remove("layout-flex");
    stage.classList.add("layout-grid");
  }
}

function reconcileStage(accounts) {
  const stage = $("#stage");
  const ids = new Set(accounts.map((account) => account.id));
  for (const [id, card] of state.cards) {
    if (!ids.has(id)) {
      if (state.observer) state.observer.unobserve(card.node);
      clearFrame(id, false);
      card.node.remove();
      state.cards.delete(id);
      state.visibleIds.delete(id);
    }
  }
  for (const child of Array.from(stage.children)) {
    if (child.classList.contains("stage-empty")) child.remove();
  }
  if (accounts.length === 0) {
    state.enlargedId = null;
    refreshCollapseButton();
    stage.className = "stage layout-grid";
    stage.replaceChildren(el("div", "stage-empty", "ยังไม่มีบัญชีในระบบ — กด “เพิ่มบัญชี” หรือ “นำเข้า CSV” ที่แถบด้านซ้าย"));
    return;
  }
  for (const child of $$(".stage-empty", stage)) child.remove();

  const enlarged = state.enlargedId && ids.has(state.enlargedId) ? state.enlargedId : null;
  if (enlarged) {
    setStageShell("grid");
    stage.classList.add("enlarged");
    for (const account of accounts) {
      const card = state.cards.get(account.id) || createCard(account.id);
      patchCard(card, account);
      card.node.classList.toggle("is-enlarged", account.id === enlarged);
      stage.appendChild(card.node);
    }
    return;
  }
  stage.classList.remove("enlarged");
  for (const card of state.cards.values()) card.node.classList.remove("is-enlarged");
  if (state.layout === "flex") {
    setStageShell("flex");
    const shell = stage.querySelector(".flex-shell");
    const main = shell.querySelector(".flex-main");
    const rail = shell.querySelector(".flex-rail");
    main.replaceChildren();
    rail.replaceChildren();
    for (const account of accounts) {
      const card = state.cards.get(account.id) || createCard(account.id);
      patchCard(card, account);
    }
    let primary = state.cards.get(state.primaryId) || state.cards.get(accounts[0].id);
    if (!primary) return;
    main.appendChild(primary.node);
    for (const account of accounts) {
      const card = state.cards.get(account.id);
      if (card && card !== primary) rail.appendChild(card.node);
    }
  } else {
    setStageShell("grid");
    for (const account of accounts) {
      const card = state.cards.get(account.id) || createCard(account.id);
      patchCard(card, account);
      stage.appendChild(card.node);
    }
  }
}

function patchCard(card, account) {
  const { node, refs } = card;
  const stateValue = account.state || "OFFLINE";
  const workerOnline = account.worker_online !== false;
  const lifecycle = account.lifecycle || "offline";
  const hasProfile = lifecycle !== "offline";
  node.dataset.state = stateValue;
  node.dataset.lifecycle = lifecycle;
  node.classList.toggle("focused", account.id === state.focusedId);
  node.classList.toggle("is-primary", account.id === state.primaryId);
  node.classList.toggle("stale", !workerOnline);
  setText(refs.name, account.name || account.id);
  refs.username.textContent = account.username ? `@${account.username}` : account.id;
  setText(refs.role, account.role === "main" ? "MAIN" : "ALT");
  setText(refs.lifecycle, LIFECYCLE_LABELS[lifecycle] || lifecycle);
  setText(refs["status-label"], workerOnline ? (account.state_label || stateValue) : "worker ออฟไลน์");
  const message = workerOnline ? (account.message || "—") : "worker ขาดการเชื่อมต่อ — แสดงข้อมูลล่าสุด";
  setText(refs.message, message);
  refs.message.classList.toggle("error", workerOnline && !!account.error);
  if (account.error && workerOnline) refs.message.title = account.error;
  else refs.message.removeAttribute("title");

  const tagsBox = refs.tags;
  tagsBox.replaceChildren();
  if (account.role === "main") {
    const chip = el("span", "chip tag-main", "Main");
    tagsBox.appendChild(chip);
  }
  for (const tag of account.tags || []) {
    if (account.role === "main" && tag.toLocaleLowerCase() === "main") continue;
    const chip = el("span", `chip ${tag === "Main" ? "tag-main" : "tag-extra"}`, tag);
    tagsBox.appendChild(chip);
  }
  if (!(account.tags || []).length && account.role !== "main") {
    tagsBox.appendChild(el("span", "chip", "ไม่มี tag"));
  }
  if (account.has_credentials === false) {
    tagsBox.appendChild(el("span", "chip warn", "ยังไม่มีรหัสผ่านใน vault"));
  }

  const cpu = Math.max(0, Number(account.cpu_percent) || 0);
  setText(refs.cpu, `${Math.round(cpu)}%`);
  refs["cpu-fill"].style.width = `${Math.min(100, cpu)}%`;
  setText(refs.ram, fmtMb(account.memory_mb));
  const viewed = workerOnline && Number(account.viewers) > 0;
  refs.view.textContent = viewed ? `${Math.round(Number(account.view_fps) || state.fps)} fps` : "ปิด";

  const buttons = {};
  for (const button of $$("[data-action]", node)) buttons[button.dataset.action] = button;
  if (buttons.start_account) {
    buttons.start_account.disabled = !workerOnline || ["STARTING", "LOGGING_IN", "ONLINE"].includes(stateValue);
    buttons.start_account.textContent = stateValue === "ERROR" ? "เริ่มใหม่" : "เริ่ม";
  }
  if (buttons.stop_account) buttons.stop_account.disabled = !workerOnline || (!hasProfile && stateValue === "OFFLINE");
  if (buttons.restart_account) buttons.restart_account.disabled = !workerOnline || stateValue === "OFFLINE";
  if (buttons.edit_account) buttons.edit_account.disabled = !workerOnline;
  if (buttons.primary) buttons.primary.setAttribute("aria-pressed", account.id === state.primaryId ? "true" : "false");
  if (buttons.enlarge) {
    buttons.enlarge.setAttribute("aria-pressed", state.enlargedId === account.id ? "true" : "false");
    buttons.enlarge.title = state.enlargedId === account.id ? "ย่อกลับเป็นหลายจอ (Esc)" : "ขยายหน้าจอนี้ (ดับเบิลคลิกก็ได้)";
  }
  refs["offline-veil"].hidden = workerOnline;
  refs["live-pill"].hidden = !(viewed && card.hasFrame);
  updatePlaceholder(card, account);
}

function refreshFocusClasses() {
  for (const [id, item] of state.sidebarItems) item.classList.toggle("selected", id === state.focusedId);
  for (const [id, card] of state.cards) {
    card.node.classList.toggle("focused", id === state.focusedId);
    card.node.classList.toggle("is-primary", id === state.primaryId);
    const primaryButton = $("[data-action='primary']", card.node);
    if (primaryButton) primaryButton.setAttribute("aria-pressed", id === state.primaryId ? "true" : "false");
  }
}

function refreshFocusedLabel() {
  const label = $("#focused-label");
  if (!label) return;
  const account = state.accounts.get(state.focusedId);
  const select = $("#target-select");
  const targetLabel = select && select.selectedOptions[0] ? select.selectedOptions[0].textContent : "—";
  label.textContent = account
    ? `โฟกัส: ${account.name || account.id} · เป้าหมาย: ${targetLabel}`
    : "โฟกัส: — · ยังไม่มีบัญชี";
}

function focusAccount(accountId, { scroll = false } = {}) {
  if (!state.accounts.has(accountId)) return;
  const changed = state.focusedId !== accountId;
  state.focusedId = accountId;
  sessionStorage.setItem(FOCUS_KEY, accountId);
  if (changed) {
    refreshFocusClasses();
    refreshTargetOptions();
    refreshFocusedLabel();
    for (const account of state.accounts.values()) {
      const card = state.cards.get(account.id);
      if (card) updatePlaceholder(card, account);
    }
  }
  if (scroll) {
    const card = state.cards.get(accountId);
    if (card) card.node.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
  }
}

function cycleFocus(delta) {
  const accounts = Array.from(state.accounts.values());
  if (!accounts.length) return;
  const index = accounts.findIndex((account) => account.id === state.focusedId);
  const nextIndex = ((index < 0 ? 0 : index) + delta + accounts.length) % accounts.length;
  focusAccount(accounts[nextIndex].id, { scroll: true });
}

function focusByIndex(index) {
  const accounts = Array.from(state.accounts.values());
  if (index < 0 || index >= accounts.length) return;
  focusAccount(accounts[index].id, { scroll: true });
}

function refreshCollapseButton() {
  const button = $("#btn-collapse");
  if (button) button.hidden = !state.enlargedId;
}

function setEnlarged(accountId) {
  if (accountId && !state.accounts.has(accountId)) return;
  state.enlargedId = accountId || null;
  refreshCollapseButton();
  if (state.enlargedId) focusAccount(state.enlargedId);
  reconcileStage(Array.from(state.accounts.values()));
  refreshFocusClasses();
  window.requestAnimationFrame(syncViews);
}

function applyLayout(layout) {
  state.layout = layout === "flex" ? "flex" : "grid";
  localStorage.setItem("nightcamp.layout", state.layout);
  for (const button of $$(".segmented [data-layout]")) {
    const active = button.dataset.layout === state.layout;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  }
  if (state.enlargedId) {
    state.enlargedId = null;
    refreshCollapseButton();
  }
  reconcileStage(Array.from(state.accounts.values()));
  refreshFocusClasses();
  window.requestAnimationFrame(syncViews);
}

async function handleCardAction(accountId, action) {
  if (action === "edit_account") {
    openAccountDialog(accountId);
    return;
  }
  if (action === "primary") {
    state.primaryId = accountId;
    localStorage.setItem("nightcamp.primary", accountId);
    reconcileStage(Array.from(state.accounts.values()));
    refreshFocusClasses();
    window.requestAnimationFrame(syncViews);
    return;
  }
  if (action === "enlarge") {
    focusAccount(accountId);
    setEnlarged(state.enlargedId === accountId ? null : accountId);
    return;
  }
  if (["start_account", "stop_account", "restart_account"].includes(action)) {
    const response = await fireCommand(action, { accountId });
    if (response?.ok) window.setTimeout(requestSnapshot, 220);
  }
}

/* ------------------------------------------------------------------ broadcast targets & quick controls */

function refreshTargetOptions() {
  const select = $("#target-select");
  if (!select) return;
  const previous = select.value;
  const accounts = Array.from(state.accounts.values());
  const options = [];
  const focused = state.accounts.get(state.focusedId);
  options.push(["focused", focused ? `เฉพาะโฟกัส — ${focused.name || focused.id}` : "เฉพาะโฟกัส — ยังไม่ได้เลือก"]);
  options.push(["all_online", "ทุกบัญชีที่ออนไลน์ (All)"]);
  options.push(["all_visible", "ทุกการ์ดที่มองเห็น"]);
  const tags = Array.from(new Set(accounts.flatMap((account) => account.tags || []))).sort((a, b) => a.localeCompare(b, "th"));
  for (const tag of tags) options.push([`tag:${tag}`, `กลุ่ม: ${tag}`]);
  for (const account of accounts) options.push([`account:${account.id}`, `บัญชี: ${account.name || account.id}`]);
  const signature = options.map(([value, label]) => `${value}|${label}`).join("\n");
  if (select.dataset.signature === signature) return;
  select.replaceChildren();
  for (const [value, label] of options) {
    const option = el("option", "", label);
    option.value = value;
    select.appendChild(option);
  }
  if (options.some(([value]) => value === previous)) select.value = previous;
  else select.value = "focused";
  select.dataset.signature = signature;
}

function currentTargetSpec() {
  const select = $("#target-select");
  const value = select ? select.value : "focused";
  if (!value) return null;
  if (value === "focused") {
    if (!state.focusedId || !state.accounts.has(state.focusedId)) return null;
    return { type: "focused", account_id: state.focusedId };
  }
  if (value === "all_online" || value === "all_visible") return { type: value };
  if (value.startsWith("tag:")) return { type: "tag", tag: value.slice(4) };
  if (value.startsWith("account:")) {
    const accountId = value.slice(8);
    if (!state.accounts.has(accountId)) return null;
    return { type: "account", account_id: accountId };
  }
  return null;
}

function setBroadcastStatus(text, status = "") {
  const node = $("#broadcast-status");
  if (!node) return;
  node.textContent = text;
  if (status) node.dataset.state = status;
  else delete node.dataset.state;
}

async function sendBroadcast(payload, label = null) {
  const target = currentTargetSpec();
  if (!target) {
    toast("ยังไม่มีบัญชีเป้าหมาย — เพิ่ม/เริ่มบัญชีก่อน หรือเลือกเป้าหมายใหม่", "error");
    return null;
  }
  setBroadcastStatus(`กำลังส่ง${label ? ` ${label}` : ""}…`);
  const response = await fireCommand("broadcast", { payload: { ...payload, target } });
  if (response?.ok) {
    const count = response.data?.target_count ?? response.data?.queued ?? 0;
    setBroadcastStatus(`ส่ง${label ? ` ${label}` : ""} → ${count} บัญชี · รอผล`); 
  } else if (response) {
    setBroadcastStatus("ส่ง input ไม่สำเร็จ", "error");
  }
  return response;
}

async function sendKey(key, modifiers = []) {
  return sendBroadcast({ kind: "key", key, modifiers, hold_ms: key === "Shift" ? 120 : 80 }, key);
}

function handleBroadcastEvent(data) {
  if (!data || typeof data !== "object") return;
  state.lastBroadcast = data;
  const total = Number(data.total) || 0;
  const ok = Number(data.ok_count) || 0;
  const bad = Number(data.error_count) || 0;
  const label = data.label || data.kind || "input";
  const jobId = data.job_id !== undefined && data.job_id !== null ? `#${data.job_id} ` : "";
  const statusText = `${jobId}${label} → สำเร็จ ${ok}/${total}${bad ? ` · พลาด ${bad}` : ""}`;
  setBroadcastStatus(statusText, bad ? "warn" : "ok");
  if (bad) {
    const first = Array.isArray(data.results) ? data.results.find((item) => !item.ok) : null;
    toast(`ส่ง ${label} ไม่สำเร็จ ${bad} บัญชี${first ? `: ${first.account_id} — ${first.error || ""}` : ""}`, "error");
  }
  if (state.activeTab === "activity" && !state.logsLoaded) ensureLogs();
}

function renderQuickKeys() {
  const box = $("#quick-keys");
  if (!box) return;
  box.replaceChildren();
  const labels = { Space: "SPACE", Shift: "SHIFT", Tab: "TAB" };
  for (const key of QUICK_KEYS) {
    const button = el("button", `quick-btn quick-key-btn key-${key.toLowerCase()}`, labels[key] || key);
    button.type = "button";
    button.dataset.sendKey = key;
    button.title = `ส่งคีย์ ${key} ไปยังเป้าหมายที่เลือก (ผู้ใช้กดเอง)`;
    button.addEventListener("click", () => {
      void sendKey(key);
      button.blur();
    });
    box.appendChild(button);
  }
}

function refreshQuickMacros() {
  const macros = state.snapshot?.quick_macros || [];
  const signature = JSON.stringify(macros.map((macro) => [macro.id, macro.label, macro.hotkey || ""]));
  if (signature === state.quickMacroSig) return;
  state.quickMacroSig = signature;
  const box = $("#quick-macros");
  if (!box) return;
  box.replaceChildren();
  if (!macros.length) {
    box.appendChild(el("span", "quick-macro-empty", "ยังไม่มี quick macro — เพิ่มใน config/macros.yaml"));
    return;
  }
  for (const macro of macros) {
    const button = el("button", "quick-btn quick-macro-btn");
    button.type = "button";
    button.dataset.macroId = macro.id;
    button.title = macro.description || macro.label;
    button.appendChild(el("span", "", macro.label));
    if (macro.hotkey) button.appendChild(el("kbd", "", macro.hotkey));
    button.addEventListener("click", () => {
      void sendBroadcast({ kind: "macro", macro_id: macro.id }, macro.label);
      button.blur();
    });
    box.appendChild(button);
  }
}

function normalizeHotkeyToken(token) {
  const lower = token.trim().toLowerCase();
  if (lower === "space" || lower === "spacebar") return " ";
  if (lower === "esc") return "Escape";
  if (/^f\d{1,2}$/.test(lower)) return lower.toUpperCase();
  if (lower.length === 1) return lower.toUpperCase();
  if (lower === "tab") return "Tab";
  if (lower === "enter" || lower === "return") return "Enter";
  return token.trim();
}

function macroForEvent(event) {
  const macros = state.snapshot?.quick_macros || [];
  const eventKey = event.key.length === 1 ? event.key.toUpperCase() : event.key;
  for (const macro of macros) {
    if (!macro.hotkey) continue;
    const parts = macro.hotkey.split("+").map((part) => part.trim()).filter(Boolean);
    if (!parts.length) continue;
    const keyToken = normalizeHotkeyToken(parts[parts.length - 1]);
    const mods = parts.slice(0, -1).map((part) => part.toLowerCase());
    const wantCtrl = mods.includes("ctrl") || mods.includes("control");
    const wantAlt = mods.includes("alt");
    const wantShift = mods.includes("shift");
    const wantMeta = mods.includes("meta") || mods.includes("cmd");
    if (event.ctrlKey !== wantCtrl || event.altKey !== wantAlt || event.shiftKey !== wantShift || event.metaKey !== wantMeta) continue;
    if (eventKey === keyToken) return macro;
  }
  return null;
}

function keyFromEvent(event) {
  const raw = event.key;
  if (raw === " " || raw === "Spacebar") return "Space";
  if (raw === "Tab") return "Tab";
  if (raw === "Shift") return "Shift";
  if (raw.length === 1) {
    const upper = raw.toUpperCase();
    return CAPTURE_KEYS.has(upper) ? upper : null;
  }
  return null;
}

function handleGlobalKeydown(event) {
  if (event.defaultPrevented) return;
  if (document.querySelector("dialog[open]")) return;
  const target = event.target instanceof Element ? event.target : null;
  if (target && target.closest("input, select, textarea, [contenteditable='true']")) return;

  // Alt+1..9 focus a tile, Alt+Q/Alt+E cycle previous/next.
  if (event.altKey && !event.ctrlKey && !event.metaKey) {
    if (/^[1-9]$/.test(event.key)) {
      event.preventDefault();
      focusByIndex(Number(event.key) - 1);
      return;
    }
    const lower = event.key.toLowerCase();
    if (lower === "q") { event.preventDefault(); cycleFocus(-1); return; }
    if (lower === "e") { event.preventDefault(); cycleFocus(1); return; }
  }

  const macro = macroForEvent(event);
  if (macro) {
    event.preventDefault();
    void sendBroadcast({ kind: "macro", macro_id: macro.id }, macro.label);
    return;
  }
  if (!event.altKey && !event.ctrlKey && !event.metaKey && event.key === "Escape") {
    if (state.enlargedId) {
      event.preventDefault();
      setEnlarged(null);
    }
    return;
  }
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (target && target.closest("button, a, [role='button']") && (event.key === " " || event.key === "Enter")) return;
  if (!state.captureEnabled) return;
  const key = keyFromEvent(event);
  if (key === null) return;
  event.preventDefault();
  void sendKey(key);
}

/* ------------------------------------------------------------------ on-demand live view */

function syncViews() {
  const stageVisible = state.liveEnabled && !document.hidden && !!state.snapshot && state.wsAuthed;
  const wanted = new Map();
  if (stageVisible) {
    const candidateIds = state.enlargedId ? new Set([state.enlargedId]) : state.visibleIds;
    for (const id of candidateIds) {
      const account = state.accounts.get(id);
      if (!account || account.worker_online === false || account.lifecycle === "offline") continue;
      wanted.set(id, state.fps);
    }
  }
  for (const id of Array.from(state.desiredViews.keys())) {
    if (!wanted.has(id)) {
      state.desiredViews.delete(id);
      sendSocket({ type: "view", account_id: id, enabled: false, fps: 0 });
      clearFrame(id, true);
    }
  }
  for (const [id, fps] of wanted) {
    if (state.desiredViews.get(id) === fps) continue;
    if (sendSocket({ type: "view", account_id: id, enabled: true, fps })) {
      state.desiredViews.set(id, fps);
      const account = state.accounts.get(id);
      const card = state.cards.get(id);
      if (account && card) updatePlaceholder(card, account);
    }
  }
  if (!stageVisible) {
    for (const id of state.cards.keys()) clearFrame(id, true);
  }
}

function clearFrame(accountId, refreshPlaceholder = true) {
  const card = state.cards.get(accountId);
  if (!card) return;
  if (card.frameUrl) {
    URL.revokeObjectURL(card.frameUrl);
    card.frameUrl = null;
  }
  const image = card.refs.frame;
  image.onload = null;
  image.onerror = null;
  image.hidden = true;
  image.removeAttribute("src");
  card.hasFrame = false;
  card.node.classList.remove("has-frame");
  card.refs["live-pill"].hidden = true;
  if (refreshPlaceholder) {
    const account = state.accounts.get(accountId);
    if (account) updatePlaceholder(card, account);
  }
}

function handleBinaryFrame(buffer) {
  if (!buffer || buffer.byteLength < 5) return;
  let header;
  let body;
  try {
    const view = new DataView(buffer);
    const headerLength = view.getUint32(0, false);
    if (headerLength <= 0 || 4 + headerLength > buffer.byteLength) return;
    header = JSON.parse(new TextDecoder("utf-8").decode(new Uint8Array(buffer, 4, headerLength)));
    if (!header || header.t !== "frame" || typeof header.account_id !== "string") return;
    body = new Uint8Array(buffer, 4 + headerLength);
  } catch (_) {
    return;
  }
  const card = state.cards.get(header.account_id);
  const account = state.accounts.get(header.account_id);
  if (!card || !account) return;
  const type = header.format === "webp" ? "image/webp" : "image/jpeg";
  const url = URL.createObjectURL(new Blob([body], { type }));
  const oldUrl = card.frameUrl;
  const image = card.refs.frame;
  card.frameUrl = url;
  card.hasFrame = true;
  image.onerror = () => {
    if (card.frameUrl === url) {
      URL.revokeObjectURL(url);
      card.frameUrl = null;
      card.hasFrame = false;
      image.hidden = true;
      card.node.classList.remove("has-frame");
      const current = state.accounts.get(header.account_id);
      if (current) updatePlaceholder(card, current);
    }
  };
  image.src = url;
  image.hidden = false;
  card.node.classList.add("has-frame");
  card.refs["live-pill"].hidden = !(account.worker_online !== false && Number(account.viewers) > 0);
  if (oldUrl) URL.revokeObjectURL(oldUrl);
}

/* ------------------------------------------------------------------ activity log */

function logIdentity(entry) {
  if (entry && entry.id !== undefined && entry.id !== null) return `id:${entry.id}`;
  return [entry?.ts, entry?.level, entry?.source, entry?.message].join("|");
}

function compareLogs(a, b) {
  const ta = Date.parse(a?.ts || "") || 0;
  const tb = Date.parse(b?.ts || "") || 0;
  if (ta !== tb) return ta - tb;
  return (Number(a?.id) || 0) - (Number(b?.id) || 0);
}

function buildLogRow(entry) {
  const level = String(entry.level || "INFO").toUpperCase();
  const row = el("div", `log-row level-${level}`);
  row.appendChild(el("span", "log-time", fmtTime(entry.ts)));
  row.appendChild(el("span", `log-level ${level}`, level));
  const source = entry.account_id ? `${entry.account_id} · ${entry.source || "worker"}` : (entry.source || "system");
  row.appendChild(el("span", "log-source", source));
  row.appendChild(el("span", "log-message", entry.message || ""));
  return row;
}

function resetLogsCache() {
  state.logs = [];
  state.logIds = new Set();
  state.logsLoaded = false;
  state.logsLoading = false;
  renderLogs();
}

function renderLogs() {
  const consoleBox = $("#activity-console");
  if (!consoleBox) return;
  const hadFocus = document.activeElement === consoleBox;
  const nearBottom = consoleBox.scrollHeight - consoleBox.scrollTop - consoleBox.clientHeight < 70;
  consoleBox.replaceChildren();
  if (!state.logs.length) {
    if (state.logsLoading) consoleBox.appendChild(el("div", "empty-note", "กำลังโหลดกิจกรรม…"));
    else if (!state.logsLoaded) consoleBox.appendChild(el("div", "empty-note", "กำลังเตรียมกิจกรรม…"));
    else consoleBox.appendChild(el("div", "empty-note", EMPTY_ACTIVITY_NOTE));
    return;
  }
  const fragment = document.createDocumentFragment();
  for (const entry of state.logs.slice(-500)) fragment.appendChild(buildLogRow(entry));
  consoleBox.appendChild(fragment);
  if (nearBottom || state.logs.length < 3) consoleBox.scrollTop = consoleBox.scrollHeight;
  if (hadFocus) consoleBox.focus({ preventScroll: true });
}

function addLogEntry(entry, { silent = false } = {}) {
  if (!entry || typeof entry !== "object") return false;
  const identity = logIdentity(entry);
  if (state.logIds.has(identity)) return false;
  state.logIds.add(identity);
  state.logs.push(entry);
  state.logs.sort(compareLogs);
  if (state.logs.length > 500) {
    const overflow = state.logs.splice(0, state.logs.length - 500);
    for (const removed of overflow) state.logIds.delete(logIdentity(removed));
  }
  if (!silent && state.activeTab === "activity") {
    const consoleBox = $("#activity-console");
    if (consoleBox) {
      const nearBottom = consoleBox.scrollHeight - consoleBox.scrollTop - consoleBox.clientHeight < 70;
      if ($(".empty-note", consoleBox)) consoleBox.replaceChildren();
      consoleBox.appendChild(buildLogRow(entry));
      while (consoleBox.children.length > 500) consoleBox.firstElementChild.remove();
      if (nearBottom || consoleBox.children.length <= 2) consoleBox.scrollTop = consoleBox.scrollHeight;
    }
  }
  return true;
}

async function ensureLogs(force = false) {
  if (!state.token) return;
  if (!force && (state.logsLoaded || state.logsLoading)) return;
  state.logsLoading = true;
  if (!state.logsLoaded) renderLogs();
  try {
    const entries = await apiFetch("/api/logs?limit=300");
    if (Array.isArray(entries)) for (const entry of entries) addLogEntry(entry, { silent: true });
    state.logsLoaded = true;
  } catch (error) {
    if (error.status === 401) invalidateSession("Token ไม่ถูกต้องหรือหมดสิทธิ์");
    else if (state.activeTab === "activity") toast(`โหลดกิจกรรมไม่สำเร็จ: ${error.message}`, "error");
  } finally {
    state.logsLoading = false;
    renderLogs();
  }
}

function clearActivityView() {
  state.logs = [];
  state.logIds = new Set();
  state.logsLoaded = true;
  state.logsLoading = false;
  renderLogs();
  toast("ล้างมุมมองกิจกรรมของแท็บนี้แล้ว (ประวัติบน Worker/Hub ยังอยู่)", "info");
}

/* ------------------------------------------------------------------ inspector tabs / workers */

function switchTab(tab) {
  if (!["activity", "workers"].includes(tab)) return;
  state.activeTab = tab;
  for (const button of $$(".tab-btn")) {
    const active = button.dataset.tab === tab;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
  }
  $("#panel-activity").hidden = tab !== "activity";
  $("#panel-workers").hidden = tab !== "workers";
  refreshInspectorVisibility();
}

function refreshInspectorVisibility() {
  if (state.activeTab === "activity") renderLogs();
  else renderWorkersTab();
}

function renderWorkersTab() {
  const list = $("#workers-list");
  if (!list) return;
  list.replaceChildren();
  const workers = state.snapshot?.workers || [];
  if (state.snapshot?.mode !== "hub") {
    list.appendChild(el("div", "empty-note", "โหมดนี้ทำงานเป็น Worker เดี่ยว — ไม่มี worker เครื่องอื่นให้จัดการในหน้านี้"));
    return;
  }
  if (workers.length === 0) {
    list.appendChild(el("div", "empty-note", "ยังไม่มี Worker เชื่อมต่อ — ตรวจ pairing token, firewall TCP และ Wi-Fi/LAN เดียวกัน"));
    return;
  }
  for (const worker of workers) list.appendChild(buildWorkerCard(worker));
}

function buildWorkerCard(worker) {
  const card = el("article", "worker-card");
  const head = el("div", "worker-head");
  const title = el("div", "worker-title");
  title.appendChild(el("h3", "worker-name", worker.name || worker.worker_id));
  title.appendChild(el("p", "worker-id", worker.worker_id));
  head.append(title, el("span", `worker-state${worker.online ? "" : " offline"}`, worker.online ? "ออนไลน์" : "ออฟไลน์"));
  card.appendChild(head);
  const meta = el("div", "worker-meta");
  for (const [label, value] of [
    ["VERSION", worker.version || "—"],
    ["HOST", worker.hostname || "—"],
    ["ACCOUNTS", String(worker.account_count ?? "—")],
    ["LAST SEEN", fmtDateTime(worker.last_seen)],
  ]) {
    const item = el("div");
    item.append(el("span", "", label), el("strong", "", value));
    meta.appendChild(item);
  }
  card.appendChild(meta);
  if (worker.platform) card.appendChild(el("p", "worker-platform", worker.platform));
  if (Array.isArray(worker.conflicts) && worker.conflicts.length) {
    card.appendChild(el("p", "worker-conflict", `account id ซ้ำ: ${worker.conflicts.join(", ")} — แก้ accounts.yaml ให้ไม่ซ้ำกัน`));
  }
  const updateBox = el("div", "worker-update");
  const info = worker.update || null;
  let message = "Updater ปิดอยู่ (ยังไม่ตั้ง manifest_url)";
  if (info) {
    if (info.available) {
      message = `มีอัปเดต v${info.latest_version}${info.downloaded ? " — ดาวน์โหลดและตรวจแล้ว" : ""}${info.notes ? `: ${info.notes}` : ""}`;
    } else if (info.state === "error") {
      message = `ตรวจอัปเดตไม่สำเร็จ: ${info.error || "unknown error"}`;
    } else if (info.configured) {
      message = `อัปเดตล่าสุด (v${info.current_version || worker.version || "?"})`;
    }
  }
  updateBox.appendChild(el("p", "", message));
  const actions = el("div", "inline-actions");
  const canCommand = worker.online !== false;
  const appendButton = (kind, label, className) => {
    const button = el("button", `btn small ${className}`, label);
    button.type = "button";
    button.disabled = !canCommand;
    button.addEventListener("click", () => { void runWorkerCommand(worker.worker_id, kind, button); });
    actions.appendChild(button);
  };
  if (info) {
    appendButton("check_update", "ตรวจอีกครั้ง", "ghost");
    if (info.available && !info.downloaded) appendButton("download_update", "ดาวน์โหลด", "primary");
    if (info.available && info.downloaded) appendButton("apply_update", "ติดตั้ง & รีสตาร์ต", "accent");
  } else {
    appendButton("check_update", "ตรวจอัปเดต", "ghost");
  }
  updateBox.appendChild(actions);
  card.appendChild(updateBox);
  return card;
}

async function runWorkerCommand(workerId, action, button) {
  if (action === "apply_update") {
    const confirmed = window.confirm("ติดตั้งอัปเดตบน Worker เครื่องนี้และรีสตาร์ต Worker?\n\nบัญชีบนเครื่องนั้นจะออฟไลน์ชั่วครู่ระหว่างรีสตาร์ต");
    if (!confirmed) return;
  }
  if (button) button.disabled = true;
  const response = await fireCommand(action, { workerId });
  if (button) button.disabled = false;
  if (response?.ok) {
    if (action === "apply_update") toast("Worker กำลังติดตั้งอัปเดตและรีสตาร์ต…", "success");
    else if (action === "download_update") toast("Worker ดาวน์โหลดและตรวจ SHA-256 แล้ว", "success");
    window.setTimeout(requestSnapshot, 600);
  }
}

/* ------------------------------------------------------------------ account dialog / CSV / YAML reload */

function showFormError(message) {
  const box = $("#account-form-error");
  box.hidden = !message;
  box.textContent = message || "";
}

function workerDisplayOptions() {
  return (state.snapshot?.workers || []).filter((worker) => worker.online !== false);
}

function openAccountDialog(accountId = null) {
  const existing = accountId ? state.accounts.get(accountId) : null;
  state.editingAccountId = existing ? existing.id : null;
  $("#account-dialog-title").textContent = existing ? `แก้ไขบัญชี ${existing.id}` : "เพิ่มบัญชี";
  showFormError("");
  $("#account-original-id").value = existing ? existing.id : "";
  $("#account-id").value = existing ? existing.id : "";
  $("#account-id").readOnly = !!existing;
  $("#account-name").value = existing ? (existing.name || "") : "";
  $("#account-username").value = existing ? (existing.username || "") : "";
  $("#account-password").value = "";
  $("#account-password").placeholder = existing ? "เว้นว่าง = ใช้รหัสผ่านเดิมใน vault" : "รหัสผ่านจะถูกเก็บเข้ารหัสใน vault";
  $("#account-tags").value = existing ? (existing.tags || []).join(", ") : "";
  $("#account-role").value = existing ? (existing.role || "alt") : "alt";
  $("#account-game-url").value = existing ? (existing.game_url || "") : "";
  $("#account-enabled").checked = existing ? existing.enabled !== false : true;
  $("#account-start-after").checked = false;
  $("#account-start-label").hidden = !!existing;
  $("#account-delete").hidden = !existing;

  const workerField = $("#account-worker-field");
  const workerSelect = $("#account-worker");
  if (state.snapshot?.mode === "hub" && !existing) {
    const online = workerDisplayOptions();
    workerSelect.replaceChildren();
    for (const worker of online) {
      const option = el("option", "", `${worker.name || worker.worker_id}${worker.online ? "" : " (ออฟไลน์)"}`);
      option.value = worker.worker_id;
      workerSelect.appendChild(option);
    }
    workerField.hidden = false;
    if (!online.length) showFormError("ยังไม่มี Worker ออนไลน์ — เปิด Worker เครื่องเกมก่อนเพิ่มบัญชี");
  } else {
    workerField.hidden = true;
  }
  const dialog = $("#account-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  window.setTimeout(() => $("#account-name").focus(), 30);
}

function closeAccountDialog() {
  const dialog = $("#account-dialog");
  if (typeof dialog.close === "function" && dialog.open) dialog.close();
  else dialog.removeAttribute("open");
  state.editingAccountId = null;
}

function parseTagInput(raw) {
  return Array.from(new Set(String(raw || "").split(/[,|;]/).map((part) => part.trim()).filter(Boolean)));
}

async function saveAccountFromDialog(event) {
  event.preventDefault();
  showFormError("");
  const existingId = state.editingAccountId;
  const editing = !!existingId;
  const accountId = editing ? existingId : $("#account-id").value.trim();
  const displayName = $("#account-name").value.trim();
  const username = $("#account-username").value.trim();
  const password = $("#account-password").value;
  const tags = parseTagInput($("#account-tags").value);
  const role = $("#account-role").value;
  const gameUrl = $("#account-game-url").value.trim();
  const enabled = $("#account-enabled").checked;
  const startAfter = !editing && $("#account-start-after").checked;
  if (!editing && !/^[A-Za-z0-9_-]{1,32}$/.test(accountId)) {
    showFormError("Account ID ต้องเป็น A-Z a-z 0-9 _ - ยาว 1-32 ตัวอักษร");
    return;
  }
  if (!username) { showFormError("ต้องระบุ Username"); return; }
  if (!editing && state.accounts.has(accountId)) { showFormError(`มีบัญชี id ${accountId} อยู่แล้ว`); return; }

  let workerId = null;
  if (state.snapshot?.mode === "hub") {
    if (editing) {
      const existing = state.accounts.get(existingId);
      workerId = existing?.worker_id || null;
    } else {
      workerId = $("#account-worker").value || null;
      if (!workerId) { showFormError("ยังไม่มี Worker ออนไลน์ให้เพิ่มบัญชี"); return; }
    }
  }
  const payload = { display_name: displayName, username, tags, role, enabled, game_url: gameUrl || null };
  if (password) payload.password = password;
  let action;
  if (editing) {
    action = "update_account";
  } else {
    action = "add_account";
    payload.id = accountId;
    payload.start = startAfter;
  }
  const saveButton = $("#account-save");
  saveButton.disabled = true;
  const response = await fireCommand(action, {
    accountId: editing ? existingId : null,
    workerId,
    payload,
    silent: true,
  });
  saveButton.disabled = false;
  if (!response?.ok) {
    showFormError(response?.error || "บันทึกไม่สำเร็จ");
    return;
  }
  closeAccountDialog();
  toast(editing ? `อัปเดตบัญชี ${existingId} แล้ว` : `เพิ่มบัญชี ${accountId} แล้ว${startAfter ? " — เริ่มเปิดในคิว" : ""}`, "success");
  window.setTimeout(requestSnapshot, 200);
}

async function deleteEditingAccount() {
  const accountId = state.editingAccountId;
  if (!accountId) return;
  const confirmed = window.confirm(`ลบบัญชี ${accountId}?\n\nบราวเซอร์ของบัญชีจะถูกปิด และ credential ใน vault จะถูกลบหากไม่มีบัญชีอื่นใช้ร่วมกัน`);
  if (!confirmed) return;
  const account = state.accounts.get(accountId);
  const response = await fireCommand("delete_account", { accountId, workerId: account?.worker_id || null });
  if (response?.ok) {
    closeAccountDialog();
    toast(`ลบบัญชี ${accountId} แล้ว`, "success");
    window.setTimeout(requestSnapshot, 200);
  }
}

async function handleCsvFile(event) {
  const file = event.target.files && event.target.files[0];
  const input = event.target;
  if (!file) return;
  try {
    const text = await file.text();
    let workerId = null;
    if (state.snapshot?.mode === "hub") {
      const online = workerDisplayOptions();
      if (!online.length) { toast("ยังไม่มี Worker ออนไลน์สำหรับนำเข้า CSV", "error"); return; }
      const target = online[0];
      if (!window.confirm(`นำเข้าบัญชีจาก ${file.name} ไปยัง Worker: ${target.name || target.worker_id}?`)) return;
      workerId = target.worker_id;
    }
    const response = await fireCommand("import_accounts_csv", { workerId, payload: { csv: text } });
    if (response?.ok) {
      const data = response.data || {};
      toast(`CSV: เพิ่ม ${data.imported ?? 0}, อัปเดต ${data.updated ?? 0}, ข้าม ${data.skipped ?? 0}, credential ${data.credentials_saved ?? 0}`, (data.skipped || data.errors?.length) ? "warning" : "success");
      if (Array.isArray(data.errors) && data.errors.length) toast(data.errors.slice(0, 3).join(" | "), "error");
      window.setTimeout(requestSnapshot, 250);
    }
  } catch (error) {
    toast(`อ่านไฟล์ CSV ไม่สำเร็จ: ${error.message || error}`, "error");
  } finally {
    input.value = "";
  }
}

async function handleReloadYaml() {
  const response = await fireCommand("reload_accounts", { workerId: null, payload: {} });
  if (response?.ok) {
    const data = response.data || {};
    if (Array.isArray(data.workers)) {
      toast(`โหลด accounts.yaml ใหม่จาก ${data.workers.length} worker แล้ว`, "success");
    } else {
      toast(`โหลด accounts.yaml ใหม่: +${data.added ?? 0} / ~${data.updated ?? 0} / -${data.removed ?? 0}`, "success");
    }
    window.setTimeout(requestSnapshot, 250);
  }
}

/* ------------------------------------------------------------------ event binding and startup */

function bindEvents() {
  $("#auth-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const token = $("#token-input").value.trim();
    if (!token) {
      $("#auth-error").hidden = false;
      $("#auth-error").textContent = "กรุณาวาง API token";
      return;
    }
    setAuthLoading(true);
    state.token = token;
    try {
      state.authMeta = await apiFetch("/api/auth/verify");
      sessionStorage.setItem(TOKEN_KEY, token);
      await startDashboard();
    } catch (error) {
      state.token = "";
      sessionStorage.removeItem(TOKEN_KEY);
      showAuth(error.status === 401 ? "Token ไม่ถูกต้องหรือหมดสิทธิ์" : error.message);
    } finally {
      setAuthLoading(false);
    }
  });

  for (const button of $$(".segmented [data-layout]")) button.addEventListener("click", () => applyLayout(button.dataset.layout));
  $("#live-toggle").addEventListener("change", (event) => {
    state.liveEnabled = event.target.checked;
    localStorage.setItem("nightcamp.live", state.liveEnabled ? "1" : "0");
    syncViews();
    for (const account of state.accounts.values()) {
      const card = state.cards.get(account.id);
      if (card) updatePlaceholder(card, account);
    }
  });
  $("#fps-select").addEventListener("change", (event) => {
    state.fps = clamp(Number(event.target.value) || 5, 2, Number(state.snapshot?.limits?.max_view_fps) || 10);
    localStorage.setItem("nightcamp.fps", String(state.fps));
    syncViews();
  });
  $("#capture-keys").addEventListener("change", (event) => {
    state.captureEnabled = event.target.checked;
    localStorage.setItem("nightcamp.capture", state.captureEnabled ? "1" : "0");
  });
  $("#target-select").addEventListener("change", refreshFocusedLabel);
  $("#btn-refresh").addEventListener("click", () => { void requestSnapshot(); });
  $("#btn-logout").addEventListener("click", () => {
    stopSocket();
    sessionStorage.removeItem(TOKEN_KEY);
    state.token = "";
    window.location.hash = "";
    window.location.reload();
  });
  $("#btn-collapse").addEventListener("click", () => setEnlarged(null));

  $("#btn-add-account").addEventListener("click", () => openAccountDialog(null));
  $("#btn-import-csv").addEventListener("click", () => $("#csv-file").click());
  $("#csv-file").addEventListener("change", (event) => { void handleCsvFile(event); });
  $("#btn-reload-yaml").addEventListener("click", () => { void handleReloadYaml(); });
  $("#account-form").addEventListener("submit", (event) => { void saveAccountFromDialog(event); });
  $("#account-cancel").addEventListener("click", closeAccountDialog);
  $("#account-cancel-x").addEventListener("click", closeAccountDialog);
  $("#account-delete").addEventListener("click", () => { void deleteEditingAccount(); });
  $("#account-dialog").addEventListener("close", () => { state.editingAccountId = null; });
  $("#account-dialog").addEventListener("click", (event) => {
    // Click on the backdrop closes the modal.
    const dialog = $("#account-dialog");
    if (event.target === dialog) closeAccountDialog();
  });

  for (const button of $$(".tab-btn")) button.addEventListener("click", () => switchTab(button.dataset.tab));
  $("#btn-clear-activity").addEventListener("click", clearActivityView);
  $("#update-download").addEventListener("click", () => { void runBannerUpdate("download"); });
  $("#update-apply").addEventListener("click", () => { void runBannerUpdate("apply"); });
  $("#update-dismiss").addEventListener("click", () => {
    state.updateDismissed = state.snapshot?.update?.latest_version || "";
    if (state.updateDismissed) sessionStorage.setItem("nightcamp.updateDismissed", state.updateDismissed);
    refreshUpdateStrip();
  });

  document.addEventListener("keydown", handleGlobalKeydown);
  document.addEventListener("visibilitychange", () => {
    syncViews();
    for (const account of state.accounts.values()) {
      const card = state.cards.get(account.id);
      if (card) updatePlaceholder(card, account);
    }
  });
  window.addEventListener("beforeunload", () => { stopSocket(); });
  window.addEventListener("unhandledrejection", (event) => {
    toast(`เกิดข้อผิดพลาด: ${event.reason?.message || event.reason || "unknown"}`, "error");
  });
}

async function startDashboard() {
  $("#auth-screen").hidden = true;
  $("#app").hidden = false;
  setConnection("connecting");
  connectSocket();
  if (!state.observer) {
    state.observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const id = entry.target.dataset.accountId;
        if (!id) continue;
        if (entry.isIntersecting && entry.intersectionRatio >= 0.08) state.visibleIds.add(id);
        else state.visibleIds.delete(id);
      }
      syncViews();
      for (const account of state.accounts.values()) {
        const card = state.cards.get(account.id);
        if (card) updatePlaceholder(card, account);
      }
    }, { threshold: [0, 0.08, 0.35] });
    for (const card of state.cards.values()) state.observer.observe(card.node);
  }
  try {
    applySnapshot(await apiFetch("/api/snapshot"));
  } catch (error) {
    if (error.status === 401) {
      invalidateSession("Token ไม่ถูกต้องหรือหมดสิทธิ์");
      return;
    }
    toast(error.message, "error");
  }
  window.clearInterval(state.wsPingTimer);
  state.wsPingTimer = window.setInterval(() => {
    if (state.wsAuthed && !document.hidden) sendSocket({ type: "ping" });
  }, 25000);
}

function init() {
  bindEvents();
  renderQuickKeys();
  for (const button of $$(".segmented [data-layout]")) {
    const active = button.dataset.layout === state.layout;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  }
  $("#live-toggle").checked = state.liveEnabled;
  $("#capture-keys").checked = state.captureEnabled;
  const fpsSelect = $("#fps-select");
  if (!Array.from(fpsSelect.options).some((option) => option.value === String(state.fps))) {
    const option = document.createElement("option");
    option.value = String(state.fps);
    option.textContent = String(state.fps);
    fpsSelect.appendChild(option);
  }
  fpsSelect.value = String(state.fps);
  const hash = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token");
  if (hash) {
    state.token = hash;
    sessionStorage.setItem(TOKEN_KEY, hash);
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }
  if (!state.token) {
    showAuth();
    return;
  }
  apiFetch("/api/auth/verify").then(async (meta) => {
    state.authMeta = meta;
    await startDashboard();
  }).catch((error) => {
    state.token = "";
    sessionStorage.removeItem(TOKEN_KEY);
    showAuth(error.status === 401 ? "Token ไม่ถูกต้องหรือหมดอายุ" : error.message);
  });
}

window.addEventListener("DOMContentLoaded", init);
