import { request } from "./api.js";
import { currentSession, signOut, validateSession } from "./auth.js";
import { containDialogFocus } from "./dialogs.js";

const $ = id => document.getElementById(id);
const staff = session => session && ["admin", "operador"].includes(session.user.rol);
const text = (id, value) => { $(id).textContent = value; };

export function createClientsView({ onChanged }) {
  let visible = false, offset = 0, total = 0, loading = false, version = 0, listAvailable = false;
  let deleting = false;
  let listRequest, dialogRequest, selected = null, saving = false, editorLoading = false, uncertain = false;
  const editor = $("client-editor"), confirmation = $("client-deactivate");
  const limit = () => Number($("clients-limit").value);
  const allowed = session => visible && staff(session) && currentSession() === session;
  function handleAuthorization(error) {
    if (error.status === 401) { signOut("expired"); return true; }
    if (error.status === 403) void validateSession();
    return false;
  }
  function updatePagination() {
    if (!listAvailable) {
      text("clients-range", loading ? "Esperando el listado…" : "Paginación no disponible");
      text("clients-page", "—");
      for (const id of ["clients-first", "clients-prev", "clients-next", "clients-last"]) $(id).disabled = true;
      $("clients-refresh").disabled = loading;
      return;
    }
    const pages = Math.max(1, Math.ceil(total / limit()));
    text("clients-page", `${Math.floor(offset / limit()) + 1} / ${pages}`);
    text("clients-range", total ? `Mostrando ${offset + 1}–${Math.min(offset + limit(), total)} de ${total} fichas` : "0 fichas");
    $("clients-first").disabled = $("clients-prev").disabled = loading || offset === 0;
    $("clients-next").disabled = $("clients-last").disabled = loading || offset + limit() >= total;
    $("clients-refresh").disabled = loading;
  }
  function addAction(container, label, client, handler, danger = false) {
    const button = document.createElement("button");
    button.type = "button"; button.className = danger ? "row-action row-action-danger" : "row-action";
    button.textContent = label; button.setAttribute("aria-label", `${label} a ${client.nombre}, ficha ${client.id}`);
    button.addEventListener("click", () => handler(client)); container.append(button);
  }
  function render(clients) {
    $("clients-body").replaceChildren();
    $("clients-empty").hidden = clients.length !== 0; $("clients-table-wrap").hidden = clients.length === 0;
    for (const client of clients) {
      const row = document.createElement("tr");
      const name = document.createElement("td");
      const strong = document.createElement("strong"); strong.textContent = client.nombre;
      const id = document.createElement("small"); id.textContent = `Ficha #${client.id}`;
      name.append(strong, id); row.append(name);
      for (const value of [client.email, client.telefono || "—"]) {
        const cell = document.createElement("td"); cell.textContent = value; row.append(cell);
      }
      const state = document.createElement("td"), badge = document.createElement("span");
      badge.className = `state-badge ${client.activo ? "state-completado" : "state-cancelado"}`;
      badge.textContent = client.activo ? "Activo" : "Inactivo"; state.append(badge); row.append(state);
      const actions = document.createElement("td"), group = document.createElement("div"); group.className = "row-actions";
      addAction(group, "Editar", client, client => openEditor(client));
      addAction(group, client.activo ? "Desactivar" : "Reactivar", client, openConfirmation, client.activo);
      if (currentSession()?.user.rol === "admin") addAction(group, "Borrar definitivamente", client, client => openConfirmation(client, true), true);
      actions.append(group); row.append(actions); $("clients-body").append(row);
    }
  }
  async function load({ goLast = false, adjust = true } = {}) {
    const session = currentSession(); if (!allowed(session)) return;
    listRequest?.abort(); const controller = new AbortController(); listRequest = controller;
    const requestVersion = ++version; loading = true; listAvailable = false; updatePagination();
    $("clients-error").hidden = true; $("clients-empty").hidden = true; $("clients-table-wrap").hidden = true;
    $("clients-body").replaceChildren(); $("clients-results").setAttribute("aria-busy", "true");
    text("clients-status", "Cargando clientes…");
    const query = new URLSearchParams({ limit: String(limit()), offset: String(offset) });
    const active = $("clients-active").value; if (active !== "") query.set("activo", active);
    try {
      const page = await request(`/clientes?${query}`, { token: session.token, signal: controller.signal });
      if (!allowed(session) || requestVersion !== version) return;
      if (!Array.isArray(page.items) || !Number.isSafeInteger(page.total) || page.total < 0) throw new Error("No se ha podido interpretar el listado.");
      total = page.total; listAvailable = true;
      const lastOffset = total ? Math.floor((total - 1) / limit()) * limit() : 0;
      if (adjust && ((goLast && active !== "false" && offset !== lastOffset) || offset > lastOffset)) {
        offset = lastOffset; await load({ adjust: false }); return;
      }
      render(page.items); text("clients-status", "Listado actualizado.");
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session) || requestVersion !== version) return;
      if (handleAuthorization(error)) return;
      text("clients-error", error.message || "No se han podido cargar los clientes."); $("clients-error").hidden = false;
      text("clients-status", "Listado no disponible. Puedes volver a actualizarlo.");
    } finally {
      if (requestVersion === version) { loading = false; updatePagination(); $("clients-results").setAttribute("aria-busy", "false"); }
    }
  }
  function editorControls() {
    $("client-fields").disabled = saving || editorLoading;
    $("client-save").disabled = saving || editorLoading || uncertain;
    $("client-editor-close").disabled = $("client-editor-cancel").disabled = saving;
    text("client-save", saving ? "Guardando…" : "Guardar cliente");
    $("client-form").setAttribute("aria-busy", String(saving || editorLoading));
  }
  async function openEditor(client = null) {
    const session = currentSession(); if (!allowed(session) || saving) return;
    selected = client; uncertain = false; editorLoading = Boolean(client);
    $("client-form").reset(); $("client-name").setCustomValidity("");
    text("client-editor-title", client ? "Editar cliente" : "Nuevo cliente");
    $("client-editor-error").hidden = true; $("client-inactive-note").hidden = true;
    text("client-editor-status", client ? "Recuperando la ficha actual…" : "");
    editorControls(); editor.showModal();
    if (!client) { $("client-name").focus(); return; }
    const controller = new AbortController(); dialogRequest = controller;
    try {
      const current = await request(`/clientes/${client.id}`, { token: session.token, signal: controller.signal });
      if (!allowed(session) || !editor.open || controller.signal.aborted) return;
      selected = current;
      $("client-name").value = current.nombre; $("client-email").value = current.email;
      $("client-phone").value = current.telefono || ""; $("client-inactive-note").hidden = current.activo;
      editorLoading = false; editorControls(); text("client-editor-status", ""); $("client-name").focus();
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session) || !editor.open) return;
      if (handleAuthorization(error)) return;
      text("client-editor-status", "No se ha podido recuperar la ficha.");
      showEditorError(error.message || "Cierra y vuelve a intentarlo.");
    }
  }
  function showEditorError(message) {
    text("client-editor-error", message); $("client-editor-error").hidden = false; $("client-editor-error").focus();
  }
  async function save(event) {
    event.preventDefault(); const session = currentSession();
    if (!allowed(session) || saving || editorLoading || uncertain) return;
    if (!$("client-name").value.trim()) { $("client-name").setCustomValidity("Escribe un nombre que no esté vacío."); $("client-name").reportValidity(); return; }
    const data = { nombre: $("client-name").value.trim(), email: $("client-email").value.trim(), telefono: $("client-phone").value.trim() || null };
    const client = selected; saving = true; editorControls(); $("client-editor-error").hidden = true;
    text("client-editor-status", "Guardando la ficha…");
    const controller = new AbortController(); dialogRequest = controller;
    try {
      const result = await request(client ? `/clientes/${client.id}` : "/clientes", {
        method: client ? "PUT" : "POST", json: data, token: session.token, signal: controller.signal });
      if (!allowed(session) || controller.signal.aborted) return;
      saving = false; editor.close();
      text("clients-notice", `Ficha #${result.id} ${client ? "actualizada" : "creada"} correctamente.${!client && $("clients-active").value === "false" ? " La nueva ficha está activa y no aparece con el filtro de inactivos." : ""}`);
      $("clients-notice").hidden = false;
      await load({ goLast: !client }); if (allowed(session)) $("clients-notice").focus(); onChanged();
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session)) return;
      if (handleAuthorization(error)) return;
      uncertain = Boolean(error.uncertain);
      showEditorError(uncertain ? "No podemos confirmar si la ficha se ha guardado. Cierra este formulario y actualiza el listado antes de repetir la operación." : error.status === 409 ? "Ese correo ya está registrado. Utiliza otro correo." : error.message || "No se ha podido guardar la ficha.");
    } finally {
      if (currentSession() === session) { saving = false; editorControls(); text("client-editor-status", ""); }
    }
  }
  function confirmationControls() {
    for (const id of ["client-deactivate-confirm", "client-deactivate-cancel", "client-deactivate-close"]) $(id).disabled = saving;
    if (uncertain) $("client-deactivate-confirm").disabled = true;
    const activating = !deleting && selected && !selected.activo;
    text("client-deactivate-confirm", saving ? "Guardando…" : deleting ? "Borrar definitivamente" : activating ? "Reactivar cliente" : "Desactivar cliente");
    $("client-deactivate-confirm").classList.toggle("button-danger", !activating);
    $("client-deactivate-confirm").classList.toggle("button-primary", Boolean(activating));
  }
  function openConfirmation(client, permanent = false) {
    if (!allowed(currentSession()) || saving) return;
    selected = client; uncertain = false; deleting = permanent;
    if (deleting && currentSession()?.user.rol !== "admin") return;
    text("client-deactivate-title", deleting ? "¿Borrar definitivamente esta ficha y sus pedidos?" : client.activo ? "¿Desactivar esta ficha?" : "¿Reactivar esta ficha?");
    text("client-state-description", deleting ? "Se borrarán el cliente, su cuenta de acceso vinculada si existe, TODOS sus pedidos, detalles y avisos guardados. No se puede deshacer. Solo se devolverá stock de pedidos pendientes. La cuenta borrada perderá el acceso. Administradores y operadores se conservan. Si hay un aviso en envío, el borrado se bloqueará. Puedes cancelar y utilizar Desactivar para conservar el historial." : client.activo ? "No podrá utilizarse en nuevos pedidos. Sus pedidos anteriores se conservarán. Si tiene una cuenta vinculada, también perderá el acceso." : "Volverá a estar disponible para nuevos pedidos. Conserva sus datos e historial. Si tiene una cuenta vinculada y habilitada, podrá volver a acceder.");
    text("client-deactivate-cancel", deleting ? "Cancelar, conservar todo" : client.activo ? "Mantener activo" : "Mantener inactivo");
    text("client-deactivate-name", `${client.nombre} · Ficha #${client.id}`);
    $("client-deactivate-error").hidden = true; text("client-deactivate-status", "");
    $("client-deactivate-close").setAttribute("aria-label", "Cerrar confirmación de cliente");
    confirmationControls(); confirmation.showModal(); $("client-deactivate-cancel").focus();
  }
  async function deactivate() {
    const session = currentSession(), client = selected;
    if (!allowed(session) || saving || uncertain || !client) return;
    const activating = !deleting && !client.activo;
    if (deleting && session.user.rol !== "admin") return;
    saving = true; confirmationControls(); text("client-deactivate-status", "Guardando estado de la ficha…");
    const controller = new AbortController(); dialogRequest = controller;
    try {
      await request(deleting ? `/clientes/${client.id}/definitivo?confirmacion=true` : activating ? `/clientes/${client.id}/reactivar` : `/clientes/${client.id}`, { method: activating ? "POST" : "DELETE", token: session.token, signal: controller.signal });
      if (!allowed(session) || controller.signal.aborted) return;
      saving = false; confirmation.close(); text("clients-notice", deleting ? `Ficha #${client.id} y sus pedidos eliminados definitivamente.` : `Ficha #${client.id} ${activating ? "reactivada" : "desactivada"}. Se conservan sus pedidos anteriores.`);
      $("clients-notice").hidden = false; await load(); if (allowed(session)) $("clients-notice").focus(); onChanged();
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session)) return;
      if (handleAuthorization(error)) return;
      uncertain = Boolean(error.uncertain);
      text("client-deactivate-error", uncertain ? "No podemos confirmar el resultado. Cierra y actualiza el listado antes de repetir." : deleting && error.status === 409 ? "Borrado bloqueado: puede haber un aviso en envío o una devolución de stock que supera el máximo. Conserva la ficha o utiliza Desactivar." : error.message || "No se ha podido cambiar el estado de la ficha.");
      $("client-deactivate-error").hidden = false; $("client-deactivate-error").focus();
    } finally {
      if (currentSession() === session) { saving = false; confirmationControls(); text("client-deactivate-status", ""); }
    }
  }
  function hide() {
    visible = false; version += 1; listRequest?.abort(); dialogRequest?.abort();
    editor.close(); confirmation.close(); saving = false; loading = false;
  }
  function reset() {
    hide(); offset = total = 0; listAvailable = false; selected = null; uncertain = false; editorLoading = false;
    $("client-form").reset(); $("client-fields").disabled = false;
    $("clients-body").replaceChildren(); text("client-deactivate-name", "");
    for (const id of ["clients-notice", "clients-error", "client-editor-error", "client-deactivate-error"]) { text(id, ""); $(id).hidden = true; }
    $("clients-active").value = ""; $("clients-limit").value = "10";
  }
  $("client-new").addEventListener("click", () => openEditor());
  $("client-form").addEventListener("submit", save);
  $("client-name").addEventListener("input", () => $("client-name").setCustomValidity(""));
  for (const id of ["client-editor-close", "client-editor-cancel"]) $(id).addEventListener("click", () => { if (!saving) editor.close(); });
  for (const id of ["client-deactivate-close", "client-deactivate-cancel"]) $(id).addEventListener("click", () => { if (!saving) confirmation.close(); });
  for (const dialog of [editor, confirmation]) {
    containDialogFocus(dialog);
    dialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
    dialog.addEventListener("close", () => { if (!saving && !editor.open && !confirmation.open) { dialogRequest?.abort(); selected = null; $("client-form").reset(); } });
  }
  $("client-deactivate-confirm").addEventListener("click", deactivate);
  $("clients-refresh").addEventListener("click", () => void load());
  for (const id of ["clients-active", "clients-limit"]) $(id).addEventListener("change", () => { offset = 0; $("clients-notice").hidden = true; void load(); });
  for (const [id, next] of [["clients-first", () => 0], ["clients-prev", () => Math.max(0, offset - limit())], ["clients-next", () => offset + limit()], ["clients-last", () => total ? Math.floor((total - 1) / limit()) * limit() : 0]]) {
    $(id).addEventListener("click", () => { if (!loading) { offset = next(); void load(); } });
  }
  return { show() { if (staff(currentSession())) { visible = true; void load(); } }, hide, reset, refresh() { if (!visible) return true; if (editor.open || confirmation.open || saving || loading) return false; void load(); return true; } };
}
