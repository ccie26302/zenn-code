"""Gemini Decisions API の呼び出し(接続を使い回す)と、無料枠向けの流量制御。
- API キーは ~/.config/gemini/decision.key から読み、表示しない
- 流量制御: 直近60秒の送信トークンが TPM_LIMIT を超えないように待つ。待ったあとの最初の1回は cold=True として記録(応答時間の集計から除く)
- 429 は指数で待って再試行し、回数を返す
"""
import os, json, time, http.client, collections, threading

HOST = "generativelanguage.googleapis.com"
PATH = "/v1beta/decisions"
TPM_LIMIT = int(os.environ.get("D1_TPM", "40000"))
RPM_LIMIT = int(os.environ.get("D1_RPM", "180"))
_KEYF = os.path.expanduser("~/.config/gemini/decision.key")
_KEY = open(_KEYF).read().strip() if os.path.exists(_KEYF) else None   # 集計だけならキーは要らない


class Client:
    def __init__(self):
        self.conn = None
        self.window = collections.deque()   # (送信時刻, トークン見積もり)
        self.lock = threading.Lock()
        self.last_est = 800

    def _connect(self):
        self.conn = http.client.HTTPSConnection(HOST, timeout=60)
        self.conn.connect()

    def _pace(self, est):
        """直近60秒の合計が上限を超えないように待つ。待った秒数を返す"""
        waited = 0.0
        while True:
            now = time.time()
            while self.window and now - self.window[0][0] > 60:
                self.window.popleft()
            used = sum(t for _, t in self.window)
            if used + est <= TPM_LIMIT and len(self.window) < RPM_LIMIT:
                return waited
            sleep = max(0.2, 60 - (now - self.window[0][0]) + 0.05)
            time.sleep(sleep); waited += sleep

    def decide(self, body, est_tokens=None):
        """戻り値: dict(status, ms, out, tokens, bytes, waited, retries429, cold)"""
        est = est_tokens or self.last_est
        waited = self._pace(est)
        payload = json.dumps(body).encode()
        retries = 0
        while True:
            if self.conn is None:
                self._connect(); cold = True
            else:
                cold = waited > 5
            t0 = time.perf_counter()
            try:
                self.conn.request("POST", PATH, body=payload, headers={"x-goog-api-key": _KEY, "Content-Type": "application/json"})
                resp = self.conn.getresponse()
                data = resp.read()
            except (http.client.HTTPException, OSError):
                self.conn = None
                retries += 1
                if retries > 5:
                    raise
                continue
            ms = (time.perf_counter() - t0) * 1000
            if resp.status == 429:
                retries += 1
                time.sleep(min(60, 2 ** retries))
                waited += min(60, 2 ** retries)
                continue
            out = json.loads(data) if data else {}
            tokens = (out.get("usage") or {}).get("total_tokens")
            if tokens:
                self.last_est = tokens
            self.window.append((time.time(), tokens or est))
            return {"status": resp.status, "ms": ms, "out": out, "tokens": tokens, "bytes": len(payload),
                    "waited": round(waited, 2), "retries429": retries, "cold": cold}
