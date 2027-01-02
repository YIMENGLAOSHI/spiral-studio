"""abc_render.py — 谱面文本 → 自包含五线谱 HTML（abcjs 渲染 + 浏览器端合成播放）。

内建守恒门禁：每小节（L:1/8 制）时值总和必须为 8 单位，否则 exit 2 拒绝产出。
"""
import sys
import re
import json
import argparse

sys.stdout.reconfigure(encoding="utf-8")

DURMAP = {"1/1": "32", "1": "32", "1/2": "16", "1/4": "8", "1/8": "4", "1/16": "2", "1/32": "1",
          "3/16": "6", "3/8": "12", "5/16": "10", "7/16": "14", "5/8": "20", "7/8": "28"}
from fractions import Fraction as _F32
for _k in range(1, 32):            # 1/32 全网格（32分曲跨界切段的奇数余量）
    _v = _F32(_k, 32)
    DURMAP.setdefault(("%d/%d" % (_v.numerator, _v.denominator) if _v.numerator != 1
                      else "1/%d" % _v.denominator), str(_k))
UNITS = {str(n): n for n in range(1, 33)}


def parse_score(path):
    bars = {}
    order = []
    cur = None
    title = "无题"
    tempo = 120
    keyk = "D"
    keyk_t = (4, 4)
    tempo_marks = {}
    barcount = {}
    times = {}       # voice -> {bar: (n,d)}
    kt = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("# title:"):
            title = line.split(":", 1)[1].strip()
        elif line.startswith("# key:"):
            m = re.search(r"([A-G][#b]?)\s+(major|minor)", line)
            if m:
                keyk = m.group(1) + ("m" if m.group(2) == "minor" else "")
        elif line.startswith("# voice:"):
            cur = line.split(":", 1)[1].strip()
            if cur not in bars:
                bars[cur] = []
                barcount[cur] = 0
                times[cur] = {}
                order.append(cur)
        elif line.startswith("# tempo:"):
            m = re.search(r"(\d+)\s*$", line)
            if m:
                tempo = int(m.group(1))
        elif line.startswith("T=") and cur:
            tempo_marks.setdefault(cur, {})[barcount[cur]] = int(line[2:].strip())
        elif line.startswith("# time:"):
            m = re.search(r"(\d+)/(\d+)", line)
            if m:
                kt = (int(m.group(1)), int(m.group(2)))
                if cur:
                    times[cur][barcount[cur]] = kt
        elif cur and not line.startswith("#"):
            if line.strip() == "|":
                barcount[cur] += 1
                continue
            if line.strip().startswith(("ped=", "dyn=")):
                # 纯属性行跳过；"dyn=f X4 d=1/4 ..." 带音符的只剥属性头
                rest = line.strip().split(" ", 1)[1].strip() if " " in line.strip() else ""
                if rest:
                    bars[cur].append(rest)
                continue
            ms = re.match(r"\[M:(\d+)/(\d+)\]\s*(.*)", line.strip())
            if ms:
                # 行内小节换拍(引擎契约: [M:a/b] 前缀行,bar 对齐)
                times[cur][barcount[cur]] = (int(ms.group(1)), int(ms.group(2)))
                if ms.group(3):
                    bars[cur].append(ms.group(3))
                continue
            if line.strip():
                bars[cur].append(line.strip())
    return title, tempo, keyk, bars, order, tempo_marks, kt, times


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


TRIPWR = {"1/3": "16", "1/6": "8", "1/12": "4"}   # 三连音: 每音时值→ABC 记写值(3占2)


def to_abc(token):
    dm = re.search(r"d=(\S+)", token)
    key = dm.group(1) if dm else "1/8"
    if key in TRIPWR:                 # 三连音音: 记写值 + 前缀标记(供 voice_bars 组括)
        d = TRIPWR[key]
    else:
        d = DURMAP.get(key, "2")
    parts = []
    tie = False
    for tk in token.split(" "):
        if tk.startswith(("d=", "dyn=", "ped=")):
            continue
        if tk == "tie":
            tie = True
            continue
        for p in tk.split("/"):
            if p and p != "r":
                parts.append(p)
    trip = key in TRIPWR
    if not parts:
        return ("Z" if trip else "") + "z" + d      # Z=三连休止占位标记
    if len(parts) == 1:
        return ("@" if trip else "") + pitch_of(parts[0]) + d + ("-" if tie else "")
    ps = [pitch_of(p) for p in parts]
    return ("<" + " ".join(ps) + ">" + d + ("-" if tie else "")) + ("*" if trip else "")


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
        seq = _group_triplets(seq)
        out.append(" ".join(seq))
    return out


def _group_triplets(seq):
    """把连续 3 个三连标记(^单音/*和弦/Z休止)折成 (3 组, 去标记."""
    res = []
    n = len(seq)
    i = 0
    while i < n:
        tok = seq[i]
        marked = tok.startswith("@") or tok.startswith("Z") or tok.endswith("*")
        if marked and i + 2 < n + 0:
            grp = seq[i:i + 3]
            def is_trp(x):
                return x.startswith("@") or x.startswith("Z") or x.endswith("*")
            if len(grp) == 3 and all(is_trp(x) for x in grp):
                clean = []
                for x in grp:
                    if x.startswith("@") or x.startswith("Z"):
                        x = x[1:]
                    if x.endswith("*"):
                        x = x[:-1]
                    clean.append(x)
                res.append("(3" + " ".join(clean))
                i += 3
                continue
        res.append(tok)
        i += 1
    return res


