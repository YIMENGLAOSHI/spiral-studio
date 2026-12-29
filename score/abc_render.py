"""abc_render.py — 谱面文本 → 自包含五线谱 HTML（abcjs 渲染 + 浏览器端合成播放）。

内建守恒门禁：每小节（L:1/8 制）时值总和必须为 8 单位，否则 exit 2 拒绝产出。
"""
import sys
import re
import json
import argparse

sys.stdout.reconfigure(encoding="utf-8")

DURMAP = {"1/1": "16", "1/2": "8", "1/4": "4", "1/8": "2", "1/16": "1"}
UNITS = {"16": 16, "8": 8, "4": 4, "2": 2, "1": 1}


def parse_score(path):
    bars = {"rh": [], "lh": []}
    cur = None
    title = "无题"
    tempo = 120
    keyk = "D"
    tempo_marks = {}
    barcount = {"rh": 0, "lh": 0}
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
            if m:
                tempo = int(m.group(1))
        elif line.startswith("T=") and cur:
            tempo_marks[barcount[cur]] = int(line[2:].strip())
        elif cur and not line.startswith("#"):
            if line.strip() == "|":
                barcount[cur] += 1
                continue
            if line.strip():
                bars[cur].append(line.strip())
    return title, tempo, keyk, bars["rh"], bars["lh"], tempo_marks


def pitch_of(note):
    m = re.match(r"([A-G])(##|bb|x|#|b)?(-?\d+)$", note)
    if not m:
        return None
    letter = m.group(1)
    acc = m.group(2) or ""
    octv = int(m.group(3))
    a = {"#": "^", "##": "^^", "b": "_", "bb": "__", "x": "^^", "": ""}[acc]
    if octv >= 5:
        return a + letter + "'" * (octv - 4)
    return a + letter.lower() + "," * (4 - octv)


def to_abc(token):
    dm = re.search(r"d=(\S+)", token)
    d = DURMAP.get(dm.group(1) if dm else "1/8", "2")
    parts = []
    for tk in token.split(" "):
        if tk.startswith(("d=", "dyn=", "ped=")):
            continue
        for p in tk.split("/"):
            if p and p != "r":
                parts.append(p)
    if not parts:
        return "z" + d
    if len(parts) == 1:
        return pitch_of(parts[0]) + d
    ps = [pitch_of(p) for p in parts]
    return "<" + " ".join(ps) + ">" + d


def is_cluster(t):
    first = t.split("/")[0]
    return first == "r" or bool(re.match(r"^[A-G](##|bb|x|#|b)?-?\d+$", first))


def voice_bars(blines):
    out = []
    for bar in blines:
        toks = bar.split(" ")
        seq = []
        i = 0
        while i < len(toks):
            if is_cluster(toks[i]):
                j = i + 1
                attrs = []
                while j < len(toks) and not is_cluster(toks[j]):
                    attrs.append(toks[j])
                    j += 1
                seq.append(to_abc(toks[i] + " " + " ".join(attrs)))
                i = j
            else:
                i += 1
        out.append(" ".join(seq))
    return out


def verify_pages(pages):
    bad = 0
    for page in pages:
        sums = {}
        for line in page.splitlines():
            if line == "|]":
                for t in sums.values():
                    if t != 16:
                        bad += 1
                sums = {}
                continue
            m = re.match(r"\[?V:(RH|LH)\]?\s*(.*)", line)
            if not m:
                continue
            body = re.sub(r"<[^>]*>", "", m.group(2))      # 和弦时长单独加
            t = 0
            for grp in re.finditer(r"<[^>]*>(\d+)|(?:z|(?:\^{1,2}|_{1,2})?[A-Ga-g][,']*)(\d+)", m.group(2)):
                t += int(grp.group(1) or grp.group(2))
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
    title, tempo, keyk, rbs, lbs, tmarks = parse_score(a.score)
    rh = voice_bars(rbs)
    lh = voice_bars(lbs)
    assert len(rh) == len(lh), "声部小节数不一致"
    n = len(rh)
    pp = a.bars_per_page
    pages = []
    for i in range(0, n, pp):
        header = ["X:%d" % (i // pp + 1),
                  "T:%s (页 %d/%d)" % (title, i // pp + 1, (n + pp - 1) // pp),
                  "M:4/4", "L:1/16", "Q:1/4=%d" % tempo, "K:" + keyk,
                  'V:RH clef=treble name="右手"',
                  'V:LH clef=bass name="左手"']
        body = list(header)
        for k, (rb, lb) in enumerate(zip(rh[i:i + pp], lh[i:i + pp])):
            baridx = i + k
            if baridx in tmarks:
                body.append("[V:RH] [Q:1/4=%d]" % tmarks[baridx])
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
