const state = {
  coreState: "STANDBY", // STANDBY | LISTENING | WORKING | RESEARCH | SPEAKING | AUTONOMOUS
  actionLabel: "Monitoring workstation",
  ttsEnabled: true,
  wakeMode: false,
  personas: [],
  activePersona: "jarvis",
  accent: "#00e5ff",
};

const el = {
  globeCanvas: document.getElementById("globeCanvas"),
  circuitCanvas: document.getElementById("circuitCanvas"),
  officeCanvas: document.getElementById("officeCanvas"),
  isoCanvas: document.getElementById("isoCanvas"),
  coreState: document.getElementById("coreState"),
  characterActionLabel: document.getElementById("characterActionLabel"),
  providerBadge: document.getElementById("providerBadge"),
  autoCountBadge: document.getElementById("autoCountBadge"),
  personaPills: document.getElementById("personaPills"),
  ttsToggleBtn: document.getElementById("ttsToggleBtn"),
  micBtn: document.getElementById("micBtn"),
  wakeToggleBtn: document.getElementById("wakeToggleBtn"),
  chatStream: document.getElementById("chatStream"),
  chatForm: document.getElementById("chatForm"),
  chatInput: document.getElementById("chatInput"),
  clearChatBtn: document.getElementById("clearChatBtn"),
  hostLabel: document.getElementById("hostLabel"),
  cpuVal: document.getElementById("cpuVal"),
  cpuBar: document.getElementById("cpuBar"),
  ramVal: document.getElementById("ramVal"),
  ramBar: document.getElementById("ramBar"),
  diskVal: document.getElementById("diskVal"),
  diskBar: document.getElementById("diskBar"),
  batVal: document.getElementById("batVal"),
  batBar: document.getElementById("batBar"),
  autoList: document.getElementById("autoList"),
  queueList: document.getElementById("queueList"),
  queueTextarea: document.getElementById("queueTextarea"),
  activityFeed: document.getElementById("activityFeed"),
  procTableBody: document.getElementById("procTableBody"),
  notesList: document.getElementById("notesList"),
  noteFilename: document.getElementById("noteFilename"),
  noteContent: document.getElementById("noteContent"),
};

function setCharacterBehavior(mode, label) {
  state.coreState = mode;
  state.actionLabel = label || mode;
  el.coreState.textContent = `OFFICE: ${mode}`;
  el.characterActionLabel.textContent = state.actionLabel;
}

