const grid = document.querySelector("#camera-grid");
const emptyState = document.querySelector("#empty-state");
const dialog = document.querySelector("#add-dialog");
const form = document.querySelector("#camera-form");
const sourceInput = document.querySelector("#camera-source");
const errorBox = document.querySelector("#form-error");
const aiBanner = document.querySelector("#ai-banner");
const eventList = document.querySelector("#event-list");

async function request(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try { message = (await response.json()).detail || message; } catch {}
    throw new Error(message);
  }
  return response.status === 204 ? null : response.json();
}

function cameraCard(camera) {
  const card = document.createElement("article");
  card.className = "camera-card";
  const title = document.createElement("div");
  title.className = "camera-title";
  const dot = document.createElement("i");
  dot.className = `cam-dot ${camera.status?.startsWith("live") ? "online" : ""}`;
  const name = document.createElement("span");
  name.className = "camera-name";
  name.textContent = camera.name;
  const status = document.createElement("small");
  status.className = "camera-status";
  status.textContent = camera.status || "connecting";
  const actions = document.createElement("div");
  actions.className = "camera-actions";
  const zone = document.createElement("select");
  zone.className = "zone-select";
  zone.setAttribute("aria-label", `Detection zone for ${camera.name}`);
  zone.add(new Option("Full frame", "full"));
  zone.add(new Option("Center area", "center"));
  const isCenter = camera.zone && (camera.zone[0] > 0 || camera.zone[1] > 0 || camera.zone[2] < 1 || camera.zone[3] < 1);
  zone.value = isCenter ? "center" : "full";
  zone.addEventListener("change", async () => {
    const selected = zone.value === "center"
      ? { x0: 0.2, y0: 0.15, x1: 0.8, y1: 0.85 }
      : { x0: 0, y0: 0, x1: 1, y1: 1 };
    try { await request(`/api/cameras/${encodeURIComponent(camera.id)}/zone`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(selected) }); }
    catch (error) { alert(error.message); }
  });
  const remove = document.createElement("button");
  remove.className = "icon-button";
  remove.type = "button";
  remove.textContent = "Remove";
  remove.setAttribute("aria-label", `Remove ${camera.name}`);
  remove.addEventListener("click", async () => {
    try { await request(`/api/cameras/${encodeURIComponent(camera.id)}`, { method: "DELETE" }); await refresh(); }
    catch (error) { alert(error.message); }
  });
  actions.append(zone, remove);
  title.append(dot, name, status, actions);
  card.append(title);
  const image = document.createElement("img");
  image.className = "camera-feed";
  image.alt = `Live stream from ${camera.name}, detected faces are blurred`;
  image.src = `/api/cameras/${encodeURIComponent(camera.id)}/stream.mjpg`;
  card.append(image);
  return card;
}

async function refresh() {
  try {
    const cameras = await request("/api/cameras");
    grid.replaceChildren(...cameras.map(cameraCard));
    emptyState.hidden = cameras.length > 0;
    document.querySelector("#camera-count").textContent = String(cameras.length);
  } catch (error) { errorBox.textContent = `Could not load cameras: ${error.message}`; }
}

async function refreshAiStatus() {
  try {
    const status = await request("/api/ai/status");
    aiBanner.hidden = status.model_installed;
    if (!status.model_installed) {
      aiBanner.textContent = "AI is ready to enable. Download the optional person/vehicle model using the steps in models/README.md.";
    }
  } catch {}
}

async function refreshEvents() {
  try {
    const events = await request("/api/events");
    if (!events.length) {
      eventList.innerHTML = '<div class="events-empty">No detections yet. Alerts stay on this device and are cleared when the app closes.</div>';
      return;
    }
    eventList.replaceChildren(...events.slice(0, 30).map((event) => {
      const row = document.createElement("div");
      row.className = "event-row";
      const icon = document.createElement("span");
      icon.className = `event-icon ${event.kind}`;
      icon.textContent = event.kind === "person" ? "●" : event.kind === "vehicle" ? "▰" : "◆";
      const detail = document.createElement("div");
      detail.className = "event-detail";
      const label = document.createElement("strong");
      label.textContent = `${event.kind[0].toUpperCase()}${event.kind.slice(1)} detected`;
      const camera = document.createElement("span");
      camera.textContent = event.camera;
      detail.append(label, camera);
      const time = document.createElement("time");
      time.textContent = new Date(event.timestamp * 1000).toLocaleTimeString();
      const confidence = document.createElement("span");
      confidence.className = "event-confidence";
      confidence.textContent = `${Math.round(event.confidence * 100)}%`;
      row.append(icon, detail, confidence, time);
      return row;
    }));
  } catch {}
}

function openDialog() {
  errorBox.textContent = "";
  form.reset();
  dialog.showModal();
  document.querySelector("#camera-name").focus();
}

document.querySelector("#add-open").addEventListener("click", openDialog);
document.querySelector("#empty-add").addEventListener("click", openDialog);
document.querySelector("#dialog-close").addEventListener("click", () => dialog.close());
document.querySelector("#cancel-add").addEventListener("click", () => dialog.close());
document.querySelector("#events-nav").addEventListener("click", () => document.querySelector("#events-panel").scrollIntoView({ behavior: "smooth" }));

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorBox.textContent = "";
  const button = document.querySelector("#submit-camera");
  button.disabled = true;
  try {
    await request("/api/cameras", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: document.querySelector("#camera-name").value, source: sourceInput.value }) });
    dialog.close();
    sourceInput.value = "";
    await refresh();
  } catch (error) { errorBox.textContent = error.message; }
  finally { button.disabled = false; }
});

refresh();
refreshAiStatus();
refreshEvents();
setInterval(refresh, 5000);
setInterval(refreshEvents, 3000);
