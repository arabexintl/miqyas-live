// in-page mock of the firebase-database subset, backed by Node via exposed binding
const listeners = new Set();
let tree = null; let ready = false; const waiting = [];
const norm = p => (p || "").split("/").filter(Boolean);
const at = (t, p) => { let c = t; for (const k of norm(p)) { if (c == null || typeof c !== "object") return null; c = c[k]; } return c === undefined ? null : c; };
const snap = (path, v) => ({ val: () => (v == null ? null : JSON.parse(JSON.stringify(v))), exists: () => v != null, key: norm(path).pop() });
window.__dbChanged = t => { tree = t; ready = true; while (waiting.length) waiting.shift()(); for (const l of listeners) l.check(); };
const call = (...a) => window.__db(...a);
export const getDatabase = () => ({});
export const ref = (db, path) => ({ path: path || "", key: norm(path).pop() });
export const serverTimestamp = () => ({ ".sv": "timestamp" });
export const set = (r, v) => call("set", r.path, v);
export const update = (r, v) => call("update", r.path, v);
export const remove = r => call("set", r.path, null);
export const get = async r => snap(r.path, await call("get", r.path));
export const push = r => { const k = "p" + Math.random().toString(36).slice(2, 10); return ref(null, r.path + "/" + k); };
export const onDisconnect = r => ({ set: () => Promise.resolve() });
export async function runTransaction(r, fn) { const cur = await call("get", r.path); const nv = fn(cur); if (nv !== undefined) await call("set", r.path, nv); return {}; }
export function onValue(r, cb) {
  if (r.path === ".info/serverTimeOffset") { setTimeout(() => cb(snap("", 0))); return () => {}; }
  if (r.path === ".info/connected") { setTimeout(() => cb(snap("", true))); return () => {}; }
  let last = "__init";
  const l = { check() { const v = at(tree, r.path); const s = JSON.stringify(v); if (s !== last) { last = s; cb(snap(r.path, v)); } } };
  listeners.add(l);
  if (ready) setTimeout(() => l.check()); else waiting.push(() => l.check());
  call("hello");
  return () => listeners.delete(l);
}