// 1. Rotating 3D Dot-Matrix Globe ("YOUR WORLD")
function startGlobeAnimation() {
  const ctx = el.globeCanvas.getContext("2d");
  const w = el.globeCanvas.width;
  const h = el.globeCanvas.height;
  const cx = w / 2;
  const cy = h / 2;
  const R = 76;
  const points = [];
  for (let lat = -75; lat <= 75; lat += 12) {
    const phi = (lat * Math.PI) / 180;
    const count = Math.max(6, Math.round(Math.cos(phi) * 26));
    for (let i = 0; i < count; i++) {
      points.push({ phi, theta: (i / count) * Math.PI * 2 });
    }
  }
  let rot = 0;

  function draw() {
    ctx.clearRect(0, 0, w, h);
    rot += 0.008;

    const glow = ctx.createRadialGradient(cx, cy, R * 0.4, cx, cy, R + 20);
    glow.addColorStop(0, "rgba(0, 229, 255, 0.08)");
    glow.addColorStop(1, "transparent");
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(cx, cy, R + 20, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = "rgba(0, 229, 255, 0.22)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.stroke();

    points.forEach((p, idx) => {
      const th = p.theta + rot;
      const x = R * Math.cos(p.phi) * Math.sin(th);
      const y = R * Math.sin(p.phi);
      const z = R * Math.cos(p.phi) * Math.cos(th);
      if (z > -15) {
        const alpha = Math.max(0.15, (z + R) / (2 * R));
        ctx.fillStyle = idx % 17 === 0 ? "#10b981" : state.accent;
        ctx.globalAlpha = alpha;
        ctx.beginPath();
        ctx.arc(cx + x, cy + y, idx % 17 === 0 ? 2.2 : 1.4, 0, Math.PI * 2);
        ctx.fill();
      }
    });
    ctx.globalAlpha = 1;
    requestAnimationFrame(draw);
  }
  draw();
}

// 2. Animated Circuit-Trace Connectors
function startCircuitAnimation() {
  const ctx = el.circuitCanvas.getContext("2d");
  const w = el.circuitCanvas.width;
  const h = el.circuitCanvas.height;
  const traces = [
    { y1: 35, y2: 112, color: "#00e5ff" },
    { y1: 95, y2: 120, color: "#10b981" },
    { y1: 155, y2: 130, color: "#ff4d6d" },
    { y1: 215, y2: 138, color: "#94a3b8" },
  ];
  let t = 0;

  function draw() {
    ctx.clearRect(0, 0, w, h);
    const speed = state.coreState === "WORKING" ? 0.045 : 0.018;
    t += speed;

    traces.forEach((tr, i) => {
      const midX = 36 + i * 7;
      ctx.strokeStyle = tr.color;
      ctx.globalAlpha = 0.42;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.moveTo(0, tr.y1);
      ctx.lineTo(midX, tr.y1);
      ctx.lineTo(midX + 18, tr.y2);
      ctx.lineTo(w, tr.y2);
      ctx.stroke();

      // Traveling data pulse
      const p = (t + i * 0.25) % 1;
      let px, py;
      if (p < 0.35) {
        px = (p / 0.35) * midX;
        py = tr.y1;
      } else if (p < 0.65) {
        const k = (p - 0.35) / 0.3;
        px = midX + k * 18;
        py = tr.y1 + k * (tr.y2 - tr.y1);
      } else {
        const k = (p - 0.65) / 0.35;
        px = midX + 18 + k * (w - midX - 18);
        py = tr.y2;
      }
      ctx.globalAlpha = 1;
      ctx.fillStyle = tr.color;
      ctx.beginPath();
      ctx.arc(px, py, 3, 0, Math.PI * 2);
      ctx.fill();
    });
    requestAnimationFrame(draw);
  }
  draw();
}

// 3. Interactive Holographic Working Office Environment & Character
function startOfficeAnimation() {
  const ctx = el.officeCanvas.getContext("2d");
  const w = el.officeCanvas.width;
  const h = el.officeCanvas.height;
  let t = 0;

  function draw() {
    ctx.clearRect(0, 0, w, h);
    t += 0.04;
    const mode = state.coreState;
    const accent = mode === "LISTENING" ? "#ff4d6d" : mode === "WORKING" ? "#10b981" : state.accent;

    // Perspective Office Floor Grid
    ctx.strokeStyle = "rgba(0, 229, 255, 0.14)";
    ctx.lineWidth = 1;
    for (let i = -5; i <= 5; i++) {
      ctx.beginPath();
      ctx.moveTo(w / 2 + i * 32, 195);
      ctx.lineTo(w / 2 + i * 75, h);
      ctx.stroke();
    }
    for (let y = 205; y <= h; y += 16) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    // Left Server Rack with blinking LEDs
    ctx.fillStyle = "rgba(12, 22, 42, 0.9)";
    ctx.strokeStyle = "rgba(0, 229, 255, 0.28)";
    ctx.fillRect(26, 72, 54, 130);
    ctx.strokeRect(26, 72, 54, 130);
    for (let r = 0; r < 6; r++) {
      const y = 84 + r * 19;
      ctx.fillStyle = "rgba(255,255,255,0.06)";
      ctx.fillRect(32, y, 42, 10);
      const blink = Math.sin(t * (mode === "WORKING" ? 6 : 2) + r * 1.7) > 0;
      ctx.fillStyle = blink ? accent : "#1e293b";
      ctx.beginPath();
      ctx.arc(38, y + 5, 2.2, 0, Math.PI * 2);
      ctx.fill();
    }

    // Futuristic Desk
    ctx.fillStyle = "rgba(14, 27, 50, 0.92)";
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(125, 190);
    ctx.lineTo(405, 190);
    ctx.lineTo(435, 226);
    ctx.lineTo(95, 226);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Dual Floating Holographic Monitors
    const monGlow = mode === "WORKING" ? 0.9 : 0.55;
    [
      { x: 148, y: 86, w: 84, h: 52 },
      { x: 294, y: 86, w: 84, h: 52 },
    ].forEach((m, idx) => {
      ctx.fillStyle = `rgba(0, 229, 255, ${0.08 * monGlow})`;
      ctx.strokeStyle = accent;
      ctx.lineWidth = 1.2;
      ctx.fillRect(m.x, m.y, m.w, m.h);
      ctx.strokeRect(m.x, m.y, m.w, m.h);

      // Animated code / chart bars inside monitor
      for (let line = 0; line < 4; line++) {
        const len = 24 + ((Math.sin(t * (mode === "WORKING" ? 5 : 1.5) + line + idx) + 1) * 22);
        ctx.fillStyle = idx === 0 ? accent : "#10b981";
        ctx.fillRect(m.x + 8, m.y + 10 + line * 10, len, 4);
      }
    });

    // Coffee Mug + Rising Steam
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(374, 174, 14, 14);
    ctx.strokeStyle = "rgba(255,255,255,0.25)";
    ctx.strokeRect(374, 174, 14, 14);
    for (let s = 0; s < 2; s++) {
      const sy = 170 - ((t * 14 + s * 10) % 18);
      const sx = 381 + Math.sin(t * 2 + s) * 3;
      ctx.fillStyle = "rgba(226, 232, 240, 0.35)";
      ctx.beginPath();
      ctx.arc(sx, sy, 1.8, 0, Math.PI * 2);
      ctx.fill();
    }

    // Animated Holographic AI Character at the Desk
    const cx = 264;
    const breathe = Math.sin(t * 2) * 2;
    const lean = mode === "WORKING" ? 5 : mode === "LISTENING" ? -3 : 0;
    const headY = 104 + breathe + (mode === "WORKING" ? 3 : 0);

    // Character Aura
    const aura = ctx.createRadialGradient(cx, headY + 28, 10, cx, headY + 28, 72);
    aura.addColorStop(0, accent + "44");
    aura.addColorStop(1, "transparent");
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(cx, headY + 28, 72, 0, Math.PI * 2);
    ctx.fill();

    // Torso / Shoulders
    ctx.fillStyle = "rgba(20, 42, 74, 0.92)";
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(cx - 28, 188);
    ctx.quadraticCurveTo(cx - 24, 136 + lean, cx, 134 + lean);
    ctx.quadraticCurveTo(cx + 24, 136 + lean, cx + 28, 188);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Head & Sci-Fi Visor
    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.arc(cx, headY, 17, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Glowing Visor / Eyes
    ctx.fillStyle = accent;
    const visorY = headY - 2 + (mode === "WORKING" ? 3 : 0);
    ctx.fillRect(cx - 10, visorY, 20, 5);

    // Animated Arms & Hands (Typing vs Researching vs Speaking)
    const armSpeed = mode === "WORKING" ? 12 : 2;
    const leftHandY = mode === "RESEARCH" ? 132 + Math.sin(t * 3) * 4 : 184 + Math.sin(t * armSpeed) * (mode === "WORKING" ? 5 : 1);
    const rightHandY = 184 + Math.cos(t * armSpeed) * (mode === "WORKING" ? 5 : 1);

    ctx.strokeStyle = accent;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(cx - 22, 148);
    ctx.lineTo(cx - 34, 170);
    ctx.lineTo(cx - 14, leftHandY);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(cx + 22, 148);
    ctx.lineTo(cx + 34, 170);
    ctx.lineTo(cx + 14, rightHandY);
    ctx.stroke();

    // Floating Hologram Projection when Researching or Speaking
    if (mode === "RESEARCH" || mode === "SPEAKING" || mode === "LISTENING") {
      ctx.strokeStyle = accent;
      ctx.globalAlpha = 0.7;
      for (let r = 1; r <= 3; r++) {
        const rad = 22 + r * 9 + Math.sin(t * 4 + r) * 3;
        ctx.beginPath();
        ctx.arc(cx, headY, rad, -0.7, 0.7);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(cx, headY, rad, Math.PI - 0.7, Math.PI + 0.7);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    requestAnimationFrame(draw);
  }
  draw();
}

// 4. Isometric Visual Hub Stack
function startIsoAnimation() {
  const ctx = el.isoCanvas.getContext("2d");
  const w = el.isoCanvas.width;
  const h = el.isoCanvas.height;
  let t = 0;

  function drawLayer(yCenter, fill, stroke) {
    ctx.fillStyle = fill;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(w / 2, yCenter - 26);
    ctx.lineTo(w / 2 + 64, yCenter);
    ctx.lineTo(w / 2, yCenter + 26);
    ctx.lineTo(w / 2 - 64, yCenter);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }

  function draw() {
    ctx.clearRect(0, 0, w, h);
    t += 0.03;
    const bob = Math.sin(t) * 4;
    drawLayer(132, "rgba(0, 229, 255, 0.05)", "rgba(0, 229, 255, 0.4)");
    drawLayer(94 + bob * 0.5, "rgba(16, 185, 129, 0.08)", "rgba(16, 185, 129, 0.55)");
    drawLayer(56 + bob, "rgba(0, 229, 255, 0.14)", state.accent);

    // Mini animated bars on top layer
    for (let i = 0; i < 4; i++) {
      const bh = 10 + Math.abs(Math.sin(t * 1.6 + i)) * 18;
      ctx.fillStyle = state.accent;
      ctx.fillRect(w / 2 - 22 + i * 13, 54 + bob - bh, 7, bh);
    }
    requestAnimationFrame(draw);
  }
  draw();
}

function speakText(text) {
  if (!state.ttsEnabled || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  const persona = state.personas.find((p) => p.id === state.activePersona);
  if (persona) {
    utter.rate = persona.voice_rate || 1.0;
    utter.pitch = persona.voice_pitch || 1.0;
  }
  utter.onstart = () => setCharacterBehavior("SPEAKING", "Speaking response");
  utter.onend = () => setCharacterBehavior("STANDBY", "Monitoring workstation");
  window.speechSynthesis.speak(utter);
}

function appendMessage(role, content, toolTrace = []) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = content;

  if (toolTrace && toolTrace.length > 0) {
    const trace = document.createElement("div");
    trace.className = "trace-box";
    trace.textContent = toolTrace
      .map((t) => `⚡ ${t.tool}(${JSON.stringify(t.args)}) → ${t.result?.ok === false ? "ERR" : "OK"}`)
      .join("\n");
    div.appendChild(trace);
  }

  el.chatStream.appendChild(div);
  el.chatStream.scrollTop = el.chatStream.scrollHeight;
}

async function sendMessage(text) {
  const trimmed = text.trim();
  if (!trimmed) return;
  appendMessage("user", trimmed);
  el.chatInput.value = "";

  const lower = trimmed.toLowerCase();
  if (lower.includes("search") || lower.includes("fetch") || lower.includes("youtube")) {
    setCharacterBehavior("RESEARCH", `Researching: ${trimmed.slice(0, 26)}`);
  } else {
    setCharacterBehavior("WORKING", `Executing: ${trimmed.slice(0, 26)}`);
  }

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: trimmed, session_id: "default" }),
    });
    const data = await res.json();
    el.providerBadge.textContent = `PROVIDER: ${String(data.provider || "local").toUpperCase()}`;
    appendMessage("assistant", data.reply, data.tool_trace || []);
    refreshAutonomy();
    if (state.ttsEnabled) {
      speakText(data.reply);
    } else {
      setCharacterBehavior("STANDBY", "Monitoring workstation");
    }
  } catch (err) {
    appendMessage("assistant", `Connection error: ${err.message}`);
    setCharacterBehavior("STANDBY", "Monitoring workstation");
  }
}

