"""fetch_salamander.py — 免费钢琴采样库（Salamander V3, CC 许可）下载+校验+制备一条龙。

  python render/fetch_salamander.py --dest ./salamander

说明：
- 用 urllib 断点续传（Windows 上 BITS/curl 对 archive.org 均不可靠，此为实测唯一稳路）。
- 下载后强制 md5 对账，不符即删重下（最多 3 次）。
- 制备调用 prepare_salamander_full.py，产出 48khz24bit 多力度目录 + 台账。
"""
import os
import sys
import time
import hashlib
import urllib.request
import subprocess
import argparse

sys.stdout.reconfigure(encoding="utf-8")

URL = "https://archive.org/download/SalamanderGrandPianoV3/SalamanderGrandPianoV3_48khz24bit.tar.bz2"
MD5 = "44c5be2c774aeb968cf9bc09952511dd"
SIZE = 1381495296


def download(url, path):
    got = os.path.getsize(path) if os.path.exists(path) else 0
    if got >= SIZE:
        return
    mode = "ab" if got else "wb"
    req = urllib.request.Request(url, headers={"Range": "bytes=%d-" % got} if got else {}})
    with urllib.request.urlopen(req, timeout=60) as r, open(path, mode) as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if got % (50 << 20) < (1 << 20):
                print("  %d / %d MB" % (got >> 20, SIZE >> 20))


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True)
    a = ap.parse_args()
    os.makedirs(a.dest, exist_ok=True)
    arc = os.path.join(a.dest, os.path.basename(URL))
    here = os.path.dirname(os.path.abspath(__file__))
    for attempt in range(3):
        print("下载（第 %d 次，断点续传）：%s" % (attempt + 1, URL))
        try:
            download(URL, arc)
        except Exception as e:
            print("  网络中断（%s），10s 后续传" % type(e).__name__)
            time.sleep(10)
            continue
        if os.path.getsize(arc) == SIZE and md5(arc) == MD5:
            print("md5 对账通过")
            subprocess.run([sys.executable, os.path.join(here, "prepare_salamander_full.py"),
                            "--archive", arc, "--out-dir", a.dest], check=True)
            out = os.path.join(a.dest, "SalamanderGrandPianoV3_48khz24bit", "48khz24bit")
            n = len([f for f in os.listdir(out) if f.endswith(".wav")]) if os.path.isdir(out) else 0
            print("制备完成：%d 个 wav → %s" % (n, out))
            print("把该目录设为 SALAMANDER_DIR 或 spiral.py --samples 即可渲染。")
            return
        print("校验失败，删除重下")
        os.replace(arc, arc + ".bad")
    sys.exit("下载/校验 3 次均失败：archive.org 可能不可达，请在可访问网络重试")


if __name__ == "__main__":
    main()
