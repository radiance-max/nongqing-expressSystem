#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农业知识库检索器
从结构化知识库（JSON 文件）中检索区域、作物、季节等农情知识，
用于增强 LLM 决策提示词。
"""
import json
import os
import re
from datetime import datetime
from scripts.knowledge_utils import load_crop_aliases, load_crop_database, resolve_crop_name

# HuggingFace 国内镜像（模型下载加速）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "knowledge_base"))


class KnowledgeRetriever:
    """农业知识库检索器（知识图谱 + 向量 RAG 双引擎）"""

    def __init__(self):
        self._cache = {}
        self._graph = None
        self._vector = None

    # ======================== 内部加载 ========================

    def _load(self, filename):
        """?? JSON ??????????"""
        if filename not in self._cache:
            if filename == "crop_knowledge.json":
                self._cache[filename] = load_crop_database()
            elif filename == "crop_aliases.json":
                self._cache[filename] = load_crop_aliases()
            else:
                path = os.path.join(BASE_DIR, filename)
                if os.path.exists(path):
                    try:
                        with open(path, "r", encoding="utf-8") as f:
                            self._cache[filename] = json.load(f)
                    except Exception as e:
                        print(f"??????? {filename}: {e}")
                        self._cache[filename] = {}
                else:
                    self._cache[filename] = {}
        return self._cache[filename]

    def resolve_crop_name(self, crop_name):
        """??????????????????"""
        crop_db = self._load("crop_knowledge.json")
        aliases = self._load("crop_aliases.json")
        return resolve_crop_name(crop_name, crop_db=crop_db, aliases=aliases)

    # ======================== 查询方法 ========================

    def get_city_info(self, city):
        """获取城市信息（省份、区域、推荐作物）"""
        db = self._load("city_crop_map.json")
        info = db.get(city, {})
        if not info:
            # 模糊匹配
            for k, v in db.items():
                if k.startswith(city[:2]) or city in k:
                    info = v
                    break
        return info

    def get_region_info(self, region_name):
        """获取区域农业知识"""
        db = self._load("regional_knowledge.json")
        return db.get(region_name, {})

    def get_region_by_city(self, city):
        """根据城市获取区域名称"""
        city_info = self.get_city_info(city)
        if city_info:
            return city_info.get("region", "")
        # 兜底：查省份→区域映射
        from scripts.china_regions import get_province_by_city
        province = get_province_by_city(city)
        if province:
            pmap = self._load("province_region_map.json")
            return pmap.get(province, "")
        return ""

    def get_recommended_crops(self, city):
        """获取城市推荐作物"""
        info = self.get_city_info(city)
        crops = info.get("crops", []) if info else []
        # 如果本城市没有映射，从区域的典型作物获取
        if not crops:
            region = self.get_region_by_city(city)
            region_info = self.get_region_info(region)
            crops = region_info.get("typical_crops", [])[:3]
        return crops

    def get_crop_knowledge(self, crop_name):
        """?????????"""
        db = self._load("crop_knowledge.json")
        canonical_name = self.resolve_crop_name(crop_name)
        return db.get(canonical_name, {})

    def get_seasonal_tips(self, month=None):
        """按月份检索节气农事建议"""
        month = month or datetime.now().month
        db = self._load("seasonal_tips.json")
        for item in db:
            if item.get("month") == month:
                return item
        return {}

    def get_current_solar_term_tips(self):
        """获取当前节气建议（从 scheduler 获取准确节气）"""
        try:
            from scripts.scheduler import get_current_solar_term
            st = get_current_solar_term()
            term_name = st.get("current", {}).get("name", "")
            month = datetime.now().month
            tips = self.get_seasonal_tips(month)
            if term_name:
                for t in self._load("seasonal_tips.json"):
                    if term_name in t.get("solar_terms", []):
                        tips = t
                        break
            return tips, term_name
        except Exception:
            month = datetime.now().month
            return self.get_seasonal_tips(month), ""

    # ======================== 综合检索 ========================

    def build_knowledge_context(self, city):
        """
        综合检索 → 返回格式化的知识文本，可直接注入到 LLM prompt

        返回格式如：
        【区域概况】...
        【当前节气】...
        【推荐作物与农事】...
        【作物知识】...
        """
        parts = []
        now = datetime.now()
        month = now.month

        # 1. 区域概况
        region = self.get_region_by_city(city)
        region_info = self.get_region_info(region)
        if region:
            parts.append(
                f"【区域概况】{city}位于{region_info.get('name', region)}。"
                f"{region_info.get('climate', '')}。"
                f"土壤特征：{region_info.get('soil', '')}。"
                f"主要限制因素：{region_info.get('major_risks', '')}。"
                f"灌溉建议：{region_info.get('irrigation_advice', '')}。"
                f"当地政策重点：{region_info.get('policy_focus', '')}。"
            )

        # 2. 节气农事
        tips, term_name = self.get_current_solar_term_tips()
        if tips:
            proverb = tips.get("proverb", "")
            season = tips.get("season", "")
            if term_name:
                parts.append(
                    f"【当前节气】{term_name}（{month}月，{season}）。"
                    f"农谚：{proverb}。"
                )
            elif tips.get("solar_terms"):
                parts.append(
                    f"【当前节气】{','.join(tips['solar_terms'])}（{month}月，{season}）。"
                    f"农谚：{proverb}。"
                )
            else:
                parts.append(
                    f"【当前农时】{month}月，{season}。农谚：{proverb}。"
                )

            # 通用建议
            if tips.get("general_advice"):
                parts.append(f"总体农事建议：{tips['general_advice']}。")
            if tips.get("disaster_prevention"):
                parts.append(f"防灾提醒：{tips['disaster_prevention']}。")

        # 3. 推荐作物及其当前阶段知识
        crops = self.get_recommended_crops(city)
        if crops:
            crop_advice = []
            # 获取节气中对应的作物管理建议
            crop_manage = tips.get("crop_management", {}) if tips else {}
            for crop in crops:
                canonical_crop = self.resolve_crop_name(crop)
                info = self.get_crop_knowledge(crop)
                if info:
                    # 找到当前的物候期
                    stages = info.get("growth_stages", [])
                    current_stage = ""
                    if stages:
                        # 根据月份估算当前生长阶段（简化逻辑）
                        stage_idx = min(month // 2, len(stages) - 1) if month > 2 else 0
                        if stage_idx < len(stages):
                            stage = stages[stage_idx]
                            current_stage = (
                                f"当前约处于{stage['stage']}，"
                                f"适宜温度{stage.get('temp_range', '')}。"
                                f"关键管理：{stage.get('management', '')}。"
                            )

                    # 病虫害提示
                    pest_parts = []
                    pests = info.get("pest_diseases", {})
                    for ptype, plist in pests.items():
                        for p in plist[:2]:  # 每种取前2个
                            if "condition" in p:
                                pest_parts.append(f"{p['name']}（{p.get('condition', '')}，{p.get('prevention', '')}）")
                            else:
                                pest_parts.append(f"{p['name']}（{p.get('prevention', '')}）")

                    pest_text = "；".join(pest_parts[:3]) if pest_parts else ""
                    fertilizer = info.get("fertilizer_guide", "")
                    water = info.get("water_guide", "")

                    crop_advice.append(
                        f"【{crop}】{current_stage}"
                        f"施肥参考：{fertilizer}。"
                        f"灌溉参考：{water}。"
                        f"{('病虫害防治：' + pest_text + '。') if pest_text else ''}"
                    )
                else:
                    # 没有详细作物知识，但节气有管理建议
                    if crop in crop_manage:
                        crop_advice.append(
                            f"[{crop}] current advice: {crop_manage[crop]}"
                        )
                    elif canonical_crop in crop_manage:
                        crop_advice.append(
                            f"[{crop}] current advice: {crop_manage[canonical_crop]}"
                        )

            if crop_advice:
                parts.append("【作物农事建议】")
                parts.extend(crop_advice)

        # 4. 区域防灾提示
        risks = region_info.get("major_risks", "")
        if risks:
            parts.append(f"【本地气象灾害提示】{city}所在区域主要风险：{risks}。请结合天气预报提前防范。")

        # ========== 5. 知识图谱推理增强 ==========
        try:
            from scripts.knowledge_graph import AgriKnowledgeGraph
            if self._graph is None:
                self._graph = AgriKnowledgeGraph()
                self._graph.build()
            if self._graph.graph:
                graph_info = self._graph.format_for_prompt(city, month)
                # 只取图谱独有的内容（病虫害推理、当前物候管理），避免重复
                if graph_info:
                    # 提取作物详情部分（图谱特有的推理信息）
                    crop_lines = []
                    for line in graph_info.split("\n"):
                        if any(kw in line for kw in ["易感", "易发", "管理要点", "当前阶段"]):
                            crop_lines.append(line)
                    if crop_lines:
                        parts.append("【知识图谱推理】")
                        # 去重（同一作物可能重复出现）
                        seen_crops = set()
                        for line in crop_lines:
                            key = line[:20]
                            if key not in seen_crops:
                                seen_crops.add(key)
                                parts.append(line)
        except Exception as e:
            print(f"⚠️ 知识图谱查询异常: {e}")

        # ========== 6. 向量 RAG 语义检索增强 ==========
        try:
            from scripts.rag_vector import VectorRetriever
            if self._vector is None:
                self._vector = VectorRetriever()
                self._vector.load(force_rebuild=False)

            if self._vector.is_ready():
                # 语义检索：用自然语言查询找相关知识
                query = f"{city} {month}月 农业 种植 管理"
                rag_results = self._vector.query_for_prompt(city, month)
                if rag_results:
                    # 只取向量检索特有的内容（避免与结构化部分重复）
                    vector_lines = rag_results.split("\n")
                    new_lines = []
                    for line in vector_lines:
                        if line.strip() and not any(kw in line for kw in ["【区域", "【当前", "【作物", "知识库"]):
                            new_lines.append(line)
                    if new_lines:
                        parts.append("【语义检索参考】")
                        parts.extend(new_lines[:6])
        except Exception as e:
            print(f"⚠️ 向量检索异常: {e}")

        return "\n".join(parts)

    def get_equipment_tips(self, city):
        """获取区域的装备建议"""
        region = self.get_region_by_city(city)
        region_info = self.get_region_info(region)
        irrigation = region_info.get("irrigation_advice", "")
        return irrigation


# ======================== 测试 ========================

if __name__ == "__main__":
    kr = KnowledgeRetriever()
    for city in ["兰州", "长沙", "北京", "广州"]:
        print(f"\n{'='*50}")
        print(f"📍 {city}")
        print(f'{"="*50}')
        ctx = kr.build_knowledge_context(city)
        print(ctx[:800])
        print("...")