async function refreshHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    el.providerBadge.textContent = `PROVIDER: ${String(data.active_provider).toUpperCase()}`;
    el.autoCountBadge.textContent = `AUTONOMY: ${data.active_automations || 0} ACTIVE`;
    const keepBtn = document.getElementById("keepActiveBtn");
    if (keepBtn) {
      keepBtn.textContent = data.keep_active ? "⚡ Active: ON" : "⚡ Active: OFF";
      keepBtn.style.borderColor = data.keep_active ? "#10b981" : "";
    }
    const t = data.telemetry;
    el.hostLabel.textContent = t.hostname || "--";
    el.cpuVal.textContent = `${t.cpu_percent}%`;
    el.cpuBar.style.width = `${t.cpu_percent}%`;
    el.ramVal.textContent = `${t.ram_percent}% (${t.ram_used_gb}/${t.ram_total_gb} GB)`;
    el.ramBar.style.width = `${t.ram_percent}%`;
    el.diskVal.textContent = `${t.disk_percent}% (${t.disk_free_gb} GB free)`;
    el.diskBar.style.width = `${t.disk_percent}%`;
    if (t.battery_percent !== null && t.battery_percent !== undefined) {
      el.batVal.textContent = `${t.battery_percent}% ${t.charging ? "⚡" : ""}`;
      el.batBar.style.width = `${t.battery_percent}%`;
    } else {
      el.batVal.textContent = "AC Power";
      el.batBar.style.width = "100%";
    }
  } catch {}
}

