// Security-rules tests for database.rules.json, run against the Firebase emulator.
// Usage (from tools/rules):  npm install && npm test
import { readFileSync } from "node:fs";
import { initializeTestEnvironment, assertFails, assertSucceeds } from "@firebase/rules-unit-testing";
import { ref, set, update, get, remove, serverTimestamp } from "firebase/database";

const rules = readFileSync(new URL("../../database.rules.json", import.meta.url), "utf8");
const env = await initializeTestEnvironment({
  projectId: "miqyas-rules-test",
  database: { rules, host: "127.0.0.1", port: 9000 },
});

const PIN = "123456";
const db = uid => (uid ? env.authenticatedContext(uid) : env.unauthenticatedContext()).database();
const G = p => `games/${PIN}${p ? "/" + p : ""}`;
const META = { title: "T", total: 5, time: 20, host: "host", created: serverTimestamp() };

// Seed a game directly (bypassing rules) in a given state.
async function seed(state, extra = {}) {
  await env.clearDatabase();
  await env.withSecurityRulesDisabled(async c => {
    await set(ref(c.database(), G()), {
      meta: { ...META, created: 1 },
      state,
      players: { p1: { name: "Fatima", score: 0, streak: 0, online: true } },
      ...extra,
    });
  });
}
const question = (startedAt = Date.now()) => ({ phase: "question", i: 0, startedAt, q: { text: "x", o: ["a", "b", "c", "d"], d: "General" } });

let pass = 0, fail = 0;
async function t(name, fn) {
  try { await fn(); pass++; console.log("  ok  ", name); }
  catch (e) { fail++; console.log("  FAIL", name, "-", e.message.split("\n")[0]); }
}

console.log("Reading");
await seed({ phase: "lobby", i: -1 });
await t("signed-out user cannot read a game", () => assertFails(get(ref(db(null), G()))));
await t("signed-in user can read a game by PIN", () => assertSucceeds(get(ref(db("x"), G()))));
await t("nobody can list all games", () => assertFails(get(ref(db("x"), "games"))));

console.log("Creating games");
await env.clearDatabase();
await t("host can create a game as themselves", () => assertSucceeds(set(ref(db("host"), G()), { meta: META, state: { phase: "lobby", i: -1 } })));
await t("cannot overwrite someone else's game", () => assertFails(set(ref(db("mallory"), G()), { meta: { ...META, host: "mallory" }, state: { phase: "lobby", i: -1 } })));
await env.clearDatabase();
await t("cannot create a game claiming another host", () => assertFails(set(ref(db("mallory"), G()), { meta: META, state: { phase: "lobby", i: -1 } })));
await t("PIN must be 6 digits", () => assertFails(set(ref(db("host"), "games/12ab"), { meta: META, state: { phase: "lobby" } })));
await t("time must be 5–120 s", () => assertFails(set(ref(db("host"), G()), { meta: { ...META, time: 999 }, state: { phase: "lobby" } })));
await t("signed-out user cannot create a game", () => assertFails(set(ref(db(null), G()), { meta: { ...META, host: "x" }, state: {} })));

console.log("Joining");
await seed({ phase: "lobby", i: -1 });
const join = { name: "Yusuf", score: 0, streak: 0, joined: serverTimestamp(), online: true };
await t("player can join with score 0", () => assertSucceeds(set(ref(db("p2"), G("players/p2")), join)));
await t("player cannot re-create (reset) own node", () => assertFails(set(ref(db("p2"), G("players/p2")), join)));
await t("player cannot join with a score", () => assertFails(set(ref(db("p3"), G("players/p3")), { ...join, score: 9999 })));
await t("player cannot join with a rank (last)", () => assertFails(set(ref(db("p3"), G("players/p3")), { ...join, last: { i: 0, rank: 1 } })));
await t("player cannot join as someone else", () => assertFails(set(ref(db("p3"), G("players/p4")), join)));
await t("name longer than 20 chars rejected", () => assertFails(set(ref(db("p3"), G("players/p3")), { ...join, name: "x".repeat(21) })));
await t("player can toggle own online flag", () => assertSucceeds(set(ref(db("p1"), G("players/p1/online")), false)));
await t("player cannot toggle another's online flag", () => assertFails(set(ref(db("p2"), G("players/p1/online")), false)));
await t("player cannot change own score", () => assertFails(set(ref(db("p1"), G("players/p1/score")), 5000)));
await t("player cannot change game state", () => assertFails(update(ref(db("p1"), G("state")), { phase: "final" })));
await t("host can remove a player", () => assertSucceeds(remove(ref(db("host"), G("players/p2")))));
await t("online flag cannot re-create a removed player", () => assertFails(set(ref(db("p2"), G("players/p2/online")), false)));
await seed({ phase: "final", i: 4 });
await t("cannot join a finished game", () => assertFails(set(ref(db("p5"), G("players/p5")), join)));

console.log("Answering");
await seed(question());
const ans = c => ({ c, at: serverTimestamp() });
await t("player can answer during a question", () => assertSucceeds(set(ref(db("p1"), G("answers/0/p1")), ans(2))));
await t("player cannot change their answer", () => assertFails(set(ref(db("p1"), G("answers/0/p1")), ans(1))));
await seed(question());
await t("answer must be 0–3", () => assertFails(set(ref(db("p1"), G("answers/0/p1")), ans(7))));
await t("client-chosen timestamp rejected", () => assertFails(set(ref(db("p1"), G("answers/0/p1")), { c: 1, at: Date.now() - 5000 })));
await t("non-player cannot answer", () => assertFails(set(ref(db("zz"), G("answers/0/zz")), ans(1))));
await t("cannot answer for another player", () => assertFails(set(ref(db("p2"), G("answers/0/p1")), ans(1))));
await seed(question(Date.now() - 60_000)); // 20 s question that started a minute ago
await t("late answer rejected", () => assertFails(set(ref(db("p1"), G("answers/0/p1")), ans(1))));
await seed({ phase: "reveal", i: 0 });
await t("cannot answer after the reveal", () => assertFails(set(ref(db("p1"), G("answers/0/p1")), ans(1))));

console.log("Host control");
await seed(question());
await t("host can score and reveal in one update", () => assertSucceeds(update(ref(db("host"), G()), {
  "players/p1/score": 990, "players/p1/streak": 1, "players/p1/last": { i: 0, ok: true, ans: true, p: 990, rank: 1, of: 1 },
  "state/phase": "reveal", "state/reveal": { a: 2, e: "", answer: "c", counts: [0, 0, 1, 0], n: 1 },
})));
await t("host can delete the game", () => assertSucceeds(remove(ref(db("host"), G()))));
await seed({ phase: "lobby", i: -1 });
await t("player cannot delete the game", () => assertFails(remove(ref(db("p1"), G()))));
await t("unknown top-level keys rejected", () => assertFails(set(ref(db("host"), G("junk")), 1)));

await env.cleanup();
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
