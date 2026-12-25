#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
结构化农业知识图谱
基于 NetworkX 构建：作物-区域-病害-虫害-农事操作-物候期 之间的实体关系图
支持关系推理查询："湖南双季稻当前易发什么病？→ 稻瘟病"
"""
import json
import os
from datetime import datetime
from scripts.knowledge_utils import load_crop_aliases, load_crop_database, resolve_crop_name

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "knowledge_base"))

try:
    import networkx as nx
    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False


class AgriKnowledgeGraph:
    """农业知识图谱：实体-关系-实体 图结构"""

    # 实体类型
    ENTITY_CROP = "crop"
    ENTITY_REGION = "region"
    ENTITY_CITY = "city"
    ENTITY_DISEASE = "disease"
    ENTITY_PEST = "pest"
    ENTITY_STAGE = "growth_stage"
    ENTITY_OPERATION = "operation"
    ENTITY_FERTILIZER = "fertilizer"
    ENTITY_RISK = "risk"
    ENTITY_SEASON = "season"
    ENTITY_POLICY = "policy"

    # 关系类型
    REL_SUITABLE_IN = "suitable_in"          # 作物→适宜区域
    REL_HAS_CROP = "has_crop"                # 区域→典型作物
    REL_RECOMMENDS = "recommends"            # 城市→推荐作物
    REL_LOCATED_IN = "located_in"            # 城市→所属区域
    REL_HAS_STAGE = "has_stage"              # 作物→物候期
    REL_SUSCEPTIBLE_TO = "susceptible_to"    # 作物→病害
    REL_PEST_OF = "pest_of"                  # 虫害→危害作物
    REL_PREVENTED_BY = "prevented_by"        # 病害→防治方法
    REL_CONTROLLED_BY = "controlled_by"      # 虫害→防治方法
    REL_HAS_RISK = "has_risk"                # 区域→主要风险
    REL_SEASON_FOR = "season_for"            # 季节→农事活动
    REL_HAS_POLICY = "has_policy"            # 区域→政策重点

    def __init__(self):
        self.graph = nx.DiGraph() if HAS_NETWORKX else None
        self._built = False

    def build(self):
        """从 JSON 知识库构建图谱"""
        if not HAS_NETWORKX:
            print("networkx ???????????")
            return
        if self._built:
            return

        self._add_crops()
        self._add_regions()
        self._add_cities()
        self._add_seasons()
        self._built = True
        print(f"???????: {self.graph.number_of_nodes()}???, {self.graph.number_of_edges()}???")

    # ==================== 实体加载 ====================

    def _load_json(self, filename):
        if filename == "crop_knowledge.json":
            return load_crop_database()
        if filename == "crop_aliases.json":
            return load_crop_aliases()
        path = os.path.join(BASE_DIR, filename)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _add_crops(self):
        """从 crop_knowledge.json 加载作物实体及关系"""
        db = self._load_json("crop_knowledge.json")
        for crop_name, info in db.items():
            self.graph.add_node(crop_name, type=self.ENTITY_CROP,
                                scientific_name=info.get("scientific_name", ""),
                                fertilizer=info.get("fertilizer_guide", ""),
                                water=info.get("water_guide", ""))

            # 适宜区域
            for region in info.get("suitable_regions", []):
                self.graph.add_edge(crop_name, region, relation=self.REL_SUITABLE_IN)

            # 物候期
            for stage in info.get("growth_stages", []):
                stage_name = f"{crop_name}_{stage['stage']}"
                props = {
                    "duration": stage.get("duration", ""),
                    "temp_range": stage.get("temp_range", ""),
                    "key_points": stage.get("key_points", ""),
                    "management": stage.get("management", ""),
                }
                self.graph.add_node(stage_name, type=self.ENTITY_STAGE, **props)
                self.graph.add_edge(crop_name, stage_name, relation=self.REL_HAS_STAGE)

            # 病害
            pests = info.get("pest_diseases", {})
            for disease in pests.get("主要病害", []):
                d_name = disease["name"]
                self.graph.add_node(d_name, type=self.ENTITY_DISEASE,
                                    condition=disease.get("condition", ""),
                                    prevention=disease.get("prevention", ""))
                self.graph.add_edge(crop_name, d_name, relation=self.REL_SUSCEPTIBLE_TO)
                # 防治方法→操作
                for op in ["灌溉", "施肥", "病虫害防治", "通风", "排水"]:
                    if op in disease.get("prevention", ""):
                        self.graph.add_edge(d_name, op, relation=self.REL_PREVENTED_BY)

            for pest in pests.get("主要虫害", []):
                p_name = pest["name"]
                self.graph.add_node(p_name, type=self.ENTITY_PEST,
                                    stage=pest.get("stage", ""),
                                    prevention=pest.get("prevention", ""))
                self.graph.add_edge(crop_name, p_name, relation=self.REL_SUSCEPTIBLE_TO)
                self.graph.add_edge(p_name, crop_name, relation=self.REL_PEST_OF)

    def _add_regions(self):
        """从 regional_knowledge.json 加载区域实体"""
        db = self._load_json("regional_knowledge.json")
        for region_name, info in db.items():
            self.graph.add_node(region_name, type=self.ENTITY_REGION,
                                climate=info.get("climate", ""),
                                soil=info.get("soil", ""),
                                risks=info.get("major_risks", ""),
                                irrigation=info.get("irrigation_advice", ""),
                                calendar=info.get("farming_calendar", ""))

            # 典型作物
            crop_db = self._load_json("crop_knowledge.json")
            aliases = self._load_json("crop_aliases.json")
            for crop in info.get("typical_crops", []):
                canonical_crop = resolve_crop_name(crop, crop_db=crop_db, aliases=aliases)
                self.graph.add_edge(region_name, canonical_crop, relation=self.REL_HAS_CROP)

            # 风险
            for risk_text in info.get("major_risks", "").split("、"):
                risk_text = risk_text.strip()
                if risk_text and len(risk_text) > 2:
                    self.graph.add_node(risk_text, type=self.ENTITY_RISK)
                    self.graph.add_edge(region_name, risk_text, relation=self.REL_HAS_RISK)

            # 政策重点
            policy = info.get("policy_focus", "")
            if policy:
                self.graph.add_node(policy, type=self.ENTITY_POLICY)
                self.graph.add_edge(region_name, policy, relation=self.REL_HAS_POLICY)

    def _add_cities(self):
        """从 city_crop_map.json 加载城市→区域→作物关系"""
        db = self._load_json("city_crop_map.json")
        for city_name, info in db.items():
            region = info.get("region", "")
            crops = info.get("crops", [])
            self.graph.add_node(city_name, type=self.ENTITY_CITY,
                                province=info.get("province", ""))
            if region:
                self.graph.add_edge(city_name, region, relation=self.REL_LOCATED_IN)
            crop_db = self._load_json("crop_knowledge.json")
            aliases = self._load_json("crop_aliases.json")
            for crop in crops:
                canonical_crop = resolve_crop_name(crop, crop_db=crop_db, aliases=aliases)
                self.graph.add_edge(city_name, canonical_crop, relation=self.REL_RECOMMENDS)

    def _add_seasons(self):
        """从 seasonal_tips.json 加载季节→作物→农事关系"""
        db = self._load_json("seasonal_tips.json")
        season_map = {"春季": "spring", "夏季": "summer", "秋季": "autumn", "冬季": "winter"}
        for item in db:
            season = item.get("season", "")
            month = item.get("month", 0)
            eng = season_map.get(season, f"month_{month}")
            self.graph.add_node(eng, type=self.ENTITY_SEASON,
                                month=month, season=season,
                                proverb=item.get("proverb", ""),
                                advice=item.get("general_advice", ""),
                                disaster=item.get("disaster_prevention", ""))
            # 作物管理
            for crop, advice in item.get("crop_management", {}).items():
                node_name = f"{eng}_{crop}"
                self.graph.add_node(node_name, type=f"advice", advice=advice)
                self.graph.add_edge(eng, node_name, relation=self.REL_SEASON_FOR)
                self.graph.add_edge(node_name, crop, relation="for_crop")

    # ==================== 查询方法 ====================

    def query_crop(self, crop_name):
        """查询作物相关知识：病害、虫害、物候期"""
        crop_db = self._load_json("crop_knowledge.json")
        aliases = self._load_json("crop_aliases.json")
        canonical_crop = resolve_crop_name(crop_name, crop_db=crop_db, aliases=aliases)
        if not self.graph or canonical_crop not in self.graph:
            return {}
        result = {"name": canonical_crop}
        for _, target, data in self.graph.edges(canonical_crop, data=True):
            rel = data.get("relation", "")
            node = self.graph.nodes[target]
            ntype = node.get("type", "")
            if rel == self.REL_SUSCEPTIBLE_TO and ntype == self.ENTITY_DISEASE:
                if "diseases" not in result:
                    result["diseases"] = []
                result["diseases"].append({
                    "name": target,
                    "condition": node.get("condition", ""),
                    "prevention": node.get("prevention", ""),
                })
            elif rel == self.REL_SUSCEPTIBLE_TO and ntype == self.ENTITY_PEST:
                if "pests" not in result:
                    result["pests"] = []
                result["pests"].append({
                    "name": target,
                    "stage": node.get("stage", ""),
                    "prevention": node.get("prevention", ""),
                })
            elif rel == self.REL_HAS_STAGE:
                if "stages" not in result:
                    result["stages"] = []
                result["stages"].append({
                    "name": target.replace(f"{canonical_crop}_", ""),
                    "management": node.get("management", ""),
                    "temp_range": node.get("temp_range", ""),
                })
            elif rel == self.REL_SUITABLE_IN:
                if "regions" not in result:
                    result["regions"] = []
                result["regions"].append(target)
        return result

    def query_region(self, region_name):
        """查询区域知识"""
        if not self.graph or region_name not in self.graph:
            return {}
        node = self.graph.nodes[region_name]
        result = {
            "name": region_name,
            "climate": node.get("climate", ""),
            "soil": node.get("soil", ""),
            "risks": node.get("risks", ""),
            "irrigation": node.get("irrigation", ""),
        }
        crops = []
        policies = []
        for _, target, data in self.graph.edges(region_name, data=True):
            rel = data.get("relation", "")
            if rel == self.REL_HAS_CROP:
                crops.append(target)
            elif rel == self.REL_HAS_POLICY:
                policies.append(target)
        result["crops"] = crops
        result["policies"] = policies
        return result

    def query_city(self, city_name):
        """查询城市知识：所在区域、推荐作物"""
        if not self.graph or city_name not in self.graph:
            return {}
        result = {"name": city_name, "province": self.graph.nodes[city_name].get("province", "")}
        for _, target, data in self.graph.edges(city_name, data=True):
            rel = data.get("relation", "")
            if rel == self.REL_LOCATED_IN:
                result["region"] = target
                region_info = self.query_region(target)
                result.update({k: v for k, v in region_info.items() if k != "name"})
            elif rel == self.REL_RECOMMENDS:
                if "crops" not in result:
                    result["crops"] = []
                result["crops"].append(target)
        return result

    def query_disease(self, disease_name):
        """查询病害及防治方法"""
        if not self.graph or disease_name not in self.graph:
            return {}
        node = self.graph.nodes[disease_name]
        result = {
            "name": disease_name,
            "condition": node.get("condition", ""),
            "prevention": node.get("prevention", ""),
        }
        # 哪些作物易感
        crops = []
        for source, _, data in self.graph.in_edges(disease_name, data=True):
            s_node = self.graph.nodes[source]
            if s_node.get("type") == self.ENTITY_CROP:
                crops.append(source)
        result["crops"] = crops
        return result

    def query_season(self, month=None):
        """查询当前月份的农事建议"""
        month = month or datetime.now().month
        for node_name, data in self.graph.nodes(data=True):
            if data.get("type") == self.ENTITY_SEASON and data.get("month") == month:
                result = {
                    "season": data.get("season", ""),
                    "proverb": data.get("proverb", ""),
                    "advice": data.get("advice", ""),
                    "disaster": data.get("disaster", ""),
                }
                # 作物建议
                for _, target, _ in self.graph.edges(node_name, data=True):
                    t_data = self.graph.nodes[target]
                    if t_data.get("type") == "advice":
                        crop = list(self.graph.successors(target))
                        if crop:
                            if "crop_advice" not in result:
                                result["crop_advice"] = []
                            result["crop_advice"].append({
                                "crop": crop[0],
                                "advice": t_data.get("advice", ""),
                            })
                return result
        return {}

    def infer_for_city(self, city_name, month=None):
        """
        综合推理：给定城市和月份，返回完整的农情知识
        这是知识图谱的核心推理入口
        """
        month = month or datetime.now().month
        result = {"city": city_name, "month": month}

        # 1. 城市→区域知识
        city_info = self.query_city(city_name)
        if city_info:
            result["region"] = city_info.get("region", "")
            result["climate"] = city_info.get("climate", "")
            result["soil"] = city_info.get("soil", "")
            result["risks"] = city_info.get("risks", "")
            result["irrigation_advice"] = city_info.get("irrigation", "")
            city_crops = city_info.get("crops", [])

            # 2. 对每种推荐作物查生长阶段
            crop_details = []
            for crop in city_crops:
                cinfo = self.query_crop(crop)
                if cinfo:
                    # 估算当前物候期
                    stages = cinfo.get("stages", [])
                    stage_idx = min(month // 2 - 1, len(stages) - 1) if month > 2 else 0
                    stage_idx = max(0, min(stage_idx, len(stages) - 1))
                    current_stage = stages[stage_idx] if stages else {}

                    diseases = cinfo.get("diseases", [])
                    pests = cinfo.get("pests", [])
                    # 筛选当前月份高发的病虫害
                    active_pests = []
                    for p in pests:
                        stage_name = current_stage.get("name", "")
                        if not stage_name or p.get("stage", "").startswith(stage_name[:2]):
                            active_pests.append(p)

                    crop_details.append({
                        "crop": crop,
                        "current_stage": current_stage.get("name", ""),
                        "management": current_stage.get("management", ""),
                        "diseases": diseases[:3],
                        "active_pests": active_pests[:3],
                    })
            result["crop_details"] = crop_details

        # 3. 季节农事
        season_info = self.query_season(month)
        if season_info:
            result["season"] = season_info.get("season", "")
            result["proverb"] = season_info.get("proverb", "")
            result["season_advice"] = season_info.get("advice", "")
            result["disaster_prevention"] = season_info.get("disaster", "")

        return result

    def format_for_prompt(self, city_name, month=None):
        """
        将推理结果格式化为自然语言，用于注入 LLM prompt
        比 KnowledgeRetriever.build_knowledge_context 更结构化
        """
        info = self.infer_for_city(city_name, month)
        parts = []

        # 区域概况
        if info.get("region"):
            parts.append(f"📍【区域】{info['region']} | {info.get('climate', '')} | 土壤：{info.get('soil', '')}")

        # 风险提示
        if info.get("risks"):
            parts.append(f"⚠️【主要风险】{info['risks']}")
        if info.get("disaster_prevention"):
            parts.append(f"🛡️【防灾提醒】{info['disaster_prevention']}")

        # 季节农事
        if info.get("season"):
            parts.append(f"🌾【农时】{info['season']}（{info.get('proverb', '')}）")
            if info.get("season_advice"):
                parts.append(f"📋 {info['season_advice']}")
        if info.get("irrigation_advice"):
            parts.append(f"💧【灌溉建议】{info['irrigation_advice']}")

        # 作物详情
        for cd in info.get("crop_details", []):
            parts.append(f"🌱【{cd['crop']}】当前阶段：{cd.get('current_stage', '')}")
            if cd.get("management"):
                parts.append(f"  管理要点：{cd['management']}")
            for d in cd.get("diseases", []):
                parts.append(f"  🦠 易感{d['name']}（{d.get('condition', '')}）→ {d.get('prevention', '')}")
            for p in cd.get("active_pests", []):
                parts.append(f"  🐛 易发{p['name']}（{p.get('stage', '')}期）→ {p.get('prevention', '')}")

        return "\n".join(parts)


# ==================== 测试 ====================
if __name__ == "__main__":
    g = AgriKnowledgeGraph()
    g.build()

    for city in ["兰州", "长沙", "北京"]:
        print(f"\n{'='*50}")
        print(f"📍 {city} 推理结果")
        print(g.format_for_prompt(city))