async function refreshAutonomy() {
  try {
    const res = await fetch("/api/autonomy");
    const data = await res.json();
    el.autoList.innerHTML = "";
    (data.automations || []).forEach((task) => {
      const card = document.createElement("div");
      card.className = "auto-card";
      card.innerHTML = `
        <div>
          <strong>${task.name}</strong>
          <div class="auto-meta">${task.kind} • Every ${task.interval_minutes}m • ${task.last_status || "pending"}</div>
        </div>
      `;
      const actions = document.createElement("div");
      actions.className = "auto-actions";

      const runBtn = document.createElement("button");
      runBtn.className = "hud-btn small";
      runBtn.textContent = "▶";
      runBtn.onclick = async () => {
        setCharacterBehavior("WORKING", `Running: ${task.name}`);
        await fetch(`/api/autonomy/${task.id}/run`, { method: "POST" });
        await refreshAutonomy();
        setCharacterBehavior("STANDBY", "Monitoring workstation");
      };

      const toggleBtn = document.createElement("button");
      toggleBtn.className = "hud-btn small";
      toggleBtn.textContent = task.enabled ? "Pause" : "On";
      toggleBtn.onclick = async () => {
        await fetch(`/api/autonomy/${task.id}/toggle`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled: !task.enabled }),
        });
        refreshAutonomy();
        refreshHealth();
      };

      const delBtn = document.createElement("button");
      delBtn.className = "hud-btn small";
      delBtn.textContent = "✕";
      delBtn.onclick = async () => {
        await fetch(`/api/autonomy/${task.id}`, { method: "DELETE" });
        refreshAutonomy();
        refreshHealth();
      };

      actions.append(runBtn, toggleBtn, delBtn);
      card.appendChild(actions);
      el.autoList.appendChild(card);
    });

    el.activityFeed.innerHTML = "";
    (data.activity || []).forEach((act) => {
      const item = document.createElement("div");
      item.className = `act-item ${act.status || "ok"}`;
      const ts = act.created_at ? new Date(act.created_at).toLocaleTimeString() : "";
      item.innerHTML = `
        <div class="act-title">[${act.source}] ${act.title}</div>
        <div class="act-detail">${act.detail}</div>
        <div class="act-time">${ts}</div>
      `;
      el.activityFeed.appendChild(item);
    });
  } catch {}
}

