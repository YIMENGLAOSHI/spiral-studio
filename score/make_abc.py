import sys, re
sys.stdout.reconfigure(encoding='utf-8')

txt = open(r"D:\_timbre\luoxuan.txt", encoding="utf-8").read()
voices = {}
cur = None
bars = {"rh": [], "lh": []}
for line in txt.splitlines():
    if line.startswith("# voice:"):
        cur = line.split(":")[1].strip()
        continue
    if cur and not line.startswith("#"):
        line = line.strip()
        if line == "|":
            continue
        if line:
            bars[cur].append(line)

DUR = {"1/1": "8", "1/2": "4", "1/4": "2", "1/8": "1"}

def to_abc(token):
    m = re.match(r"([A-G](?:##|bb|x|#|b)?-?\d) d=(\S+)", token)
    if not m:
        dm = re.search(r"d=(\S+)", token)
        return "z" + DUR.get(dm.group(1) if dm else "1/8", "1")
    note, d = m.group(1), m.group(2)
    if token.strip().startswith("r"):
        return "z" + DUR.get(d, "1")
    letter = note[0]
    rest = note[1:]
    acc = ""
    if "#" in rest:
        acc = "^"
    elif "b" in rest:
        acc = "_"
    octv = int(re.search(r"(-?\d)", rest).group(1))
    pitch = acc + letter
    if octv >= 5:
        pitch = pitch + ("'" * (octv - 4))
    elif octv <= 4:
        pitch = pitch.lower() if octv == 4 else pitch.lower() + ("," * (4 - octv))
    return pitch + DUR.get(d, "1")

def voice_abc(name, blines):
    out = []
    for bar in blines:
        toks = [t for t in bar.split(" ")
                if t and not t.startswith(("dyn=", "ped=", "cresc", "dim"))]
        pairs = [(toks[i], toks[i + 1]) for i in range(0, len(toks) - 1, 2)]
        bar_abc = [to_abc(n + " " + d) for n, d in pairs]
        out.append(" ".join(bar_abc))
    return out

rh = voice_abc("rh", bars["rh"])
lh = voice_abc("lh", bars["lh"])

PAGESIZE = 24
pages = []
for i in range(0, len(rh), PAGESIZE):
    seg_r = rh[i:i + PAGESIZE]
    seg_l = lh[i:i + PAGESIZE]
    body = ["X:%d" % (i // PAGESIZE + 1),
            "T:螺旋 (页 %d/%d)" % (i // PAGESIZE + 1, (len(rh) + PAGESIZE - 1) // PAGESIZE),
            "M:4/4", "L:1/8", "Q:1/4=120", "K:D",
            "V:RH clef=treble name=\"右手\"",
            "V:LH clef=bass name=\"左手\""]
    for rb, lb in zip(seg_r, seg_l):
        body.append("[V:RH] " + rb)
        body.append("[V:LH] " + lb)
        body.append("|]")
    pages.append("\n".join(body))

html = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<title>螺旋 · 乐谱</title>
<style>
body{font-family:"Segoe UI",sans-serif;margin:24px;background:#fafaf7;color:#222}
h1{font-size:22px;margin:0 0 4px}
.meta{color:#666;font-size:13px;margin-bottom:16px}
.score{background:#fff;border:1px solid #ddd;border-radius:8px;padding:16px 20px;margin-bottom:18px}
.btns{margin:10px 0}
button{padding:6px 18px;margin-right:10px;font-size:14px;cursor:pointer}
</style>
<script src="https://cdn.jsdelivr.net/npm/abcjs@6.4.4/dist/abcjs-basic-min.js"></script>
</head><body>
<h1>螺旋（D 大调 · 轻快高雅的螺旋起伏）</h1>
<div class="meta">120 小节 · 4/4 · ♩=120 · 两声部钢琴 · ScoreIR AI · 2026-12-28<br>
AB 实证：v4 = Salamander V3 16 力度层渲染（音频另交付）</div>
<div class="btns"><button onclick="playAll()">▶ 播放（内置合成）</button><button onclick="stopAll()">■ 停止</button></div>
<div id="scores"></div>
<script>
const ABC_PAGES = __PAGES__;
const win = window;
function render(){
  const host=document.getElementById('scores');
  ABC_PAGES.forEach((abc,i)=>{
    const d=document.createElement('div');d.className='score';host.appendChild(d);
    const id='sc'+i;d.id=id;
    const pre=document.createElement('pre');pre.style.display='none';pre.textContent=abc;host.appendChild(pre);
    ABCJS.renderAbc(id,abc,{scale:1.1,staffwidth:820,add_classes:true});
  });
}
let synthCtl=null;
function playAll(){ if(synthCtl){synthCtl.stop();} 
  const all=ABC_PAGES.join("\\n");
  synthCtl=ABCJS.synth.SynthCreateController();
  synthCtl.load(document.body,all,{});
  synthCtl.play();
}
function stopAll(){ if(synthCtl){synthCtl.stop();synthCtl=null;} }
render();
</script></body></html>"""

import json as J
html = html.replace("__PAGES__", J.dumps(pages))
open(r"D:\_timbre\luoxuan_score.html", "w", encoding="utf-8").write(html)
print("pages:", len(pages), "| html written:", len(html) // 1024, "KB")
