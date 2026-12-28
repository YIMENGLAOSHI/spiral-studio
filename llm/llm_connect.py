"""llm_connect.py — 大模型接入层（任何 OpenAI 兼容接口均可）。

顾客只需设置三个环境变量（或命令行等价物）：
  LLM_BASE_URL  默认 https://api.openai.com/v1（DeepSeek/Moonshot/通义/OpenRouter/内网网关均兼容）
  LLM_API_KEY   必填
  LLM_MODEL     默认 gpt-4o-mini

LLM 的职责被严格限定为「把自然语言需求翻译成参数 JSON」；
乐谱质量由确定性引擎 + 门禁保证，不依赖模型水平。
"""
import os
import sys
import json
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

SCHEMA_DOC = """你要把用户的音乐需求翻译成一个 JSON 参数对象（只输出 JSON，不要别的）。
可用字段与取值约束：
{
  "title": "曲名（中文，<=12字）",
  "key_shift": 整数半音移调, D大调=0, C大调=-2, G大调=5, E大调=2, A大调=7, F大调=3, Bb大调=-4,
  "tempo": 60..168 整数,
  "bars": {"intro":4..16, "A":8..64, "B":8..48, "C":8..32, "A2":8..32, "coda":4..24},
  "progression": 由 0..3 组成的 4~16 个整数数组（0=D和弦 1=G 2=A 3=Bm）,
  "climb": 8 个 0..16 整数的数组（A 段主题轮廓，建议单调上扬或波浪）,
  "b_base": 55..75, "b_step": 1..6, "b_cap": 76..96（B 段螺旋：起始音/每4小节上移半音/封顶音）,
  "c_start": 66..84, "a2_base": 66..84,
  "dyn_map": 各段落力度，仅允许 "pp","p","mp","mf","f","ff","fff" 之一:
             {"intro":..,"A":..,"B":..,"C":..,"A2":..,"coda":..}（注意 B 高潮段应比 A 强、coda 与 B 呼应）,
  "lh_dyn": "pp".."mp"（左手恒弱于右手=声部错峰法则，不得强于 mf）,
  "form_note": 一句话曲式说明（中文）
}
省略的字段将使用默认值（默认=已验证的黄金曲目《螺旋》）。"""


def request_json(url, payload, key):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def extract_json(text):
    try:
        return json.loads(text)
    except Exception:
        pass
    s = text.find("{")
    e = text.rfind("}")
    if s >= 0 and e > s:
        return json.loads(text[s:e + 1])
    raise ValueError("模型未返回 JSON: " + text[:200])


def params_from_prompt(prompt, temperature=0.7):
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "未设置 LLM_API_KEY。任何 OpenAI 兼容接口均可："
            " set LLM_BASE_URL=... & set LLM_API_KEY=... & set LLM_MODEL=...")
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": SCHEMA_DOC},
            {"role": "user", "content": prompt},
        ],
    }
    for attempt in (0, 1):
        data = request_json(base + "/chat/completions", payload, key)
        content = data["choices"][0]["message"]["content"]
        try:
            return extract_json(content)
        except ValueError:
            if attempt:
                raise
            payload["messages"] += [{"role": "assistant", "content": content},
                                    {"role": "user", "content": "只输出合法 JSON，重发一次。"}]


if __name__ == "__main__":
    print(json.dumps(params_from_prompt(sys.argv[1] if len(sys.argv) > 1 else "轻快高雅的螺旋上行，D大调"),
                     ensure_ascii=False, indent=1))
