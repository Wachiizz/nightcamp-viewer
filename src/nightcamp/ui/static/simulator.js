/* Nightcamp Simulator — purely local demo page for calibrating and testing the suite. */
"use strict";

const SESSION_KEY = "nightcamp.simulator.session.v1";
const MAX_LOG_LINES = 12;
const MAX_HP = 100;
const MAX_MP = 100;

const sim = {
  hp: MAX_HP,
  mp: MAX_MP,
  dead: false,
  auto: false,
  tick: null,
  started: false,
};

let ui = null;

function initSimulator() {
  ui = {
    loginView: document.getElementById("login-view"),
    loginForm: document.getElementById("login-form"),
    username: document.getElementById("username"),
    password: document.getElementById("password"),
    loginError: document.getElementById("login-error"),
    game: document.getElementById("game-root"),
    autoBtn: document.getElementById("auto-btn"),
    autoLabel: document.getElementById("auto-label"),
    hpText: document.getElementById("hp-text"),
    mpText: document.getElementById("mp-text"),
    hpBar: document.getElementById("hp-bar"),
    mpBar: document.getElementById("mp-bar"),
    log: document.getElementById("combat-log"),
    dead: document.getElementById("dead-overlay"),
    banner: document.getElementById("scenario-banner"),
  };

  ui.loginForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const username = ui.username.value.trim();
    const password = ui.password.value;
    if (!username || !password) {
      ui.loginError.hidden = false;
      ui.loginError.textContent = "กรุณากรอกชื่อผู้เล่นและรหัสผ่าน (ไม่บังคับค่าใดค่าหนึ่ง)";
      return;
    }
    localStorage.setItem(SESSION_KEY, JSON.stringify({ username, at: Date.now() }));
    showGame();
  });

  ui.autoBtn.addEventListener("click", () => {
    if (sim.dead) return;
    setAuto(!sim.auto, true);
  });

  for (const button of document.querySelectorAll("[data-sim]")) {
    button.addEventListener("click", () => handleSimCommand(button.dataset.sim));
  }
  document.getElementById("sim-reset").addEventListener("click", resetScenario);
  document.addEventListener("keydown", handleKeydown);

  let session = null;
  try { session = JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); } catch (_) { session = null; }
  if (session && session.username) showGame();
  else ui.loginView.hidden = false;
}

function showGame() {
  if (sim.started) return;
  sim.started = true;
  ui.loginView.hidden = true;
  ui.game.hidden = false;
  ui.game.dataset.state = "playing";
  document.body.classList.add("in-game");
  sim.hp = MAX_HP;
  sim.mp = MAX_MP;
  sim.dead = false;
  sim.auto = false;
  setAuto(false, false);
  updateVitals();
  ui.log.replaceChildren();
  addLog("เข้าสู่เขต Nightcamp (SIMULATOR)", "muted");
  addLog("ปาร์ตี้ 2/5 พร้อมสำหรับ AUTO", "muted");
  addLog("AUTO ปิดทำงาน", "muted");
  window.clearInterval(sim.tick);
  sim.tick = window.setInterval(tick, 250);
}

function setAuto(enabled, announce = true) {
  sim.auto = enabled;
  ui.autoBtn.dataset.state = enabled ? "on" : "off";
  ui.autoBtn.setAttribute("aria-pressed", enabled ? "true" : "false");
  ui.autoLabel.textContent = enabled ? "AUTO เปิด" : "AUTO ปิด";
  if (announce) addLog(enabled ? "AUTO เปิดทำงาน" : "AUTO ปิดทำงาน", enabled ? "good" : "muted");
  if (announce) hideBanner();
}

function tick() {
  if (!sim.started || sim.dead) return;
  if (sim.auto) {
    sim.hp = Math.max(0, sim.hp - 1.1 * 0.25);
    sim.mp = Math.max(0, sim.mp - 0.18 * 0.25);
    if (sim.hp <= 0) {
      die();
      return;
    }
    updateVitals();
  }
}

function updateVitals() {
  const hp = Math.max(0, Math.min(MAX_HP, sim.hp));
  const mp = Math.max(0, Math.min(MAX_MP, sim.mp));
  ui.hpText.textContent = `HP ${Math.ceil(hp)}/${MAX_HP}`;
  ui.mpText.textContent = `MP ${Math.floor(mp)}/${MAX_MP}`;
  ui.hpBar.style.width = `${(hp / MAX_HP) * 100}%`;
  ui.mpBar.style.width = `${(mp / MAX_MP) * 100}%`;
}

