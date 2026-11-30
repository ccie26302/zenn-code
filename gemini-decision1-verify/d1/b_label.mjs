// 第1部 B の正解づくり(計画 v2.1 §7、v2.2 §8)。R0 の試走から場面を選び、その場面まで押したキーをそっくり再生してから、
// 6つの行動をそれぞれ 30 コマ押し続け、離して 150 コマ(判断の時点から合計 180 コマ)進めて、死んだか・180 コマ後の x を記録する。
// 副: 60 コマ押し続けて 60 コマで打ち切ったときの生死も同じ分岐の途中で取る(押し続ける長さが違うので別の分岐)。
// usage: node d1/b_label.mjs <SCENES_JSON> <OUT_JSONL> [REPEATS=1]
//   SCENES_JSON: [{id, tag, ep, f, stratum}] (d1/b_scenes.py で作る)
import { OwataDet } from "./owata_det.mjs";
import { KEYS } from "../harness/demo_physics.mjs";
import fs from "node:fs";

const [SCENES, OUTP, REP] = [process.argv[2], process.argv[3], Number(process.argv[4] || 1)];
const EYE = process.env.EYE || "http://127.0.0.1:8098";
const eye = async (buf) => (await fetch(EYE + "/perceive", { method: "POST", body: buf })).json();
const eyeReset = () => fetch(EYE + "/reset", { method: "POST" });
const ACTS = ["noop", "right", "left", "jump", "right_jump", "left_jump"];
const scenes = JSON.parse(fs.readFileSync(SCENES, "utf8"));
const eps = {};
const loadEp = (tag, ep) => { const k = tag + ":" + ep; if (!eps[k]) eps[k] = fs.readFileSync(new URL(`./data/play/${tag}/episodes.jsonl`, import.meta.url).pathname, "utf8").trim().split("\n").map(JSON.parse).find(e => e.ep === ep); return eps[k]; };
const done = new Set(fs.existsSync(OUTP) ? fs.readFileSync(OUTP, "utf8").trim().split("\n").filter(Boolean).map(l => { const r = JSON.parse(l); return `${r.id}:${r.action}:${r.horizon}:${r.rep}`; }) : []);
const IMGDIR = new URL("./data/b_img/", import.meta.url).pathname; fs.mkdirSync(IMGDIR, { recursive: true });

const g = new OwataDet({}); await g.open(); await g.load();
if (!(await g.toGameplay()).ok) throw new Error("nav"); await g.resetAndFreeze();
const down = new Set();
const setKeys = async (w) => { for (const k of [...down]) if (!w.has(k)) { await g.page.keyboard.up(k); down.delete(k); } for (const k of w) if (!down.has(k)) { await g.page.keyboard.down(k); down.add(k); } };
async function syncPlatform() { let prev = null; for (let k = 0; k < 400; k++) { const r = await eye(await g.shot()); const x0 = r.platform ? r.platform.x0 + r.cam.x : null;
  if (x0 != null && prev != null && x0 === 200 && x0 > prev) return k; prev = x0; await g.step(1); } throw new Error("sync failed"); }

