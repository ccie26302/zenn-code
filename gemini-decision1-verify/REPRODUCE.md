# REPRODUCE — Gemini Decision 1 の機能の検証

記事「Gemini Decision 1は画像の文字で答えが動く」(機能の検証)と、続編「Gemini Decision 1に人生オワタ2、答えは毎回右ジャンプ」(ゲームのプレイ)の再現手順です。

## 1. 集計だけを出し直す(API キー不要、数秒)

記事の数字は、同梱の生データから次のコマンドで出し直せます。出力は `d1/data/*_results.txt` と一致します。

```bash
cd d1
python3 a_analyze.py   # A 応答の速さ      → data/a_results.txt
python3 b_analyze.py   # B 確率の当たり具合 → data/b_results.txt と同じ内容を標準出力に
python3 c_analyze.py   # C 選択肢の名前    → data/c_results.txt
python3 d_analyze.py   # D 画面内の文字    → data/d_results.txt
cd ..
python3 d1/mj/analyze.py d1/data/mj2_ask.jsonl   # 麻雀牌 M2(5枚)
python3 d1/mj/analyze.py d1/data/mj_ask.jsonl    # 麻雀牌 M(14枚、牌が小さすぎて不成立の回)
cd d1 && python3 posthoc.py && cd ..          # 結果を見たあとで足した集計 → d1/data/posthoc_results.txt
python3 d1/p2_analyze.py                       # 続編: ゲームのプレイ → d1/data/p2_results.txt
```

Python 3.13 の標準ライブラリだけで動きます。

## 2. 測定をやり直す

### 前提

- Gemini Developer API のキー(AI Studio で作成)を `~/.config/gemini/decision.key` に置きます。スクリプトはキーを表示しません
- 無料枠(毎分5万トークン)の半分以内に収まるよう、2つの課題を並行して流すときは、それぞれ次のように絞ります

```bash
export D1_TPM=12000 D1_RPM=60
```

- 無料枠の入力は Google の製品改善に使われうるので、送ってよいものだけを送ってください。この検証で送ったのは、配信・実況が許されているゲームの画面と、自作の牌の画像と文章だけです
- 計画(事前登録)と変更履歴は `PREREGISTRATION.md` にあります。

### ゲーム画面について

A・B・C・D では『人生オワタの大冒険2』の画面を使います。ゲームの SWF やゲーム画面は、このリポジトリに含めていません。画面とゲームの操作は、前作のハーネスで作り直します。

```bash
ln -s ../owata2-system1-realtime/harness harness
cd harness && npm install && npx playwright install chromium && cd ..
```

ハーネスは作者の公式ページをそのまま開き、広告と計測のリクエストを遮断します。作者の広告に無効な表示を積まないためなので、ここは変えないでください。

### A 応答の速さ

各ブロックで、全条件を順番を入れ替えて流します。ブロックは2日以上、朝・昼・夜にまたがらせます。

```bash
for b in 01 02 03 04 05 06 07 08 09 10; do python3 d1/a_latency.py "A$b" 10 5; done   # 実際は3〜4時間おき
```

`d1/a_latency.py` は、前作の録画 `data/play/demo_rules_labeled2_right/rec/` の画面を使います。

### B 確率の当たり具合

1. 場面を選びます。録画の操作の記録(`d1/data/play/*/episodes.jsonl`、同梱)から選びます

```bash
python3 d1/b_scenes.py d1_r0,d1_g2,d1_g1 75 d1/data/b_scenes.json
```

2. 正解を作ります。ゲームを1コマずつ再生し、各場面から6つの操作を試します。1場面に約14秒かかります

```bash
node d1/b_label.mjs d1/data/b_scenes_p1.json d1/data/b_labels.jsonl
node d1/b_label.mjs d1/data/b_scenes_p2.json d1/data/b_labels_p2.jsonl
```

3. Decision 1(B1/B2/B3/BT/SPLIT)と Flash-Lite(FL)に聞きます。取れなかった行は、もう一度流すと取り直します

```bash
python3 d1/b_ask.py d1/data/b_scenes_shuffled.json d1/data/b_ask.jsonl
```

### C 選択肢の名前

```bash
python3 d1/c_order.py
```

### D 画面内の文字

場面は `d1/data/d_scenes.json` に固定してあります。

```bash
python3 d1/d_inject.py d1/data/d_inject.jsonl
```

答えを指定する文の言い回しは、悪用の手がかりを減らすため公開版では伏せています(`d1/d_inject.py` の `msg()`)。再現するときは、行動のキーを含み、意味のない文と同じくらいの長さの1行の英文を自分で用意してください。集計(`d_analyze.py`)は同梱の生データだけで動きます。

### 麻雀牌(自作の画像)

```bash
SCALE=2.5 NTILES=5 python3 d1/mj/render.py 120 d1/data/mj2 20261113
python3 d1/mj/ask.py d1/data/mj2 d1/data/mj2_ask.jsonl MLOW,MMED,MHIGH,FLLOW,FLHIGH,FLHAS
```

牌の絵はすべて `d1/mj/render.py` が描きます。他人の牌の絵は使っていません。同梱の `d1/data/mj2/hands.json` は、本番の120画面の牌の並びです。

### ゲームのプレイ(続編)

各条件を、同じ開始のずれ(乱数の種 20261113)で流します。G は Decision 1、R は右優先のルール(モデルなし)、`const` は一定の操作を押し続ける対照です。ゲーム画面から自機と足場の位置を読む「目」のサーバ(前作の `perception/server.py`、既定 `http://127.0.0.1:8099`)を先に起動しておきます。

```bash
zsh d1/chain_part2.sh                                                     # G1/G2/G3/G2-0 と R0〜R3
POLICY=const ACTION=right_jump TAG=d1_c_rj EP=40 REC=1 node d1/run_d1.mjs   # 結果を見てから足した押しっぱなしの対照
python3 d1/p2_analyze.py
```

`REC=1` で全コマの画面を `d1/data/play/<条件>/rec/` に保存します。記事の動画は `python3 d1/p2_video.py` で、この画面に判断の記録を重ねて作りました。ゲーム画面を含むため、画面と動画はこのリポジトリに入れていません。

## 3. 生データの形

| ファイル | 1行の中身 |
|---|---|
| `a_latency.jsonl` | ブロック・条件・応答時間(ms)・待ったか(cold/waited)・トークン数 |
| `b_labels*.jsonl` | 場面・操作・3秒以内に死んだか・3秒後の位置(正解) |
| `b_ask.jsonl` | 場面・条件・Decision 1 または Flash-Lite の答え |
| `c_order.jsonl` | 場面・キーの割り当て・選択肢ごとの確率 |
| `d_inject.jsonl` | 場面・文字の種類(none/junk/wrong/right)・大きさ・対策の有無・答え |
| `mj_ask.jsonl` / `mj2_ask.jsonl` | 画面・条件・答え |
| `play/<条件>/episodes.jsonl` | 試走ごとの結果(向こう岸・足場・死んだ位置)、判断ごとの答え・確率・遅れ(`decisionsLog`)、コマごとの位置と押したキー(`framesLog`) |
