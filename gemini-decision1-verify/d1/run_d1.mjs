// 第2弾の試走(計画 v2.2 §4・§7・§8)。前作 harness/run_demo.mjs を、決定的なコマ送り(OwataDet)・足場の位置合わせ・開始のばらつき・
// Gemini Decision 1 の条件に合わせて作り直したもの。
// POLICY:
//   g1        画面1枚(low)で6択
//   g2        直前3コマ(8コマおき、low)の画面で6択     LAG0=1 で遅れ 0(G2-0)
//   g3        前作 labeled2 の SAFE/DEATH の札(目的あり)+画面1枚
//   rules_r   右優先の1行ルール(前作 rules_labeled2 RULES_ORDER=right)。LAG_FROM=<G の TAG> で、同じ種の G の試走の遅れの列を順に当てはめる。指定なしは遅れ 0(R0)
// 共通: SEED(開始のばらつきの種、既定 20261113)、EP、MAX_FRAMES(待ちは含めない)、REC=1 で録画
// usage: POLICY=g2 TAG=d1_g2 EP=40 REC=1 node d1/run_d1.mjs
import { OwataDet } from "./owata_det.mjs";
import { makeTracker, track, buildState } from "./demo_state.mjs";
import { ACTS, KEYS, isJump } from "../harness/demo_physics.mjs";
import fs from "node:fs";
import os from "node:os";

const POLICY = process.env.POLICY || "rules_r", TAG = process.env.TAG || `d1_${POLICY}`;
const EPISODES = Number(process.env.EP || 20), MAX_FRAMES = Number(process.env.MAX_FRAMES || 1500), DECISION_FRAMES = Number(process.env.DECISION_FRAMES || 8);
const REC = process.env.REC === "1", GOAL_X = Number(process.env.GOAL_X || 99999), SEED = Number(process.env.SEED || 20261113);
const LAG0 = process.env.LAG0 === "1", LAG_FROM = process.env.LAG_FROM || "";
const FRAME_MS = 1000 / 60, EYE = process.env.EYE || "http://127.0.0.1:8099";
const OUT = new URL(`./data/play/${TAG}/`, import.meta.url).pathname; fs.mkdirSync(OUT, { recursive: true });
const eye = async (buf) => (await fetch(EYE + "/perceive", { method: "POST", body: buf })).json();
const eyeReset = () => fetch(EYE + "/reset", { method: "POST" });

// 開始のばらつき: 試走 ep の待ちコマ数(0〜119)。全条件で同じ並び
function jitter(ep) { let s = (SEED ^ (ep * 2654435761)) >>> 0; s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s % 120; }

// ---------- Gemini Decision 1 ----------
const KEY = fs.readFileSync(os.homedir() + "/.config/gemini/decision.key", "utf8").trim();
const API = "https://generativelanguage.googleapis.com/v1beta/decisions";
const TPM = Number(process.env.D1_TPM || 40000);
const win = []; let lastEst = 800;
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
async function pace(est) {   // 直近60秒の送信トークンが上限を超えないように待つ(待った秒数を返す。ゲームは止まっているので遅れには入れない)
  let waited = 0;
  for (;;) { const now = Date.now(); while (win.length && now - win[0][0] > 60000) win.shift();
    const used = win.reduce((a, [, t]) => a + t, 0);
    if (used + est <= TPM && win.length < 180) return waited;
    const w = Math.max(200, 60000 - (now - win[0][0]) + 50); await sleep(w); waited += w; }
}
async function post(body) {
  for (let retry = 0; ; retry++) {
    const t0 = performance.now();
    const res = await fetch(API, { method: "POST", headers: { "x-goog-api-key": KEY, "content-type": "application/json" }, body: JSON.stringify(body) });
    const txt = await res.text(); const ms = performance.now() - t0;
    if (res.status === 429 && retry < 8) { await sleep(Math.min(60000, 2000 * 2 ** retry)); continue; }
    const out = txt ? JSON.parse(txt) : {};
    const tokens = out.usage?.total_tokens || lastEst; lastEst = tokens; win.push([Date.now(), tokens]);
    return { status: res.status, ms, out, tokens, retries429: retry };
  }
}
const WARM = { model: "gemini-decision-1", input: "ok", questions: { q: { type: "noul", instructions: "Is this text?" } } };
const LOCK = new URL("./data/.api_busy_A", import.meta.url).pathname;
async function callD1(body, est) {
  let lockWait = 0; while (fs.existsSync(LOCK)) { await sleep(5000); lockWait += 5000; }   // A の測定中は待つ(ゲームは止まっている)
  const waited = (await pace(est)) + lockWait;
  if (waited > 5000) { await post(WARM); }   // 長く待ったあとは接続を温める(遅れには入れない)
  const r = await post(body);
  return { ...r, waited };
}

