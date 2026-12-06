// 前作の harness/run_demo.mjs の目の追跡と状態づくりを、そのまま切り出したもの(第2弾の run_d1.mjs から使う)
import { PH, ACTS, KEYS, onPlat, landingFacts, stepPress, pressFacts, stepTrap, trapFacts, searchPlan } from "../harness/demo_physics.mjs";
const DECISION_FRAMES = Number(process.env.DECISION_FRAMES || 8);
// ---------- 目(毎コマ)と状態 ----------
export function makeTracker() { return { hist: [], airF: 0, takeoffX: null, missing: 0, best: -1e9, platDir: 1, lastPlat: null, press: { state: "idle", t: 0 }, trap: { state: "idle", t: 0, y: PH.TR_Y_REST }, lastX: null }; }
export function track(T, r) {
  if (!r.player || r.retry) { T.missing++; return null; }
  T.missing = 0;
  const x = r.world.x, dy = PH.GROUND_Y - r.world.y, prev = T.hist.at(-1);
  // 速さは直近3コマの平均でならす(画面の1コマの揺れで、1コマ差だと 0 や 2倍になるため)
  const base = T.hist.length >= 3 ? T.hist.at(-3) : prev, nb = T.hist.length >= 3 ? 3 : 1;
  const vx = base ? (x - base.x) / nb : 0, vy = base ? (dy - base.dy) / nb : 0;
  let plat = null;
  if (r.platform) {
    const wx0 = r.platform.x0 + r.cam.x;
    if (T.lastPlat != null && wx0 !== T.lastPlat) T.platDir = wx0 > T.lastPlat ? 1 : -1;
    T.lastPlat = wx0; plat = { x0: wx0, dir: T.platDir };
  }
  const onPlatform = plat && Math.abs(dy - PH.PL_DY) <= 4 && onPlat(x, plat) && Math.abs(vy) <= 2;
  const grounded = !!r.ground?.on_ground || onPlatform;
  const surf = !grounded ? null : onPlatform ? "platform" : x >= PH.FAR_X ? "far" : "near";
  if (grounded) { T.airF = 0; T.takeoffX = null; } else { if (T.airF === 0) T.takeoffX = prev ? prev.x : x; T.airF++; }
  T.best = Math.max(T.best, x);
  // 板: 見えていれば目の値、見えていなければ作動の記憶から進める
  const pv = (r.press || [])[0];
  if (pv) { const y = pv.wy; T.press = { state: y >= PH.PR_GROUND_Y - 2 ? "down" : "falling", t: 0, y, v: T.press.y != null && T.press.state === "falling" ? Math.max(PH.PR_V0, y - T.press.y) : PH.PR_V0 }; }
  else if (T.press.state !== "down") stepPress(T.press, { x });
  T.lastX = x;
  // トゲの床: 目で見えるトゲの列(幅の広いもの)の高さで状態を決める。足場に乗ったら作動
  const spk = (r.spikes || []).find(q => q.x1 - q.x0 > 100);
  if (spk && spk.y < PH.TR_Y_REST - 3) { const prevY = T.trap.y; T.trap = { state: spk.y <= PH.TR_Y_UP + 3 ? "up" : spk.y < prevY ? "rising" : spk.y > prevY ? "lowering" : T.trap.state, t: T.trap.t + 1, y: spk.y }; }
  else if (T.trap.state === "idle" && onPlatform && x >= PH.TR_TRIGGER_X) T.trap = { state: "armed", t: 0, y: PH.TR_Y_REST };
  else if (T.trap.state === "armed") stepTrap(T.trap);
  const surf2 = grounded && T.press.state === "down" && Math.abs(dy - PH.PR_TOP) <= 4 && x >= PH.PR_X0 - 10 && x <= PH.PR_X1 + 10 ? "press_top" : surf;
  const o = { x, dy, vx, vy, grounded, surf: surf2, plat, spikes: r.spikes || [], player: r.player };
  T.hist.push(o); if (T.hist.length > 4) T.hist.shift();
  return o;
}
export function buildState(o, T, lag, prevAction, prevInfo, frame) {
  const plat = o.plat || { x0: (PH.PL_MIN + PH.PL_MAX) / 2, dir: 1 };
  const st = { self: { x: o.x, dy: Math.max(0, o.dy), vy: o.grounded ? 0 : o.vy, surf: o.surf, zh: 0, zPrev: KEYS[prevAction].includes("z") }, plat: { ...plat }, press: { ...T.press }, trap: { ...T.trap } };
  if (!o.grounded && o.vy > 0 && KEYS[prevAction].includes("z")) st.self.zh = T.airF;   // 跳んでからのコマ数(12コマを過ぎていれば押し上げは効かない)
  const sp = o.spikes.find(q => q.x1 - q.x0 > 100);
  return { st, json: {
    objective: "Cross the pit to the far ground and keep moving right.",
    player: { x: o.x, height_above_ground_px: Math.round(o.dy), horizontal_speed_px_per_frame: o.vx, vertical_speed_px_per_frame: o.vy,
      grounded: o.grounded, standing_on: { near: "near_ground", far: "far_ground", platform: "platform", press_top: "press_top" }[o.surf] ?? null, jump_phase: o.grounded ? "grounded" : o.vy > 0 ? "rising" : "falling" },
    trajectory: { airborne_frames: T.airF, horizontal_distance_since_takeoff_px: T.takeoffX == null ? 0 : o.x - T.takeoffX, crossing_pit: !o.grounded && o.x > PH.CLIFF_X - 20 && o.x < PH.FAR_X },
    terrain: { cliff_edge_distance_px: o.x <= PH.CLIFF_X ? PH.CLIFF_X - o.x : null, pit_width_px: PH.FAR_X - PH.CLIFF_X, far_ground_distance_px: Math.max(0, PH.FAR_X - o.x), pit_has_spikes: true,
      observation_reliability: o.grounded ? "high" : "medium" },
    platform: o.plat ? { left_edge_relative_px: o.plat.x0 - o.x, right_edge_relative_px: o.plat.x0 + PH.PL_W - o.x, top_height_above_ground_px: PH.PL_DY,
      velocity_px_per_frame: PH.PL_SPEED * o.plat.dir, direction: o.plat.dir > 0 ? "right" : "left", travel_range_x: [PH.PL_MIN, PH.PL_MAX + PH.PL_W] } : { visible: false },
    landing: landingFacts(st, lag, prevAction, DECISION_FRAMES),
    search: process.env.SEARCH === "0" ? undefined : searchPlan(st, lag, prevAction, DECISION_FRAMES),
    press: pressFacts(T.press, o.x),
    trap: trapFacts(T.trap),
    reaction_timing: { action_horizon_frames: DECISION_FRAMES, last_inference_delay_frames: lag, total_reaction_horizon_frames: lag },
    recent_control: prevInfo,
    episode: { elapsed_frames: frame, best_x: T.best },
  } };
}