def verify_pages(pages, default_target, keyk_t):
    """逐声部逐小节守恒：目标拍账随行内 [M:a/b] 动态切换（混拍谱）。"""
    bad = 0
    for page in pages:
        sums = {}
        vtgt = {}
        for line in page.splitlines():
            if line.startswith("M:"):
                mm = re.match(r"M:(\d+)/(\d+)", line)
                if mm:
                    default_t = int(mm.group(1)) * 32 // int(mm.group(2))
                continue
            if line == "|]":
                for v, t in sums.items():
                    if t != vtgt.get(v, default_t):
                        bad += 1
                sums = {}
                continue
            m = re.match(r"\[?V:([A-Z0-9]+)\]?(?:\[M:(\d+)/(\d+)\])?\s*(.*)", line)
            if not m:
                continue
            vv = m.group(1)
            if m.group(2):
                vtgt[vv] = int(m.group(2)) * 32 // int(m.group(3))
            body = m.group(4)
            # 三连组 (3a b c：三音合计=两音占位 → 计首两音、消第三音
            while True:
                mk = re.search(r"\(3(\S+)\s+(\S+)\s+(\S+)", body)
                if not mk:
                    break
                vals = []
                for g in mk.groups():
                    vm = re.search(r"(\d+)$", g)
                    vals.append(int(vm.group(1)) if vm else 1)
                keep = "%d" % (vals[0] + vals[1])      # 折叠为两音之和的单休止记值
                body = body[:mk.start()] + "z" + keep + body[mk.end():]
            tmp = re.sub(r"<[^>]*>", "HIDE", body)   # 和弦簇内音名遮蔽，时长留后
            t = 0
            for grp in re.finditer(r"HIDE(\d+)|(?:z|(?:\^{1,2}|_{1,2})?[A-Ga-g][,']*)(\d+)", tmp):
                t += int(grp.group(1) or grp.group(2))
            sums[vv] = sums.get(vv, 0) + t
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
    title, tempo, keyk, bars, order, tmarks, keyk_t, times = parse_score(a.score)
    target = keyk_t[0] * 32 // keyk_t[1]
    voiced = [(v, voice_bars(bars[v])) for v in order]
    lens = set(len(b) for _, b in voiced)
    assert len(lens) == 1, "声部小节数不一致: %s" % lens
    n = lens.pop()
    pp = a.bars_per_page
    CLEF = {"rh": ("RH", "treble", "右手"), "upper": ("UPPER", "treble", "高声部"),
            "middle": ("MIDDLE", "treble-8", "中声部"), "bass": ("BASS", "bass", "低声部"),
            "lh": ("LH", "bass", "左手")}
    pages = []
    for i in range(0, n, pp):
        def ts_at(baridx):
            cur_v = keyk_t
            for v in order:
                for b in sorted(times.get(v, {})):
                    if b <= baridx:
                        cur_v = times[v][b]
            return cur_v
        start_ts = ts_at(i)
        header = ["X:%d" % (i // pp + 1),
                  "T:%s (页 %d/%d)" % (title, i // pp + 1, (n + pp - 1) // pp),
                  "M:%d/%d" % start_ts, "L:1/32", "Q:1/4=%d" % tempo, "K:" + keyk]
        for v, _ in voiced:
            tag, clef, name = CLEF.get(v, (v.upper(), "treble", v))
            header.append('V:%s clef=%s name="%s"' % (tag, clef, name))
        body = list(header)
        cur_tgt = {v: None for v, _ in voiced}
        for k in range(min(pp, n - i)):
            baridx = i + k
            for v, vb in voiced:
                tag = CLEF.get(v, (v.upper(),))[0]
                tv = times.get(v, {}).get(baridx)
                if tv and tv != cur_tgt[v]:
                    body.append("[V:%s][M:%d/%d]" % (tag, tv[0], tv[1]))
                    cur_tgt[v] = tv
                tm = tmarks.get(v, {}).get(baridx)
                if tm:
                    body.append("[V:%s] [Q:1/4=%d]" % (tag, tm))
                body.append("[V:%s] %s" % (tag, vb[baridx]))
            body.append("|]")
        pages.append("\n".join(body))
    bad = verify_pages(pages, target, keyk_t)   # 混拍谱：按行内 M: 动态定目标
    if bad:
        print("GATE FAIL: %d 小节拍数不守恒" % bad)
        sys.exit(2)
    html = (HTML.replace("__TITLE__", title)
                .replace("__META__", "%d 小节 · %d/%d · ♩=%d · %d 声部" % (n, keyk_t[0], keyk_t[1], tempo, len(order)))
                .replace("__PAGES__", json.dumps(pages)))
    open(a.out, "w", encoding="utf-8").write(html)
    print("score OK: %d bars · %d voices · %d pages · 0 bad · %s" % (n, len(order), len(pages), a.out))


if __name__ == "__main__":
    main()
