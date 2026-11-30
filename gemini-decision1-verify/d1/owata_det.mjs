// 決定的なコマ送り版の Owata(第2弾で追加)
// 問題: Playwright の偽の時計は描画の合図(requestAnimationFrame)を 16ms 刻みで出すため、ゲーム(60fps = 16.67ms)とずれ、
//       1回の runFor で 0コマや2コマ進むことがある(実測: 300回中 0コマ 11回・2コマ 16回)。
// 対策: Ruffle の起動後に requestAnimationFrame を置き換えて合図をため込み、コマ送り1回につき、ちょうど1回だけ
//       時刻 n × 1000/60 で合図を出す。時計(setTimeout など)は従来どおり runFor で進める。
import { Owata, FRAME_MS } from "../harness/owata.mjs";

const RAF = `(() => { const P = 1000 / 60; let n = Math.floor(performance.now() / P) + 1, q = [], id = 0;
  window.requestAnimationFrame = (cb) => { q.push([++id, cb]); return id; };
  window.cancelAnimationFrame = (k) => { q = q.filter(([i]) => i !== k); };
  window.__flushRaf = () => { const run = q; q = []; const stamp = n * P; n++; for (const [, cb] of run) cb(stamp); return run.length; }; })();`;

export class OwataDet extends Owata {
  async load() {
    await super.load();
    await this.page.evaluate(RAF);
  }
  async step(frames = 1) {
    for (let f = 0; f < frames; f++) {
      await this.page.clock.runFor(FRAME_MS);
      await this.page.evaluate(() => window.__flushRaf && window.__flushRaf());
      if (this.rec) this.rec.push({ buf: await this.shot(), ...this.recLabel });
    }
  }
}