async function refreshQueue() {
  try {
    const res = await fetch("/api/queue");
    const data = await res.json();
    el.queueList.innerHTML = "";
    const tasks = data.tasks || [];
    if (!tasks.length) {
      el.queueList.innerHTML = `<div class="mono-dim">No tasks in queue. Paste a task list above or load the sample template.</div>`;
      return;
    }
    tasks.forEach((t) => {
      const card = document.createElement("div");
      card.className = "queue-card";
      card.innerHTML = `
        <div class="queue-head">
          <strong>#${t.id}: ${t.title}</strong>
          <span class="q-badge ${t.status}">${t.status}</span>
        </div>
      `;
      if (t.output) {
        const out = document.createElement("div");
        out.className = "queue-output";
        out.textContent = t.output;
        card.appendChild(out);
      }
      el.queueList.appendChild(card);
    });
  } catch {}
}

async function refreshProcesses() {
  const res = await fetch("/api/processes?limit=10");
  const data = await res.json();
  el.procTableBody.innerHTML = "";
  (data.processes || []).forEach((p) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${p.Name}</td><td class="mono-dim">${p.Id}</td><td>${p.MemMB} MB</td>`;
    el.procTableBody.appendChild(tr);
  });
}

async function refreshNotes() {
  const res = await fetch("/api/quick-action", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tool: "manage_files", args: { action: "list_notes" } }),
  });
  const data = await res.json();
  el.notesList.innerHTML = "";
  (data.notes || []).forEach((n) => {
    const btn = document.createElement("button");
    btn.className = "note-item";
    btn.textContent = n.name;
    btn.onclick = async () => {
      const r = await fetch("/api/quick-action", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: "manage_files", args: { action: "read_note", path: n.name } }),
      });
      const d = await r.json();
      el.noteFilename.value = n.name;
      el.noteContent.value = d.content || "";
    };
    el.notesList.appendChild(btn);
  });
}

async function loadPersonas() {
  const res = await fetch("/api/personas");
  const data = await res.json();
  state.personas = data.personas || [];
  renderPersonas();
}

function applyAccent(hex) {
  state.accent = hex;
  document.documentElement.style.setProperty("--accent", hex);
  document.documentElement.style.setProperty("--accent-dim", hex + "28");
}

function renderPersonas() {
  el.personaPills.innerHTML = "";
  state.personas.forEach((p) => {
    const btn = document.createElement("button");
    btn.className = `persona-pill ${p.id === state.activePersona ? "active" : ""}`;
    btn.textContent = p.name;
    btn.onclick = async () => {
      state.activePersona = p.id;
      applyAccent(p.accent);
      renderPersonas();
      await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ active_persona: p.id }),
      });
    };
    el.personaPills.appendChild(btn);
  });
}

async function loadHistory() {
  const res = await fetch("/api/history?limit=20");
  const data = await res.json();
  el.chatStream.innerHTML = "";
  if (!data.messages || data.messages.length === 0) {
    appendMessage("assistant", "SYSTEM READY. Command your office agent or connect from your Android phone.");
    return;
  }
  data.messages.forEach((m) => appendMessage(m.role, m.content, m.tool_trace));
}

function setupVoice() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    el.micBtn.disabled = true;
    el.wakeToggleBtn.disabled = true;
    return;
  }
  const recognition = new SpeechRec();
  recognition.lang = "en-US";
  recognition.interimResults = false;

  el.micBtn.onclick = () => {
    if (state.coreState === "LISTENING") {
      recognition.stop();
      return;
    }
    window.speechSynthesis?.cancel();
    setCharacterBehavior("LISTENING", "Listening to voice...");
    el.micBtn.classList.add("listening");
    recognition.start();
  };

  el.wakeToggleBtn.onclick = () => {
    state.wakeMode = !state.wakeMode;
    el.wakeToggleBtn.classList.toggle("active", state.wakeMode);
    el.wakeToggleBtn.textContent = state.wakeMode ? "👂 Hands-Free: ON" : "👂 Hands-Free: OFF";
    if (state.wakeMode) {
      setCharacterBehavior("LISTENING", "Hands-free wake active");
      recognition.start();
    } else {
      recognition.stop();
    }
  };

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    if (state.wakeMode) {
      const lower = transcript.toLowerCase();
      if (lower.includes("padam") || lower.includes("agent") || lower.includes("orion") || lower.includes("jarvis")) {
        const cleaned = transcript.replace(/^(?:hey\s+)?(?:padam(?:'s)?\s*agent|padam|orion|jarvis)[,\s]*/i, "").trim();
        sendMessage(cleaned || "System health");
      }
    } else {
      sendMessage(transcript);
    }
  };

  recognition.onend = () => {
    el.micBtn.classList.remove("listening");
    if (state.wakeMode) {
      setTimeout(() => { if (state.wakeMode) try { recognition.start(); } catch {} }, 400);
    } else if (state.coreState === "LISTENING") {
      setCharacterBehavior("STANDBY", "Monitoring workstation");
    }
  };

  recognition.onerror = () => {
    el.micBtn.classList.remove("listening");
    if (!state.wakeMode) setCharacterBehavior("STANDBY", "Monitoring workstation");
  };
}

// Modals
async function openMobileModal() {
  const res = await fetch("/api/mobile-info");
  const data = await res.json();
  const port = window.location.port ? `:${window.location.port}` : "";
  const url = `http://${data.lan_ip}${port}`;
  document.getElementById("mobileUrlInput").value = url;
  document.getElementById("mobileModal").classList.remove("hidden");
}

async function openMemoryModal() {
  document.getElementById("memoryModal").classList.remove("hidden");
  const res = await fetch("/api/memories");
  const data = await res.json();
  const list = document.getElementById("memoryList");
  list.innerHTML = data.facts.length ? "" : `<div class="mono-dim">No memories stored yet.</div>`;
  data.facts.forEach((f) => {
    const row = document.createElement("div");
    row.className = "memory-item";
    row.innerHTML = `<span>${f.fact}</span>`;
    const del = document.createElement("button");
    del.className = "hud-btn small";
    del.textContent = "Delete";
    del.onclick = async () => {
      await fetch(`/api/memories/${f.id}`, { method: "DELETE" });
      openMemoryModal();
    };
    row.appendChild(del);
    list.appendChild(row);
  });
}

async function openSettingsModal() {
  const res = await fetch("/api/settings");
  const s = await res.json();
  document.getElementById("setUserName").value = s.user_name || "";
  document.getElementById("setProvider").value = s.provider || "auto";
  document.getElementById("setOllamaUrl").value = s.ollama_url || "";
  document.getElementById("setOllamaModel").value = s.ollama_model || "";
  document.getElementById("setOpenaiKey").value = s.openai_api_key || "";
  document.getElementById("setOpenaiModel").value = s.openai_model || "";
  document.getElementById("setGeminiKey").value = s.gemini_api_key || "";
  document.getElementById("setGeminiModel").value = s.gemini_model || "";
  document.getElementById("setAllowShell").checked = Boolean(s.allow_shell_commands);
  document.getElementById("settingsModal").classList.remove("hidden");
}

function activateTab(tabId) {
  document.querySelectorAll(".env-tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tabId));
  document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === tabId));
  if (tabId === "tabQueue") refreshQueue();
  if (tabId === "tabAutonomy") refreshAutonomy();
  if (tabId === "tabSystem") refreshProcesses();
  if (tabId === "tabNotes") refreshNotes();
}