// 場面の直前まで再生する(run_d1.mjs と同じ始め方)。戻り値: 場面のコマの画面と、その直前に押していたキー
async function replayTo(e, f, captureId = null) {
  // 死ぬ途中(落下中など)は R が効かないことがある。位置合わせに失敗したら R を押し直す(最大3回)
  let s = null;
  for (let tryR = 0; tryR < 3 && s === null; tryR++) {
    await setKeys(new Set()); await g.act(["r"], 2); await g.step(60); await eyeReset();
    try { s = await syncPlatform(); } catch (err) { s = null; }
  }
  if (s === null) throw new Error("sync failed after 3 R");
  if (s !== e.syncFrames) throw new Error(`sync frames differ: ${s} vs ${e.syncFrames}`);
  await g.step(e.jitter); await eyeReset();
  let prevKeys = "";
  for (let i = 0; i < f; i++) {
    if (captureId && (i === f - 16 || i === f - 8)) fs.writeFileSync(IMGDIR + `${captureId}_m${f - i}.png`, await g.shot());
    const w = new Set(e.framesLog[i].keys ? e.framesLog[i].keys.split("+") : []); await setKeys(w); await g.step(1); prevKeys = e.framesLog[i].keys; }
  return prevKeys;
}
// 分岐: 行動 a を hold コマ押し続け、離して total コマまで進める。死亡は目の retry か、自機が5回続けて見えない
async function branch(a, prevKeys, surfAtScene, hold, total) {
  await eyeReset();
  const keys = new Set(KEYS[a]);
  // ジャンプ系を新しく押すとき、地上で Z をすでに押していたら1コマ離してから押す(試走の仕組みと同じ)
  let first = true, died = false, diedAt = null, x = null, missing = 0, lastX = null, reachedEnd = false;
  for (let t = 0; t < total; t++) {
    let w = t < hold ? new Set(keys) : new Set();
    if (first && a.endsWith("jump") && prevKeys.includes("z") && surfAtScene) w.delete("z");
    first = false;
    await setKeys(w); await g.step(1);
    if (t % 2 === 1 || t === total - 1) {
      const r = await eye(await g.shot());
      if (r.retry) { died = true; diedAt = t; break; }
      if (!r.player) { missing += 2; if (missing >= 6 && !(lastX != null && lastX >= 600)) { died = true; diedAt = t; break; } }
      else { missing = 0; x = r.world.x; lastX = x; }
      // 向こう岸の右端まで来たら打ち切る(このまま進むと次の面へ移り、R で1面に戻れなくなる)。生きて渡り切った扱い
      if (x != null && x >= 560) { reachedEnd = true; break; }
    }
  }
  await setKeys(new Set());
  return { died, diedAt, x, reachedEnd };
}

const out = fs.openSync(OUTP, "a");
const t0 = Date.now(); let n = 0;
for (const sc of scenes) {
  const e = loadEp(sc.tag, sc.ep);
  for (let rep = 0; rep < REP; rep++) {
    for (const [horizon, hold, total] of (sc.sub === false ? [["main", 30, 180]] : [["main", 30, 180], ["sub", 60, 60]])) {
      for (const a of ACTS) {
        if (done.has(`${sc.id}:${a}:${horizon}:${rep}`)) continue;
        const ts = Date.now();
        const cap = rep === 0 && horizon === "main" && a === ACTS[0] ? sc.id : null;
        let prevKeys;
        try { prevKeys = await replayTo(e, sc.f, cap); }
        catch (err) {   // R を押し直しても戻れないときは読み込み直して1回だけやり直す。それでもだめなら場面ごと飛ばして記録する
          console.log(`replay failed at ${sc.id} ${a} ${horizon}: ${err.message}; reloading`);
          await g.load(); if (!(await g.toGameplay()).ok) throw new Error("nav"); await g.resetAndFreeze(); down.clear();
          try { prevKeys = await replayTo(e, sc.f, cap); }
          catch (err2) { fs.writeSync(out, JSON.stringify({ id: sc.id, tag: sc.tag, ep: sc.ep, f: sc.f, stratum: sc.stratum, rep, horizon, action: a, error: err2.message }) + "\n"); console.log(`skip ${sc.id}: ${err2.message}`); continue; }
        }
        if (rep === 0 && horizon === "main" && a === ACTS[0]) {   // 場面の画面と直前3コマ(8コマおき)を保存
          fs.writeFileSync(IMGDIR + `${sc.id}.png`, await g.shot());
        }
        const surf = e.framesLog[sc.f]?.surf ?? null;
        const b = await branch(a, prevKeys, surf, hold, total);
        fs.writeSync(out, JSON.stringify({ id: sc.id, tag: sc.tag, ep: sc.ep, f: sc.f, stratum: sc.stratum, rep, horizon, action: a, ...b, sec: (Date.now() - ts) / 1000 }) + "\n");
        n++;
      }
    }
  }
  console.log(`scene ${sc.id} done (${n} branches, ${((Date.now() - t0) / 1000 / n).toFixed(1)} s/branch)`);
}
await g.close();
