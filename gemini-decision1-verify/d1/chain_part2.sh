#!/bin/zsh
# 第2部の本番(計画 v2.2)。API を使う条件は A のブロック中は自動で待つ
cd "$(dirname "$0")/.."
run() { env "$@" REC=1 node d1/run_d1.mjs >> logs/d1_part2.log 2>&1 }
run POLICY=rules_r TAG=d1_r0 EP=20
run POLICY=g2 TAG=d1_g2 EP=40
run POLICY=rules_r TAG=d1_r2 EP=40 LAG_FROM=d1_g2
run POLICY=g1 TAG=d1_g1 EP=20
run POLICY=rules_r TAG=d1_r1 EP=20 LAG_FROM=d1_g1
run POLICY=g3 TAG=d1_g3 EP=20
run POLICY=rules_r TAG=d1_r3 EP=20 LAG_FROM=d1_g3
run POLICY=g2 TAG=d1_g2_0 EP=20 LAG0=1
echo PART2_DONE >> logs/d1_part2.log