function addLog(text, tone = "") {
  const line = document.createElement("div");
  line.className = `log-line ${tone}`.trim();
  line.textContent = text;
  ui.log.appendChild(line);
  while (ui.log.children.length > MAX_LOG_LINES) ui.log.firstElementChild.remove();
}

function showBanner(text) {
  ui.banner.textContent = text;
  ui.banner.hidden = false;
}

function hideBanner() {
  ui.banner.hidden = true;
}

function die() {
  if (sim.dead) return;
  sim.dead = true;
  sim.hp = 0;
  sim.auto = false;
  setAuto(false, false);
  hideBanner();
  ui.dead.hidden = false;
  ui.dead.removeAttribute("aria-hidden");
  addLog("ตาย", "danger");
  updateVitals();
  showBanner("ตัวละครตาย — กด 3 หรือส่ง Quick Macro เพื่อฟื้นคืนชีพ");
}

function revive() {
  if (!sim.dead) return;
  sim.dead = false;
  sim.hp = Math.max(70, sim.hp);
  sim.mp = Math.max(45, sim.mp);
  ui.dead.hidden = true;
  addLog("ฟื้นคืนชีพสำเร็จ", "good");
  hideBanner();
  updateVitals();
}

function handleSimCommand(command) {
  if (command === "camp") {
    if (sim.dead) return;
    setAuto(false, false);
    addLog("AUTO กลับค่ายแล้ว", "warn");
    showBanner("ถึงค่ายแล้ว — รอ 'AUTO พร้อมออกจากค่ายแล้ว'");
    return;
  }
  if (command === "leave") {
    if (sim.dead) return;
    addLog("AUTO พร้อมออกจากค่ายแล้ว", "good");
    hideBanner();
    return;
  }
  if (command === "death") {
    sim.hp = 0;
    die();
    return;
  }
  if (command === "expire") {
    localStorage.removeItem(SESSION_KEY);
    window.location.reload();
  }
}

function resetScenario() {
  sim.dead = false;
  sim.hp = MAX_HP;
  sim.mp = MAX_MP;
  setAuto(false, false);
  ui.dead.hidden = true;
  hideBanner();
  updateVitals();
  addLog("รีเซ็ตสถานะจำลอง", "muted");
}

function drinkPotion(kind) {
  if (sim.dead) return;
  if (kind === "hp") {
    sim.hp = Math.min(MAX_HP, sim.hp + 35);
    addLog("ใช้ยา HP +35", "good");
  } else {
    sim.mp = Math.min(MAX_MP, sim.mp + 32);
    addLog("ใช้ยา MP +32", "good");
  }
  updateVitals();
}

function castSkill(key) {
  if (sim.dead) return;
  const costs = { Q: 5, W: 8, E: 10, R: 20 };
  const cost = costs[key] || 0;
  if (sim.mp < cost) {
    addLog(`MP ไม่พอสำหรับสกิล ${key}`, "warn");
    return;
  }
  sim.mp -= cost;
  addLog(`ใช้สกิล ${key}`, "");
  updateVitals();
}

function handleKeydown(event) {
  if (!sim.started) return;
  if (event.ctrlKey || event.altKey || event.metaKey) return;
  const raw = event.key;
  const key = raw.length === 1 ? raw.toUpperCase() : raw;
  if (sim.dead) {
    if (key === "3" || key === "R") {
      event.preventDefault();
      revive();
    }
    return;
  }
  if (key === "F8") {
    event.preventDefault();
    setAuto(!sim.auto, true);
    return;
  }
  if (key === "X") {
    event.preventDefault();
    handleSimCommand("camp");
    return;
  }
  if (["Q", "W", "E", "R"].includes(key)) {
    event.preventDefault();
    castSkill(key);
    return;
  }
  if (key === "1" || key === "2") {
    event.preventDefault();
    drinkPotion(key === "1" ? "hp" : "mp");
    return;
  }
  if (key === "3") {
    event.preventDefault();
    addLog("ยังไม่ตาย — ปุ่ม 3 ใช้ตอนฟื้นคืนชีพ", "muted");
    return;
  }
  if (key === "4") {
    event.preventDefault();
    addLog("ใช้ไอเทมช่อง 4", "muted");
    return;
  }
  if (key === "Tab") {
    event.preventDefault();
    addLog("สลับเป้าหมาย", "muted");
    return;
  }
  if (key === " " || raw === " ") {
    event.preventDefault();
    addLog("กระโดด", "muted");
    return;
  }
  if (key === "Shift") {
    addLog("เร่งความเร็ว", "muted");
    return;
  }
  if (["A", "S", "D"].includes(key)) {
    addLog(`เคลื่อนที่ ${key}`, "muted");
  }
}

window.addEventListener("DOMContentLoaded", initSimulator);
