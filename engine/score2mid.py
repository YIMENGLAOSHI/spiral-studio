#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""score2mid.py —— 谱面文本 → MIDI（补上渲染链缺的一环）。

谱面语法扩展（向后兼容旧格式）：
  C4/E4/G4 d=1/4      斜杠 = 同时击键（和弦/八度）
  dyn=f               该音力度（pp..fff → 40..116）
  T=132               独立行：从当前位置起设速度（支持全曲变速）
  r d=1/8             休止
渲染器 read_events/pedal_ticks 均按 tick 累加，变速下踏板与音长一致。
"""
from __future__ import annotations

import re
import sys
from fractions import Fraction as F

import mido

PPQ = 480
LV_VEL = {"pp": 40, "p": 52, "mp": 64, "mf": 76, "f": 88, "ff": 104, "fff": 116,
          "fp": 88}   # fp（突强）按 f 力度渲染
CLAMP_LOG = []
NOTE_RE = re.compile(r"^([A-G])(##|bb|x|#|b)?(-?\d+)$")
BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_to_midi(token: str):
    m = NOTE_RE.match(token)
    if not m:
        return None
    sem = BASE[m.group(1)] + {"#": 1, "##": 2, "b": -1, "bb": -2, "x": 2, None: 0}[m.group(2)]
    midi = (int(m.group(3)) + 1) * 12 + sem
    if not 21 <= midi <= 108:            # 钢琴音域外：钉回并留痕（不静默）
        CLAMP_LOG.append((token, midi))
        midi = max(21, min(108, midi))
    return midi


def ticks_of(d: str) -> int:
    return int(round(float(F(d)) * 4 * PPQ))


def score_to_midi(lines, out_path, default_tempo=120, default_dyn="mf"):
    mid = mido.MidiFile(ticks_per_beat=PPQ)
    meta = mid.add_track("meta")
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(default_tempo), time=0))
    meta_last = 0
    # 声部通道泛化：按谱面 # voice: 头动态建轨（赋格 N 声部）
    voice_names = []
    for raw in lines:
        if raw.startswith("# voice:"):
            voice_names.extend(v.strip() for v in raw.split(":", 1)[1].split(",") if v.strip())
    if not voice_names:
        voice_names = ["rh", "lh"]
    tracks = {vn: mid.add_track(vn) for vn in voice_names}
    cursor = {vn: 0 for vn in voice_names}
    dyn = {vn: LV_VEL[default_dyn] for vn in voice_names}
    last = {vn: 0 for vn in voice_names}
    cur = voice_names[0]
    barpos = {vn: 0 for vn in voice_names}
    pending = {vn: None for vn in voice_names}
    BAR_TICKS = {vn: 4 * PPQ for vn in voice_names}   # 小节线=整音符时长(1920 tick)：4/4=4拍、6/4=6拍皆天然成立
    global SNAP_WARN
    SNAP_WARN = []
    n_ev = 0

    def emit(voice, midis, dur_t, v, at=None):
        nonlocal n_ev
        t = cursor[voice] if at is None else at
        tr = tracks[voice]
        tr.append(mido.Message("note_on", note=midis[0], velocity=max(1, min(127, v)),
                               time=t - last[voice]))
        last[voice] = t
        n_ev += 1
        for mn in midis[1:]:  # 同时击键：1 tick 差（480PPQ 下 0.5ms，听感同帧）
            tr.append(mido.Message("note_on", note=mn, velocity=max(1, min(127, v)), time=1))
            last[voice] += 1
        n_ev += len(midis) - 1
        off_at = t + max(2, dur_t - max(2, int(dur_t * 0.08)))
        for mn in midis:
            tr.append(mido.Message("note_off", note=mn, time=off_at - last[voice]))
            last[voice] = off_at
        cursor[voice] = t + dur_t

    for raw in lines:
        ln = raw.strip()
        if ln.startswith("# voice:"):
            cur = ln.split(":", 1)[1].strip()
            continue
        if not ln or ln.startswith("#"):
            continue
        if ln.startswith("T="):
            bpm = int(ln[2:].strip())
            pos = max(cursor.values())          # 变速按小节线位置（两轨同步）
            meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm),
                                         time=pos - meta_last))
            meta_last = pos
            continue
        if ln == "|":
            # 小节线：不封 tie（跨小节连音线正是设计目标）；仅吸附网格
            bnew = barpos[cur] + 1
            tgt = bnew * BAR_TICKS[cur]        # 全小节=1整音符（tick 域）
            if abs(cursor[cur] - tgt) > BAR_TICKS[cur] // 2:
                SNAP_WARN.append((cur, bnew, int(cursor[cur] - tgt)))
            cursor[cur] = tgt
            if last[cur] > tgt:
                last[cur] = tgt             # 越拍声部回拉：防下一事件 delta 为负
            if pending.get(cur) is not None:
                pending[cur]["until"] = tgt  # 跨小节 tie：音持续到下一小节头（吸附间隙并入延音）
            barpos[cur] = bnew
            continue
        if ln.startswith("ped="):
            # 独立踏板行（和声换脚）：不占小节，直接发 CC64
            val = ln[4:].strip()
            pos = max(cursor[vv] for vv in voice_names)
            meta.append(mido.Message("control_change", control=64,
                                     value=127 if val in ("down", "change") else 0,
                                     time=max(0, pos - meta_last)))
            meta_last = pos
            continue
        # token 流：音符簇（可含/）+ 任意序属性 d= dyn= ped= tie
        toks = ln.split(" ")

        def is_note(tk):
            first = tk.split("/")[0]
            return first == "r" or bool(NOTE_RE.match(first))

        def flush(voice):
            p = pending.get(voice)
            if p is None:
                return
            pending[voice] = None
            emit(voice, p["midis"], p["dt"], p["v"], at=p["t"])

        i = 0
        while i < len(toks):
            t = toks[i]
            if not is_note(t):
                if t.startswith("dyn="):
                    dyn[cur] = LV_VEL.get(t[4:], LV_VEL[default_dyn])
                i += 1
                continue
            group = [g for g in t.split("/") if g and g != "r"]
            midis = []
            for g in group:
                mn = note_to_midi(g)
                if mn is None:
                    raise SystemExit("音名无法解析: %r in %r" % (g, ln))
                midis.append(mn)
            dur_s = "1/4"
            ped = ""
            tie = False
            j = i + 1
            while j < len(toks) and not is_note(toks[j]):
                if toks[j].startswith("d="):
                    dur_s = toks[j][2:]
                elif toks[j].startswith("dyn="):
                    dyn[cur] = LV_VEL.get(toks[j][4:], LV_VEL[default_dyn])
                elif toks[j].startswith("ped="):
                    ped = toks[j][4:]
                elif toks[j] == "tie":
                    tie = True
                j += 1
            dt = ticks_of(dur_s)
            if ped:
                # 延音踏板（通道消息进 meta 轨；9/8 等复合拍不依赖小节网格推算）
                pos = cursor[cur]
                meta.append(mido.Message("control_change", control=64,
                                         value=127 if ped in ("down", "change") else 0,
                                         time=max(0, pos - meta_last)))
                meta_last = pos
            if midis:
                pos0 = cursor[cur]          # 本音起点（dt 加算前）
                p = pending[cur]
                adj = p is not None and p["midis"] == sorted(midis) and (
                    p["t"] + p["dt"] == pos0 or p.get("until") == pos0)
                if adj:
                    p["dt"] = pos0 + dt - p["t"]   # 合并：真实时长含吸附间隙
                    if not tie:
                        flush(cur)
                else:
                    flush(cur)
                    pending[cur] = {"t": pos0, "midis": sorted(midis), "dt": dt,
                                    "v": dyn[cur]}
                    if not tie:
                        flush(cur)
                cursor[cur] = pos0 + dt
            else:  # 休止：断开连音线，推进游标
                flush(cur)
                cursor[cur] += dt
            i = j
    for voice in tracks:
        flush(voice)
    for voice, tr in tracks.items():
        tr.append(mido.MetaMessage("track_name", name=voice))
    mid.save(out_path)
    return n_ev, max(cursor.values())


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lines = open(a.score, encoding="utf-8").read().splitlines()
    n, tk = score_to_midi(lines, a.out)
    if CLAMP_LOG:
        print("WARN 音域钉回 %d 处: %s" % (len(CLAMP_LOG), CLAMP_LOG[:5]))
    print("score2mid: %d note_on · %.1f s @base tempo → %s" % (n, tk / PPQ / 4 * 60 / 120, a.out))

