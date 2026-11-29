import { currentSession, validateSession } from "./auth.js";

const $ = id => document.getElementById(id);
const types = new Set(["catalogo.actualizado", "stock.actualizado", "pedido.creado", "pedido.estado_actualizado"]);
const labels = { "catalogo.actualizado": "El catálogo ha cambiado.", "stock.actualizado": "Han cambiado las existencias.", "pedido.creado": "Se ha registrado un pedido.", "pedido.estado_actualizado": "Ha cambiado el estado de un pedido." };

export function createLiveUpdates({ onRefresh }) {
  let session = null, socket = null, generation = 0, attempts = 0, rejected = false;
  let retryTimer, authTimer, heartbeatTimer, batchTimer, pollTimer;
  let ready = false, lastMessage = 0, pending = false, lastRecovery = 0;
  const seen = new Set(), topics = new Set();
  function status(value, state) { $("live-status").textContent = value; $("live-status").dataset.state = state; }
  function notice() {
    $("live-pending").hidden = !pending;
    $("live-pending-text").textContent = "Hay cambios pendientes. Cierra los formularios o termina tu borrador y pulsa Actualizar datos.";
  }
  function recover(full = false) {
    if (!session || currentSession() !== session || document.hidden) return;
    lastRecovery = Date.now();
    try { pending = onRefresh({ full, types: new Set(topics) }) === false; }
    catch { pending = true; }
    topics.clear(); notice();
  }
  function clearConnection() {
    clearTimeout(retryTimer); clearTimeout(authTimer); clearInterval(heartbeatTimer);
    retryTimer = authTimer = heartbeatTimer = null;
    ready = false;
    if (socket) { const old = socket; socket = null; old.onopen = old.onmessage = old.onclose = old.onerror = null; old.close(); }
  }
  function stop() {
    generation++; clearConnection(); clearTimeout(batchTimer); clearInterval(pollTimer);
    session = null; rejected = false; attempts = 0; pending = false; seen.clear(); topics.clear();
    $("live-panel").hidden = true; $("live-events").replaceChildren(); notice();
    $("live-retry").hidden = true;
  }
  function retry() {
    if (!session || document.hidden || rejected) return;
    if (attempts >= 6) {
      status("Tiempo real no disponible. Actualización periódica por API.", "offline"); $("live-retry").hidden = false; return;
    }
    const delay = Math.min(30000, 1000 * 2 ** Math.max(0, attempts - 1)) + Math.floor(Math.random() * 400);
    status("Reconectando… La API sigue disponible.", "waiting");
    retryTimer = setTimeout(connect, delay);
  }
  function validEvent(event) {
    if (!event || !types.has(event.tipo) || typeof event.id !== "string" || !/^[0-9a-f]{32}$/.test(event.id) || !Number.isFinite(Date.parse(event.fecha))) return false;
    if (event.tipo === "stock.actualizado") return ["admin", "operador"].includes(session.user.rol) && Number.isSafeInteger(event.variante_id) && event.variante_id > 0 && Number.isInteger(event.stock) && event.stock >= 0;
    if (event.tipo.startsWith("pedido.")) return Number.isSafeInteger(event.pedido_id) && event.pedido_id > 0 && ["pendiente", "completado", "cancelado"].includes(event.estado);
    return true;
  }
  function receive(data) {
    if (typeof data !== "string" || data.length > 8192) return;
    let event; try { event = JSON.parse(data); } catch { return; }
    lastMessage = Date.now();
    if (event?.tipo === "conexion.lista" && event.recuperar_estado === true && !ready) {
      ready = true; attempts = 0; clearTimeout(authTimer); $("live-retry").hidden = true;
      status("Tiempo real conectado", "connected"); recover(true); return;
    }
    if (!ready || event?.tipo === "pong" || !validEvent(event) || seen.has(event.id)) return;
    seen.add(event.id); if (seen.size > 500) seen.delete(seen.values().next().value);
    const item = document.createElement("li");
    const suffix = event.pedido_id ? ` Pedido #${event.pedido_id}.` : event.variante_id ? ` Variante #${event.variante_id}.` : "";
    item.textContent = labels[event.tipo] + suffix;
    $("live-events").prepend(item); while ($("live-events").children.length > 5) $("live-events").lastElementChild.remove();
    topics.add(event.tipo); clearTimeout(batchTimer); batchTimer = setTimeout(() => recover(false), 500);
  }
  function connect() {
    if (!session || currentSession() !== session || document.hidden || rejected) return;
    clearConnection(); const expected = ++generation; attempts++;
    status("Conectando avisos…", "waiting");
    const url = new URL("/ws/eventos", location.href); url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    let connection;
    try { connection = new WebSocket(url.href); } catch { retry(); return; }
    socket = connection;
    const current = () => generation === expected && socket === connection && currentSession() === session;
    // Includes handshake and application authentication: no unbounded CONNECTING state.
    authTimer = setTimeout(() => { if (current() && !ready) connection.close(4000, "Tiempo de conexión agotado"); }, 8000);
    connection.onopen = () => {
      if (!current()) return;
      connection.send(JSON.stringify({ tipo: "autenticar", token: session.token })); lastMessage = Date.now();
      heartbeatTimer = setInterval(() => {
        if (!current() || !ready) return;
        if (Date.now() - lastMessage > 45000) { connection.close(4000, "Sin respuesta"); return; }
        if (connection.readyState === WebSocket.OPEN) connection.send(JSON.stringify({ tipo: "ping" }));
      }, 20000);
    };
    connection.onmessage = event => { if (current()) receive(event.data); };
    connection.onerror = () => {}; // onclose schedules the single retry path.
    connection.onclose = event => {
      if (!current()) return;
      socket = null; ready = false; clearTimeout(authTimer); clearInterval(heartbeatTimer);
      if (event.code === 1008 || event.code === 1009) {
        rejected = true; status("Avisos pausados: revisa sesión o configuración. Actualización por API.", "offline"); $("live-retry").hidden = false;
        void validateSession(); return;
      }
      retry();
    };
  }
  function start(next) {
    stop(); if (!next) return; session = next; $("live-panel").hidden = false;
    pollTimer = setInterval(() => recover(true), 60000);
    if (document.hidden) status("Avisos en pausa mientras la pestaña está oculta", "waiting"); else connect();
  }
  $("live-refresh").addEventListener("click", () => recover(true));
  $("live-retry").addEventListener("click", () => { rejected = false; attempts = 0; connect(); });
  document.addEventListener("visibilitychange", () => {
    if (!session) return;
    if (document.hidden) { generation++; clearConnection(); status("Avisos en pausa mientras la pestaña está oculta", "waiting"); }
    else { recover(true); if (!rejected) { attempts = 0; connect(); } }
  });
  window.addEventListener("online", () => { if (session && !rejected) { attempts = 0; recover(true); connect(); } });
  window.addEventListener("offline", () => { if (session) { generation++; clearConnection(); status("Sin red. Los envíos no se repetirán automáticamente.", "offline"); } });
  window.addEventListener("focus", () => { if (session && !document.hidden && Date.now() - lastRecovery > 15000) recover(true); });
  window.addEventListener("pagehide", () => { generation++; clearConnection(); });
  window.addEventListener("pageshow", event => { if (event.persisted && session) connect(); });
  return { start, stop };
}
