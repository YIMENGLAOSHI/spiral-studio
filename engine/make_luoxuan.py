import sys
sys.stdout.reconfigure(encoding='utf-8')

NOTE12 = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

def name(midi):
    return NOTE12[midi % 12] + str(midi // 12 - 1)

BARS = 120
CHORDS = [
    ("D",  ["D3", "A3", "F#4"]),
    ("G",  ["G2", "D3", "B3"]),
    ("A",  ["A2", "E3", "C#4"]),
    ("Bm", ["B2", "F#3", "D4"]),
]
PROG = [0, 1, 2, 0, 0, 1, 2, 1]

def sec_of(b):
    return ("intro" if b < 8 else "A" if b < 40 else "B" if b < 72 else
            "C" if b < 88 else "A2" if b < 104 else "coda")

rh_bars, lh_bars = [], []
for b in range(BARS):
    sec = sec_of(b)
    root, tones = CHORDS[PROG[b % len(PROG)]]
    rh, lh = [], []
    if sec == "intro":
        if b % 2 == 0:
            rh = [("A4", "1/2"), ("B4", "1/4"), ("C#5", "1/4")]
        else:
            rh = [("F#4", "1/2"), ("G4", "1/4"), ("A4", "1/4")]
        lh = [(tones[k % 3], "1/4") for k in range(4)]
    elif sec in ("A", "A2"):
        base = 62 if sec == "A" else 74
        climb = [0, 4, 2, 5, 4, 7, 5, 9]
        rh = [(name(base + climb[k] + (2 if sec == "A2" else 0)), "1/8") for k in range(8)]
        lh = [(tones[k % 3], "1/8") for k in range(4)] + [("r", "1/8") for k in range(4)]
    elif sec == "B":
        step = ((b - 40) // 4) * 3
        base = min(64 + step, 88)
        rh = [(name(base + [0, 4, 7, 12][k]), "1/4") for k in range(4)]
        lh = [(tones[k % 3], "1/8") for k in range(4)] + [("r", "1/8") for k in range(4)]
    elif sec == "C":
        base = 74 - (b - 72)
        rh = [(name(base - off), d) for off, d in [(0, "1/2"), (5, "1/4"), (9, "1/4")]]
        lh = [(tones[k % 3], "1/4") for k in range(2)] + [("r", "1/4") for k in range(2)]
    else:
        rh = [("D5", "1/2"), ("A4", "1/4"), ("F#4", "1/4")]
        lh = [(tones[k % 3], "1/4") for k in range(2)] + [("r", "1/4") for k in range(2)]
    rh_bars.append(rh)
    lh_bars.append(lh)

from fractions import Fraction as F
def dur(d):
    return {"1/8": F(1, 8), "1/4": F(1, 4), "1/2": F(1, 2), "1/1": F(1, 1)}[d]

bad = 0
for i, (r, l) in enumerate(zip(rh_bars, lh_bars)):
    sr_ = sum(dur(d) for _, d in r)
    sl_ = sum(dur(d) for _, d in l)
    if sr_ != 1 or sl_ != 1:
        bad += 1
        print("BAD", i, str(sr_), str(sl_))
print("bad bars:", bad, "/", BARS)

def bar_tokens(evs):
    return " ".join("%s d=%s" % (n, d) for n, d in evs)

LV = ["pp", "p", "mp", "mf", "f", "ff", "fff"]
BASE_DYN = {"intro": "mf", "A": "f", "B": "ff", "C": "mf", "A2": "f", "coda": "ff"}

def dyn_for(b):
    sec = sec_of(b)
    lv = LV.index(BASE_DYN[sec])
    if b % 4 >= 2 and sec in ("A", "A2", "B"):
        lv += 1
    return LV[min(lv, 6)]

lines = ["# title: 螺旋（D 大调 · 轻快高雅的螺旋起伏）",
         "# composer: ScoreIR AI",
         "# key: D major",
         "# time: 4/4",
         "# tempo: Allegretto ♩=120",
         "# voices: rh,lh",
         "# form: 引子(8)-A(32)-B螺旋上行(32)-C下行回落(16)-A2(16)-尾声(16)",
         "# note: 主题四度-五度螺旋爬升；B 段每 4 小节上移模进（四级螺旋）；C 段镜像下落；",
         "# note: A2 高八度再现；左手八分分解伴奏恒 mp，与右手旋律错峰（声部力度法则）。",
         "# voice: rh"]
for b in range(BARS):
    d = dyn_for(b)
    ped = "ped=down" if b in (0, 8, 40, 72, 88, 104) else ("ped=change" if b % 4 == 3 else "")
    toks = bar_tokens(rh_bars[b]).split(" ")
    toks[0] = toks[0] + " dyn=" + d
    if ped:
        toks[-1] = toks[-1] + " " + ped
    lines.append(" ".join(toks))
    lines.append("|")
lines.append("# voice: lh")
for b in range(BARS):
    lines.append(bar_tokens(lh_bars[b]) + (" dyn=mp" if b == 0 else ""))
    lines.append("|")
open(r"D:\_timbre\luoxuan.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("score written:", len(lines), "lines")