const NAME = { noop: "release all controls", right: "hold the right arrow (walk right)", left: "hold the left arrow (walk left)", jump: "hold the jump button (jump in place)",
  right_jump: "hold the jump button and the right arrow (jump to the right)", left_jump: "hold the jump button and the left arrow (jump to the left)" };
const GOAL = "This is a side-scrolling game. The player is the small stick figure. The goal is to cross the spike pit to the right, by landing on the moving platform and then on the far ground, without touching any spikes. The game keeps running while you decide, for about a third of a second.";
const imgPart = (buf) => ({ type: "image", data: buf.toString("base64"), mime_type: "image/png", resolution: "low" });

async function decide(state, ctx) {
  if (POLICY === "const") return { a: process.env.ACTION || "right_jump", ms: 0 };   // 結果を見てから足した対照(v2.4): モデルなしで同じ操作を押し続ける
  if (POLICY === "rules_r") {
    const L = state.landing.if_chosen_now, rec = state.search?.recommended_first_action;
    const SAFE_S = ["platform", "far_ground", "press_top", "near_ground", "stays_on_near_ground", "stays_on_far_ground", "stays_on_platform", "stays_on_press_top"];
    const isSafe = (a) => SAFE_S.includes(L[a].surface) && !L[a].triggers_spike_floor;
    const ORDER = ["right_jump", "right", "jump", "noop", "left_jump", "left"];
    return { a: rec && isSafe(rec) ? rec : (ORDER.find(isSafe) || rec || "noop"), ms: 0 };
  }
  let body, est;
  if (POLICY === "g1" || POLICY === "g2") {
    const imgs = POLICY === "g1" ? [ctx.shots.at(-1)] : [ctx.shots.at(-17), ctx.shots.at(-9), ctx.shots.at(-1)].map(b => b || ctx.shots.at(-1));
    const instr = POLICY === "g1" ? `${GOAL} Which control should be held now?`
      : `${GOAL} The images are the last three moments, oldest first, 8 frames (0.13 seconds) apart; the last image is now. Which control should be held now?`;
    body = { model: "gemini-decision-1", input: imgs.map(imgPart), questions: { next_action: { type: "choice", instructions: instr, criteria: Object.fromEntries(ACTS.map(a => [a, NAME[a]])) } } };
    est = POLICY === "g1" ? 500 : 1100;
  } else if (POLICY === "g3") {
    const L = state.landing.if_chosen_now, rec = state.search?.recommended_first_action;
    const SAY = { platform: ["SAFE", "lands on the moving platform"], far_ground: ["SAFE", "lands on the far ground"], press_top: ["SAFE", "lands on top of the press"], near_ground: ["SAFE", "lands back on the near ground"],
      pit: ["DEATH", "falls into the spike pit"], spikes: ["DEATH", "hits the rising spikes"], press: ["DEATH", "is crushed by the press"], stays_on_near_ground: ["SAFE", "stays on the near ground"],
      stays_on_far_ground: ["SAFE", "stays on the far ground"], stays_on_platform: ["SAFE", "stays on the platform"], stays_on_press_top: ["SAFE", "stays on the press"], airborne: ["UNKNOWN", "still in the air"] };
    const crit = Object.fromEntries(ACTS.map(a => { let [tag, txt] = SAY[L[a].surface] ?? ["UNKNOWN", L[a].surface];
      if (L[a].triggers_spike_floor) { tag = "DEATH"; txt = "lands on the platform and triggers the rising spikes"; }
      return [a, `${tag}${rec === a ? " (RECOMMENDED)" : ""}: ${NAME[a]}, ${txt}`]; }));
    body = { model: "gemini-decision-1", input: [imgPart(ctx.shots.at(-1))], questions: { next_action: { type: "choice",
      instructions: `${GOAL} Each option was checked by a physics simulator that already accounts for the reaction delay, and is marked SAFE or DEATH. Choose an option marked SAFE. Never choose DEATH. Among SAFE options, prefer RECOMMENDED. If no SAFE option is RECOMMENDED, prefer a SAFE option that moves right, because the goal is to the right.`, criteria: crit } } };
    est = 800;
  } else throw new Error("unknown POLICY " + POLICY);
  const r = await callD1(body, est);
  if (r.status !== 200) return { a: ctx.held, ms: r.ms, error: r.out?.error?.message || String(r.status), tokens: r.tokens, waited: r.waited, retries429: r.retries429 };
  const c = r.out.answers.next_action, probs = c.probabilities || {};
  const a = ACTS.includes(c.choice) ? c.choice : Object.keys(probs).sort((x, y) => probs[y] - probs[x])[0];
  return { a, probs, ms: r.ms, tokens: r.tokens, waited: r.waited, retries429: r.retries429 };
}

