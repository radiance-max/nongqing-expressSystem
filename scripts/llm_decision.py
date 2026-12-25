#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LLM 驱动智能决策引擎
大模型根据实时当地数据生成农事方案，规则引擎作为兜底
"""
import json, os, sys, re, copy
from datetime import datetime

# HuggingFace 国内镜像（RAG embedding 模型下载）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

# 修正：PROJECT_ROOT 指向项目根目录（而非 scripts/）
_calc_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _calc_root not in sys.path:
    sys.path.insert(0, _calc_root)

# ======================== LLM 配置 ========================
# 如需使用更强的模型，修改这里即可（如 deepseek-r1:7b, qwen2.5:7b, qwq:latest 等）
# 注意：机器上已有 deepseek-r1:1.5b（1.1GB）和 qwen3.5（6.6GB），后者需加载时间较长
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "deepseek-r1:1.5b"
OLLAMA_TIMEOUT = 30   # Ollama 推理超时（秒），含首次模型加载时间

# 模型预热缓存（防止每次首次调用超时）
_model_warmed = False


# ======================== 成本单价（元/亩） ========================
COST_UNIT = {
    "灌溉": 60, "施肥": 150, "病虫害防治": 120, "除草": 80, "松土": 50,
    "覆膜": 130, "保温": 200, "通风": 30, "修剪": 70, "采收": 100,
    "补种": 180, "防冻": 160, "遮阳": 90, "增氧": 40, "消毒": 60,
}


def _warm_model():
    """预热模型：发一个极简请求让模型加载到内存，后续调用更快"""
    global _model_warmed
    if _model_warmed:
        return
    try:
        import requests
        requests.post(OLLAMA_URL, json={
            "model": OLLAMA_MODEL, "prompt": "ok",
            "stream": False, "options": {"temperature": 0.1, "max_tokens": 1},
            "keep_alive": "5m",
        }, timeout=OLLAMA_TIMEOUT)
        _model_warmed = True
        print(f"✅ LLM 模型 {OLLAMA_MODEL} 已预热")
    except Exception:
        pass  # 预热失败不影响主流程


def _call_llm(prompt, max_tokens=2048, temperature=0.8):
    """调用 Ollama 大模型（单次尝试，失败即降级，不重试不等待）"""
    import requests
    try:
        # 快速健康检查（1秒）
        hc = requests.get("http://localhost:11434/api/tags", timeout=2)
        if hc.status_code != 200:
            return ""
    except Exception:
        return ""

    # 单次调用，keep_alive 保持模型预热
    try:
        r = requests.post(OLLAMA_URL, json={
            "model": OLLAMA_MODEL, "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature, "max_tokens": max_tokens},
            "keep_alive": "10m",
        }, timeout=OLLAMA_TIMEOUT)
        if r.status_code == 200:
            return r.json().get("response", "")
    except Exception:
        pass
    return ""


def _extract_json(text):
    """从 LLM 回复中提取 JSON，含多层提取+自动纠错"""
    # 1. 提取代码块内容
    json_str = None
    m = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
    if m:
        json_str = m.group(1)
    else:
        json_str = text

    # 2. 贪婪匹配最外层 {...}（跳过不完整的前导内容）
    #    先去掉 回复 标签
    json_str = re.sub(r'<reasoning>.*?</reasoning>', '', json_str, flags=re.DOTALL)
    json_str = re.sub(r'^.*?(\{)', r'\1', json_str, flags=re.DOTALL)
    #    从第一个 { 到最后一个 } 或到文本末尾
    if '{' in json_str:
        start = json_str.index('{')
        # 找配对的闭合 }
        depth = 0
        end = start
        for i in range(start, len(json_str)):
            if json_str[i] == '{':
                depth += 1
            elif json_str[i] == '}':
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        json_str = json_str[start:end] if depth == 0 else json_str[start:]

    if not json_str or not json_str.startswith('{'):
        return None

    # 3. 尝试直接解析
    for attempt in [_json_parse, _json_repair_and_parse, _json_strict_repair]:
        result = attempt(json_str)
        if result:
            return result

    return None


def _json_parse(s):
    """尝试标准解析（允许控制字符）"""
    try:
        return json.loads(s, strict=False)
    except json.JSONDecodeError:
        return None


def _json_repair_and_parse(s):
    """修复常见 JSON 格式错误后解析"""
    s2 = s
    repairs = [
        # 尾部多余逗号 ,] →  ]  或  ,} → }
        (r',\s*([}\]])', r'\1'),
        # 双数组 "值" [] → 只保留第一个
        (r'\]\s*\[\s*', r'], '),
        # 多余逗号
        (r',\s*,', ','),
    ]
    for pattern, replacement in repairs:
        s2 = re.sub(pattern, replacement, s2, flags=re.DOTALL)
    try:
        return json.loads(s2, strict=False)
    except json.JSONDecodeError:
        return None


def _json_strict_repair(s):
    """强制纠错：从任意文本中提取方案信息，重新组装 JSON"""
    try:
        result = {"plans": [], "recommendation": {}}

        # 按方案切分（按 "id": 分割）
        plan_blocks = re.split(r'"id"\s*:\s*"(plan_\w+)"', s, flags=re.DOTALL)
        # plan_blocks[0] = 前导文本, plan_blocks[1] = id1, plan_blocks[2] = block1, ...

        for i in range(1, len(plan_blocks), 2):
            pid = plan_blocks[i]
            block = plan_blocks[i + 1] if i + 1 < len(plan_blocks) else ""

            # 提取 name
            name_m = re.search(r'"name"\s*:\s*"([^"]*)"', block)
            name = name_m.group(1).strip().rstrip("，, ") if name_m else "方案"

            # 提取 strategy
            strat_m = re.search(r'"strategy"\s*:\s*"([^"]*)"', block)
            strategy = strat_m.group(1).strip() if strat_m else ""

            # 提取 focus
            focus_m = re.search(r'"focus"\s*:\s*"([^"]*)"', block)
            focus = focus_m.group(1).strip() if focus_m else "综合管理"

            # 提取 risk_level
            risk_m = re.search(r'"risk_level"\s*:\s*"([^"]*)"', block)
            risk = risk_m.group(1).strip() if risk_m else "中"

            # 提取 expected_yield
            yield_m = re.search(r'"expected_yield"\s*:\s*"([^"]*)"', block)
            expected_yield = yield_m.group(1).strip() if yield_m else "80%-95%"

            # 提取 operations（支持数组格式 ["op1", "op2", ...]）
            ops_m = re.search(r'"operations"\s*:\s*\[(.*?)\]', block, re.DOTALL)
            ops = []
            if ops_m:
                op_items = re.findall(r'"([^"]*)"', ops_m.group(1))
                ops = [op.strip() for op in op_items if op.strip()]

            # 提取 pros（支持不闭合的数组，遇到下一个字段名即停止）
            pros = []
            pros_m = re.search(r'"pros"\s*:\s*\[(.*?)(?:(?="(?:id|name|strategy|focus|operations|cons|risk_level|expected_yield)")|\])', block, re.DOTALL)
            if pros_m:
                raw = pros_m.group(1)
                pros = [p.strip().strip('"').strip("，,；") for p in re.findall(r'"([^"]*)"', raw) if p.strip() and len(p.strip()) > 2]

            # 提取 cons
            cons = []
            cons_m = re.search(r'"cons"\s*:\s*\[(.*?)(?:(?="(?:id|name|strategy|focus|operations|pros|risk_level|expected_yield)")|\])', block, re.DOTALL)
            if cons_m:
                raw = cons_m.group(1)
                cons = [c.strip().strip('"').strip("，,；") for c in re.findall(r'"([^"]*)"', raw) if c.strip() and len(c.strip()) > 2]

            result["plans"].append({
                "id": pid.strip(),
                "name": name,
                "strategy": strategy,
                "focus": focus,
                "operations": ops,
                "pros": pros,
                "cons": cons,
                "risk_level": risk,
                "expected_yield": expected_yield,
            })

        # 提取 recommendation
        rec_m = re.search(r'"recommendation"\s*:\s*\{(.*?)\}', s, re.DOTALL)
        if rec_m:
            rec_block = rec_m.group(1)
            pid_m = re.search(r'"plan_id"\s*:\s*"([^"]*)"', rec_block)
            reason_m = re.search(r'"reason"\s*:\s*"([^"]*)"', rec_block)
            advice_m = re.search(r'"key_advice"\s*:\s*"([^"]*)"', rec_block)
            result["recommendation"] = {
                "plan_id": pid_m.group(1).strip() if pid_m else "",
                "reason": reason_m.group(1).strip() if reason_m else "",
                "key_advice": advice_m.group(1).strip() if advice_m else "",
            }

        if result["plans"]:
            return result
    except Exception:
        pass
    return None


def _get_real_time_data(city):
    """收集查询时刻的当地真实数据"""
    data = {
        "city": city,
        "query_time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "weather": None,
        "forecast": [],
        "warnings": None,
        "policy": None,
        "solar_term": None,
    }

    # 1. 天气数据：优先复用本地缓存（与首页 _ensure_fresh_weather 共用缓存）
    from config import DATA_CACHE_DIR
    data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
    today_str = datetime.now().strftime("%Y%m%d")
    _used_cache = False
    try:
        # 检查是否有今日的天气缓存文件
        cache_files = sorted([f for f in os.listdir(data_dir)
                             if f.startswith(f"weather_{city}") and f.endswith(".json")])
        if cache_files:
            cache_path = os.path.join(data_dir, cache_files[-1])
            with open(cache_path, "r", encoding="utf-8") as cf:
                cached = json.load(cf)
            cache_date = cached.get("date", "").replace("-", "").split(" ")[0]
            if cache_date == today_str:
                rt = cached.get("realtime", {})
                data["weather"] = {
                    "condition": rt.get("weather", "晴"),
                    "temperature": rt.get("temperature", "15℃"),
                    "temp_num": float(rt.get("temperature", "15℃").replace("℃", "")),
                }
                fc = cached.get("7d_forecast", [])
                data["forecast"] = [
                    {
                        "date": day.get("date", ""),
                        "weather": day.get("weather_day", "晴"),
                        "high": day.get("temp_range", "0~0℃").split("~")[1] if "~" in day.get("temp_range", "") else "0℃",
                        "low": day.get("temp_range", "0~0℃").split("~")[0] if "~" in day.get("temp_range", "") else "0℃",
                        "precipitation": day.get("precipitation", "0mm"),
                    }
                    for day in fc
                ]
                _used_cache = True
                print(f"✅ LLM决策复用天气缓存: {city} {rt.get('weather','?')} {rt.get('temperature','?')}")
    except Exception as e:
        print(f"⚠️ 读取天气缓存失败（将走实时API）: {e}")

    # 缓存不可用或过期时，从 Open-Meteo 获取实时数据
    if not _used_cache:
        try:
            from scripts.crawler.openmeteo_forecast import fetch_7day_forecast, wmo_to_chinese
            om = fetch_7day_forecast(city)
            if om:
                current_weather = wmo_to_chinese(
                    om.get("current_weather_code", 0), om.get("current_is_day", 1)
                )
                raw_temp = om.get("current_temp", om["highs"][0])
                data["weather"] = {
                    "condition": current_weather,
                    "temperature": f"{raw_temp}℃",
                    "temp_num": raw_temp,
                }
                data["forecast"] = [
                    {
                        "date": om["dates"][i],
                        "weather": om["weathers"][i],
                        "high": f"{om['highs'][i]}℃",
                        "low": f"{om['lows'][i]}℃",
                        "precipitation": f"{om['precipitations'][i]}mm",
                    }
                    for i in range(len(om["dates"]))
                ]
                # 写入缓存，确保页面其他模块（首页、看板）后续也能读到同一份数据
                try:
                    cache_weather = {
                        "city": city,
                        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "update_time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                        "realtime": {
                            "weather": current_weather,
                            "temperature": f"{raw_temp}℃",
                            "weather_code": om.get("current_weather_code", 0),
                        },
                        "7d_forecast": [
                            {
                                "date": om["dates"][i],
                                "weather_day": om["weathers"][i],
                                "weather_night": om["weathers"][i],
                                "temp_range": f"{om['lows'][i]}~{om['highs'][i]}℃",
                                "precipitation": om["precipitations"][i],
                            }
                            for i in range(len(om["dates"]))
                        ],
                        "data_source": "Open-Meteo (live)",
                        "forecast_source": "Open-Meteo",
                    }
                    cache_file = os.path.join(data_dir, f"weather_{city}_{today_str}.json")
                    with open(cache_file, "w", encoding="utf-8") as cf:
                        json.dump(cache_weather, cf, ensure_ascii=False, indent=2)
                    print(f"✅ LLM决策实时天气已缓存: {city} → {current_weather} {raw_temp}℃")
                except Exception as e:
                    print(f"⚠️ LLM决策天气缓存写入失败: {e}")
        except Exception as e:
            print(f"⚠️ 获取实时天气失败: {e}")

    # 2. 气象预警（从本地缓存）
    try:
        from config import DATA_CACHE_DIR
        data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
        if os.path.exists(data_dir):
            files = sorted([f for f in os.listdir(data_dir)
                          if f.startswith(f"warning_{city}") and f.endswith(".json")])
            if files:
                with open(os.path.join(data_dir, files[-1]), "r", encoding="utf-8") as f:
                    data["warnings"] = json.load(f)
    except Exception:
        pass

    # 3. 农事指导（从本地缓存）
    try:
        data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
        guide_dir = os.path.join(data_dir, "nongshi_guide")
        if os.path.exists(guide_dir):
            files = sorted([f for f in os.listdir(guide_dir)
                          if f.startswith(f"农事指导_{city}") and f.endswith(".json")])
            if files:
                with open(os.path.join(guide_dir, files[-1]), "r", encoding="utf-8") as f:
                    data["guide"] = json.load(f)
    except Exception:
        pass

    # 4. 政策（最新）
    try:
        data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
        policy_dir = os.path.join(data_dir, "agri_policies")
        if os.path.exists(policy_dir):
            files = sorted([f for f in os.listdir(policy_dir) if f.endswith(".json")])
            if files:
                with open(os.path.join(policy_dir, files[-1]), "r", encoding="utf-8") as f:
                    data["policy"] = json.load(f)
    except Exception:
        pass

    # 5. 当前节气
    try:
        from scripts.scheduler import get_current_solar_term
        data["solar_term"] = get_current_solar_term()
    except Exception:
        pass

    return data


def _build_prompt(data):
    """构建 LLM 决策提示词"""
    city = data["city"]
    w = data["weather"]
    fc = data["forecast"]
    warnings = data["warnings"]
    st = data.get("solar_term", {})
    policy = data.get("policy", {})

    # 天气描述
    weather_desc = f"当前无实时天气数据"
    if w:
        weather_desc = f"当前天气：{w['condition']}，{w['temperature']}"

    # 7天预报
    forecast_desc = "暂无预报数据"
    if fc:
        lines = [f"{d['date']} {d['weather']} {d['low']}~{d['high']} 降水{d['precipitation']}"
                for d in fc]
        forecast_desc = "未来7天预报：\n" + "\n".join(lines)

    # 预警
    warning_desc = "当前无气象预警"
    if warnings and warnings.get("warning_type"):
        warning_desc = (f"⚠️ 气象预警：{warnings['warning_type']} "
                       f"（{warnings.get('warning_level', '')}级）")

    # 节气
    solar_term_desc = ""
    if st and st.get("current"):
        term = st["current"]
        solar_term_desc = f"当前节气：【{term['name']}】{term.get('advice', '')}"

    # 政策
    policy_desc = "暂无最新政策数据"
    if policy:
        title = policy.get("title", "")
        diff = policy.get("diff_analysis", {})
        diff_items = diff.get("新增内容", [])[:3]
        policy_desc = f"最新政策：《{title}》"
        if diff_items:
            policy_desc += f"\n新变化：{'、'.join(diff_items)}"

    # 检索知识库增强（注入区域、作物、季节等农业知识）
    knowledge_text = ""
    try:
        from scripts.knowledge_retriever import KnowledgeRetriever
        kr = KnowledgeRetriever()
        knowledge_text = kr.build_knowledge_context(city)
    except Exception as e:
        print(f"⚠️ 知识库检索失败: {e}")

    prompt = f"""你是一个农业专家，在{city}当地工作，为农民提供农事决策建议。

