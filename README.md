# spiral-studio — 一句话到成品钢琴曲（音频 + 五线谱）

自然语言需求 → 大模型翻译成参数 → **确定性作曲引擎** → 48kHz 多力度真实采样渲染 →
分页五线谱 HTML（浏览器内直接看+听）→ manifest 哈希账。**同参数必同曲，质量不靠模型赌运气。**

## 30 秒上手

```bash
git clone https://github.com/YIMENGLAOSHI/spiral-studio.git
cd spiral-studio
pip install -r requirements.txt
python tests/selfcheck.py          # 免 key 免下载，验证引擎+谱面门禁
```

## 三步出曲

```bash
# 1) 接任意 OpenAI 兼容大模型（DeepSeek / Moonshot / 通义 / OpenRouter / 内网网关均可）
set LLM_BASE_URL=https://api.deepseek.com/v1
set LLM_API_KEY=你的key
set LLM_MODEL=deepseek-chat

# 2) 首次准备 48k 真实钢琴采样库（CC 免费，1.4GB，断点续传+md5 对账）
python render/fetch_salamander.py --dest ./salamander

# 3) 一句话出曲（音频 + 五线谱 + manifest）
python spiral.py "轻快高雅的螺旋上行钢琴曲，G大调，速度126，B段推到fff" --out out/my_song
```

产出 `out/my_song/`：`song.wav`（48kHz/24bit 多力度）、`score.html`（分页五线谱，含
浏览器内播放键）、`score.txt`（谱面源文本）、`manifest.json`（参数、哈希、门禁记录）。

不想用 LLM？`python spiral.py --params examples/golden_params.json` 可逐音复算黄金参照
《螺旋》（120 小节 · 5:14，见 `golden/`）。

## 质量为什么稳定

| 门禁 | 内容 | 失败行为 |
|---|---|---|
| 节拍守恒 | 每小节两声部时值总和恰为 1 全音符 | 引擎拒绝产出（exit 2） |
| 谱面守恒 | ABC 每小节 8/8 单位逐小节验证 | 谱面拒绝渲染（exit 2） |
| 采样合规 | 器乐交付强制 ≥48kHz 真实采样（Salamander V3，16 力度层） | 无库即停并给命令 |
| 声部错峰 | 左手恒 ≤mp，高潮段右手动态爬升 | 编码在引擎规则内 |
| 哈希账 | 全部产物 sha256 入 manifest.json | 交付可审计 |

LLM 只负责把"轻快高雅"这类需求翻译成受 schema 约束的参数 JSON；**作曲、编曲、渲染、
制谱全部是确定性代码**，同一参数在任何机器上产出逐字节相同的谱面正文
（`tests/selfcheck.py` 断言 480 行正文与黄金参照一致）。

## 目录

```
spiral.py                  主入口（一键全链）
engine/compose_engine.py   参数化作曲引擎 + 守恒门禁
engine/score2mid.py        谱面→MIDI（斜杠同时击键 / T= 变速 / 音域留痕）
llm/llm_connect.py         大模型接入层（OpenAI 兼容，输出受 schema 约束）
render/render_piano.py     48k 多力度采样渲染器
render/fetch_salamander.py 采样库下载（urllib 断点续传 + md5）+ 制备
score/abc_render.py        五线谱 HTML 生成器（abcjs，支持和弦/十六分/变速）+ 守恒验证
tests/selfcheck.py         免 LLM 链路自检
golden/                    黄金参照《螺旋》谱面 + 五线谱
examples/golden_params.json 黄金参照参数
```

## 更新记录

- **0.2**：修音源接线——0.1 的渲染误把示例《苔痕》midi 当音符源（谱面只管踏板）。
  现由 `engine/score2mid.py` 从生成谱面直出 MIDI，manifest 含 song.mid 哈希。
  实测差：0.1 demo=313.7s（苔痕长度）→ 0.2 demo=244.0s / 1048 音（《螺旋》正身）。
  黄金参照音频请以《螺旋 v6（勘误修正）》为准。

## 许可

- 本仓库代码与谱面：CC BY 4.0（署名 YIMENGLAOSHI / ScoreIR）。
- Salamander Grand Piano V3：其自带免费商用许可（见 archive.org 页面），仅通过脚本
  下载制备，不随本仓库分发。

## FAQ

- **Q: 没有大模型 key 能用吗？** A: 能。`--params` 传 JSON（或留空用默认）即为纯本地确定性出曲。
- **Q: 换调/换长度？** A: 需求里直接说，LLM 会映射到 `key_shift` / `bars`；免 LLM 模式手改参数 JSON。
- **Q: 音频能商用吗？** A: 谱（CC BY）+ 采样库（免费商用许可）+ 引擎输出=可商用，建议自行复核采样库许可页。
