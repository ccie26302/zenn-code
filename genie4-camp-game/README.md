# genie4-camp-game — Genie 4 で「my キャンプサイト」

記事「Ultra契約なしでGenie 4を遊び倒した ―キャンプ場をAIだけで作る」のコードと、AI が作った絵です。

架空のキャンプギアを選んで3×3の区画に置くと、Nano Banana 3 が置いたとおりのキャンプサイトの絵を描き、その絵から Genie 4 が歩ける世界を作ります。

## 動かし方

Genie 4 は Gemini API の有料プランが必要で、遊ぶと約0.10ドル/秒かかります。

```bash
python3.13 -m venv .venv && .venv/bin/pip install google-genai pillow
# AI Studio で作ったキーを ~/.config/gemini/paid.key に置く(中身はどこにも表示しない)
.venv/bin/python gen_catalog.py        # ギア図鑑(同梱の data/catalog.json を使うなら不要)
.venv/bin/python gen_cards.py          # カードの絵(同梱)
GENIE_CAP_USD=10 .venv/bin/python server.py   # http://localhost:8765/
```

- 本物のキーはサーバだけが持ち、ブラウザには接続1回分の使い捨てトークンだけを渡します
- ブラウザから Google への WebRTC の接続要求(SDP)は CORS で止まるので、サーバの `/genai/` が中継します
- `GENIE_CAP_USD` を超えそうになると、新しい世界を作りません。費用は `data/ledger.jsonl`(初回に自動で作られる)に、つないでいた時間で多めに記録し、その合計で上限を判断します。筆者の記録は `data/ledger_author.jsonl` です
- 新しい世界を作る前に「遊ぶ秒数＋25秒」ぶんを仮に計上します。本当の安全装置は前払いのクレジットにしてください
- このサーバは手元(localhost)だけで動かしてください。公開すると、他人があなたの残高で遊べます
- 測定に使った自動操作は `static/scripts/*.json`。`http://localhost:8765/?scene=<名前>&auto=orbit&sec=28` のように使います

## 中身

| ファイル | 役割 |
|---|---|
| `gen_catalog.py` | Gemini 4 Hydrogen で架空のギア図鑑を作る |
| `gen_cards.py` | Nano Banana 3 でカードの絵を描く |
| `gen_scene.py` | 配置とカードの絵から、目線の高さ(またはドローン視点)のキャンプサイトの絵と Genie への指示を作る |
| `server.py` / `static/index.html` | ゲーム本体(配置、描画、Genie 4 を WebRTC で遊ぶ、録画) |
| `genie_session.py` | Python の WebSocket で Genie 4 を流す最初の版(回線によっては毎秒数コマしか届かない) |
| `make_youtube.py` | 録画に字幕を重ねる |
| `data/catalog.json`, `data/cards/` | AI が作ったギア図鑑と絵 |
| `out/scenes/` | AI が描いたキャンプサイトの絵と、Genie に渡した指示 |
| `PLAN.md` | 最初に立てた計画と、途中で変えた点(変更履歴 v0.3) |
