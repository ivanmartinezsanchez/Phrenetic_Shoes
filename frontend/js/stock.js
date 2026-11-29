import { request } from "./api.js";
import { currentSession, signOut, validateSession } from "./auth.js";
import { containDialogFocus } from "./dialogs.js";

const $ = id => document.getElementById(id);
const text = (id, value) => { $(id).textContent = value; };
const MAX_STOCK = 2147483647;
const staff = session => session && ["admin", "operador"].includes(session.user.rol);

export function createStockView() {
  let visible = false, selected = null, product = null, reading = false, saving = false;
  let version = 0, readRequest, writeRequest, pending = null, uncertain = false;
  const dialog = $("stock-confirmation");
  const allowed = session => visible && staff(session) && currentSession() === session;
  function authorization(error) {
    if (error.status === 401) { signOut("expired"); return true; }
    if (error.status === 403) void validateSession();
    return false;
  }
  function controls() {
    $("stock-search-fields").disabled = saving || reading;
    $("stock-change-fields").disabled = !selected || reading || saving || uncertain;
    $("stock-review").disabled = !selected || reading || saving || uncertain;
    $("stock-reload").disabled = !selected || reading || saving;
    $("stock-confirm").disabled = saving || uncertain || !pending;
    $("stock-cancel").disabled = $("stock-close").disabled = saving;
    text("stock-confirm", saving ? "Guardando…" : "Confirmar cambio");
    $("stock-results").setAttribute("aria-busy", String(reading || saving));
  }
  function clearSelection() {
    version++; readRequest?.abort(); selected = product = pending = null;
    reading = false; uncertain = false;
    $("stock-card").hidden = true; $("stock-change-form").reset();
    $("stock-quantity").setCustomValidity(""); text("stock-preview", "");
    controls();
  }
  function render(variant, model) {
    selected = variant; product = model;
    text("stock-model-name", model.nombre); text("stock-sku", variant.sku);
    text("stock-identity", `Variante #${variant.id} · Modelo #${variant.producto_id} · Talla ${variant.talla} · ${variant.color}`);
    text("stock-current", String(variant.stock));
    text("stock-state", `${model.activo ? "Modelo activo" : "Modelo inactivo"} · ${variant.activo ? "Variante activa" : "Variante inactiva"}`);
    $("stock-inactive").hidden = model.activo && variant.activo;
    $("stock-card").hidden = false;
  }
  async function retrieve(path) {
    const session = currentSession(); if (!allowed(session) || saving) return;
    readRequest?.abort(); const controller = new AbortController(); readRequest = controller;
    const currentVersion = ++version; reading = true; selected = product = null;
    $("stock-card").hidden = true; $("stock-error").hidden = true;
    text("stock-status", "Consultando variante y modelo…"); controls();
    try {
      const variant = await request(path, { token: session.token, signal: controller.signal });
      const model = await request(`/productos/${variant.producto_id}`, { token: session.token, signal: controller.signal });
      if (!allowed(session) || currentVersion !== version) return;
      if (!Number.isInteger(variant.stock) || variant.stock < 0 || variant.stock > MAX_STOCK) throw new Error("No se ha podido interpretar el stock.");
      render(variant, model); uncertain = false;
      text("stock-status", "Stock consultado. Puede cambiar si otra persona registra una operación.");
      return variant;
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session) || currentVersion !== version) return;
      if (authorization(error)) return;
      text("stock-error", error.status === 404 ? "No se ha encontrado esa variante. Revisa el SKU o identificador." : error.message || "No se ha podido consultar el stock.");
      $("stock-error").hidden = false; text("stock-status", "Consulta no disponible.");
    } finally {
      if (currentVersion === version) { reading = false; controls(); preview(); }
    }
  }
  function quantity() {
    const input = $("stock-quantity"), value = Number(input.value);
    if (!input.value.trim() || !Number.isInteger(value) || value === 0 || value > MAX_STOCK || value < -MAX_STOCK || ($("stock-operation").value === "reposiciones" && value < 1)) return null;
    return value;
  }
  function preview() {
    const input = $("stock-quantity"), replenishment = $("stock-operation").value === "reposiciones";
    input.min = replenishment ? "1" : String(-MAX_STOCK); input.setCustomValidity("");
    const value = quantity();
    text("stock-quantity-help", replenishment ? "Unidades que se añaden: entero mayor que cero." : "Diferencia que se suma o resta, distinta de cero. Para pasar de 5 a 3, introduce -2.");
    if (!selected || value === null) { text("stock-preview", "Introduce una cantidad válida para ver el cálculo."); return; }
    text("stock-preview", `Resultado previsto: ${selected.stock} ${value > 0 ? "+" : "−"} ${Math.abs(value)} = ${selected.stock + value} unidades. El servidor comprobará el stock vigente.`);
  }
  async function review(event) {
    event.preventDefault(); const session = currentSession();
    if (!allowed(session) || !selected || saving || reading || uncertain) return;
    const amount = quantity();
    if (amount === null) {
      $("stock-quantity").setCustomValidity("Introduce un entero distinto de cero; una reposición debe ser positiva."); $("stock-quantity").reportValidity(); return;
    }
    const operation = $("stock-operation").value, id = selected.id;
    // Refresh before confirmation; PostgreSQL still decides using its locked row.
    const current = await retrieve(`/variantes/${id}`);
    if (!current || !allowed(session)) return;
    if (current.stock + amount < 0 || current.stock + amount > MAX_STOCK) {
      text("stock-error", "El resultado previsto queda fuera del rango permitido: de 0 a 2147483647. No se ha enviado ningún cambio.");
      $("stock-error").hidden = false; $("stock-error").focus(); return;
    }
    pending = { id: current.id, sku: current.sku, quantity: amount, operation };
    text("stock-confirm-title", operation === "reposiciones" ? "Confirmar reposición" : "Confirmar ajuste");
    text("stock-confirm-summary", `${current.sku}: ${current.stock} ${amount > 0 ? "+" : "−"} ${Math.abs(amount)} = ${current.stock + amount} unidades previstas.`);
    $("stock-confirm-error").hidden = true; text("stock-confirm-status", ""); controls(); dialog.showModal(); $("stock-cancel").focus();
  }
  async function save() {
    const session = currentSession(), change = pending;
    if (!allowed(session) || !change || saving || uncertain) return;
    saving = true; controls(); $("stock-confirm-error").hidden = true;
    text("stock-confirm-status", "Registrando el cambio…");
    const controller = new AbortController(); writeRequest = controller;
    try {
      const result = await request(`/variantes/${change.id}/${change.operation}`, {
        method: "POST", json: { cantidad: change.quantity }, token: session.token, signal: controller.signal });
      if (!allowed(session) || controller.signal.aborted) return;
      saving = false; pending = null; uncertain = false; dialog.close(); render(result, product);
      $("stock-quantity").value = ""; preview();
      text("stock-notice", `Cambio confirmado en ${result.sku}. Stock devuelto por el servidor: ${result.stock} unidades.`);
      $("stock-notice").hidden = false; $("stock-notice").focus(); text("stock-status", "Operación registrada. Actualiza para consultar cambios posteriores.");
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session) || authorization(error)) return;
      uncertain = Boolean(error.uncertain);
      text("stock-confirm-error", uncertain ? "No podemos confirmar si se aplicó. No repitas el envío: cierra y consulta el stock. Sin historial de movimientos, el valor actual puede no bastar para atribuir un cambio si hubo otras operaciones." : error.status === 409 ? "El stock vigente ya no permite esta operación. Cierra y actualiza la variante antes de volver a calcular." : error.message || "No se ha podido registrar el cambio.");
      // A rejected write must also be recalculated before another attempt.
      pending = null; $("stock-confirm-error").hidden = false; $("stock-confirm-error").focus();
    } finally {
      if (currentSession() === session) { saving = false; controls(); text("stock-confirm-status", ""); }
    }
  }
  function hide() {
    visible = false; version++; readRequest?.abort(); writeRequest?.abort(); dialog.close(); reading = saving = false;
  }
  function reset() {
    hide(); clearSelection(); $("stock-search-form").reset();
    for (const id of ["stock-notice", "stock-error", "stock-confirm-error"]) { text(id, ""); $(id).hidden = true; }
    for (const id of ["stock-model-name", "stock-sku", "stock-identity", "stock-current", "stock-state", "stock-status", "stock-confirm-summary"]) text(id, "");
  }
  $("stock-search-form").addEventListener("submit", event => {
    event.preventDefault(); if (reading || saving) return;
    const value = $("stock-query").value.trim();
    $("stock-query").setCustomValidity("");
    if ($("stock-search-type").value === "id" && (!/^[1-9]\d{0,18}$/.test(value) || BigInt(value) > 9223372036854775807n)) {
      $("stock-query").setCustomValidity("Introduce un identificador entero positivo válido."); $("stock-query").reportValidity(); return;
    }
    $("stock-notice").hidden = true; $("stock-quantity").value = "";
    void retrieve($("stock-search-type").value === "id" ? `/variantes/${value}` : `/variantes/sku/${encodeURIComponent(value.toUpperCase())}`);
  });
  $("stock-query").addEventListener("input", () => { $("stock-query").setCustomValidity(""); if (!saving) clearSelection(); });
  $("stock-search-type").addEventListener("change", () => { $("stock-query").value = ""; $("stock-query").setCustomValidity(""); clearSelection(); });
  $("stock-reload").addEventListener("click", () => { if (selected) { $("stock-notice").hidden = true; void retrieve(`/variantes/${selected.id}`); } });
  $("stock-operation").addEventListener("change", preview); $("stock-quantity").addEventListener("input", preview);
  $("stock-change-form").addEventListener("submit", event => void review(event));
  $("stock-confirm").addEventListener("click", () => void save());
  for (const id of ["stock-close", "stock-cancel"]) $(id).addEventListener("click", () => { if (!saving) dialog.close(); });
  containDialogFocus(dialog); dialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
  dialog.addEventListener("close", () => { if (!dialog.open && !saving) { pending = null; controls(); } });
  controls(); preview();
  return { show() { if (staff(currentSession())) visible = true; }, hide, reset, refresh() { if (!visible) return true; if (dialog.open || saving || reading || $("stock-quantity").value || document.activeElement?.closest("#stock-search-form,#stock-change-form")) return false; if (selected) void retrieve(`/variantes/${selected.id}`); return true; } };
}
