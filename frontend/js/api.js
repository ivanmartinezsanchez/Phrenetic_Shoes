export class ApiError extends Error {
  constructor(message, status = 0, uncertain = false) { super(message); this.name = "ApiError"; this.status = status; this.uncertain = uncertain; }
}

export async function request(path, { token, body, json, method = "GET", signal, responseType = "json" } = {}) {
  if (!path.startsWith("/") || path.startsWith("//")) throw new ApiError("Dirección de solicitud no válida.");
  const mutation = !["GET", "HEAD"].includes(method.toUpperCase());
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted) controller.abort();
  signal?.addEventListener("abort", abort, { once: true });
  const timeout = setTimeout(abort, 8000);
  try {
    const headers = { Accept: responseType === "blob" ? "text/csv" : "application/json" };
    if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
    if (token) headers.Authorization = `Bearer ${token}`;
    const response = await fetch(path, { method, headers, body, signal: controller.signal,
      cache: "no-store", credentials: "omit", redirect: "error" });
    if (!response.ok) {
      if (response.status === 401) throw new ApiError("Tu sesión no es válida. Inicia sesión de nuevo.", 401);
      if (response.status === 403) throw new ApiError("Tu cuenta no tiene permiso para esta operación.", 403);
      if (response.status === 429) {
        const seconds = Number(response.headers.get("Retry-After"));
        const wait = Number.isInteger(seconds) && seconds > 0 && seconds <= 3600 ? ` Espera ${seconds} segundos.` : " Inténtalo más tarde.";
        throw new ApiError(`Has realizado demasiados intentos.${wait}`, 429);
      }
      if (response.status === 409) throw new ApiError("Los datos entran en conflicto con un registro existente.", 409);
      if (response.status === 404) throw new ApiError("El registro ya no está disponible. Actualiza el listado.", 404);
      if (response.status === 422) throw new ApiError("Revisa los datos e inténtalo de nuevo.", 422);
      throw new ApiError("No hemos podido completar la solicitud. Inténtalo de nuevo.", response.status, mutation && response.status >= 500);
    }
    return responseType === "blob" ? await response.blob() : await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (signal?.aborted) throw new DOMException("Operación cancelada", "AbortError");
    if (controller.signal.aborted) throw new ApiError("La conexión tarda demasiado. Inténtalo de nuevo.", 0, mutation);
    throw new ApiError("No hay conexión con el servicio. Comprueba tu conexión e inténtalo de nuevo.", 0, mutation);
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener("abort", abort);
  }
}
