import { request } from "./api.js";
import { currentSession, signOut, validateSession } from "./auth.js";
import { formatEuro } from "./format.js";
import { containDialogFocus } from "./dialogs.js";

const $ = id => document.getElementById(id);
const staff = session => session && ["admin", "operador"].includes(session.user.rol);
const text = (id, value) => { $(id).textContent = value; };

export function createCatalogView({ onChanged }) {
  let visible = false, offset = 0, total = 0, loading = false, generation = 0;
  let listRequest, formRequest, saving = false, uncertain = false, preparing = false;
  let selection = null, operation = null, lastFilters = "";
  const filterSignature = () => ["model", "size", "color", "available", "active", "limit"].map(id => $("catalog-" + id).value).join("\u0000");
  const dialog = $("catalog-editor");
  const limit = () => Number($("catalog-limit").value);
  const allowed = session => visible && session && currentSession() === session;
  const mayWrite = session => allowed(session) && staff(session);
  function authorization(error) {
    if (error.status === 401) { signOut("expired"); return true; }
    if (error.status === 403) void validateSession();
    return false;
  }
  function action(parent, label, handler, danger = false) {
    const button = document.createElement("button");
    button.type = "button"; button.className = danger ? "row-action row-action-danger" : "row-action";
    button.textContent = label; button.addEventListener("click", handler); parent.append(button);
  }
  function element(tag, value, className) {
    const item = document.createElement(tag); if (value !== undefined) item.textContent = value;
    if (className) item.className = className; return item;
  }
  function pagination(available) {
    const pages = Math.max(1, Math.ceil(total / limit()));
    text("catalog-page", available ? `${Math.floor(offset / limit()) + 1} / ${pages}` : "—");
    text("catalog-range", available ? total ? `Mostrando ${offset + 1}–${Math.min(offset + limit(), total)} de ${total} modelos` : "0 modelos" : "Paginación no disponible");
    $("catalog-prev").disabled = !available || loading || offset === 0;
    $("catalog-next").disabled = !available || loading || offset + limit() >= total;
    $("catalog-refresh").disabled = loading;
  }
  function render(products, session) {
    $("catalog-cards").replaceChildren(); $("catalog-empty").hidden = products.length !== 0;
    for (const product of products) {
      const card = element("article", undefined, "catalog-card");
      const heading = element("div", undefined, "catalog-card-heading");
      const name = element("div"); name.append(element("p", `Modelo #${product.id}`, "section-kicker"), element("h2", product.nombre));
      heading.append(name, element("p", formatEuro(product.precio), "catalog-price")); card.append(heading);
      const metadata = element("p", `${product.marca || "Sin marca"} · ${product.activo ? "Activo" : "Inactivo"}`, "muted");
      card.append(metadata, element("p", product.descripcion || "Sin descripción.", "catalog-description"));
      if (staff(session)) {
        const actions = element("div", undefined, "row-actions catalog-actions");
        action(actions, "Editar modelo", () => void open("product", product));
        if (product.activo) {
          action(actions, "Añadir variante", () => void open("variant", product));
          action(actions, "Desactivar modelo", () => void open("disable-product", product), true);
        } else action(actions, "Reactivar modelo", () => void open("enable-product", product));
        card.append(actions);
      }
      if (!product.variantes.length) card.append(element("p", "Sin variantes que coincidan con estos filtros.", "muted"));
      else {
        const region = element("div", undefined, "table-scroll catalog-variants"); region.tabIndex = 0;
        region.setAttribute("role", "region"); region.setAttribute("aria-label", `Variantes de ${product.nombre}, tabla desplazable`);
        const table = element("table"), head = element("thead"), header = element("tr"), body = element("tbody");
        table.append(element("caption", `Variantes de ${product.nombre}`, "sr-only"));
        for (const label of ["SKU", "Talla", "Color", "Stock", "Estado", ...(staff(session) ? ["Acciones"] : [])]) {
          const th = element("th", label); th.scope = "col"; header.append(th);
        }
        head.append(header);
        for (const variant of product.variantes) {
          const row = element("tr");
          const available = product.activo && variant.activo && variant.stock > 0;
          for (const value of [variant.sku, variant.talla, variant.color, variant.stock,
            !variant.activo ? "Inactiva" : !product.activo ? "Modelo inactivo" : available ? "Disponible" : "Sin stock"]) row.append(element("td", value));
          if (staff(session)) {
            const cell = element("td");
            if (variant.activo) action(cell, "Desactivar variante", () => void open("disable-variant", variant), true);
            else action(cell, "Reactivar variante", () => void open("enable-variant", variant));
            row.append(cell);
          }
          body.append(row);
        }
        table.append(head, body); region.append(table); card.append(region);
      }
      $("catalog-cards").append(card);
    }
  }
  async function load({ last = false, adjust = true } = {}) {
    const session = currentSession(); if (!allowed(session)) return;
    listRequest?.abort(); const controller = new AbortController(); listRequest = controller;
    const version = ++generation; loading = true; pagination(false);
    $("catalog-cards").replaceChildren(); $("catalog-error").hidden = true; $("catalog-empty").hidden = true;
    $("catalog-results").setAttribute("aria-busy", "true"); text("catalog-status", "Cargando catálogo…");
    lastFilters = filterSignature();
    const query = new URLSearchParams({ limit: String(limit()), offset: String(offset) });
    for (const [field, parameter] of [["model", "modelo"], ["size", "talla"], ["color", "color"], ["available", "disponible"], ["active", "activo"]]) {
      const value = $("catalog-" + field).value.trim();
      if (value && (staff(session) || !["active", "available"].includes(field))) query.set(parameter, value);
    }
    try {
      const page = await request(`/productos?${query}`, { token: session.token, signal: controller.signal });
      if (!allowed(session) || version !== generation) return;
      if (!Array.isArray(page.items) || !Number.isSafeInteger(page.total) || page.total < 0 || page.items.some(p => !Array.isArray(p.variantes))) throw new Error("No se ha podido interpretar el catálogo.");
      total = page.total;
      const lastOffset = total ? Math.floor((total - 1) / limit()) * limit() : 0;
      if (adjust && ((last && offset !== lastOffset) || offset > lastOffset)) { offset = lastOffset; await load({ adjust: false }); return; }
      render(page.items, session); text("catalog-status", "Catálogo actualizado."); loading = false; pagination(true);
    } catch (error) {
      if (error.name === "AbortError" || !allowed(session) || version !== generation) return;
      if (authorization(error)) return;
      text("catalog-error", error.message || "No se ha podido cargar el catálogo."); $("catalog-error").hidden = false;
      text("catalog-status", "Catálogo no disponible. Puedes actualizarlo.");
    } finally {
      if (version === generation) { loading = false; $("catalog-refresh").disabled = false; $("catalog-results").setAttribute("aria-busy", "false"); }
    }
  }
  function controls() {
    $("catalog-fields").disabled = saving || preparing;
    $("catalog-save").disabled = saving || preparing || uncertain;
    $("catalog-cancel").disabled = $("catalog-close").disabled = saving;
    text("catalog-save", saving ? "Guardando…" : operation?.startsWith("disable") ? "Confirmar desactivación" : operation?.startsWith("enable") ? "Confirmar reactivación" : "Guardar");
    $("catalog-save").classList.toggle("button-danger", Boolean(operation?.startsWith("disable")));
    $("catalog-form").setAttribute("aria-busy", String(saving || preparing));
  }
  function showError(message) {
    text("catalog-form-error", message); $("catalog-form-error").hidden = false; $("catalog-form-error").focus();
  }
  async function open(mode, record = null) {
    const session = currentSession(); if (!mayWrite(session) || saving) return;
    formRequest?.abort(); operation = mode; selection = record; uncertain = false;
    preparing = mode === "product" && Boolean(record);
    $("catalog-form").reset(); $("catalog-form-error").hidden = true;
    for (const kind of ["product", "variant", "disable"]) {
      const active = kind === "disable" ? (mode.startsWith("disable") || mode.startsWith("enable")) : mode === kind;
      $("catalog-" + kind + "-fields").hidden = !active;
      for (const input of $("catalog-" + kind + "-fields").querySelectorAll("input,select,textarea")) input.disabled = !active;
    }
    $("product-name").readOnly = false;
    for (const id of ["product-name", "product-price"]) $(id).setCustomValidity("");
    const titles = { product: record ? "Editar modelo" : "Nuevo modelo", variant: "Nueva variante", "disable-product": "¿Desactivar el modelo?", "disable-variant": "¿Desactivar la variante?", "enable-product": "¿Reactivar el modelo?", "enable-variant": "¿Reactivar la variante?" };
    text("catalog-editor-title", titles[mode]); text("catalog-form-status", preparing ? "Recuperando el modelo actual…" : "");
    text("catalog-selected", record ? `${record.nombre || record.sku} · #${record.id}` : "");
    text("catalog-state-description", mode === "enable-product" ? "El modelo volverá a estar activo. Sus variantes conservan su propio estado: las desactivadas deben reactivarse por separado. Se conservan precios, stock e historial." : mode === "enable-variant" ? "La variante volverá a estar activa, con el mismo SKU y stock. Solo estará disponible si su modelo también está activo y tiene unidades. Se conserva el historial." : "Dejará de estar disponible para nuevos pedidos. Se conservarán los registros, stock y pedidos anteriores. Puedes reactivarlo desde esta pantalla.");
    $("product-name-note").hidden = true;
    controls(); dialog.showModal();
    if (mode.startsWith("disable") || mode.startsWith("enable")) { $("catalog-cancel").focus(); return; }
    if (!preparing) { $(mode === "variant" ? "variant-size" : "product-name").focus(); return; }
    const controller = new AbortController(); formRequest = controller;
    try {
      const current = await request(`/productos/${record.id}`, { token: session.token, signal: controller.signal });
      if (!mayWrite(session) || !dialog.open || controller.signal.aborted) return;
      selection = current;
      for (const [id, value] of [["name", current.nombre], ["price", current.precio], ["brand", current.marca], ["description", current.descripcion]]) $("product-" + id).value = value ?? "";
      $("product-name").readOnly = current.variantes.length > 0;
      $("product-name-note").hidden = !current.variantes.length;
      preparing = false; controls(); text("catalog-form-status", ""); $("product-price").focus();
    } catch (error) {
      if (error.name !== "AbortError" && mayWrite(session) && dialog.open && !authorization(error)) showError(error.message);
    }
  }
  async function save(event) {
    event.preventDefault(); const session = currentSession();
    if (!mayWrite(session) || saving || preparing || uncertain) return;
    const mode = operation, record = selection;
    let path, method = "POST", data;
    if (mode === "product") {
      const name = $("product-name").value.trim();
      const price = $("product-price").value.trim().replace(",", ".");
      if (!name) { $("product-name").setCustomValidity("Escribe un nombre."); $("product-name").reportValidity(); return; }
      if (!/^(?:0|[1-9]\d{0,7})(?:\.\d{1,2})?$/.test(price) || !/[1-9]/.test(price)) {
        $("product-price").setCustomValidity("Introduce un precio mayor que cero, hasta 99999999,99 y con un máximo de dos decimales."); $("product-price").reportValidity(); return;
      }
      data = { nombre: name, precio: price, marca: $("product-brand").value.trim() || null, descripcion: $("product-description").value.trim() || null };
      path = record ? `/productos/${record.id}` : "/productos"; method = record ? "PUT" : "POST";
    } else if (mode === "variant") {
      data = { producto_id: record.id, talla: $("variant-size").value, color: $("variant-color").value, stock: Number($("variant-stock").value) };
      path = "/variantes";
    } else if (mode === "disable-product" || mode === "disable-variant") {
      path = `/${mode === "disable-product" ? "productos" : "variantes"}/${record.id}`; method = "DELETE";
    } else if (mode === "enable-product" || mode === "enable-variant") {
      path = `/${mode === "enable-product" ? "productos" : "variantes"}/${record.id}/reactivar`;
    } else return;
    saving = true; controls(); $("catalog-form-error").hidden = true;
    const controller = new AbortController(); formRequest = controller;
    try {
      await request(path, { method, json: data, token: session.token, signal: controller.signal });
      if (!mayWrite(session) || controller.signal.aborted) return;
      saving = false; dialog.close();
      text("catalog-notice", mode.startsWith("disable") ? "Registro desactivado. Se conserva el historial. Los filtros pueden ocultarlo." : mode.startsWith("enable") ? "Registro reactivado. Se conservan datos e historial. La disponibilidad depende del estado del modelo y la variante y de su stock; los filtros pueden ocultarlo." : "Guardado correctamente. Los filtros actuales pueden ocultar el registro; límpialos para consultarlo.");
      $("catalog-notice").hidden = false;
      await load({ last: mode === "product" && !record });
      if (allowed(session)) { $("catalog-notice").focus(); onChanged(); }
    } catch (error) {
      if (error.name === "AbortError" || !mayWrite(session) || authorization(error)) return;
      uncertain = Boolean(error.uncertain);
      showError(uncertain ? "No podemos confirmar si se ha guardado. Cierra y actualiza el catálogo antes de repetir." : error.status === 409 ? mode === "variant" ? "La variante ya existe, el modelo está inactivo o necesita un código SKU acordado. Actualiza el catálogo y revisa talla y color." : "El modelo tiene variantes y no se puede renombrar. Actualiza antes de editar." : error.message);
    } finally {
      if (currentSession() === session) { saving = false; controls(); text("catalog-form-status", ""); }
    }
  }
  function hide() {
    visible = false; generation++; listRequest?.abort(); formRequest?.abort(); dialog.close(); saving = false; loading = false;
  }
  function reset() {
    hide(); selection = operation = null; offset = total = 0; preparing = uncertain = false;
    $("catalog-filters").reset(); $("catalog-form").reset(); $("catalog-cards").replaceChildren();
    text("catalog-selected", ""); text("catalog-form-error", "");
    $("catalog-notice").hidden = $("catalog-error").hidden = true; pagination(false);
  }
  $("catalog-new").addEventListener("click", () => void open("product"));
  $("catalog-form").addEventListener("submit", save);
  $("catalog-filters").addEventListener("submit", event => { event.preventDefault(); offset = 0; $("catalog-notice").hidden = true; void load(); });
  $("catalog-clear").addEventListener("click", () => { $("catalog-filters").reset(); offset = 0; void load(); });
  $("catalog-refresh").addEventListener("click", () => void load());
  $("catalog-limit").addEventListener("change", () => { offset = 0; void load(); });
  $("catalog-prev").addEventListener("click", () => { if (!loading) { offset = Math.max(0, offset-limit()); void load(); } });
  $("catalog-next").addEventListener("click", () => { if (!loading) { offset += limit(); void load(); } });
  for (const id of ["catalog-close", "catalog-cancel"]) $(id).addEventListener("click", () => { if (!saving) dialog.close(); });
  for (const id of ["product-name", "product-price"]) $(id).addEventListener("input", () => $(id).setCustomValidity(""));
  containDialogFocus(dialog);
  dialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
  dialog.addEventListener("close", () => { if (!dialog.open && !saving) { formRequest?.abort(); selection = operation = null; $("catalog-form").reset(); } });
  return { show() { if (currentSession()) { visible = true; void load(); } }, hide, reset, refresh() { if (!visible) return true; if (dialog.open || saving || loading || filterSignature() !== lastFilters || document.activeElement?.closest("#catalog-filters")) return false; void load(); return true; } };
}
