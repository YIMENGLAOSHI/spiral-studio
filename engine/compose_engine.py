"""compose_engine.py — 螺旋曲式参数化作曲引擎（确定性，同参数必同谱）。

参数 JSON 即 LLM 输出契约；自检门禁：每小节两声部时值总和必须恰为 1 个全音符，
否则拒绝产出（exit code 2）。
"""
import sys
import json
import argparse
from fractions import Fraction as F

sys.stdout.reconfigure(encoding="utf-8")

NOTE12 = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

def name(midi):
    return NOTE12[midi % 12] + str(midi // 12 - 1)

DEFAULTS = {
    "title": "无题",
    "key_shift": 0,            # 半音移调（D 大调 = 0，G 大调 = +5，C 大调 = -2）
    "tempo": 120,
    "bars": {"intro": 8, "A": 32, "B": 32, "C": 16, "A2": 16, "coda": 16},
    "chords": [                # 每列和弦的根音/三音/五音（midi，D 大调原位）
        [50, 57, 66],          # D
        [43, 50, 59],          # G
        [45, 52, 61],          # A
        [47, 54, 62],          # Bm
    ],
    "progression": [0, 1, 2, 0, 0, 1, 2, 1],
    "climb": [0, 4, 2, 5, 4, 7, 5, 9],
    "b_base": 64, "b_step": 3, "b_cap": 88,
    "c_start": 74,
    "a2_base": 74,
    "dyn_map": {"intro": "mf", "A": "f", "B": "ff", "C": "mf", "A2": "f", "coda": "ff"},
    "lh_dyn": "mp",
    "form_note": "主题四度-五度螺旋爬升；B 段每 4 小节上移模进；C 段镜像下落；A2 高八度再现；左手恒弱与右手错峰（声部力度法则）。",
}

LV = ["pp", "p", "mp", "mf", "f", "ff", "fff"]
DUR = {"1/8": F(1, 8), "1/4": F(1, 4), "1/2": F(1, 2), "1/1": F(1, 1)}


def merge_params(user):
    p = json.loads(json.dumps(DEFAULTS))
    for k, v in (user or {}).items():
        if k == "bars":
            p["bars"].update(v)
        elif k in p:
            p[k] = v
        else:
            raise ValueError("未知参数: %s（可用: %s）" % (k, ",".join(DEFAULTS)))
    return p


def compose(params):
    p = merge_params(params)
    sh = int(p["key_shift"])
    bars = p["bars"]
    total = sum(bars.values())
    bounds, acc = {}, 0
    for sec in ("intro", "A", "B", "C", "A2", "coda"):
        bounds[sec] = (acc, acc + bars[sec])
        acc += bars[sec]

    def sec_of(b):
        for sec, (s, e) in bounds.items():
            if s <= b < e:
                return sec
        return "coda"

    tones = [[n + sh for n in c] for c in p["chords"]]
    prog = p["progression"]
    climb = p["climb"]

    def nt(midi, d):
        return (name(midi), d)

    rh_bars, lh_bars = [], []
    for b in range(total):
        sec = sec_of(b)
        ch = tones[prog[b % len(prog)]]
        if sec == "intro":
            if b % 2 == 0:
                rh = [nt(69 + sh, "1/2"), nt(71 + sh, "1/4"), nt(73 + sh, "1/4")]
            else:
                rh = [nt(66 + sh, "1/2"), nt(67 + sh, "1/4"), nt(69 + sh, "1/4")]
            lh = [nt(ch[k % 3], "1/4") for k in range(4)]
        elif sec in ("A", "A2"):
            base = (p["a2_base"] + 2 if sec == "A2" else 62) + sh
            rh = [nt(base + climb[k % len(climb)], "1/8") for k in range(8)]
            lh = [nt(ch[k % 3], "1/8") for k in range(4)] + [("r", "1/8")] * 4
        elif sec == "B":
            step = ((b - bounds["B"][0]) // 4) * int(p["b_step"])
            base = min(int(p["b_base"]) + step, int(p["b_cap"])) + sh
            rh = [nt(base + [0, 4, 7, 12][k], "1/4") for k in range(4)]
            lh = [nt(ch[k % 3], "1/8") for k in range(4)] + [("r", "1/8")] * 4
        elif sec == "C":
            base = int(p["c_start"]) + sh - (b - bounds["C"][0])
            rh = [nt(base, "1/2"), nt(base - 5, "1/4"), nt(base - 9, "1/4")]
            lh = [nt(ch[k % 3], "1/4") for k in range(2)] + [("r", "1/4")] * 2
        else:
            rh = [nt(74 + sh, "1/2"), nt(69 + sh, "1/4"), nt(66 + sh, "1/4")]
            lh = [nt(ch[k % 3], "1/4") for k in range(2)] + [("r", "1/4")] * 2
        rh_bars.append(rh)
        lh_bars.append(lh)

    bad = []
    for i, (r, l) in enumerate(zip(rh_bars, lh_bars)):
        if sum(DUR[d] for _, d in r) != 1 or sum(DUR[d] for _, d in l) != 1:
            bad.append(i)
    if bad:
        raise AssertionError("门禁拒绝：%d 个小节拍数不守恒 %s" % (len(bad), bad[:5]))

    kname = {0: "D major", -2: "C major", 5: "G major", 2: "E major", 7: "A major",
             10: "B major", 3: "F major", -4: "Bb major"}.get(sh, "shift %+d" % sh)
    lines = ["# title: %s（%s）" % (p["title"], kname),
             "# composer: ScoreIR AI (spiral-studio)",
             "# key: %s" % kname,
             "# time: 4/4",
             "# tempo: ♩=%d" % int(p["tempo"]),
             "# voices: rh,lh",
             "# form: 引子(%d)-A(%d)-B螺旋上行(%d)-C回落(%d)-A2(%d)-尾声(%d)" % tuple(bars[s] for s in ("intro", "A", "B", "C", "A2", "coda")),
             "# note: %s" % p["form_note"],
             "# voice: rh"]

    def bar_tokens(evs):
        return " ".join("%s d=%s" % (n, d) for n, d in evs)

    LVs = LV
    for b in range(total):
        sec = sec_of(b)
        lv = LVs.index(p["dyn_map"].get(sec, "mf"))
        if b % 4 >= 2 and sec in ("A", "A2", "B"):
            lv += 1
        d = LVs[min(lv, 6)]
        ped = "ped=down" if b in (0, 8, bounds["B"][0], bounds["C"][0], bounds["A2"][0], bounds["coda"][0]) else ("ped=change" if b % 4 == 3 else "")
        toks = bar_tokens(rh_bars[b]).split(" ")
        toks[0] = toks[0] + " dyn=" + d
        if ped:
            toks[-1] = toks[-1] + " " + ped
        lines.append(" ".join(toks))
        lines.append("|")
    lines.append("# voice: lh")
    for b in range(total):
        lines.append(bar_tokens(lh_bars[b]) + (" dyn=" + p["lh_dyn"] if b == 0 else ""))
        lines.append("|")
    return "\n".join(lines) + "\n", total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", help="参数 JSON（省略则用默认=黄金参照《螺旋》）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    user = json.load(open(a.params, encoding="utf-8")) if a.params else None
    text, total = compose(user)
    open(a.out, "w", encoding="utf-8").write(text)
    print("engine OK: %d bars · 0 bad · %s" % (total, a.out))
