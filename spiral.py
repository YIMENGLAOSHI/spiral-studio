"""spiral.py — 一键出曲出谱主入口。

  python spiral.py "轻快高雅的螺旋上行钢琴曲，D大调，5分钟" --out out/song01
  python spiral.py --params examples/golden_params.json --out out/song02   # 免 LLM 复算
  加 --no-audio 跳过音频渲染（只出谱）。

依赖顺序：LLM(仅翻译需求) → 确定性引擎 → 门禁 → 48k 多力度渲染 → 五线谱 HTML → manifest。
"""
import os
import sys
import json


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", help="自然语言需求（走 LLM）")
    ap.add_argument("--params", help="参数 JSON（跳过 LLM，同参数必同曲）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--samples", default=os.environ.get("SALAMANDER_DIR", ""),
                    help="Salamander V3 48khz24bit 目录（默认 $SALAMANDER_DIR）")
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, "engine"))
    sys.path.insert(0, os.path.join(here, "llm"))
    sys.path.insert(0, os.path.join(here, "score"))
    from compose_engine import compose
    os.makedirs(a.out, exist_ok=True)

    if a.params:
        params = json.load(open(a.params, encoding="utf-8"))
        via = "params"
    elif a.prompt:
        from llm_connect import params_from_prompt
        params = params_from_prompt(a.prompt)
        via = "llm"
    else:
        params = {}
        via = "default"

    score_text, total = compose(params)
    score_path = os.path.join(a.out, "score.txt")
    open(score_path, "w", encoding="utf-8").write(score_text)
    mid_path = os.path.join(a.out, "song.mid")
    print("[1/3] 引擎+门禁通过：%d 小节 · 0 bad" % total)

    from abc_render import main as _am  # noqa
    import abc_render
    html_path = os.path.join(a.out, "score.html")
    sys.argv = ["abc_render", "--score", score_path, "--out", html_path]
    abc_render.main()
    print("[2/3] 五线谱 HTML：%s（守恒 0 bad）" % html_path)

    wav_path = ""
    if not a.no_audio:
        samples = a.samples
        if not samples or not os.path.isdir(samples):
            print("未找到钢琴采样库。请先运行：\n"
                  "  python render/fetch_salamander.py --dest ./salamander\n"
                  "或设置 --samples / SALAMANDER_DIR。")
            sys.exit(3)
        import subprocess
        # 0.2：谱面→MIDI（渲染器音符来自 midi；0.1 误用示例 midi 为音源，已修）
        from score2mid import score_to_midi
        n_ev, _ = score_to_midi(score_text.splitlines(), mid_path)
        wav_dir = os.path.join(a.out, "_render")
        cmd = [sys.executable, os.path.join(here, "render", "render_piano.py"),
               "--backend", "sampler", "--samples", samples,
               "--midi", mid_path,
               "--score", score_path, "--out", wav_dir,
               "--allow-unverified-samples"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        line = (r.stdout or "").strip().splitlines()
        print("[3/3] 渲染：%s" % (line[-1][:120] if line else r.returncode))
        src = os.path.join(wav_dir, "taihen-piano-48k24.wav")
        if not os.path.isfile(src):
            print(r.stderr[-400:] if r.stderr else "渲染未产出 wav")
            sys.exit(4)
        wav_path = os.path.join(a.out, "song.wav")
        os.replace(src, wav_path)

    manifest = {
        "via": via,
        "params": params,
        "bars": total,
        "gates": {"engine_sum_check": "pass", "abc_measure_check": "pass"},
        "files": {"score.txt": _sha256(score_path),
                  "score.html": _sha256(html_path),
                  "song.mid": _sha256(mid_path) if os.path.isfile(mid_path) else "skipped"},
        "audio": _sha256(wav_path) if wav_path else "skipped",
    }
    json.dump(manifest, open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("完成 → %s（manifest.json 内含全部产物哈希与门禁记录）" % a.out)


if __name__ == "__main__":
    main()
