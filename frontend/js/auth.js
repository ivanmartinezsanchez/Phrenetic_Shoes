import { ApiError, request } from "./api.js";

let session = null, generation = 0, expiryTimer, pending, challenge = null;
const listeners = new Set();
const roles = new Set(["admin", "operador", "cliente"]);
function notify(reason) { for (const listener of listeners) listener(session, reason); }
export function currentSession() { return session; }
export function onSessionChange(listener) { listeners.add(listener); return () => listeners.delete(listener); }
export function cancelChallenge() { challenge = null; generation++; pending?.abort(); pending = null; }
export function signOut(reason = "logout") {
  cancelChallenge(); clearTimeout(expiryTimer); session = null; notify(reason);
}
function validUser(user) {
  return user && roles.has(user.rol) && user.activo === true && typeof user.nombre === "string"
    && typeof user.email === "string" && Number.isSafeInteger(user.id) && user.id > 0;
}
async function establish(result, attempt, controller) {
  if (typeof result.access_token !== "string" || !result.access_token || result.token_type !== "bearer"
      || !Number.isInteger(result.expires_in) || result.expires_in <= 0 || result.expires_in > 86400) {
    throw new ApiError("No se ha podido iniciar la sesión. Inténtalo de nuevo.");
  }
  const user = await request("/auth/me", { token: result.access_token, signal: controller.signal });
  if (!validUser(user)) throw new ApiError("No se ha podido comprobar tu cuenta.");
  if (attempt !== generation) return false;
  challenge = null;
  clearTimeout(expiryTimer);
  session = { token: result.access_token, user, expiresAt: Date.now() + result.expires_in * 1000 };
  expiryTimer = setTimeout(() => signOut("expired"), result.expires_in * 1000);
  notify("login"); return true;
}
export async function signIn(email, password) {
  const attempt = ++generation; pending?.abort(); challenge = null;
  const controller = new AbortController(); pending = controller;
  try {
    let result;
    try { result = await request("/auth/token", { method: "POST", signal: controller.signal,
      body: new URLSearchParams({ username: email.trim(), password }) }); }
    catch (error) {
      if (error.status === 401) throw new ApiError("El correo o la contraseña no son correctos, o la cuenta ha caducado.", 401);
      throw error;
    }
    if (attempt !== generation) return false;
    if (result.mfa_required === true && /^[0-9a-f]{32}$/.test(result.challenge_id)) {
      challenge = result.challenge_id; return { mfaRequired: true };
    }
    return await establish(result, attempt, controller);
  } finally { if (attempt === generation) pending = null; }
}
export async function verifyMfa(code) {
  if (!challenge) throw new ApiError("Vuelve a introducir tu correo y contraseña.");
  const attempt = ++generation; pending?.abort();
  const controller = new AbortController(); pending = controller;
  try {
    const result = await request("/auth/mfa/verificar", { method: "POST", signal: controller.signal,
      json: { challenge_id: challenge, codigo: code } });
    return await establish(result, attempt, controller);
  } finally { if (attempt === generation) pending = null; }
}
export async function validateSession() {
  const previous = session; if (!previous) return;
  if (Date.now() >= previous.expiresAt) { signOut("expired"); return; }
  try {
    const user = await request("/auth/me", { token: previous.token });
    if (session !== previous) return;
    if (!validUser(user)) { signOut("unavailable"); return; }
    if (JSON.stringify(user) !== JSON.stringify(previous.user)) { session = { ...previous, user }; notify("updated"); }
  } catch (error) { if (session === previous && error.status === 401) signOut("expired"); }
}
