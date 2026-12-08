import { createLiveUpdates } from "./live.js";
import { request } from "./api.js";
import { createOrdersView } from "./orders.js";
import { createStockView } from "./stock.js";
import { createCatalogView } from "./catalog.js";
import { createClientsView } from "./clients.js";
import { formatEuro } from "./format.js";
import { currentSession, onSessionChange, signIn, signOut, validateSession, verifyMfa, cancelChallenge } from "./auth.js";

const $ = (id) => document.getElementById(id);
const roleNames = { admin: "Administración", operador: "Operaciones", cliente: "Cliente" };
const stateNames = { pendiente: "Pendiente", completado: "Completado", cancelado: "Cancelado" };
const shortDate = new Intl.DateTimeFormat("es-ES", { day: "2-digit", month: "short", year: "numeric" });
let dashboardRequest;
let dashboardGeneration = 0;
let lastValidation = 0;
function setText(id, text) { $(id).textContent = text; }
function staff(user) { return user.rol === "admin" || user.rol === "operador"; }
function concealPassword() {
  $("password").type = "password";
  setText("toggle-password", "Mostrar");
  $("toggle-password").setAttribute("aria-label", "Mostrar contraseña");
  $("toggle-password").setAttribute("aria-pressed", "false");
}
function closeMenu() { if ($("mobile-menu").open) $("mobile-menu").close(); $("menu-button").setAttribute("aria-expanded", "false"); }
function route(focus = true) {
  const session = currentSession(); if (!session) return;
  let page = location.hash === "#cuenta" ? "cuenta" : location.hash === "#clientes" ? "clientes" : location.hash === "#catalogo" ? "catalogo" : location.hash === "#existencias" ? "existencias" : location.hash === "#pedidos" ? "pedidos" : "inicio";
  if (["clientes", "existencias"].includes(page) && !staff(session.user)) {
    page = "inicio"; history.replaceState(null, "", location.pathname + location.search + "#inicio");
  }
  $("home-panel").hidden = page !== "inicio";
  $("account-panel").hidden = page !== "cuenta";
  $("clients-panel").hidden = page !== "clientes";
  $("catalog-panel").hidden = page !== "catalogo";
  $("stock-panel").hidden = page !== "existencias";
  $("orders-panel").hidden = page !== "pedidos";
  if (page === "pedidos") orders.show(); else orders.hide();
  if (page === "existencias") stock.show(); else stock.hide();
  if (page === "catalogo") catalog.show(); else catalog.hide();
  if (page === "clientes") clients.show(); else clients.hide();
  document.querySelectorAll("[data-nav]").forEach((item) => {
    if (item.dataset.nav === page) item.setAttribute("aria-current", "page"); else item.removeAttribute("aria-current");
  });
  document.title = `${{ inicio: "Inicio", cuenta: "Mi cuenta", clientes: "Clientes", catalogo: "Catálogo", existencias: "Existencias", pedidos: "Pedidos" }[page]} · PhreneticShoes`;
  closeMenu();
  if (focus) requestAnimationFrame(() => $({ inicio: "home-title", cuenta: "account-title", clientes: "clients-title", catalogo: "catalog-title", existencias: "stock-title", pedidos: "orders-title" }[page]).focus());
}
function displayUser(session) {
  const { user } = session;
  const words = user.nombre.trim().split(/\s+/).filter(Boolean);
  const initials = words.slice(0, 2).map((word) => Array.from(word)[0]).join("").toLocaleUpperCase("es");
  document.querySelectorAll("[data-person-name]").forEach((item) => { item.textContent = user.nombre; });
  document.querySelectorAll("[data-person-role]").forEach((item) => { item.textContent = roleNames[user.rol]; });
  document.querySelectorAll("[data-initials]").forEach((item) => { item.textContent = initials || "P"; });
  document.querySelectorAll(".staff-only").forEach((item) => { item.hidden = !staff(user); });
  setText("greeting-name", words[0] || "de nuevo");
  setText("account-email", user.email);
  setText("account-lifetime", user.fecha_expiracion ? "Disponible hasta " + new Date(user.fecha_expiracion).toLocaleString("es-ES") : "Permanente");
  setText("account-expiry", `Hasta las ${new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit" }).format(new Date(session.expiresAt))}`);
  setText("home-subtitle", staff(user) ? "Todo preparado para seguir el ritmo de tu tienda." : "Tu catálogo y tus pedidos, en un mismo lugar.");
  setText("orders-label", staff(user) ? "Pedidos" : "Mis pedidos");
  setText("today", new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "long", year: "numeric" }).format(new Date()));
}
function renderOrders(orders) {
  $("orders-body").replaceChildren();
  $("orders-empty").hidden = orders.length !== 0;
  $("orders-table-wrap").hidden = orders.length === 0;
  for (const order of orders) {
    const row = document.createElement("tr");
    for (const text of [`#${order.id}`, shortDate.format(new Date(order.fecha_creacion))]) {
      const cell = document.createElement("td"); cell.textContent = text; row.append(cell);
    }
    const stateCell = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `state-badge state-${Object.hasOwn(stateNames, order.estado) ? order.estado : "pendiente"}`;
    badge.textContent = stateNames[order.estado] || "Sin información";
    stateCell.append(badge); row.append(stateCell);
    const total = document.createElement("td"); total.className = "amount";
    total.textContent = formatEuro(order.total); row.append(total);
    $("orders-body").append(row);
  }
}
async function refreshDashboard() {
  const session = currentSession();
  if (!session) return;
  dashboardRequest?.abort();
  const controller = new AbortController(); dashboardRequest = controller;
  const generation = ++dashboardGeneration;
  $("dashboard-error").hidden = true;
  $("orders-empty").hidden = true;
  $("orders-table-wrap").hidden = true;
  $("refresh-dashboard").disabled = true;
  $("home-panel").setAttribute("aria-busy", "true");
  setText("dashboard-status", "Cargando el resumen…");
  for (const id of ["products-count", "orders-count", "customers-count"]) { setText(id, "—"); $(id).classList.add("is-loading"); }
  const options = { token: session.token, signal: controller.signal };
  const queries = [request("/productos?limit=1", options), request("/pedidos?limit=3", options)];
  if (staff(session.user)) queries.push(request("/clientes?limit=1", options));
  const results = await Promise.allSettled(queries);
  if (generation !== dashboardGeneration || currentSession() !== session || controller.signal.aborted) return;
  if (results.some((result) => result.status === "rejected" && result.reason.status === 401)) { signOut("expired"); return; }
  const countIds = ["products-count", "orders-count", "customers-count"];
  let errors = false;
  results.forEach((result, index) => {
    $(countIds[index]).classList.remove("is-loading");
    if (result.status === "fulfilled" && Number.isSafeInteger(result.value.total)) {
      setText(countIds[index], String(result.value.total));
      if (index === 1) renderOrders(result.value.items);
    } else { errors = true; setText(countIds[index], "—"); }
  });
  setText("dashboard-status", errors ? "Parte del resumen no está disponible." : "Resumen actualizado.");
  if (errors) { setText("dashboard-error", "No hemos podido cargar todo el resumen. Pulsa Actualizar para volver a intentarlo."); $("dashboard-error").hidden = false; }
  $("refresh-dashboard").disabled = false;
  $("home-panel").setAttribute("aria-busy", "false");
}
const orders = createOrdersView({ onChanged: () => void refreshDashboard() });
const stock = createStockView();
const catalog = createCatalogView({ onChanged: () => void refreshDashboard() });
const clients = createClientsView({ onChanged: () => void refreshDashboard() });
function refreshLiveData({ full, types }) {
  if (document.querySelector("dialog[open]")) return false;
  const page = location.hash;
  if (page === "#catalogo") return full || types.has("catalogo.actualizado") ? catalog.refresh() : true;
  if (page === "#pedidos") return full || Array.from(types).some(type => type.startsWith("pedido.")) ? orders.refresh() : true;
  if (page === "#existencias") return full || types.has("stock.actualizado") ? stock.refresh() : true;
  if (page === "#clientes") return full ? clients.refresh() : true;
  if (page !== "#cuenta") void refreshDashboard();
  return true;
}
const live = createLiveUpdates({ onRefresh: refreshLiveData });
onSessionChange((session, reason) => {
  clients.reset();
  catalog.reset();
  stock.reset();
  orders.reset();
  live.start(session);
  if (!session) {
    accessMode("login");
    dashboardGeneration += 1; dashboardRequest?.abort();
    closeMenu();
    $("workspace-view").hidden = true; $("access-view").hidden = false;
    $("orders-body").replaceChildren();
    document.querySelectorAll("[data-person-name],[data-person-role],[data-initials]").forEach((item) => { item.textContent = ""; });
    for (const id of ["account-email", "account-expiry", "greeting-name", "home-subtitle"]) setText(id, "");
    for (const id of ["products-count", "orders-count", "customers-count"]) setText(id, "—");
    concealPassword();
    $("password").value = "";
    history.replaceState(null, "", location.pathname + location.search);
    document.title = "Acceso · PhreneticShoes";
    const messages = { expired: "Tu sesión ha caducado o ya no está disponible. Vuelve a entrar.", logout: "Has cerrado tu sesión correctamente.", unavailable: "Tu cuenta ya no está disponible. Inicia sesión de nuevo." };
    setText("session-notice", messages[reason] || ""); $("session-notice").hidden = !messages[reason];
    $("email").focus();
    return;
  }
  $("session-notice").hidden = true;
  $("login-error").hidden = true;
  $("access-view").hidden = true; $("workspace-view").hidden = false;
  displayUser(session); route(reason === "login");
  void refreshDashboard();
});
$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if ($("login-fields").disabled) return;
  const email = $("email").value;
  const password = $("password").value;
  $("password").value = "";
  concealPassword();
  $("login-error").hidden = true; $("session-notice").hidden = true;
  $("login-fields").disabled = true;
  $("login-form").setAttribute("aria-busy", "true");
  setText("login-button-label", "Entrando…");
  try { const result = await signIn(email, password); if (result?.mfaRequired) accessMode("mfa"); }
  catch (error) {
    if (error.name !== "AbortError") { setText("login-error", error.message || "No se ha podido iniciar sesión."); $("login-error").hidden = false; $("login-error").focus(); }
  } finally {
    $("login-fields").disabled = false;
    $("login-form").setAttribute("aria-busy", "false");
    setText("login-button-label", "Entrar en mi espacio");
  }
});
$("toggle-password").addEventListener("click", () => {
  const show = $("password").type === "password";
  $("password").type = show ? "text" : "password";
  setText("toggle-password", show ? "Ocultar" : "Mostrar");
  $("toggle-password").setAttribute("aria-label", show ? "Ocultar contraseña" : "Mostrar contraseña");
  $("toggle-password").setAttribute("aria-pressed", String(show));
});
document.querySelectorAll("[data-logout]").forEach((button) => button.addEventListener("click", () => signOut()));
$("refresh-dashboard").addEventListener("click", () => void refreshDashboard());
$("menu-button").addEventListener("click", () => { $("mobile-menu").showModal(); $("menu-button").setAttribute("aria-expanded", "true"); });
$("close-menu").addEventListener("click", closeMenu);
$("mobile-menu").addEventListener("keydown", (event) => {
  if (event.key !== "Tab") return;
  const controls = Array.from($("mobile-menu").querySelectorAll("a[href],button:not([disabled])"))
    .filter((item) => item.getClientRects().length > 0);
  const first = controls[0]; const last = controls.at(-1);
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
});
$("mobile-menu").addEventListener("close", () => $("menu-button").setAttribute("aria-expanded", "false"));
$("mobile-menu").querySelectorAll("a").forEach((link) => link.addEventListener("click", () => { closeMenu(); if (location.hash === link.hash) route(); }));
window.addEventListener("hashchange", () => route());
window.matchMedia("(min-width: 900px)").addEventListener("change", (event) => { if (event.matches) closeMenu(); });
function checkSession() { if (!document.hidden && Date.now() - lastValidation > 5000) { lastValidation = Date.now(); void validateSession(); } }
window.addEventListener("focus", checkSession);
document.addEventListener("visibilitychange", checkSession);
setInterval(checkSession, 60000);
document.title = "Acceso · PhreneticShoes";