document.querySelectorAll(".env-tab").forEach((tab) => {
  tab.onclick = () => activateTab(tab.dataset.tab);
});

document.querySelectorAll("[data-jump-tab]").forEach((btn) => {
  btn.onclick = () => activateTab(btn.dataset.jumpTab);
});

document.getElementById("cyclePersonaBtn").onclick = async () => {
  if (!state.personas.length) return;
  const idx = (state.personas.findIndex((p) => p.id === state.activePersona) + 1) % state.personas.length;
  const next = state.personas[idx];
  state.activePersona = next.id;
  applyAccent(next.accent);
  renderPersonas();
  await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ active_persona: next.id }),
  });
};

document.querySelectorAll(".profile-btn").forEach((btn) => {
  btn.onclick = async () => {
    setCharacterBehavior("WORKING", `Activating ${btn.dataset.profile}`);
    const res = await fetch("/api/workspace-profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile: btn.dataset.profile }),
    });
    const data = await res.json();
    state.activePersona = data.persona;
    const p = state.personas.find((x) => x.id === data.persona);
    if (p) applyAccent(p.accent);
    renderPersonas();
    appendMessage("assistant", data.message);
    refreshAutonomy();
    setCharacterBehavior("STANDBY", "Monitoring workstation");
  };
});

