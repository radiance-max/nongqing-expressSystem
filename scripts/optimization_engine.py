#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
多目标优化决策引擎
基于 TOPSIS + 加权评分，从成本/收益/气象风险/病虫害/政策匹配度/操作复杂度/装备可执行性
7个维度对农事方案进行综合评分，输出可解释的排序推荐。
"""
import math
import copy


# ======================== 1. 装备知识库 ========================

class EquipmentDB:
    """农事装备知识库：每项操作对应的装备需求与普及率"""

    # 装备数据库：操作名 → 装备信息
    # level: 1=纯人力, 2=基础工具, 3=小型机械, 4=大型机械, 5=智能设备
    # adoption: 该装备在农户中的普及率 0.0~1.0
    EQUIPMENT_MAP = {
        "灌溉": {
            "items": [
                {"name": "水泵/水管", "level": 2, "adoption": 0.85},
                {"name": "滴灌系统", "level": 3, "adoption": 0.35},
                {"name": "喷灌机", "level": 4, "adoption": 0.15},
            ]
        },
        "施肥": {
            "items": [
                {"name": "人工施肥工具", "level": 1, "adoption": 0.90},
                {"name": "施肥机", "level": 3, "adoption": 0.40},
                {"name": "无人机施肥", "level": 5, "adoption": 0.08},
            ]
        },
        "病虫害防治": {
            "items": [
                {"name": "手动喷雾器", "level": 2, "adoption": 0.88},
                {"name": "电动喷雾器", "level": 2, "adoption": 0.60},
                {"name": "植保无人机", "level": 5, "adoption": 0.12},
            ]
        },
        "除草": {
            "items": [
                {"name": "人工锄头", "level": 1, "adoption": 0.92},
                {"name": "除草机", "level": 3, "adoption": 0.30},
            ]
        },
        "松土": {
            "items": [
                {"name": "锄头/耙", "level": 1, "adoption": 0.85},
                {"name": "微耕机/旋耕机", "level": 3, "adoption": 0.50},
                {"name": "拖拉机带旋耕", "level": 4, "adoption": 0.25},
            ]
        },
        "覆膜": {
            "items": [
                {"name": "人工覆膜", "level": 1, "adoption": 0.80},
                {"name": "覆膜机", "level": 3, "adoption": 0.25},
            ]
        },
        "保温": {
            "items": [
                {"name": "草帘/无纺布", "level": 1, "adoption": 0.70},
                {"name": "大棚", "level": 3, "adoption": 0.40},
                {"name": "热风炉", "level": 4, "adoption": 0.10},
            ]
        },
        "通风": {
            "items": [
                {"name": "手动卷膜", "level": 1, "adoption": 0.75},
                {"name": "电动卷膜器", "level": 3, "adoption": 0.30},
                {"name": "智能通风系统", "level": 5, "adoption": 0.05},
            ]
        },
        "修剪": {
            "items": [
                {"name": "修枝剪", "level": 1, "adoption": 0.90},
                {"name": "电动修剪机", "level": 3, "adoption": 0.20},
            ]
        },
        "采收": {
            "items": [
                {"name": "人工采收工具", "level": 1, "adoption": 0.95},
                {"name": "小型采收机", "level": 3, "adoption": 0.15},
                {"name": "联合收割机", "level": 4, "adoption": 0.30},
            ]
        },
        "补种": {
            "items": [
                {"name": "人工播种", "level": 1, "adoption": 0.85},
                {"name": "播种机", "level": 3, "adoption": 0.45},
            ]
        },
        "防冻": {
            "items": [
                {"name": "覆盖防寒物", "level": 1, "adoption": 0.75},
                {"name": "烟雾发生器", "level": 3, "adoption": 0.15},
                {"name": "防冻风机", "level": 4, "adoption": 0.05},
            ]
        },
        "遮阳": {
            "items": [
                {"name": "遮阳网", "level": 1, "adoption": 0.70},
                {"name": "自动遮阳系统", "level": 4, "adoption": 0.08},
            ]
        },
        "增氧": {
            "items": [
                {"name": "增氧机/曝气器", "level": 3, "adoption": 0.55},
            ]
        },
        "消毒": {
            "items": [
                {"name": "手动消毒设备", "level": 1, "adoption": 0.65},
                {"name": "喷雾消毒机", "level": 3, "adoption": 0.30},
            ]
        },
    }

    # 常见操作名→标准装备键名的映射（含关键词匹配用）
    OP_ALIASES = {
        "灌": "灌溉", "浇": "灌溉", "排": "灌溉",
        "肥": "施肥", "施": "施肥", "追": "施肥",
        "虫": "病虫害防治", "病": "病虫害防治",
        "药": "病虫害防治", "喷": "病虫害防治",
        "菌": "病虫害防治", "杀": "病虫害防治",
        "草": "除草",
        "土": "松土", "耕": "松土", "翻": "松土",
        "沟": "松土", "垄": "松土",
        "膜": "覆膜",
        "温": "保温", "暖": "保温",
        "风": "通风", "通": "通风",
        "剪": "修剪", "修": "修剪",
        "采": "采收", "收": "采收",
        "种": "补种", "苗": "补种", "播": "补种",
        "冻": "防冻", "寒": "防冻",
        "阳": "遮阳", "晒": "遮阳", "暑": "遮阳",
        "氧": "增氧", "增": "增氧",
        "消": "消毒", "毒": "消毒",
    }

    @classmethod
    def lookup_operation(cls, op_name):
        """根据操作名查找装备信息"""
        op_name = op_name.strip()
        # 1. 精确匹配
        if op_name in cls.EQUIPMENT_MAP:
            return cls.EQUIPMENT_MAP[op_name]
        # 2. 别名匹配
        for alias, std_name in cls.OP_ALIASES.items():
            if alias in op_name or op_name in alias:
                return cls.EQUIPMENT_MAP.get(std_name)
        # 3. 关键词扫描
        for key in cls.EQUIPMENT_MAP:
            if key in op_name or op_name in key:
                return cls.EQUIPMENT_MAP[key]
        return None

    @classmethod
    def score_operation(cls, op_name):
        """评估单条操作的装备可执行性分数 0.0~1.0"""
        equip = cls.lookup_operation(op_name)
        if not equip:
            # 未知操作：假设纯人力可做，给基础分
            return 0.4, "通用人工操作"

        items = equip["items"]
        if not items:
            return 0.3, "无匹配装备"

        # 加权平均普及率（高等级设备权重略高，代表未来方向）
        total_weight = 0
        weighted_adoption = 0
        best_item = items[0]
        for item in items:
            w = 1 + (item["level"] - 1) * 0.2  # 等级越高权重略高
            weighted_adoption += item["adoption"] * w
            total_weight += w
            if item["adoption"] > best_item["adoption"]:
                best_item = item

        avg_adoption = weighted_adoption / total_weight if total_weight > 0 else 0

        # 分数 = 基础普及率 + 等级加成（有高等级设备可用加分）
        # 但普及率是主要因素
        score = min(1.0, avg_adoption * 1.1)

        # 生成说明
        main_tool = best_item["name"]
        level_names = {1: "人工", 2: "基础工具", 3: "小型机械", 4: "大型机械", 5: "智能设备"}
        level_name = level_names.get(best_item["level"], "通用")
        note = f"可用{main_tool}（{level_name}，普及率{int(best_item['adoption']*100)}%）"

        return round(score, 2), note


# ======================== 2. 多维度评分引擎 ========================

# 各维度权重（总和=1.0）
DEFAULT_WEIGHTS = {
    "economic_benefit": 0.25,    # 经济效益（保产率）
    "cost": 0.20,                # 投入成本（越低越好）
    "weather_risk": 0.15,        # 气象风险
    "pest_risk": 0.10,           # 病虫害风险
    "policy_fit": 0.10,          # 政策匹配度
    "complexity": 0.10,          # 操作复杂度
    "equipment": 0.10,           # 装备可执行性
}


def _normalize_cost(total_cost, min_cost, max_cost):
    """成本归一化（越低越好）：0~1，成本最低得1分"""
    if max_cost <= min_cost:
        return 1.0
    return max(0, 1 - (total_cost - min_cost) / (max_cost - min_cost))


def _normalize_benefit(yield_rate_str):
    """保产率归一化：将 '90%-95%' 转为 0~1 分数"""
    try:
        parts = yield_rate_str.replace("%", "").split("~")
        if len(parts) == 2:
            low, high = float(parts[0]), float(parts[1])
            avg = (low + high) / 2
        elif len(parts) == 1:
            avg = float(parts[0])
        else:
            return 0.5
        # 保产率 60%~130% 映射到 0~1
        return max(0, min(1, (avg - 60) / 70))
    except (ValueError, AttributeError):
        return 0.5


def _normalize_risk(risk_level):
    """风险等级归一化（越低越好）"""
    mapping = {"低": 1.0, "中": 0.5, "高": 0.0}
    return mapping.get(risk_level, 0.5)


def _normalize_complexity(ops_count):
    """操作复杂度归一化（操作越少越简单，分越高）"""
    # 3个操作以内满分，每多一个减0.15
    score = max(0, 1.0 - (max(0, ops_count - 3)) * 0.15)
    return round(score, 2)


def _normalize_policy_fit(plan_focus, has_subsidy, has_opportunity):
    """政策匹配度评分"""
    score = 0.3  # 基础分
    if has_subsidy:
        score += 0.3
        # 积极扩产类方案更能利用补贴
        if "扩产" in plan_focus or "增产" in plan_focus or "积极" in plan_focus:
            score += 0.2
        else:
            score += 0.1
    if has_opportunity:
        score += 0.1
    return min(1.0, score)


def _normalize_equipment(plan_ops):
    """装备可执行性评分：计算方案中所有操作的平均装备分"""
    if not plan_ops:
        return 0.3, []
    scores = []
    details = []
    for op in plan_ops:
        op_name = op.get("name", "")
        sc, note = EquipmentDB.score_operation(op_name)
        scores.append(sc)
        details.append({"operation": op_name, "score": sc, "note": note})
    avg = sum(scores) / len(scores) if scores else 0.3
    return round(avg, 2), details


# ======================== 3. 熵权法（客观赋权） ========================

import math as _math

def entropy_weights(decision_matrix, benefit_dims):
    """
    熵权法：根据决策矩阵的信息熵计算各维度客观权重。

    原理：
      某个维度上各方案得分差异越大 → 熵越小 → 权重越大（区分度好）
      某个维度上各方案得分都差不多 → 熵越大 → 权重越小（区分度差）

    参数:
        decision_matrix: list[dict]，每个 dict 是 {dim_name: score_0to1}
        benefit_dims: set[str]，效益型维度名（越高越好），其余视为成本型

    返回:
        dict {dim_name: weight}，权重之和 = 1.0
        当方案数 < 2 或所有方案完全一致时返回 None
    """
    n = len(decision_matrix)           # 方案数
    if n < 2:
        return None

    dims = list(decision_matrix[0].keys())
    m = len(dims)

    # --- 1. 提取原始评分矩阵（0~1）---
    raw = []
    for alt in decision_matrix:
        raw.append([alt.get(d, 0.5) for d in dims])

    # --- 2. 归一化：消除量纲，保持 0~1 ---
    # 对每个维度，效益型 x' = x / sum(x)，成本型 x' = (1-x) / sum(1-x)
    # 但更稳妥的做法：min-max 归一化后保证非负
    norm = []
    for j in range(m):
        col = [raw[i][j] for i in range(n)]
        mn, mx = min(col), max(col)
        if mx - mn < 1e-8:
            # 该维度所有方案无差异 → 用平均值填充，后续熵=最大
            norm_col = [1.0 / n] * n
        else:
            if dims[j] in benefit_dims:
                # 效益型：越高越好
                norm_col = [(v - mn) / (mx - mn + 1e-10) for v in col]
            else:
                # 成本型：越低越好
                norm_col = [(mx - v) / (mx - mn + 1e-10) for v in col]
        norm.append(norm_col)

    # --- 3. 计算比重 p_ij ---
    p = []
    for j in range(m):
        col_sum = sum(norm[j]) + 1e-10
        p.append([v / col_sum for v in norm[j]])

    # --- 4. 计算熵值 e_j ---
    k = 1.0 / _math.log(n + 1e-10)   # 熵系数
    e = []
    for j in range(m):
        entropy = -k * sum(
            p_ij * _math.log(p_ij + 1e-10) for p_ij in p[j]
        )
        # 熵值范围 [0, 1]，clamp 避免数值误差
        e.append(max(0.0, min(1.0, entropy)))

    # --- 5. 计算差异系数 d_j = 1 - e_j ---
    d = [1.0 - v for v in e]

    d_sum = sum(d)
    if d_sum < 1e-10:
        return None   # 所有维度无差异 → 无法用熵权

    # --- 6. 计算熵权 w_j ---
    w = [v / d_sum for v in d]

    return {dim: round(w[j], 4) for j, dim in enumerate(dims)}


def _blend_weights(entropy_w, default_w, blend_ratio=0.5):
    """
    混合主客观权重（可选功能，当前未使用）。
    entropy_w: 熵权法结果 dict
    default_w: 默认权重 dict
    blend_ratio: 熵权占比（0~1），0=全默认，1=全熵权
    """
    if entropy_w is None:
        return default_w.copy()
    blended = {}
    for k in default_w:
        ew = entropy_w.get(k, default_w[k])
        blended[k] = round(ew * blend_ratio + default_w[k] * (1 - blend_ratio), 4)
    # 重新归一化
    total = sum(blended.values())
    return {k: round(v / total, 4) for k, v in blended.items()}


# ======================== 4. TOPSIS 多目标排序 ========================

def _topsis_rank(decision_matrix, weights, benefit_dims):
    """
    TOPSIS 排序算法
    - decision_matrix: list of dicts, each has dimension scores 0~1
    - weights: dict of dimension→weight
    - benefit_dims: set of dimension names where higher=better
    返回: list of (plan_index, closeness_score, ranks)
    """
    n = len(decision_matrix)  # 方案数
    if n == 0:
        return []

    dims = list(weights.keys())
    m = len(dims)

    # 1. 构建归一化决策矩阵
    norm_matrix = []
    for alt in decision_matrix:
        row = [alt.get(d, 0.5) for d in dims]
        norm_matrix.append(row)

    # 2. 构建加权归一化矩阵
    weighted_matrix = []
    for row in norm_matrix:
        w_row = [row[j] * weights[dims[j]] for j in range(m)]
        weighted_matrix.append(w_row)

    # 3. 确定正理想解 A+ 和负理想解 A-
    ideal_best = []
    ideal_worst = []
    for j in range(m):
        col = [weighted_matrix[i][j] for i in range(n)]
        if dims[j] in benefit_dims:
            ideal_best.append(max(col))
            ideal_worst.append(min(col))
        else:
            ideal_best.append(min(col))
            ideal_worst.append(max(col))

    # 4. 计算每个方案到正/负理想解的距离
    results = []
    for i in range(n):
        d_plus = math.sqrt(sum((weighted_matrix[i][j] - ideal_best[j]) ** 2 for j in range(m)))
        d_minus = math.sqrt(sum((weighted_matrix[i][j] - ideal_worst[j]) ** 2 for j in range(m)))

        # 5. 计算相对接近度
        if d_plus + d_minus == 0:
            closeness = 0.5
        else:
            closeness = d_minus / (d_plus + d_minus)

        results.append((i, round(closeness, 4)))

    # 按接近度降序排序
    results.sort(key=lambda x: x[1], reverse=True)
    return results


# ======================== 4. 主入口 ========================

def evaluate_plans(plans, factors=None, weights=None):
    """
    对方案集进行多目标优化评分

    参数:
        plans: list[dict] — 方案列表，每项需包含:
            id, name, operations, cost_estimate, risk_assessment,
            expected_benefit, pros, cons
        factors: dict — 综合因子（含政策信息等）
        weights: dict — 各维度权重，默认使用 DEFAULT_WEIGHTS

    返回:
        {
            "scores": [各方案评分详情],
            "ranking": TOPSIS排序结果,
            "recommendation": 推荐方案,
            "dimension_explain": 各维度说明,
            "equipment_details": 装备评估详情,
        }
    """
    if not plans:
        return {
            "scores": [],
            "ranking": [],
            "recommendation": None,
            "dimension_explain": {},
            "equipment_details": [],
        }

    if weights is None:
        weights = DEFAULT_WEIGHTS.copy()

    # 提取政策信息
    policy_info = (factors or {}).get("policy", {})
    has_subsidy = bool(policy_info and policy_info.get("subsidy"))
    has_opportunity = bool(policy_info and policy_info.get("opportunity"))

    # 收集所有方案的成本用于归一化
    all_costs = [p["cost_estimate"]["total"] for p in plans if p.get("cost_estimate")]
    min_cost = min(all_costs) if all_costs else 0
    max_cost = max(all_costs) if all_costs else 1

    # 逐方案评分（第一阶段：只构建决策矩阵，不加权）
    decision_matrix = []
    equipment_details = []

    for plan in plans:
        cost = plan.get("cost_estimate", {}).get("total", 500)
        yield_rate = plan.get("expected_benefit", {}).get("yield_rate", "80%-90%")
        risk = plan.get("risk_assessment", {})
        ops = plan.get("operations", [])
        plan_focus = plan.get("focus", "") + plan.get("name", "")

        # 7维度评分（原始分，0~1）
        cost_score = _normalize_cost(cost, min_cost, max_cost)
        benefit_score = _normalize_benefit(yield_rate)
        weather_score = _normalize_risk(risk.get("weather_risk", "中"))
        pest_score = _normalize_risk(risk.get("pest_risk", "中"))
        policy_score = _normalize_policy_fit(plan_focus, has_subsidy, has_opportunity)
        complexity_score = _normalize_complexity(len(ops))
        equip_score, equip_detail = _normalize_equipment(ops)

        equipment_details.append({
            "plan_id": plan["id"],
            "plan_name": plan.get("name", ""),
            "score": equip_score,
            "details": equip_detail,
        })

        decision_matrix.append({
            "economic_benefit": round(benefit_score, 2),
            "cost": round(cost_score, 2),
            "weather_risk": round(weather_score, 2),
            "pest_risk": round(pest_score, 2),
            "policy_fit": round(policy_score, 2),
            "complexity": round(complexity_score, 2),
            "equipment": round(equip_score, 2),
        })

    # ---- 第二阶段：熵权法确定权重 ----
    benefit_dims = {"economic_benefit", "policy_fit", "equipment"}
    entropy_w = entropy_weights(decision_matrix, benefit_dims)
    if entropy_w and len(plans) >= 3:
        used_weights = entropy_w
        weight_source = "entropy"
        print(f"✅ 熵权法动态权重: { {d: f'{w:.3f}' for d, w in entropy_w.items()} }")
    else:
        used_weights = weights
        weight_source = "default"

    # ---- 第三阶段：加权总分 + TOPSIS 排序 ----
    score_details = []
    for i, plan in enumerate(plans):
        dim_scores = decision_matrix[i]
        total = sum(dim_scores[d] * used_weights[d] for d in dim_scores)
        score_details.append({
            "plan_id": plan["id"],
            "plan_name": plan.get("name", ""),
            "dimensions": dim_scores,
            "weighted_total": round(total, 4),
        })

    # TOPSIS 排序
    ranking = _topsis_rank(decision_matrix, used_weights, benefit_dims)

    # 构建排序结果
    ranked_plans = []
    for idx, closeness in ranking:
        detail = score_details[idx]
        detail["topsis_score"] = closeness
        ranked_plans.append(detail)

    # 推荐方案（TOPSIS 第一）
    best_idx = ranking[0][0] if ranking else 0
    best_plan = plans[best_idx]

    # 解释：各维度权重
    dim_explain = {
        "economic_benefit": {"name": "经济效益", "weight": used_weights["economic_benefit"], "desc": "预期保产率越高越好"},
        "cost": {"name": "投入成本", "weight": used_weights["cost"], "desc": "每亩投入成本越低越好"},
        "weather_risk": {"name": "气象风险", "weight": used_weights["weather_risk"], "desc": "气象风险越低越好"},
        "pest_risk": {"name": "病虫害风险", "weight": used_weights["pest_risk"], "desc": "病虫害风险越低越好"},
        "policy_fit": {"name": "政策匹配度", "weight": used_weights["policy_fit"], "desc": "与最新农业补贴政策匹配程度"},
        "complexity": {"name": "操作复杂度", "weight": used_weights["complexity"], "desc": "操作越简单越易执行"},
        "equipment": {"name": "装备可执行性", "weight": used_weights["equipment"], "desc": "所需农用装备的普及率"},
        "_weight_source": weight_source,
        "_weight_note": "基于当前方案数据差异自动计算" if weight_source == "entropy" else "专家经验预设",
    }

    # 推荐理由（可解释）
    best_plan_detail = score_details[best_idx]
    reason_parts = []
    dim_names = {
        "economic_benefit": "经济效益", "cost": "投入成本", "weather_risk": "气象风险",
        "pest_risk": "病虫害风险", "policy_fit": "政策匹配度", "complexity": "操作复杂度",
        "equipment": "装备可执行性"
    }
    # 找出该方案的强项维度
    all_dim_scores = decision_matrix
    for dim in dim_names:
        dim_vals = [dm[dim] for dm in all_dim_scores]
        if dim_vals:
            max_val = max(dim_vals)
            if best_plan_detail["dimensions"][dim] == max_val and max_val > 0.6:
                reason_parts.append(f"{dim_names[dim]}最优")

    reason = "；".join(reason_parts[:3]) if reason_parts else "综合评分最优"

    # 综合推荐
    method_note = "熵权法动态权重+TOPSIS多目标排序" if weight_source == "entropy" else "专家权重+TOPSIS多目标排序"
    recommendation = {
        "plan_id": best_plan.get("id", ""),
        "plan_name": best_plan.get("name", ""),
        "reason": reason,
        "topsis_score": ranking[0][1] if ranking else 0.5,
        "weighted_total": best_plan_detail["weighted_total"],
        "method": method_note,
        "key_advice": f"推荐方案「{best_plan.get('name', '')}」，{reason}。"
                      f"预计成本{best_plan.get('cost_estimate', {}).get('total', 0)}元/亩，"
                      f"预期保产率{best_plan.get('expected_benefit', {}).get('yield_rate', '未知')}",
    }

    return {
        "scores": ranked_plans,
        "ranking": [(plans[idx]["id"], round(cs, 4)) for idx, cs in ranking],
        "recommendation": recommendation,
        "dimension_explain": dim_explain,
        "equipment_details": equipment_details,
    }


def format_comparison_table(plans, evaluation):
    """
    根据评估结果生成前端友好的对比表格
    """
    if not plans or not evaluation.get("scores"):
        return {"rows": [], "recommendation": evaluation.get("recommendation", {})}

    score_map = {s["plan_id"]: s for s in evaluation["scores"]}
    equipment_map = {e["plan_id"]: e for e in evaluation.get("equipment_details", [])}

    dim_config = {
        "economic_benefit": "📈 预期保产率",
        "cost": "💰 投入成本(元/亩)",
        "weather_risk": "🌤 气象风险",
        "pest_risk": "🐛 病虫害风险",
        "policy_fit": "📋 政策匹配度",
        "complexity": "🎯 操作复杂度",
        "equipment": "🔧 装备可执行性",
    }
    dim_units = {
        "economic_benefit": "越高越优",
        "cost": "越低越优",
        "weather_risk": "越低越优",
        "pest_risk": "越低越优",
        "policy_fit": "越高越优",
        "complexity": "越低越优",
        "equipment": "越高越优",
    }

    # 从 plan 原始数据取数值用于显示
    rows = []

    # 1. 成本行
    cost_row = {
        "dimension": "💰 投入成本(元/亩)",
        "values": {p["id"]: f"{p.get('cost_estimate', {}).get('total', 0)}元" for p in plans},
        "unit": "越低越优",
        "normalized": {p["id"]: score_map.get(p["id"], {}).get("dimensions", {}).get("cost", 0)
                       for p in plans},
    }
    rows.append(cost_row)

    # 2. 保产率
    benefit_row = {
        "dimension": "📈 预期保产率",
        "values": {p["id"]: p.get("expected_benefit", {}).get("yield_rate", "未知") for p in plans},
        "unit": "越高越优",
        "normalized": {p["id"]: score_map.get(p["id"], {}).get("dimensions", {}).get("economic_benefit", 0)
                       for p in plans},
    }
    rows.append(benefit_row)

    # 3. 各风险维度
    # 注意：risk_assessment 中的 key 与评分引擎的 key 同名（weather_risk, pest_risk）
    risk_configs = [
        ("weather_risk", "🌤 气象风险"),
        ("pest_risk", "🐛 病虫害风险"),
    ]
    r_map = {"低": "🟢低", "中": "🟡中", "高": "🔴高"}
    for dim_key, label in risk_configs:
        row = {
            "dimension": label,
            "values": {p["id"]: r_map.get(
                p.get("risk_assessment", {}).get(dim_key, "中"), "中")
                       for p in plans},
            "unit": dim_units.get(dim_key, ""),
            "normalized": {p["id"]: score_map.get(p["id"], {}).get("dimensions", {}).get(dim_key, 0)
                           for p in plans},
        }
        rows.append(row)

    # 4. 政策匹配度
    policy_row = {
        "dimension": "📋 政策匹配度",
        "values": {p["id"]: f"{int(score_map.get(p['id'], {}).get('dimensions', {}).get('policy_fit', 0)*100)}%"
                   for p in plans},
        "unit": "越高越优",
        "normalized": {p["id"]: score_map.get(p["id"], {}).get("dimensions", {}).get("policy_fit", 0)
                       for p in plans},
    }
    rows.append(policy_row)

    # 5. 操作复杂度（星号 + 归一化分）
    complex_row = {
        "dimension": "🎯 操作复杂度",
        "values": {},
        "unit": "星号越少越优",
        "normalized": {p["id"]: score_map.get(p["id"], {}).get("dimensions", {}).get("complexity", 0)
                       for p in plans},
    }
    for p in plans:
        cnt = len(p.get("operations", []))
        stars = "⭐" * min(cnt, 5)
        complex_row["values"][p["id"]] = stars
    rows.append(complex_row)

    # 6. 装备可执行性
    equip_row = {
        "dimension": "🔧 装备可执行性",
        "values": {},
        "unit": "越高越优",
        "normalized": {p["id"]: score_map.get(p["id"], {}).get("dimensions", {}).get("equipment", 0)
                       for p in plans},
    }
    for p in plans:
        eq = equipment_map.get(p["id"], {})
        equip_row["values"][p["id"]] = f'{int(eq.get("score", 0)*100)}%'
    rows.append(equip_row)

    return {
        "rows": rows,
        "recommendation": evaluation.get("recommendation", {}),
        "topsis_ranking": evaluation.get("ranking", []),
        "weighted_scores": {s["plan_id"]: s["weighted_total"] for s in evaluation.get("scores", [])},
        "dimension_explain": evaluation.get("dimension_explain", {}),
    }


# ======================== 5. 快速测试 ========================

if __name__ == "__main__":
    # 测试装备查询
    print("=== 装备可执行性测试 ===")
    for op in ["灌溉", "施肥", "病虫害防治", "无人机喷洒", "人工除草"]:
        sc, note = EquipmentDB.score_operation(op)
        print(f"  {op}: {sc:.2f} — {note}")

    # 测试评分
    print("\n=== 评分测试 ===")
    test_plans = [
        {
            "id": "plan_a",
            "name": "稳产保供方案",
            "focus": "稳产保供",
            "operations": [{"name": "灌溉", "cost": 60}, {"name": "施肥", "cost": 150}],
            "cost_estimate": {"total": 210, "unit": "元/亩"},
            "risk_assessment": {"weather_risk": "低", "pest_risk": "中", "overall": "中"},
            "expected_benefit": {"yield_rate": "95%-98%", "stability": "高"},
            "pros": ["风险低"], "cons": ["产量上限低"],
        },
        {
            "id": "plan_b",
            "name": "积极扩产方案",
            "focus": "积极扩产",
            "operations": [{"name": "施肥", "cost": 150}, {"name": "灌溉", "cost": 60}],
            "cost_estimate": {"total": 480, "unit": "元/亩"},
            "risk_assessment": {"weather_risk": "中", "pest_risk": "高", "overall": "高"},
            "expected_benefit": {"yield_rate": "110%-130%", "stability": "中"},
            "pros": ["产量高"], "cons": ["风险大"],
        },
    ]
    result = evaluate_plans(test_plans)
    for s in result["scores"]:
        print(f'  {s["plan_id"]}: 总分={s["weighted_total"]}, TOPSIS={s["topsis_score"]}')
        for d, v in s["dimensions"].items():
            print(f'    {d}: {v}')
    print(f'\n推荐: {result["recommendation"]["plan_name"]} — {result["recommendation"]["reason"]}')