function accessMode(mode) {
  $("login-form").hidden = mode !== "login";
  $("show-registration").hidden = mode !== "login";
  $("registration-form").hidden = mode !== "register";
  $("mfa-form").hidden = mode !== "mfa";
  $("login-title").hidden = mode !== "login";
  if (mode === "register") $("registration-name").focus();
  if (mode === "mfa") { $("mfa-code").value = ""; $("mfa-error").hidden = true; $("mfa-code").focus(); }
}
$("show-registration").addEventListener("click", () => { cancelChallenge(); accessMode("register"); });
for (const id of ["registration-back", "mfa-back"]) $(id).addEventListener("click", () => {
  cancelChallenge(); $("registration-form").reset(); $("mfa-form").reset(); accessMode("login"); $("email").focus();
});
$("registration-form").addEventListener("submit", async event => {
  event.preventDefault(); if ($("registration-fields").disabled) return;
  $("registration-error").hidden = true;
  const password = $("registration-password").value;
  if (password !== $("registration-confirm").value) {
    setText("registration-error", "Las contraseñas no coinciden."); $("registration-error").hidden = false; return;
  }
  const email = $("registration-email").value.trim();
  $("registration-fields").disabled = true; $("registration-back").disabled = true;
  try {
    await request("/auth/registro", { method: "POST", json: { nombre: $("registration-name").value.trim(), email,
      rol: $("registration-role").value, password } });
    $("registration-form").reset(); accessMode("login"); $("email").value = email;
    setText("session-notice", "Cuenta creada. Dispones de 3 horas desde el registro; después se borrarán automáticamente la cuenta y sus datos vinculados. Ya puedes iniciar sesión."); $("session-notice").hidden = false;
    $("password").focus();
  } catch (error) { setText("registration-error", error.message || "No se ha podido crear la cuenta."); $("registration-error").hidden = false; $("registration-error").focus(); }
  finally { $("registration-fields").disabled = false; $("registration-back").disabled = false; $("registration-password").value = $("registration-confirm").value = ""; }
});
$("mfa-form").addEventListener("submit", async event => {
  event.preventDefault(); if ($("mfa-fields").disabled) return;
  const code = $("mfa-code").value; $("mfa-code").value = "";
  $("mfa-fields").disabled = true; $("mfa-back").disabled = true; $("mfa-error").hidden = true;
  try { await verifyMfa(code); }
  catch (error) { if (error.name !== "AbortError") { setText("mfa-error", error.message || "No se ha podido verificar el código."); $("mfa-error").hidden = false; $("mfa-error").focus(); } }
  finally { $("mfa-fields").disabled = false; $("mfa-back").disabled = false; }
});
