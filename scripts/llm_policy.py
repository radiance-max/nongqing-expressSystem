#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
政策内容简化引擎：LLM + 规则双重架构
优先调用本地 Ollama 大模型改写为通俗语言，不可用时用规则简化
"""
import json
import os
import re
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "deepseek-r1:1.5b"


def _call_llm(prompt, max_tokens=800):
    """调用本地 Ollama 大模型"""
    import requests
    try:
        r = requests.post(OLLAMA_URL, json={
            "model": OLLAMA_MODEL, "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.3, "max_tokens": max_tokens}
        }, timeout=30)
        resp = r.json().get("response", "")
        return resp.strip()
    except Exception:
        return ""


# ===================== 规则简化引擎（兜底） =====================

# 政策术语通俗化映射表
JARGON_MAP = {
    "农业生产发展资金": "农业补贴资金",
    "补贴标准": "补贴金额",
    "耕地地力保护补贴": "耕地保护补贴",
    "农机购置与应用补贴": "买农机补贴",
    "高标准农田建设补助": "高标准农田建设补贴",
    "农业社会化服务补贴": "农业服务补贴",
    "大豆玉米带状复合种植": "大豆玉米套种",
    "生产者补贴": "种植补贴",
    "资金分配": "钱怎么分",
    "绩效导向": "按效果分配",
    "资金使用效益": "钱花得更值",
    "一卡（折）通": "一卡通",
    "县级财政部门": "县财政局",
    "动态管理": "实时更新管理",
    "配套资金": "地方配套的钱",
    "绩效评价": "效果考核",
    "新型职业农民": "新农人",
    "面源污染": "农业污染",
    "种业振兴": "种子产业升级",
    "科技成果转化": "技术落地",
}


def _rule_simplify(policy_data):
    """
    规则简化引擎：提取政策关键信息，转为通俗语言
    返回 dict: { "title": str, "summary": str, "points": [str], "changes": [str] }
    """
    title = policy_data.get("title", "最新政策")
    publish_unit = policy_data.get("publish_unit", "")
    publish_time = policy_data.get("publish_time", "")
    doc_no = policy_data.get("doc_no", "")

    # 从 diff_analysis 提取新增/调整内容
    diff = policy_data.get("diff_analysis", {})
    add_items = diff.get("新增内容", [])
    del_items = diff.get("删除内容", [])

    points = []
    changes = []

    # 处理新增内容
    for line in add_items:
        clean = line.strip()
        # 跳过标题和章节
        if len(clean) < 10:
            continue
        if "章 " in clean and "第" in clean:
            continue
        if clean == title:
            continue

        # 条文号替换：将"第X条"、"（X）"去掉
        display = re.sub(r'^第[一二三四五六七八九十百千0-9]+条\s*', '', clean)
        display = re.sub(r'^（[一二三四五六七八九十百]+）\s*', '', display)
        display = re.sub(r'^\([一二三四五六七八九十百]+\)\s*', '', display)

        # 术语通俗化替换
        for jargon, plain in JARGON_MAP.items():
            display = display.replace(jargon, plain)

        # 只保留完整句子（包含句号或者足够长）
        if len(display) >= 8:
            # 确保以句号结尾
            if not display.endswith("。"):
                display += "。"
            points.append(display)

        if len(points) >= 5:
            break

    # 如果 diff 内容不足，从正文提取
    if not points:
        content = policy_data.get("content", "")
        for line in content.split("\n"):
            line = line.strip()
            if len(line) < 12:
                continue
            if line == title:
                continue
            if "章 " in line:
                continue
            display = re.sub(r'^第[一二三四五六七八九十百千0-9]+条\s*', '', line)
            for jargon, plain in JARGON_MAP.items():
                display = display.replace(jargon, plain)
            if not display.endswith("。"):
                display += "。"
            points.append(display)
            if len(points) >= 5:
                break

    # 处理删除/调整内容
    for line in del_items[:3]:
        clean = line.strip()
        if len(clean) < 10:
            continue
        display = re.sub(r'^第[一二三四五六七八九十百千0-9]+条\s*', '', clean)
        for jargon, plain in JARGON_MAP.items():
            display = display.replace(jargon, plain)
        if not display.endswith("。"):
            display += "。"
        changes.append(display)

    # 生成一句话总结
    summary = _gen_summary(title, points)

    return {
        "title": title,
        "publish_unit": publish_unit,
        "publish_time": publish_time,
        "doc_no": doc_no,
        "summary": summary,
        "points": points,
        "changes": changes,
    }


def _gen_summary(title, points):
    """根据标题和要点生成一句话总结"""
    if "资金管理" in title or "补贴" in title:
        return "国家发布了最新农业补贴政策，补贴标准提高了，发放更快了。"
    elif "科技" in title or "创新" in title:
        return "国家大力支持农业科技创新，推动种业、智慧农业和绿色发展。"
    elif points:
        return points[0][:40] + "。"
    return "最新农业政策已发布，请查看详情。"


# ===================== LLM 简化引擎 =====================

def _llm_simplify(policy_data):
    """
    LLM 简化引擎：调用本地大模型改写为通俗易懂的语言
    """
    title = policy_data.get("title", "")
    unit = policy_data.get("publish_unit", "")
    doc_no = policy_data.get("doc_no", "")
    publish_time = policy_data.get("publish_time", "")

    # 构建政策内容摘要作为 LLM 输入
    diff = policy_data.get("diff_analysis", {})
    add_items = diff.get("新增内容", [])
    del_items = diff.get("删除内容", [])
    content = policy_data.get("content", "")

    context_parts = [f"政策名称：{title}"]
    if add_items:
        context_parts.append("新增/调整内容：\n" + "\n".join(add_items[:8]))
    if del_items:
        context_parts.append("取消/删除内容：\n" + "\n".join(del_items[:5]))
    if not add_items and not del_items:
        # 没有 diff 分析，从正文提取
        lines = [l.strip() for l in content.split("\n") if l.strip() and len(l.strip()) > 10][:8]
        context_parts.append("政策要点：\n" + "\n".join(lines))

    context = "\n".join(context_parts)

    prompt = f"""你是一个政策解读专家。请把下面的农业政策改写成农民能听懂的"大白话"。

