async function postJSON(url, body = {}) {
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return await res.json();
  } catch (err) {
    console.error("Erro na requisição:", url, err);
    return null;
  }
}

// Troca de modo com 1 clique
document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const mode = btn.dataset.mode;
    postJSON("/api/mode", { mode });
  });
});

// Alvo da Busca Ativa
const targetSelect = document.getElementById("target-select");
targetSelect.addEventListener("change", () => {
  postJSON("/api/target", { target: targetSelect.value });
});

// Opções de segurança e patrulha
const chkSafety = document.getElementById("chk-safety");
const chkPatrol = document.getElementById("chk-patrol");
const speedSlider = document.getElementById("speed-slider");
const speedVal = document.getElementById("speed-val");

chkSafety.addEventListener("change", () => {
  postJSON("/api/options", { safety_brake: chkSafety.checked });
});

chkPatrol.addEventListener("change", () => {
  postJSON("/api/options", { patrol_enabled: chkPatrol.checked });
});

speedSlider.addEventListener("input", () => {
  speedVal.textContent = `${speedSlider.value}%`;
});
speedSlider.addEventListener("change", () => {
  postJSON("/api/options", { manual_speed: Number(speedSlider.value) / 100 });
});

// Simulador de distância ultrassônica (apenas modo PC/simulado)
const simDistBox = document.getElementById("sim-dist-box");
const simDistSlider = document.getElementById("sim-dist-slider");
const simDistVal = document.getElementById("sim-dist-val");
simDistSlider.addEventListener("input", () => {
  simDistVal.textContent = `${simDistSlider.value} cm`;
  postJSON("/api/sim_distance", { distance_cm: Number(simDistSlider.value) });
});

// Foto manual
document.getElementById("btn-snapshot").addEventListener("click", () => {
  postJSON("/api/snapshot");
});

// D-pad touch e mouse (segura para andar, solta para parar)
function sendDrive(action) {
  postJSON("/api/drive", { action });
}

document.querySelectorAll(".pad-btn").forEach((btn) => {
  const action = btn.dataset.action;
  if (action === "stop") {
    btn.addEventListener("click", () => sendDrive("stop"));
    return;
  }

  const startMove = (e) => {
    e.preventDefault();
    btn.classList.add("pressed");
    sendDrive(action);
  };
  const stopMove = (e) => {
    e.preventDefault();
    btn.classList.remove("pressed");
    sendDrive("stop");
  };

  btn.addEventListener("mousedown", startMove);
  btn.addEventListener("mouseup", stopMove);
  btn.addEventListener("mouseleave", () => {
    if (btn.classList.contains("pressed")) {
      btn.classList.remove("pressed");
      sendDrive("stop");
    }
  });
  btn.addEventListener("touchstart", startMove, { passive: false });
  btn.addEventListener("touchend", stopMove, { passive: false });
  btn.addEventListener("touchcancel", stopMove, { passive: false });
});

// Controle pelo teclado (WASD / Setas + Espaço)
const keyMap = {
  w: "forward",
  arrowup: "forward",
  s: "backward",
  arrowdown: "backward",
  a: "left",
  arrowleft: "left",
  d: "right",
  arrowright: "right",
  " ": "stop",
};
let activeKey = null;

window.addEventListener("keydown", (e) => {
  if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
  const k = e.key.toLowerCase();
  if (k in keyMap && activeKey !== k) {
    e.preventDefault();
    activeKey = k;
    sendDrive(keyMap[k]);
  }
});

window.addEventListener("keyup", (e) => {
  const k = e.key.toLowerCase();
  if (k === activeKey) {
    activeKey = null;
    if (keyMap[k] !== "stop") sendDrive("stop");
  }
});

// Atualização periódica de telemetria
let lastAlertsSignature = "";

async function pollStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();

    document.getElementById("conn-dot").classList.add("online");
    document.getElementById("status-text").textContent = data.status_text;
    document.getElementById("badge-fps").textContent = `${data.camera_fps} FPS`;
    document.getElementById("badge-hw").textContent = data.motors.simulated
      ? "GPIO: Simulado"
      : "GPIO: Raspberry Pi";
    document.getElementById("badge-ai").textContent = `IA: ${data.detector_backend}`;

    const tgBadge = document.getElementById("badge-tg");
    tgBadge.textContent = data.telegram_enabled ? "Telegram: ON" : "Telegram: OFF";
    tgBadge.classList.toggle("ok", data.telegram_enabled);

    // Modos
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === data.mode);
    });

    if (document.activeElement !== targetSelect) {
      targetSelect.value = data.target_label;
    }
    chkSafety.checked = data.safety_brake;
    chkPatrol.checked = data.patrol_enabled;

    // Distância ultrassônica
    const dist = Number(data.distance_cm || 0);
    document.getElementById("dist-value").textContent = `${dist.toFixed(0)} cm`;
    const bar = document.getElementById("dist-bar");
    const pct = Math.min(100, Math.max(4, (dist / 150) * 100));
    bar.style.width = `${pct}%`;
    bar.style.background = dist <= 25 ? "#f85149" : dist <= 45 ? "#d29922" : "#3fb950";

    simDistBox.classList.toggle("hidden", !data.ultrasonic_simulated);

    // Esteiras
    const lPct = Math.round(data.motors.left_speed * 100);
    const rPct = Math.round(data.motors.right_speed * 100);
    document.getElementById("motors-value").textContent = `${lPct}% / ${rPct}%`;

    // Objetos detectados
    const detBox = document.getElementById("detections-list");
    if (data.detections && data.detections.length > 0) {
      detBox.innerHTML = data.detections
        .map(
          (d) =>
            `<span class="chip">${d.label_pt} (${Math.round(d.confidence * 100)}%)</span>`
        )
        .join("");
    } else {
      detBox.innerHTML = `<span class="muted">Nenhum objeto detectado</span>`;
    }

    // Alertas recentes
    const sig = JSON.stringify(data.alerts.map((a) => a.id));
    if (sig !== lastAlertsSignature) {
      lastAlertsSignature = sig;
      const alertsBox = document.getElementById("alerts-list");
      if (data.alerts && data.alerts.length > 0) {
        alertsBox.innerHTML = data.alerts
          .map(
            (a) => `
            <a class="alert-item" href="/captures/${a.image}" target="_blank">
              <img src="/captures/${a.image}" alt="${a.title}" />
              <div class="alert-meta">
                <strong>${a.title}</strong>
                <div>${a.message}</div>
                <span>${a.date} às ${a.time}${a.telegram_sent ? " • Telegram ✓" : ""}</span>
              </div>
            </a>`
          )
          .join("");
      } else {
        alertsBox.innerHTML = `<span class="muted">Sem alertas recentes</span>`;
      }
    }
  } catch (err) {
    document.getElementById("conn-dot").classList.remove("online");
  }
}

setInterval(pollStatus, 500);
pollStatus();