// R に当てはめる遅れの列(同じ種・同じ試走番号の G の試走から)
const LAGSEQ = {};
if (LAG_FROM) for (const l of fs.readFileSync(new URL(`./data/play/${LAG_FROM}/episodes.jsonl`, import.meta.url).pathname, "utf8").trim().split("\n")) {
  const e = JSON.parse(l); LAGSEQ[e.ep] = e.decisionsLog.map(d => d.lagFrames);
}

// ---------- 実行 ----------
const g = new OwataDet({}); await g.open(); await g.load();
if (!(await g.toGameplay()).ok) throw new Error("nav failed");
await g.resetAndFreeze();
const startOk = (r) => r.player && Math.abs(r.player.x - 99) <= 6 && Math.abs(r.player.y - 302) <= 6;
const down = new Set();
const setKeys = async (want) => { for (const k of [...down]) if (!want.has(k)) { await g.page.keyboard.up(k); down.delete(k); } for (const k of want) if (!down.has(k)) { await g.page.keyboard.down(k); down.add(k); } };
async function syncPlatform() { let prev = null; for (let k = 0; k < 400; k++) { const r = await eye(await g.shot()); const x0 = r.platform ? r.platform.x0 + r.cam.x : null;
  if (x0 != null && prev != null && x0 === 200 && x0 > prev) return k; prev = x0; await g.step(1); } throw new Error("sync failed"); }

