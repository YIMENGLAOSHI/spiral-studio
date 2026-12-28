"""selfcheck.py — 免 LLM、免采样的链路自检（顾客装机后第一条应跑的命令）。

  python tests/selfcheck.py

断言：
1) golden_params → 引擎产出与仓库内黄金参照谱逐音正文一致（480 行音符/力度/踏板）。
2) abc_render → HTML 且每小节拍数守恒（0 bad）。
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
sys.path.insert(0, os.path.join(root, "engine"))
sys.path.insert(0, os.path.join(root, "score"))

import json
from compose_engine import compose
import abc_render

params = json.load(open(os.path.join(root, "examples", "golden_params.json"), encoding="utf-8"))
text, total = compose(params)
body = [l for l in text.splitlines() if not l.startswith("#")]
gold = [l for l in open(os.path.join(root, "golden", "luoxuan.txt"), encoding="utf-8").read().splitlines()
        if not l.startswith("#")]
assert total == 120, total
assert body == gold, "与黄金参照正文不一致: %d vs %d 行" % (len(body), len(gold))
print("[1/2] 引擎复刻黄金参照正文一致（%d 行）" % len(body))

tmp = os.path.join(root, "out", "selfcheck")
os.makedirs(tmp, exist_ok=True)
score_path = os.path.join(tmp, "score.txt")
open(score_path, "w", encoding="utf-8").write(text)
sys.argv = ["abc_render", "--score", score_path, "--out", os.path.join(tmp, "score.html")]
abc_render.main()
print("[2/2] 谱面 HTML + 守恒门禁通过")
print("SELFCHECK PASS — 可以接 LLM 出曲了。")