要求：
1. 用词简单，语句通顺，一看就懂
2. 每条不超过 30 个字
3. 先说"啥变化"，再说"啥好处"
4. 输出 3-5 条，用 JSON 格式
5. 不要任何编号和前缀

政策原文：
{context}

JSON 格式（只输出 JSON）：
{{"summary": "一句话总结（20字内）", "points": ["第1条通俗解释", "第2条通俗解释", "第3条通俗解释"]}}"""

    resp = _call_llm(prompt)
    if not resp:
        return None

    # 提取 JSON
    m = re.search(r'\{.*\}', resp, re.DOTALL)
    if m:
        try:
            data = json.loads(m.group())
        except json.JSONDecodeError:
            # 尝试修复常见 JSON 错误
            try:
                data = json.loads(m.group().replace("'", '"'))
            except:
                return None
    else:
        return None

    if not isinstance(data, dict):
        return None

    points = data.get("points", [])
    if not points or not isinstance(points, list):
        return None

    # 过滤掉 LLM 输出的占位符/模板文本
    def _is_placeholder(text):
        text = text.strip()
        if not text: return True
        # "第1条XXX" "第2条XXX" "第3条XXX" 模板
        if re.match(r'^第[0-9一二三]条', text):
            return True
        # "通俗解释" "第X条通俗" 类
        if "通俗" in text or "解释" in text:
            return True
        if len(text) < 6:
            return True
        # 以"怎么"开头的模板句式
        if re.match(r'^怎么', text):
            return True
        return False

    real_points = [p for p in points if isinstance(p, str) and not _is_placeholder(p)]
    if len(real_points) < 2:
        # LLM 输出内容不真实，降级到规则引擎
        print("⚠️ LLM 输出占位符内容，降级到规则引擎")
        return None

    return {
        "title": title,
        "publish_unit": unit,
        "publish_time": publish_time,
        "doc_no": doc_no,
        "summary": data.get("summary", "农业政策有新变化了。"),
        "points": [p for p in points if isinstance(p, str) and len(p) >= 6],
        "changes": [],  # LLM 已整合到 points 中
    }


# ===================== 统一入口 =====================

def simplify_policy(policy_data):
    """
    统一入口：先试 LLM，失败则用规则简化
    返回 dict: { title, publish_unit, publish_time, doc_no, summary, points, changes }
    """
    if not policy_data:
        return None

    # 先试 LLM
    try:
        result = _llm_simplify(policy_data)
        if result and result.get("points"):
            print("✅ 使用 LLM 简化政策内容")
            return result
    except Exception as e:
        print(f"⚠️  LLM 简化失败: {e}")

    # 兜底：规则简化
    result = _rule_simplify(policy_data)
    print("✅ 使用规则引擎简化政策内容")
    return result


# 测试
if __name__ == "__main__":
    test_data = {
        "title": "2026年中央财政农业生产发展资金管理办法",
        "publish_time": "2026-06-15",
        "publish_unit": "财政部 农业农村部",
        "doc_no": "财农〔2026〕42号",
        "diff_analysis": {
            "新增内容": [
                "2026年中央财政农业生产发展资金管理办法",
                "第四条 2026年新增对大豆玉米带状复合种植补贴，每亩补贴标准提高至200元",
                "第十一条 补贴发放时限：县级财政部门在收到上级资金文件后30个工作日内完成发放",
                "第十二条 取消小麦种植补贴的面积下限限制，小规模种植户可按实际种植面积申领",
                "第六条 耕地地力保护补贴标准保持稳定，每亩约100-150元，通过一卡通直接发放到户",
                "第七条 农机购置与应用补贴：对购置智能农机、绿色农机具给予不超过30%的补贴",
            ],
            "删除内容": [
                "第三条 小麦种植补贴仅限连片种植5亩以上的农户申领",
                "第四条 补贴资金在次年一季度完成发放",
                "第五条 大豆玉米带状复合种植试点补贴标准为每亩150元",
            ]
        }
    }
    result = simplify_policy(test_data)
    if result:
        print(f"\n标题: {result['title']}")
        print(f"总结: {result['summary']}")
        print(f"要点:")
        for p in result['points']:
            print(f"  • {p}")
        if result['changes']:
            print(f"调整:")
            for c in result['changes']:
                print(f"  • {c}")