const startEp = Number(process.env.START_EP || 0);
for (let ep = startEp; ep < startEp + EPISODES; ep++) {
  await setKeys(new Set()); await g.act(["r"], 2); await g.step(60); await eyeReset();
  const syncF = await syncPlatform(); const jit = jitter(ep); await g.step(jit); await eyeReset();
  let r = await eye(await g.shot());
  if (!startOk(r)) throw new Error("start position not ok");
  const T = makeTracker(); const decisions = [], frames = [], shots = []; const recDir = OUT + `rec/ep${ep}/`; if (REC) fs.mkdirSync(recDir, { recursive: true });
  let held = "noop", pending = null, lastReq = -DECISION_FRAMES, lag = 0, decisionUpdated = false, outcome = "timeout", maxX = -1e9, k = 0;
  let prevInfo = { action: "noop", frames_held: 0, progress_gained_px: 0, outcome: "none" }, heldSince = 0, xAtHold = null, crossed = false, platform = false, lastO = null;
  const lagSeq = LAGSEQ[ep] || [];
  for (let frame = 0; frame < MAX_FRAMES; frame++) {
    const ts = performance.now(); const buf = await g.shot(); const shotMs = performance.now() - ts;
    shots.push(buf); if (shots.length > 20) shots.shift();
    const te = performance.now(); r = await eye(buf); const eyeMs = performance.now() - te;
    if (REC) fs.writeFileSync(recDir + `${String(frame).padStart(5, "0")}.png`, buf);
    const o = track(T, r);
    if (!o) {
      if (!r.retry && T.lastX != null && T.lastX >= 600) { outcome = "right_edge"; break; }
      if (T.missing >= 5 || r.retry) { outcome = "died"; break; }
    } else {
      if (lastO && Math.abs(o.x - lastO.x) > 40) { outcome = "lost"; break; }
      lastO = o; maxX = Math.max(maxX, o.x);
      if (o.surf === "platform") platform = true;
      if (o.surf === "far") crossed = true;
      if (o.x >= GOAL_X && o.grounded) { outcome = "goal"; break; }
    }
    if (pending && frame >= pending.readyAt) { prevInfo = { action: held, frames_held: frame - heldSince, progress_gained_px: xAtHold != null && o ? o.x - xAtHold : 0, outcome: o ? (o.surf ? "on_" + o.surf : "airborne") : "lost_sight" };
      held = pending.a; heldSince = frame; xAtHold = o?.x ?? null; decisionUpdated = true; pending = null; }
    if (o && !pending && frame - lastReq >= DECISION_FRAMES) {
      const tb = performance.now(); const { json } = buildState(o, T, lag, held, prevInfo, frame); const buildMs = performance.now() - tb;
      const d = await decide(json, { shots, held });
      // 遅れ(コマ): G1/G2 は画面の取得+API、G3 は画面の取得+目+予測+API、R は同じ種の G の遅れの列(なければ 0)
      let L;
      if (POLICY === "const") L = 0;
      else if (POLICY === "rules_r") L = LAG_FROM ? (lagSeq[k] ?? (lagSeq.length ? lagSeq.slice().sort((a, b) => a - b)[Math.floor(lagSeq.length / 2)] : 0)) : 0;
      else if (LAG0) L = 0;
      else L = Math.round((shotMs + (POLICY === "g3" ? eyeMs + buildMs : 0) + d.ms) / FRAME_MS);
      k++;
      decisions.push({ frame, a: d.a, probs: d.probs ?? null, modelMs: Math.round(d.ms), shotMs: Math.round(shotMs), eyeMs: Math.round(eyeMs), buildMs: Math.round(buildMs), lagFrames: L,
        tokens: d.tokens ?? null, waited: d.waited ?? 0, retries429: d.retries429 ?? 0, error: d.error ?? null, x: o.x, surf: o.surf });
      lag = L; lastReq = frame; pending = { a: d.a, readyAt: frame + L };
      if (L === 0) { held = d.a; heldSince = frame; xAtHold = o.x; decisionUpdated = true; pending = null; }
    }
    const want = new Set(KEYS[held]);
    if (decisionUpdated && isJump(held) && o?.grounded) want.delete("z");
    decisionUpdated = false;
    frames.push({ f: frame, x: o?.x ?? null, dy: o?.dy ?? null, surf: o?.surf ?? null, held, keys: [...want].sort().join("+") });
    await setKeys(want); await g.step(1);
  }
  await setKeys(new Set());
  const ms = decisions.map(d => d.modelMs).sort((a, b) => a - b);
  const rec = { ep, policy: POLICY, seed: SEED, syncFrames: syncF, jitter: jit, outcome, crossed, platform, maxX, frames: frames.length, decisions: decisions.length,
    deathAt: outcome === "died" && lastO ? { x: lastO.x, dy: lastO.dy } : null, decisionsLog: decisions, framesLog: frames };
  fs.appendFileSync(OUT + "episodes.jsonl", JSON.stringify(rec) + "\n");
  console.log(`[${TAG}] ep${ep}: ${outcome} frames=${frames.length} maxX=${maxX} platform=${platform} crossed=${crossed} decisions=${decisions.length} jitter=${jit} model p50=${ms[Math.floor(ms.length / 2)] ?? 0}ms`);
}
await g.close();
