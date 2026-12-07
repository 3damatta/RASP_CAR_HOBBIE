const feedbackBox = document.getElementById("feedback-box");

function showFeedback(text, isError = false) {
  feedbackBox.textContent = text;
  feedbackBox.classList.remove("hidden", "error", "success");
  feedbackBox.classList.add(isError ? "error" : "success");
}

async function postJSON(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

async function loadStatus() {
  try {
    const res = await fetch("/api/wifi/status");
    const data = await res.json();

    const modeLabels = {
      wifi: "Wi-Fi Normal",
      hotspot: "Hotspot Próprio",
      disconnected: "Desconectado",
      simulated: "Simulado (PC)",
    };

    document.getElementById("wifi-mode").textContent = modeLabels[data.mode] || data.mode;
    document.getElementById("wifi-active").textContent = data.active_ssid || "--";
    document.getElementById("wifi-ip").textContent = data.ip_address || "--";
    document.getElementById("wifi-pref").textContent = data.preferred_ssid || "Nenhum";

    if (data.preferred_ssid && !document.getElementById("wifi-ssid").value) {
      document.getElementById("wifi-ssid").value = data.preferred_ssid;
    }
    document.getElementById("ap-ssid").value = data.hotspot_ssid || "RASPCAR_WIFI";
    document.getElementById("ap-pass").value = data.hotspot_password || "raspcar123";

    const savedBox = document.getElementById("saved-list");
    if (data.saved_networks && data.saved_networks.length > 0) {
      savedBox.innerHTML = data.saved_networks
        .map(
          (ssid) => `
          <span class="chip chip-action">
            <span class="chip-name" data-ssid="${ssid}">${ssid}</span>
            <button type="button" class="chip-del" data-del="${ssid}" title="Remover">×</button>
          </span>`
        )
        .join("");

      savedBox.querySelectorAll(".chip-name").forEach((el) => {
        el.addEventListener("click", () => {
          document.getElementById("wifi-ssid").value = el.dataset.ssid;
        });
      });
      savedBox.querySelectorAll(".chip-del").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const r = await postJSON("/api/wifi/delete", { ssid: btn.dataset.del });
          showFeedback(r.message || "Removido.");
          loadStatus();
        });
      });
    } else {
      savedBox.innerHTML = `<span class="muted">Nenhuma rede cadastrada pelo painel ainda</span>`;
    }
  } catch (err) {
    showFeedback("Não foi possível carregar o status do Wi-Fi.", true);
  }
}

document.getElementById("btn-scan").addEventListener("click", async () => {
  const btn = document.getElementById("btn-scan");
  const list = document.getElementById("scan-results");
  btn.textContent = "⏳ Buscando...";
  btn.disabled = true;

  try {
    const res = await fetch("/api/wifi/scan");
    const data = await res.json();
    list.classList.remove("hidden");

    if (!data.networks || data.networks.length === 0) {
      list.innerHTML = `<div class="muted">Nenhuma rede Wi-Fi encontrada no momento.</div>`;
    } else {
      list.innerHTML = data.networks
        .map(
          (net) => `
          <button type="button" class="scan-item" data-ssid="${net.ssid}">
            <strong>${net.ssid}</strong>
            <span>Sinal: ${net.signal}% • ${net.security}</span>
          </button>`
        )
        .join("");

      list.querySelectorAll(".scan-item").forEach((item) => {
        item.addEventListener("click", () => {
          document.getElementById("wifi-ssid").value = item.dataset.ssid;
          document.getElementById("wifi-pass").focus();
          showFeedback(`Rede '${item.dataset.ssid}' selecionada. Digite a senha e clique em Salvar.`);
        });
      });
    }
  } catch (err) {
    showFeedback("Erro ao buscar redes Wi-Fi.", true);
  } finally {
    btn.textContent = "🔍 Buscar Redes";
    btn.disabled = false;
  }
});

document.getElementById("wifi-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ssid = document.getElementById("wifi-ssid").value;
  const password = document.getElementById("wifi-pass").value;
  const res = await postJSON("/api/wifi/save", { ssid, password });
  if (res.ok) {
    showFeedback(res.message);
    document.getElementById("wifi-pass").value = "";
    loadStatus();
  } else {
    showFeedback(res.error || "Erro ao salvar Wi-Fi.", true);
  }
});

document.getElementById("hotspot-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ssid = document.getElementById("ap-ssid").value;
  const password = document.getElementById("ap-pass").value;
  const res = await postJSON("/api/wifi/hotspot", { ssid, password });
  if (res.ok) {
    showFeedback(res.message);
    loadStatus();
  } else {
    showFeedback(res.error || "Erro ao salvar Hotspot.", true);
  }
});

document.getElementById("btn-reboot").addEventListener("click", async () => {
  if (!confirm("Reiniciar o Raspberry Pi agora para aplicar o Wi-Fi?")) return;
  const res = await postJSON("/api/wifi/reboot");
  showFeedback(res.message || "Reiniciando...");
});

loadStatus();