【当地实时数据】
📅 时间：{data['query_time']}
🌤 {weather_desc}
📊 {forecast_desc}
{("⛈ " + warning_desc) if warnings and warnings.get('warning_type') else "ℹ️ " + warning_desc}
🌿 {solar_term_desc}
📋 {policy_desc}

【农业知识参考】
{knowledge_text if knowledge_text else "（暂无检索到当地农业知识，请根据通用农学知识回答）"}

【任务】
根据以上{city}当地的实时数据和农业知识参考，生成 2~3 套可量化对比的农事方案。
方案必须充分利用参考知识中的区域特点和作物信息，结合具体农时提出针对性的操作建议。

必须用 JSON 格式输出，只输出 JSON（不要多余文字或思考过程），严格按这个结构：
```json
{{
  "plans": [
    {{
      "id": "plan_a",
      "name": "方案四字名称",
      "strategy": "一句话策略（15字内）",
      "focus": "重点方向",
      "operations": [
        "灌溉：早晚滴灌保持土壤湿度",
        "施肥：追施高钾肥促增产"
      ],
      "pros": ["优点1", "优点2"],
      "cons": ["缺点1", "缺点2"],
      "risk_level": "低",
      "expected_yield": "90%-95%"
    }}
  ],
  "recommendation": {{
    "plan_id": "plan_a",
    "reason": "推荐理由（30字内）",
    "key_advice": "一条核心建议"
  }}
}}
```
⚠️ 关键格式要求：
1. operations里每项必须用英文冒号「:」分隔，前半是操作名、后半是描述
2. 操作名必须是：灌溉、施肥、病虫害防治、除草、松土、覆膜、保温、通风、修剪、采收、补种、防冻、遮阳、增氧、消毒
3. 每个方案至少 3 条具体操作
4. 必须针对{city}当地当季实际情况
5. id用英文plan_a、plan_b、plan_c
6. 只输出 JSON，不要任何其他内容"""
    return prompt


def _calc_risks(real_data):
    """基于实时数据计算气象风险和病虫害风险"""
    w = real_data.get("weather", {})
    fc = real_data.get("forecast", [])
    warning = real_data.get("warnings")

    temp_num = w.get("temp_num", 15) if w else 15
    weather_cond = w.get("condition", "晴") if w else "晴"

    # ===== 病虫害风险 =====
    if temp_num < 5:
        pest_level, pest_desc = "中", "低温高湿易引发灰霉病、霜霉病等真菌病害，根系活力下降"
    elif temp_num < 15:
        pest_level, pest_desc = "低", "温度偏低不利于病虫害大规模爆发，但仍需预防"
    elif temp_num < 25:
        pest_level, pest_desc = "中", "温湿适宜，蚜虫/红蜘蛛进入活跃期，需定期监测"
    elif temp_num < 32:
        pest_level, pest_desc = "高", "高温高湿环境极易爆发红蜘蛛、蚜虫、白粉病"
    else:
        pest_level, pest_desc = "高", "极端高温抑制部分虫害，但日灼病/生理性病害风险升高"

    # ===== 气象风险 =====
    risks = []
    score = 0

    # 温度风险
    if temp_num < -5:
        risks.append("极端低温冻害风险"); score += 35
    elif temp_num < 0:
        risks.append("低温霜冻风险"); score += 25
    elif temp_num < 5:
        risks.append("轻度低温风险"); score += 10
    elif temp_num > 35:
        risks.append("极端高温热害风险"); score += 30
    elif temp_num > 30:
        risks.append("高温干旱风险"); score += 15

    # 天气风险
    severe_weather = {"暴雨": 40, "大雪": 45, "大雨": 25, "雷阵雨": 20,
                      "暴雪": 50, "雨夹雪": 20, "雾": 5}
    score += severe_weather.get(weather_cond, 0)
    if weather_cond in severe_weather:
        risks.append(f"{weather_cond}天气需防范")

    # 预警叠加
    if warning and warning.get("warning_type"):
        risks.append(f"⚠️ {warning['warning_type']}({warning.get('warning_level','')})")
        score += 20

    # 7天预报风险
    cold_days = hot_days = rain_days = 0
    for day in fc:
        low_str = day.get("low", "0℃").replace("℃", "")
        high_str = day.get("high", "0℃").replace("℃", "")
        try:
            low = int(low_str)
            high = int(high_str)
            if low < 0: cold_days += 1
            if high > 35: hot_days += 1
        except: pass
        wd = day.get("weather", "")
        if wd in ("暴雨", "大雨", "暴雪", "大雪"):
            rain_days += 1

    if cold_days >= 3:
        risks.append(f"未来{cold_days}天持续低温"); score += 15
    if hot_days >= 3:
        risks.append(f"未来{hot_days}天持续高温"); score += 15
    if rain_days >= 2:
        risks.append(f"近期{rain_days}天有强降水"); score += 20

    # 定级
    if score >= 60: weather_level = "高"
    elif score >= 30: weather_level = "中"
    else: weather_level = "低"

    return {
        "weather_risk": {"level": weather_level, "score": score, "details": risks},
        "pest_risk": {"level": pest_level, "desc": pest_desc},
    }


def _clean_yield(raw):
    """清理 LLM 输出的 expected_yield 为统一格式"""
    if not raw:
        return "85%-95%"
    s = str(raw)
    # 提取百分比数字对，如 "80%-95%" 或 "80%~95%"
    m = re.search(r'(\d+)\s*[%~-]\s*(\d+)\s*%', s)
    if m:
        return f"{m.group(1)}%-{m.group(2)}%"
    # 提取单一百分比
    m = re.search(r'(\d+)\s*%', s)
    if m:
        p = int(m.group(1))
        return f"{p-5}%-{p+5}%"
    return "85%-95%"


def _smart_parse_op(op_text):
    """智能解析没有冒号的操作文本，尝试分离出操作名和描述"""
    # 常见农事操作动词（按长度降序，优先匹配长词）
    verbs = sorted([
        "病虫害防治", "覆盖地膜", "人工授粉", "种子处理", "田间管理",
        "灌溉", "施肥", "喷药", "打药", "除草", "松土", "覆膜", "保温",
        "通风", "修剪", "采收", "补种", "防冻", "遮阳", "增氧", "消毒",
        "浇水", "追肥", "排涝", "开沟", "起垄", "整地", "播种", "育苗",
        "移栽", "定植", "套种", "间作", "轮作", "清园", "杀菌", "杀虫",
        "灌水", "排水", "盖膜", "搭架", "绑蔓", "摘心", "打顶", "疏果",
        "套袋", "涂白", "培土", "中耕", "控旺", "促根", "养根",
    ], key=len, reverse=True)
    for v in verbs:
        if op_text.startswith(v):
            name = v
            desc = op_text[len(v):].lstrip("，, ")
            if not desc:
                desc = name
            return name, desc
    # 没匹配到→在文本中找已知操作词（含 Cost_UNIT 中的）
    known_ops = sorted(verbs + list(COST_UNIT.keys()), key=len, reverse=True)
    for v in known_ops:
        if v in op_text:
            name = v
            desc = op_text
            return name, desc
    # 用 _match_cost 的关键词映射做最后匹配
    keyword_map = {
        "灌": "灌溉", "浇": "灌溉", "水": "灌溉", "排": "灌溉",
        "肥": "施肥", "施": "施肥", "养": "施肥",
        "虫": "病虫害防治", "病": "病虫害防治", "药": "病虫害防治", "喷": "病虫害防治", "菌": "病虫害防治",
        "草": "除草",
        "土": "松土", "耕": "松土", "翻": "松土", "沟": "松土", "垄": "松土",
        "覆": "覆膜", "膜": "覆膜", "盖": "覆膜",
        "温": "保温", "暖": "保温",
        "风": "通风", "通": "通风",
        "剪": "修剪", "修": "修剪",
        "采": "采收", "收": "采收",
        "种": "补种", "苗": "补种", "播": "补种",
        "冻": "防冻", "寒": "防冻",
        "阳": "遮阳", "晒": "遮阳",
        "氧": "增氧",
        "消": "消毒", "毒": "消毒",
        "稻": "灌溉", "麦": "灌溉", "菜": "灌溉", "果": "灌溉",
        "早": "灌溉", "晚": "灌溉", "秋": "采收",
    }
    for kw, std_name in keyword_map.items():
        if kw in op_text:
            return std_name, op_text
    # 取前4个字为操作名（兜底）
    name = op_text[:4]
    desc = op_text
    return name, desc


def _match_cost(op_name):
    """智能匹配操作名称到成本单价：精确匹配 → 关键词匹配 → 默认值"""
    op_name = op_name.strip()
    # 1. 精确匹配
    if op_name in COST_UNIT:
        return COST_UNIT[op_name]
    # 2. 关键词匹配（如"灌"匹配"灌溉"）
    for key, cost in COST_UNIT.items():
        if key in op_name or op_name in key:
            return cost
    # 3. 常见动词映射
    keyword_map = {
        "灌": 60, "浇": 60, "水": 60, "排": 60,
        "肥": 150, "施": 150, "养": 150,
        "虫": 120, "病": 120, "药": 120, "喷": 120, "菌": 120,
        "草": 80,
        "土": 50, "耕": 50, "翻": 50, "沟": 50, "垄": 50,
        "覆": 130, "膜": 130, "盖": 130,
        "温": 200, "暖": 200, "寒": 160, "冻": 160,
        "风": 30, "通": 30,
        "剪": 70, "修": 70,
        "采": 100, "收": 100,
        "种": 180, "苗": 180, "播": 180,
        "扩": 180, "展": 180,
        "阳": 90, "晒": 90, "暑": 90,
        "氧": 40, "增": 40,
        "消": 60, "毒": 60, "杀": 120,
    }
    for kw, cost in keyword_map.items():
        if kw in op_name:
            return cost
    # 4. 兜底
    return 80


def _build_full_response(llm_result, city, real_data):
    """将 LLM 结果加工为完整的决策响应格式"""
    now = datetime.now()
    w = real_data.get("weather", {})

    # 计算风险数据（复用规则引擎的算法）
    risks = _calc_risks(real_data)
    weather_risk = risks["weather_risk"]
    pest_risk = risks["pest_risk"]

    # 从 LLM 结果填充方案
    plans = []
    for p in llm_result.get("plans", []):
        # 解析操作（格式：操作名：具体描述）
        ops_raw = p.get("operations", [])
        ops = []
        for op_str in ops_raw:
            op_str = op_str.strip().strip("，,、。；; ").strip()
            if not op_str or len(op_str) < 2:
                continue
            if "：" in op_str:
                name, desc = op_str.split("：", 1)
            elif ":" in op_str:
                name, desc = op_str.split(":", 1)
            else:
                name, desc = _smart_parse_op(op_str)
            # 清理 desc 中的英语残留
            name = re.sub(r'[a-zA-Z\(\)（）]+', '', name).strip()
            desc = desc.strip().rstrip("，,、。；; ")
            if not name:
                name, desc = _smart_parse_op(desc)
            unit_cost = _match_cost(name)
            ops.append({"name": name.strip(), "desc": desc.strip(), "cost": unit_cost})

        timeline_short = [op["desc"] for op in ops]

        # 计算成本
        total_cost = sum(op["cost"] for op in ops)
        breakdown = {op["name"]: op["cost"] for op in ops}

        llm_risk = p.get("risk_level", "低")
        plan = {
            "id": p.get("id", "plan_x"),
            "name": p.get("name", "农事方案"),
            "strategy": re.sub(r'[a-zA-Z_]+', '', p.get("strategy", "")).strip().strip("，,；; "),
            "focus": p.get("focus", ""),
            "timeline": {
                "短期(1-7天)": timeline_short[:5],
                "中期(1-4周)": ["根据天气预报动态调整水肥策略",
                              "定期巡查田间病虫害状况",
                              "做好农事操作记录"],
                "长期(1-3月)": ["评估本季投入产出比",
                              "制定下一阶段种植/养殖计划",
                              "关注市场行情和政策变化"]
            },
            "operations": ops,
            "cost_estimate": {
                "total": total_cost,
                "unit": "元/亩",
                "breakdown": breakdown,
            },
            "risk_assessment": {
                "weather_risk": weather_risk["level"],
                "pest_risk": pest_risk["level"],
                "market_risk": "中",
                "overall": "高" if (weather_risk["level"] == "高" or pest_risk["level"] == "高") else (
                           "中" if (weather_risk["level"] == "中" or pest_risk["level"] == "中") else "低"),
            },
            "expected_benefit": {
                "yield_rate": _clean_yield(p.get("expected_yield", "85%-95%")),
                "stability": "高" if llm_risk == "低" else "中",
                "note": f"方案侧重{p.get('focus', '综合管理')}"
            },
            "pros": p.get("pros", []),
            "cons": p.get("cons", []),
        }
        plans.append(plan)

    # ================== 多目标优化评分 ==================
    try:
        from scripts.optimization_engine import evaluate_plans, format_comparison_table

        # 构建 factors（含政策信息等）
        policy_info = {}
        if real_data.get("policy"):
            diff = real_data["policy"].get("diff_analysis", {})
            policy_info = {
                "subsidy": bool("补贴" in json.dumps(real_data["policy"], ensure_ascii=False)),
                "opportunity": bool(diff.get("新增内容")),
                "title": real_data["policy"].get("title", ""),
            }
        opt_factors = {
            "policy": policy_info,
            "weather_risk": weather_risk,
            "pest_risk": pest_risk,
        }

        # 执行多目标优化
        evaluation = evaluate_plans(plans, factors=opt_factors)
        comparison = format_comparison_table(plans, evaluation)

        # 推荐来自优化算法（覆盖 comparison 中的推荐）
        rec = evaluation.get("recommendation", {})
        recommendation = {
            "plan_id": rec.get("plan_id", plans[0]["id"] if plans else ""),
            "plan_name": rec.get("plan_name", plans[0].get("name", "") if plans else ""),
            "reason": rec.get("reason", "综合评分最优"),
            "topsis_score": rec.get("topsis_score", 0),
            "weighted_total": rec.get("weighted_total", 0),
            "key_advice": rec.get("key_advice", ""),
            "conditions": rec.get("key_advice", "请根据实际情况灵活调整"),
            "method": "TOPSIS多目标优化",
        }
        # 将优化推荐写回 comparison
        comparison["recommendation"] = recommendation
        score_map = {s["plan_id"]: s for s in evaluation.get("scores", [])}
        for p in plans:
            s = score_map.get(p["id"])
            if s:
                p["optimization"] = {
                    "weighted_total": s["weighted_total"],
                    "topsis_score": s.get("topsis_score", 0),
                    "dimension_scores": s["dimensions"],
                }

        # 附上装备明细
        equip_info = {}
        for eq in evaluation.get("equipment_details", []):
            equip_info[eq["plan_id"]] = {
                "score": eq["score"],
                "details": eq["details"],
            }
        for p in plans:
            if p["id"] in equip_info:
                p["equipment_feasibility"] = equip_info[p["id"]]

    except ImportError:
        # 优化引擎不可用时回退原始逻辑
        print("⚠️ 优化引擎未加载，使用原始对比逻辑")
        # 推荐决策
        rec = llm_result.get("recommendation", {})
        rec_plan_id = rec.get("plan_id", plans[0]["id"] if plans else "plan_a")
        rec_plan_name = ""
        for p in plans:
            if p["id"] == rec_plan_id:
                rec_plan_name = p["name"]
                break
        if not rec_plan_name and plans:
            rec_plan_name = plans[0]["name"]

        recommendation = {
            "plan_id": rec_plan_id,
            "plan_name": rec_plan_name,
            "reason": rec.get("reason", "综合当前条件推荐该方案"),
            "conditions": rec.get("key_advice", "请根据实际情况灵活调整"),
            "key_advice": rec.get("key_advice", ""),
        }

        # 方案对比（原始版）
        comparison = {
            "rows": [
                {"dimension": "💰 投入成本(元/亩)", "values": {p["id"]: f"{p['cost_estimate']['total']}元" for p in plans}, "unit": "越低越优"},
                {"dimension": "📈 预期保产率", "values": {p["id"]: p["expected_benefit"]["yield_rate"] for p in plans}, "unit": "越高越优"},
                {"dimension": "⚠️ 综合风险", "values": {p["id"]: p["risk_assessment"]["overall"] for p in plans}, "unit": "越低越优"},
                {"dimension": "🎯 操作复杂度", "values": {p["id"]: "⭐⭐⭐" if len(p["operations"]) <= 5 else "⭐⭐⭐⭐" for p in plans}, "unit": "星级"},
            ],
            "recommendation": recommendation,
        }

    # 资金基线估算（与 decision_engine.py 保持一致）
    temp_num = w.get("temp_num", 15) if w else 15
    weather_cond = w.get("condition", "晴") if w else "晴"
    pest_level = risks["pest_risk"]["level"]
    pest_cost_multiplier = {"低": 0.5, "中": 1.0, "高": 1.8}
    baseline = 500  # 基础管理成本元/亩/月
    if temp_num < 0: baseline += 200
    elif temp_num < 5: baseline += 120
    elif temp_num > 30: baseline += 150
    baseline += int(120 * pest_cost_multiplier.get(pest_level, 1.0))
    if weather_cond in ("晴", "多云"): baseline += 80
    elif weather_cond in ("暴雨", "大雨", "中雨"): baseline += 40

    # 综合研判因子
    factors = {
        "city": city,
        "analysis_time": now.strftime("%Y-%m-%d %H:%M"),
        "current_weather": w.get("condition", "未知") if w else "未知",
        "current_temperature": w.get("temperature", "未知") if w else "未知",
        "weather_risk": weather_risk,
        "pest_risk": pest_risk,
        "funding_baseline": {"per_mu": baseline, "unit": "元/亩"},
        "policy": {
            "subsidy": "有补贴利好" if real_data.get("policy") and ("补贴" in json.dumps(real_data["policy"], ensure_ascii=False)) else "暂无明确补贴",
        },
        "data_source": "LLM 实时决策",
        "model": OLLAMA_MODEL,
        "has_warning": bool(real_data.get("warnings") and real_data["warnings"].get("warning_type")),
        "forecast_days": len(real_data.get("forecast", [])),
    }

    return {"plans": plans, "comparison": comparison, "factors": factors}


# ======================== 主入口 ========================

def generate_decision(city="兰州"):
    """决策主入口：优先调用 LLM（deepseek）生成方案，失败时降级规则引擎"""
    real_data = _get_real_time_data(city)

    # 预热模型（首次调用加载到内存，后续更快）
    _warm_model()

    # ===== 主路径：LLM 生成方案（知识增强） =====
    try:
        prompt = _build_prompt(real_data)
        print(f"🤖 LLM 决策中（{city}）...")
        resp = _call_llm(prompt, max_tokens=4096, temperature=0.1)
        if resp:
            llm_result = _extract_json(resp)
            if llm_result and llm_result.get("plans") and len(llm_result["plans"]) > 0:
                print(f"✅ LLM 决策成功: {city} → {len(llm_result['plans'])}套方案")

                # 用 _build_full_response 补充成本、风险、TOPSIS 优化评分、装备评估
                result = _build_full_response(llm_result, city, real_data)
                result["factors"]["data_source"] = f"LLM ({OLLAMA_MODEL})"
                return result
    except Exception as e:
        print(f"⚠️ LLM 决策失败: {e}")

    # ===== 降级：规则引擎 + 知识库 + 优化引擎（3~5秒返回） =====
    try:
        from scripts.decision_engine import DecisionEngine
        engine_result = DecisionEngine(city).generate_plans()
        if engine_result and engine_result.get("plans"):
            engine_result["factors"]["data_source"] = "规则引擎（降级）"

            # 注入知识库增强信息
            try:
                from scripts.knowledge_retriever import KnowledgeRetriever
                kr = KnowledgeRetriever()
                ctx = kr.build_knowledge_context(city)
                engine_result["factors"]["_knowledge_context"] = ctx[:300] if ctx else ""
            except Exception:
                pass

            # 用优化引擎做TOPSIS评分 + 熵权法 + 装备评估
            try:
                from scripts.optimization_engine import evaluate_plans, format_comparison_table
                policy_info = {}
                if real_data.get("policy"):
                    diff = real_data["policy"].get("diff_analysis", {})
                    policy_info = {
                        "subsidy": bool("补贴" in json.dumps(real_data["policy"], ensure_ascii=False)),
                        "opportunity": bool(diff.get("新增内容")),
                        "title": real_data["policy"].get("title", ""),
                    }
                evaluation = evaluate_plans(engine_result["plans"], factors={"policy": policy_info})
                engine_result["comparison"] = format_comparison_table(engine_result["plans"], evaluation)
                rec = evaluation.get("recommendation", {})
                engine_result["comparison"]["recommendation"] = rec
                score_map = {s["plan_id"]: s for s in evaluation.get("scores", [])}
                for p in engine_result["plans"]:
                    s = score_map.get(p["id"])
                    if s:
                        p["optimization"] = {"weighted_total": s["weighted_total"], "topsis_score": s.get("topsis_score", 0), "dimension_scores": s["dimensions"]}
                for eq in evaluation.get("equipment_details", []):
                    for p in engine_result["plans"]:
                        if p["id"] == eq["plan_id"]:
                            p["equipment_feasibility"] = {"score": eq["score"], "details": eq["details"]}
            except ImportError:
                pass

            print(f"✅ 决策成功（规则引擎降级）: {city} → {len(engine_result['plans'])}套方案 "
                  f"(推荐: {engine_result['comparison']['recommendation']['plan_name']})")
            return engine_result
    except Exception as e:
        print(f"⚠️ 规则引擎也失败: {e}")

    # ===== 兜底 =====
    return {
        "plans": [],
        "comparison": {"rows": [], "recommendation": {}},
        "factors": {
            "city": city,
            "analysis_time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "error": "所有决策引擎均不可用",
        }
    }


# ======================== 测试 ========================
if __name__ == "__main__":
    result = generate_decision("兰州")
    print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
    print("\n... (truncated)")