el.chatForm.onsubmit = (e) => { e.preventDefault(); sendMessage(el.chatInput.value); };
el.ttsToggleBtn.onclick = () => {
  state.ttsEnabled = !state.ttsEnabled;
  el.ttsToggleBtn.textContent = state.ttsEnabled ? "🔊 Voice: ON" : "🔇 Voice: OFF";
  if (!state.ttsEnabled) window.speechSynthesis?.cancel();
};
el.clearChatBtn.onclick = async () => { await fetch("/api/history", { method: "DELETE" }); loadHistory(); };

document.querySelectorAll(".chip").forEach((btn) => {
  btn.onclick = () => sendMessage(btn.dataset.prompt);
});

document.querySelectorAll("[data-tool]").forEach((btn) => {
  btn.onclick = async () => {
    const tool = btn.dataset.tool;
    const args = JSON.parse(btn.dataset.args || "{}");
    setCharacterBehavior("WORKING", `Running ${tool}`);
    const res = await fetch("/api/quick-action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tool, args }),
    });
    const out = await res.json();
    appendMessage("assistant", `Quick action '${tool}': ${out.ok ? "Executed." : out.error}`, [{ tool, args, result: out }]);
    setCharacterBehavior("STANDBY", "Monitoring workstation");
  };
});

document.getElementById("autoCreateForm").onsubmit = async (e) => {
  e.preventDefault();
  await fetch("/api/autonomy", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: document.getElementById("autoName").value.trim(),
      kind: document.getElementById("autoKind").value,
      interval_minutes: Number(document.getElementById("autoInterval").value) || 30,
      payload: document.getElementById("autoPayload").value.trim(),
      notify: document.getElementById("autoNotify").checked,
      enabled: true,
    }),
  });
  document.getElementById("autoName").value = "";
  document.getElementById("autoPayload").value = "";
  refreshAutonomy();
  refreshHealth();
};

