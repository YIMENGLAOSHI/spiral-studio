"""abc_render.py — 谱面文本 → 自包含五线谱 HTML（abcjs 渲染 + 浏览器端合成播放）。

内建守恒门禁：每小节（L:1/8 制）时值总和必须为 8 单位，否则 exit 2 拒绝产出。
"""
import sys
import re
import json
import argparse

sys.stdout.reconfigure(encoding="utf-8")

DURMAP = {"1/1": "8", "1/2": "4", "1/4": "2", "1/8": "1"}
UNITS = {"8": 8, "4": 4, "3": 3, "2": 2, "1": 1}


def parse_score(path):
    bars = {"rh": [], "lh": []}
    cur = None
    title = "无题"
    tempo = 120
    keyk = "D"
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("# title:"):
            title = line.split(":", 1)[1].strip()
        elif line.startswith("# key:"):
            m = re.search(r"([A-G][#b]?)\s+major", line)
            if m:
                keyk = m.group(1)
        elif line.startswith("# voice:"):
            cur = line.split(":", 1)[1].strip()
        elif line.startswith("# tempo:"):
            m = re.search(r"(\d+)\s*$", line)
            tempo = int(m.group(1)) if m else 120
        elif cur and not line.startswith("#"):
            if line.strip() == "|" or not line.strip():
                continue
            bars[cur].append(line.strip())
    return title, tempo, keyk, bars["rh"], bars["lh"]


def to_abc(token):
    m = re.match(r"([A-G](?:##|bb|x|#|b)?-?\d)\s+d=(\S+)", token)
    if not m:
        dm = re.search(r"d=(\S+)", token)
        return "z" + DURMAP.get(dm.group(1) if dm else "1/8", "1")
    note, d = m.group(1), m.group(2)
    letter = note[0]
    rest = note[1:]
    acc = "^" if "#" in rest else ("_" if "b" in rest else "")
    octv = int(re.search(r"(-?\d)", rest).group(1))
    pitch = acc + letter
    if octv >= 5:
        pitch += "'" * (octv - 4)
    else:
        pitch = pitch.lower() + ("," * (4 - octv)) if octv <= 4 else pitch
    return pitch + DURMAP.get(d, "1")


def voice_bars(blines):
    out = []
    for bar in blines:
        toks = [t for t in bar.split(" ")
                if t and not t.startswith(("dyn=", "ped=", "cresc", "dim"))]
        pairs = [(toks[i], toks[i + 1]) for i in range(0, len(toks) - 1, 2)]
        if len(pairs) * 2 != len(toks):
            raise AssertionError("token 无法配对: " + bar[:80])
        out.append(" ".join(to_abc(n + " " + d) for n, d in pairs))
    return out


def verify_pages(pages):
    bad = 0
    for page in pages:
        sums = {}
        for line in page.splitlines():
            if line == "|]":
                for t in sums.values():
                    if t != 8:
                        bad += 1
                sums = {}
                continue
            m = re.match(r"\[?V:(RH|LH)\]?\s*(.*)", line)
            if not m:
                continue
            t = 0
            for tok in re.findall(r"(?:z|\^?_?[A-Ga-g][,']*)(\d+)", m.group(2)):
                t += UNITS.get(tok, 0)
            sums[m.group(1)] = sums.get(m.group(1), 0) + t
    return bad


HTML = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<title>__TITLE__ · 乐谱</title>
<style>
body{font-family:"Segoe UI",sans-serif;margin:24px;background:#fafaf7;color:#222}
h1{font-size:22px;margin:0 0 4px}.meta{color:#666;font-size:13px;margin-bottom:16px}
.score{background:#fff;border:1px solid #ddd;border-radius:8px;padding:16px 20px;margin-bottom:18px}
button{padding:6px 18px;margin:10px 10px 10px 0;font-size:14px;cursor:pointer}
</style>
<script src="https://cdn.jsdelivr.net/npm/abcjs@6.4.4/dist/abcjs-basic-min.js"></script>
</head><body>
<h1>__TITLE__</h1>
<div class="meta">__META__ · spiral-studio 自动制谱 · 每小节拍数守恒已验证</div>
<button onclick="playAll()">▶ 播放（浏览器内置合成）</button><button onclick="stopAll()">■ 停止</button>
<div id="scores"></div>
<script>
const ABC_PAGES = __PAGES__;
ABC_PAGES.forEach((abc,i)=>{
  const d=document.createElement('div');d.className='score';d.id='sc'+i;
  document.getElementById('scores').appendChild(d);
  ABCJS.renderAbc('sc'+i,abc,{scale:1.1,staffwidth:820,responsive:'resize'});
});
let ctl=null;
function playAll(){if(ctl)ctl.stop();ctl=ABCJS.synth.SynthCreateController();ctl.load(document.body,ABC_PAGES.join('\\n'),{});ctl.play();}
function stopAll(){if(ctl){ctl.stop();ctl=null;}}
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bars-per-page", type=int, default=24)
    a = ap.parse_args()
    title, tempo, keyk, rbs, lbs = parse_score(a.score)
    rh = voice_bars(rbs)
    lh = voice_bars(lbs)
    assert len(rh) == len(lh), "声部小节数不一致"
    n = len(rh)
    pp = a.bars_per_page
    pages = []
    for i in range(0, n, pp):
        header = ["X:%d" % (i // pp + 1),
                  "T:%s (页 %d/%d)" % (title, i // pp + 1, (n + pp - 1) // pp),
                  "M:4/4", "L:1/8", "Q:1/4=%d" % tempo, "K:" + keyk,
                  'V:RH clef=treble name="右手"',
                  'V:LH clef=bass name="左手"']
        body = list(header)
        for rb, lb in zip(rh[i:i + pp], lh[i:i + pp]):
            body += ["[V:RH] " + rb, "[V:LH] " + lb, "|]"]
        pages.append("\n".join(body))
    bad = verify_pages(pages)
    if bad:
        print("GATE FAIL: %d 小节拍数不守恒" % bad)
        sys.exit(2)
    html = (HTML.replace("__TITLE__", title)
                .replace("__META__", "%d 小节 · 4/4 · ♩=%d · 两声部钢琴" % (n, tempo))
                .replace("__PAGES__", json.dumps(pages)))
    open(a.out, "w", encoding="utf-8").write(html)
    print("score OK: %d bars · %d pages · 0 bad · %s" % (n, len(pages), a.out))


if __name__ == "__main__":
    main()
