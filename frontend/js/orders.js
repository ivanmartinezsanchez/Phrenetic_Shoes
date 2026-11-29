import { request } from "./api.js";
import { currentSession, signOut, validateSession } from "./auth.js";
import { containDialogFocus } from "./dialogs.js";
import { formatEuro } from "./format.js";

const $ = id => document.getElementById(id);
const text = (id, value) => { $(id).textContent = value; };
const staff = session => session && ["admin", "operador"].includes(session.user.rol);
const states = { pendiente: "Pendiente", completado: "Completado", cancelado: "Cancelado" };
const dateFormat = new Intl.DateTimeFormat("es-ES", { dateStyle: "short", timeStyle: "short" });
const validId = value => /^[1-9]\d{0,15}$/.test(String(value)) && Number.isSafeInteger(Number(value));
const cents = value => { const match = /^(\d+)\.(\d{2})$/.exec(String(value)); if (!match) throw new Error("Precio no disponible."); return BigInt(match[1]) * 100n + BigInt(match[2]); };
const decimal = value => `${value / 100n}.${String(value % 100n).padStart(2, "0")}`;
const node = (tag, value, cls) => { const item = document.createElement(tag); if (value !== undefined) item.textContent = value; if (cls) item.className = cls; return item; };

export function createOrdersView({ onChanged }) {
  let visible = false, offset = 0, total = 0, listVersion = 0, detailVersion = 0;
  let listRequest, detailRequest, formRequest, transitionRequest, exportRequest;
  let loading = false, exporting = false, preparing = false, saving = false, uncertain = false;
  let lines = new Map(), customer = null, transition = null, detail = null;
  let applied = new URLSearchParams();
  const editor = $("order-editor"), viewer = $("order-viewer"), confirmation = $("order-confirmation");
  const allowed = session => visible && session && currentSession() === session;
  const limit = () => Number($("orders-limit").value);
  function authorization(error) {
    if (error.status === 401) { signOut("expired"); return true; }
    if (error.status === 403) void validateSession(); return false;
  }
  function errorAt(id, message) { text(id, message); $(id).hidden = false; $(id).focus(); }
  function button(parent, label, handler, danger = false) {
    const item = node("button", label, danger ? "row-action row-action-danger" : "row-action"); item.type = "button";
    item.addEventListener("click", handler); parent.append(item);
  }
  function controls() {
    $("order-create-fields").disabled = saving || preparing;
    $("order-create-save").disabled = saving || preparing || uncertain || !customer || !lines.size;
    $("order-create-cancel").disabled = $("order-create-close").disabled = saving;
    $("order-state-confirm").disabled = saving || uncertain || !transition;
    $("order-state-cancel").disabled = $("order-state-close").disabled = saving;
    $("orders-export").disabled = exporting;
    text("order-create-save", saving ? "Guardando…" : "Confirmar pedido");
    text("order-state-confirm", saving ? "Guardando…" : "Confirmar");
    editor.setAttribute("aria-busy", String(saving || preparing));
  }
  function pagination(available) {
    text("orders-range", available ? total ? `Mostrando ${offset+1}–${Math.min(offset+limit(),total)} de ${total} pedidos` : "0 pedidos" : "Paginación no disponible");
    text("orders-page", available ? `${Math.floor(offset/limit())+1} / ${Math.max(1,Math.ceil(total/limit()))}` : "—");
    $("orders-prev").disabled = !available || loading || offset === 0;
    $("orders-next").disabled = !available || loading || offset+limit() >= total;
    $("orders-refresh").disabled = loading;
  }
  function renderList(items, session) {
    $("order-list-body").replaceChildren(); $("order-list-empty").hidden = items.length !== 0;
    $("order-list-wrap").hidden = items.length === 0;
    for (const order of items) {
      const row = node("tr");
      for (const value of [`#${order.id}`, dateFormat.format(new Date(order.fecha_creacion)), order.cliente.nombre, states[order.estado] || order.estado, formatEuro(order.total)]) row.append(node("td", value));
      const actions = node("td"), group = node("div", undefined, "row-actions");
      button(group, `Ver #${order.id}`, () => void openDetail(order.id));
      if (staff(session) && order.estado === "pendiente") {
        button(group, `Completar #${order.id}`, () => void openTransition(order.id, "completar"));
        button(group, `Cancelar #${order.id}`, () => void openTransition(order.id, "cancelar"), true);
      }
      actions.append(group); row.append(actions); $("order-list-body").append(row);
    }
  }
  async function load(adjust = true) {
    const session = currentSession(); if (!allowed(session)) return;
    listRequest?.abort(); const controller = new AbortController(); listRequest = controller;
    const version = ++listVersion; loading = true; pagination(false);
    $("order-list-body").replaceChildren(); $("order-list-wrap").hidden = $("order-list-empty").hidden = true;
    $("orders-error").hidden = true; text("orders-status", "Cargando pedidos…"); $("order-list-results").setAttribute("aria-busy", "true");
    const query = new URLSearchParams(applied); query.set("limit", String(limit())); query.set("offset", String(offset));
    try {
      const page = await request(`/pedidos?${query}`, { token: session.token, signal: controller.signal });
      if (!allowed(session) || version !== listVersion) return;
      if (!Array.isArray(page.items) || !Number.isSafeInteger(page.total) || page.total < 0) throw new Error("Listado no válido.");
      total = page.total;
      const last = total ? Math.floor((total-1)/limit())*limit() : 0;
      if (adjust && offset > last) { offset = last; await load(false); return; }
      renderList(page.items, session); text("orders-status", "Pedidos actualizados."); loading = false; pagination(true);
    } catch (error) {
      if (error.name !== "AbortError" && allowed(session) && version === listVersion && !authorization(error)) {
        errorAt("orders-error", error.message || "No se han podido cargar los pedidos."); text("orders-status", "Listado no disponible.");
      }
    } finally { if (version === listVersion) { loading = false; $("orders-refresh").disabled = false; $("order-list-results").setAttribute("aria-busy", "false"); } }
  }
  function readFilters() {
    const query = new URLSearchParams(), session = currentSession();
    const customerId = $("orders-customer-filter").value.trim();
    if (staff(session) && customerId) { if (!validId(customerId)) throw new Error("El ID de cliente no es válido."); query.set("cliente_id", customerId); }
    if ($("orders-state-filter").value) query.set("estado", $("orders-state-filter").value);
    let from, until;
    for (const [id,key] of [["orders-from","desde"],["orders-until","hasta"]]) {
      if (!$(id).value) continue;
      const date = new Date($(id).value); if (Number.isNaN(date.getTime())) throw new Error("Revisa las fechas.");
      query.set(key,date.toISOString()); if (key === "desde") from=date; else until=date;
    }
    if (from && until && from > until) throw new Error("La fecha final no puede ser anterior a la inicial.");
    return query;
  }
  async function exportCsv() {
    const session = currentSession(); if (!allowed(session) || exporting) return;
    exporting = true; controls(); exportRequest?.abort(); const controller = new AbortController(); exportRequest = controller;
    try {
      const blob = await request(`/pedidos/exportar.csv?${applied}`, { token: session.token, signal: controller.signal, responseType: "blob" });
      if (!allowed(session) || controller.signal.aborted) return;
      const url = URL.createObjectURL(blob), anchor = document.createElement("a"); anchor.href = url; anchor.download = "pedidos.csv";
      document.body.append(anchor); anchor.click(); anchor.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      text("orders-notice", "CSV descargado con todos los pedidos que coinciden con los filtros aplicados, sin paginación."); $("orders-notice").hidden = false;
    } catch (error) { if (error.name !== "AbortError" && allowed(session) && !authorization(error)) errorAt("orders-error", error.message); }
    finally { if (currentSession() === session) { exporting = false; controls(); } }
  }
  async function openDetail(id) {
    const session = currentSession(); if (!allowed(session)) return;
    detailRequest?.abort(); const controller = new AbortController(); detailRequest = controller; const version = ++detailVersion;
    detail = null; $("order-detail-body").replaceChildren(); $("order-detail-actions").replaceChildren(); text("order-detail-total", "—"); text("order-detail-info", "");
    $("order-detail-error").hidden = true; text("order-detail-title", `Pedido #${id}`); text("order-detail-status", "Cargando detalle…");
    if (!viewer.open) viewer.showModal();
    try {
      const order = await request(`/pedidos/${id}`, { token: session.token, signal: controller.signal });
      if (!allowed(session) || version !== detailVersion || !viewer.open) return;
      detail = order;
      text("order-detail-info", `${order.cliente.nombre} · Cliente #${order.cliente_id} · ${dateFormat.format(new Date(order.fecha_creacion))} · ${states[order.estado] || order.estado}`);
      for (const line of order.detalles) {
        const row = node("tr");
        for (const value of [line.variante.sku, line.cantidad, formatEuro(line.precio_unitario), formatEuro(line.subtotal)]) row.append(node("td", value));
        $("order-detail-body").append(row);
      }
      text("order-detail-total", formatEuro(order.total)); text("order-detail-status", "Importes históricos guardados en el pedido.");
      if (staff(session) && order.estado === "pendiente") {
        button($("order-detail-actions"), "Completar pedido", () => void openTransition(order.id,"completar"));
        button($("order-detail-actions"), "Cancelar pedido", () => void openTransition(order.id,"cancelar"), true);
      }
    } catch (error) { if (error.name !== "AbortError" && allowed(session) && version === detailVersion && !authorization(error)) { text("order-detail-status", "Detalle no disponible."); errorAt("order-detail-error", error.message); } }
  }
  function draft() {
    $("order-draft-body").replaceChildren(); let sum = 0n;
    for (const [id,line] of lines) {
      const subtotal = cents(line.price)*BigInt(line.quantity); sum += subtotal;
      const row = node("tr");
      for (const value of [line.sku,line.quantity,formatEuro(line.price),formatEuro(decimal(subtotal))]) row.append(node("td",value));
      const actions = node("td"); button(actions,`Quitar ${line.sku}`,()=>{if(!saving&&!preparing){lines.delete(id);draft();controls();}});row.append(actions);$("order-draft-body").append(row);
    }
    text("order-estimate",formatEuro(decimal(sum))); $("order-draft-empty").hidden = lines.size !== 0; controls();
  }
  function openEditor() {
    const session=currentSession();if(!allowed(session)||saving)return;
    formRequest?.abort(); lines=new Map();customer=null;uncertain=preparing=false;$("order-create-form").reset();
    $("order-create-error").hidden=true;text("order-customer-summary","");text("order-create-status","");
    if(!staff(session)){customer={id:session.user.cliente_id,nombre:session.user.nombre};text("order-customer-summary",`Pedido para tu ficha de cliente #${customer.id}.`);}
    draft();editor.showModal();$(staff(session)?"order-customer-id":"order-variant-sku").focus();
  }
  async function verifyCustomer() {
    const session=currentSession(),id=$("order-customer-id").value.trim();if(!allowed(session)||!staff(session)||preparing||saving)return;
    if(!validId(id)){errorAt("order-create-error","Introduce un ID de cliente válido.");return;}
    preparing=true;controls();const controller=new AbortController();formRequest=controller;
    try{
      const client=await request(`/clientes/${id}`,{token:session.token,signal:controller.signal});
      if(!allowed(session)||!editor.open||controller.signal.aborted)return;
      if(!client.activo)throw new Error("El cliente está inactivo. Selecciona una ficha activa.");
      customer=client;text("order-customer-summary",`${client.nombre} · Cliente #${client.id}`);$("order-create-error").hidden=true;
    }catch(error){if(error.name!=="AbortError"&&allowed(session)&&!authorization(error)){customer=null;errorAt("order-create-error",error.message);}}
    finally{if(currentSession()===session){preparing=false;controls();}}
  }
  async function addLine() {
    const session=currentSession(),sku=$("order-variant-sku").value.trim().toUpperCase(),quantity=Number($("order-line-quantity").value);
    if(!allowed(session)||preparing||saving||uncertain)return;
    if(!sku||sku.length>64||!Number.isInteger(quantity)||quantity<1||quantity>2147483647){errorAt("order-create-error","Introduce SKU y cantidad entera positiva válida.");return;}
    preparing=true;controls();const controller=new AbortController();formRequest=controller;
    try{
      const variant=await request(`/variantes/sku/${encodeURIComponent(sku)}`,{token:session.token,signal:controller.signal});
      const model=await request(`/productos/${variant.producto_id}`,{token:session.token,signal:controller.signal});
      if(!allowed(session)||!editor.open||controller.signal.aborted)return;
      const grouped=quantity+(lines.get(variant.id)?.quantity||0);
      if(!variant.activo||!model.activo||grouped>variant.stock||grouped>2147483647)throw new Error("Variante inactiva o stock consultado insuficiente para la cantidad agrupada.");
      cents(model.precio);if(lines.size>=1000&&!lines.has(variant.id))throw new Error("Máximo 1000 variantes por pedido.");
      lines.set(variant.id,{sku:variant.sku,quantity:grouped,price:model.precio});draft();$("order-create-error").hidden=true;
      $("order-variant-sku").value="";$("order-line-quantity").value="1";
    }catch(error){if(error.name!=="AbortError"&&allowed(session)&&!authorization(error))errorAt("order-create-error",error.message);}
    finally{if(currentSession()===session){preparing=false;controls();}}
  }
  async function create(event) {
    event.preventDefault();const session=currentSession();if(!allowed(session)||saving||preparing||uncertain||!customer||!lines.size)return;
    const payload={cliente_id:customer.id,lineas:Array.from(lines,([id,line])=>({variante_id:id,cantidad:line.quantity}))};
    saving=true;controls();$("order-create-error").hidden=true;const controller=new AbortController();formRequest=controller;
    try{
      const order=await request("/pedidos",{method:"POST",json:payload,token:session.token,signal:controller.signal});
      if(!allowed(session)||controller.signal.aborted)return;
      saving=false;editor.close();lines.clear();customer=null;offset=0;
      text("orders-notice",`Pedido #${order.id} creado. Total confirmado: ${formatEuro(order.total)}. Los filtros pueden ocultarlo; puedes consultarlo por ID.`);$("orders-notice").hidden=false;
      await load();if(allowed(session)){$("orders-notice").focus();onChanged();}
    }catch(error){if(error.name!=="AbortError"&&allowed(session)&&!authorization(error)){
      uncertain=Boolean(error.uncertain);
      errorAt("order-create-error",uncertain?"No podemos confirmar si se creó. Cierra y consulta los pedidos recientes antes de decidir repetir; cada envío crea otro pedido.":error.status===409?"Stock insuficiente o cliente/catálogo inactivo. Revisa el catálogo y vuelve a preparar el pedido.":error.message);
    }}finally{if(currentSession()===session){saving=false;controls();}}
  }
  async function openTransition(id,operation) {
    const session=currentSession();if(!allowed(session)||!staff(session)||saving)return;
    transition=null;uncertain=false;transitionRequest?.abort();const controller=new AbortController();transitionRequest=controller;
    text("order-state-title",operation==="cancelar"?"Cancelar pedido":"Completar pedido");text("order-state-summary","Consultando el estado actual…");$("order-state-error").hidden=true;controls();confirmation.showModal();
    try{
      const order=await request(`/pedidos/${id}`,{token:session.token,signal:controller.signal});
      if(!allowed(session)||!confirmation.open||controller.signal.aborted)return;
      if(order.estado!=="pendiente")throw new Error("El pedido ya no está pendiente. Actualiza el listado.");
      transition={id,operation};text("order-state-summary",`Pedido #${id} · ${formatEuro(order.total)}. ${operation==="cancelar"?"Se devolverán todas sus unidades al stock.":"Se conservará el stock ya descontado."} Los importes históricos se conservan.`);controls();$("order-state-cancel").focus();
    }catch(error){if(error.name!=="AbortError"&&allowed(session)&&!authorization(error))errorAt("order-state-error",error.message);}
  }
  async function changeState() {
    const session=currentSession(),change=transition;if(!allowed(session)||!staff(session)||saving||uncertain||!change)return;
    saving=true;controls();const controller=new AbortController();transitionRequest=controller;
    try{
      await request(`/pedidos/${change.id}/${change.operation}`,{method:"POST",token:session.token,signal:controller.signal});
      if(!allowed(session)||controller.signal.aborted)return;
      saving=false;transition=null;confirmation.close();if(viewer.open)viewer.close();
      text("orders-notice",`Pedido #${change.id} ${change.operation==="cancelar"?"cancelado; unidades devueltas al stock":"completado"}.`);$("orders-notice").hidden=false;
      await load();if(allowed(session)){$("orders-notice").focus();onChanged();}
    }catch(error){if(error.name!=="AbortError"&&allowed(session)&&!authorization(error)){
      uncertain=Boolean(error.uncertain);transition=null;
      errorAt("order-state-error",uncertain?"Resultado incierto. Cierra y consulta el estado antes de repetir.":error.status===409?"El estado cambió o no se puede devolver el stock. Cierra y actualiza el pedido.":error.message);
    }}finally{if(currentSession()===session){saving=false;controls();}}
  }
  function hide() {
    visible=false;listVersion++;detailVersion++;
    for(const controller of [listRequest,detailRequest,formRequest,transitionRequest,exportRequest])controller?.abort();
    editor.close();viewer.close();confirmation.close();saving=preparing=loading=exporting=false;
  }
  function reset() {
    hide();lines.clear();customer=detail=transition=null;uncertain=false;offset=total=0;applied=new URLSearchParams();
    $("orders-filters").reset();$("order-create-form").reset();$("order-lookup-form").reset();
    for(const id of ["order-list-body","order-detail-body","order-detail-actions","order-draft-body"])$(id).replaceChildren();
    for(const id of ["orders-notice","orders-error","order-create-error","order-detail-error","order-state-error"]){text(id,"");$(id).hidden=true;}
    for(const id of ["order-detail-info","order-customer-summary","order-state-summary","order-detail-total","order-estimate"])text(id,"");controls();pagination(false);
  }
  $("order-new").addEventListener("click",openEditor);$("order-check-customer").addEventListener("click",()=>void verifyCustomer());
  $("order-customer-id").addEventListener("input",()=>{customer=null;text("order-customer-summary","");controls();});
  $("order-add-line").addEventListener("click",()=>void addLine());$("order-create-form").addEventListener("submit",event=>void create(event));
  $("orders-filters").addEventListener("submit",event=>{event.preventDefault();try{applied=readFilters();offset=0;$("orders-notice").hidden=true;void load();}catch(error){errorAt("orders-error",error.message);}});
  $("orders-clear").addEventListener("click",()=>{$("orders-filters").reset();applied=new URLSearchParams();offset=0;void load();});
  $("orders-refresh").addEventListener("click",()=>void load());$("orders-export").addEventListener("click",()=>void exportCsv());
  $("orders-limit").addEventListener("change",()=>{offset=0;void load();});
  $("orders-prev").addEventListener("click",()=>{if(!loading){offset=Math.max(0,offset-limit());void load();}});
  $("orders-next").addEventListener("click",()=>{if(!loading){offset+=limit();void load();}});
  $("order-lookup-form").addEventListener("submit",event=>{event.preventDefault();const id=$("order-lookup-id").value.trim();if(validId(id))void openDetail(id);else errorAt("orders-error","Introduce un ID de pedido válido.");});
  $("order-state-confirm").addEventListener("click",()=>void changeState());
  for(const [modal,ids] of [[editor,["order-create-cancel","order-create-close"]],[viewer,["order-detail-close"]],[confirmation,["order-state-cancel","order-state-close"]]]){
    containDialogFocus(modal);for(const id of ids)$(id).addEventListener("click",()=>{if(!saving)modal.close();});
    modal.addEventListener("cancel",event=>{if(saving)event.preventDefault();});
    modal.addEventListener("close",()=>{if(modal.open||saving)return;if(modal===editor){formRequest?.abort();lines.clear();customer=null;$("order-create-form").reset();}if(modal===viewer){detailVersion++;detailRequest?.abort();detail=null;}if(modal===confirmation){transitionRequest?.abort();transition=null;}});
  }
  return {show(){if(currentSession()){visible=true;void load();}},hide,reset,refresh(){if(!visible)return true;if(editor.open||viewer.open||confirmation.open||saving||preparing||loading||document.activeElement?.closest("#order-list-results"))return false;void load();return true;}};
}