document.getElementById("loadSampleQueueBtn").onclick = () => {
  el.queueTextarea.value = [
    "# Sample Autonomous Task List (one task per line)",
    "1. Check system health and battery status",
    "2. What is using my RAM?",
    "3. Run Get-ChildItem $HOME\\Desktop -Name | Select-Object -First 10",
    "4. Take a screenshot",
    "5. Take a note: Absence batch run completed successfully.",
  ].join("\n");
};

document.getElementById("enqueueBtn").onclick = async () => {
  const raw = el.queueTextarea.value.trim();
  if (!raw) return;
  setCharacterBehavior("WORKING", "Starting autonomous task list");
  await fetch("/api/queue", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tasks: raw }),
  });
  el.queueTextarea.value = "";
  await refreshQueue();
  await refreshAutonomy();
};

document.getElementById("clearQueueBtn").onclick = async () => {
  await fetch("/api/queue", { method: "DELETE" });
  refreshQueue();
};

document.getElementById("refreshProcBtn").onclick = refreshProcesses;
document.getElementById("saveNoteBtn").onclick = async () => {
  await fetch("/api/quick-action", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tool: "manage_files",
      args: { action: "write_note", path: el.noteFilename.value.trim() || "quick_note.md", content: el.noteContent.value },
    }),
  });
  refreshNotes();
};

document.getElementById("keepActiveBtn").onclick = async () => {
  const isOn = document.getElementById("keepActiveBtn").textContent.includes("ON");
  const res = await fetch("/api/keep-active", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled: !isOn }),
  });
  const data = await res.json();
  document.getElementById("keepActiveBtn").textContent = data.keep_active ? "⚡ Active: ON" : "⚡ Active: OFF";
  appendMessage("assistant", data.keep_active ? "Active presence & keep-awake enabled." : "Active presence disabled.");
};

document.getElementById("dualMonitorBtn").onclick = async () => {
  const res = await fetch("/api/dual-monitor-layout", { method: "POST" });
  const data = await res.json();
  appendMessage("assistant", data.message);
};

document.getElementById("mobileBtn").onclick = openMobileModal;
document.getElementById("copyMobileUrlBtn").onclick = () => {
  const inp = document.getElementById("mobileUrlInput");
  inp.select();
  navigator.clipboard?.writeText(inp.value);
};
document.getElementById("memoryBtn").onclick = openMemoryModal;
document.getElementById("settingsBtn").onclick = openSettingsModal;
document.querySelectorAll("[data-close]").forEach((btn) => {
  btn.onclick = () => document.getElementById(btn.dataset.close).classList.add("hidden");
});

document.getElementById("addMemoryForm").onsubmit = async (e) => {
  e.preventDefault();
  const input = document.getElementById("newFactInput");
  if (!input.value.trim()) return;
  await fetch("/api/memories", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fact: input.value.trim(), category: "user" }),
  });
  input.value = "";
  openMemoryModal();
};

document.getElementById("settingsForm").onsubmit = async (e) => {
  e.preventDefault();
  await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_name: document.getElementById("setUserName").value.trim(),
      provider: document.getElementById("setProvider").value,
      ollama_url: document.getElementById("setOllamaUrl").value.trim(),
      ollama_model: document.getElementById("setOllamaModel").value.trim(),
      openai_api_key: document.getElementById("setOpenaiKey").value.trim(),
      openai_model: document.getElementById("setOpenaiModel").value.trim(),
      gemini_api_key: document.getElementById("setGeminiKey").value.trim(),
      gemini_model: document.getElementById("setGeminiModel").value.trim(),
      allow_shell_commands: document.getElementById("setAllowShell").checked,
    }),
  });
  document.getElementById("settingsModal").classList.add("hidden");
  refreshHealth();
};

// Boot & PWA Service Worker
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

(async function init() {
  startGlobeAnimation();
  startCircuitAnimation();
  startOfficeAnimation();
  setupVoice();
  await loadPersonas();
  const s = await (await fetch("/api/settings")).json();
  state.activePersona = s.active_persona || "jarvis";
  const active = state.personas.find((p) => p.id === state.activePersona);
  if (active) applyAccent(active.accent);
  renderPersonas();
  await loadHistory();
  await refreshHealth();
  await refreshAutonomy();
  await refreshQueue();
  setInterval(refreshHealth, 4000);
  setInterval(refreshAutonomy, 6000);
  setInterval(refreshQueue, 4000);
})();
