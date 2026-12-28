import sys, re, json
sys.stdout.reconfigure(encoding='utf-8')
s = open(r"D:\_timbre\luoxuan_score.html", encoding="utf-8").read()
pages = json.loads(re.search(r"ABC_PAGES = (\[.*?\]);\n", s).group(1))
DUR = {"1": 1, "2": 2, "4": 4, "8": 8, "3": 3, "6": 6}
bad = 0
total_bars = 0
for pi, page in enumerate(pages):
    cur = None
    sums = {}
    for line in page.splitlines():
        if line.startswith("V:"):
            cur = line.split("]")[0][1:]
            continue
        if line == "|]":
            for v, t in sums.items():
                if t != 8:
                    bad += 1
                    print("BAD page%d %s = %d/8" % (pi + 1, v, t))
            sums = {}
            total_bars += 1
            continue
        m = re.match(r"\[?V:(RH|LH)\]?\s*(.*)", line)
        if not m:
            continue
        v, body = m.group(1), m.group(2)
        t = 0
        for tok in re.findall(r"(z|\^?[A-Ga-g][,']*)(\d+)", body):
            t += DUR.get(tok[1], 0)
        sums[v] = sums.get(v, 0) + t
print("bars checked:", total_bars, "| bad measures:", bad)
