#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
RAG 向量检索引擎
基于 ChromaDB + sentence-transformers 对知识库做语义检索
支持：自然语言查询 → 向量搜索 → top-k 相关片段 → LLM 上下文增强
"""
import json
import os
import re
from datetime import datetime
from scripts.knowledge_utils import load_crop_aliases, load_crop_database, resolve_crop_name

# 设置 HuggingFace 国内镜像（解决网络不可达）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "knowledge_base"))
INDEX_DIR = os.path.join(BASE_DIR, ".rag_index")

try:
    import chromadb
    from sentence_transformers import SentenceTransformer
    HAS_VECTOR = True
except ImportError:
    HAS_VECTOR = False


class VectorRetriever:
    """向量检索器：Embedding → ChromaDB → 语义搜索"""

    # 优先使用的中文 embedding 模型（轻量）
    EMBEDDING_MODELS = [
        "BAAI/bge-small-zh-v1.5",          # 33MB，中文优化，推荐
        "paraphrase-multilingual-MiniLM-L12-v2",  # 470MB，多语言
        "all-MiniLM-L6-v2",                 # 80MB，英文为主
    ]

    def __init__(self, model_name=None):
        self.model = None
        self.client = None
        self.collection = None
        self._ready = False
        self._chunks = []  # 原始文本缓存（用于去重）
        self.model_name = model_name or self.EMBEDDING_MODELS[0]

    def is_ready(self):
        return self._ready

    def load(self, force_rebuild=False):
        """加载或构建向量索引"""
        if not HAS_VECTOR:
            print("chromadb/sentence_transformers ???????????")
            return

        # 创建保存目录
        os.makedirs(INDEX_DIR, exist_ok=True)

        # 加载 embedding 模型（只加载一次）
        if self.model is None:
            try:
                self.model = SentenceTransformer(self.model_name)
                print(f"✅ embedding 模型已加载: {self.model_name} (dim={self.model.get_sentence_embedding_dimension()})")
            except Exception as e:
                print(f"⚠️ 模型加载失败 ({self.model_name})，尝试备用模型...")
                for fallback in self.EMBEDDING_MODELS[1:]:
                    if fallback == self.model_name:
                        continue
                    try:
                        self.model = SentenceTransformer(fallback)
                        self.model_name = fallback
                        print(f"✅ 改用: {fallback}")
                        break
                    except Exception:
                        continue
                if self.model is None:
                    print("⚠️ 所有 embedding 模型加载失败")
                    return

        # 加载或创建 ChromaDB 集合
        self.client = chromadb.PersistentClient(path=INDEX_DIR)
        collection_name = "agri_knowledge"

        if force_rebuild:
            try:
                self.client.delete_collection(collection_name)
            except Exception:
                pass

        try:
            self.collection = self.client.get_collection(collection_name)
            count = self.collection.count()
            print(f"✅ 向量索引已加载（{count} 条）")
            self._ready = True
            return
        except Exception:
            pass

        # 不存在 → 构建
        print("🔄 构建向量索引（首次加载较慢）...")
        self._build_index()
        if self.collection:
            count = self.collection.count()
            print(f"✅ 向量索引构建完成: {count} 条")

    def _build_index(self):
        """从知识库文件构建向量索引"""
        all_chunks = []

        # 1. 作物知识
        crop_db = self._load_json("crop_knowledge.json")
        for crop_name, info in crop_db.items():
            # 作物概况
            all_chunks.append({
                "text": f"【{crop_name}】概述：适宜区域：{','.join(info.get('suitable_regions', []))}。"
                        f"施肥：{info.get('fertilizer_guide', '')}。灌溉：{info.get('water_guide', '')}",
                "source": f"crop_knowledge/{crop_name}/概述",
                "category": "crop",
            })
            # 物候期
            for stage in info.get("growth_stages", []):
                all_chunks.append({
                    "text": f"【{crop_name}】{stage['stage']}："
                            f"持续时间{stage.get('duration', '')}，适宜温度{stage.get('temp_range', '')}。"
                            f"关键要点：{stage.get('key_points', '')}。管理：{stage.get('management', '')}",
                    "source": f"crop_knowledge/{crop_name}/{stage['stage']}",
                    "category": "growth_stage",
                    "crop": crop_name,
                })
            # 病害
            pests = info.get("pest_diseases", {})
            for d in pests.get("主要病害", []):
                all_chunks.append({
                    "text": f"【{crop_name}】病害：{d['name']}。发病条件：{d.get('condition', '')}。"
                            f"防治方法：{d.get('prevention', '')}",
                    "source": f"crop_knowledge/{crop_name}/病害/{d['name']}",
                    "category": "disease",
                    "crop": crop_name,
                })
            for p in pests.get("主要虫害", []):
                all_chunks.append({
                    "text": f"【{crop_name}】虫害：{p['name']}。高发阶段：{p.get('stage', '')}。"
                            f"防治方法：{p.get('prevention', '')}",
                    "source": f"crop_knowledge/{crop_name}/虫害/{p['name']}",
                    "category": "pest",
                    "crop": crop_name,
                })

        # 2. 区域知识
        region_db = self._load_json("regional_knowledge.json")
        for rname, info in region_db.items():
            all_chunks.append({
                "text": f"【{rname}地区】气候：{info.get('climate', '')}。土壤：{info.get('soil', '')}。"
                        f"典型作物：{','.join(info.get('typical_crops', []))}。"
                        f"主要风险：{info.get('major_risks', '')}。"
                        f"灌溉建议：{info.get('irrigation_advice', '')}。"
                        f"政策重点：{info.get('policy_focus', '')}",
                "source": f"regional/{rname}",
                "category": "region",
            })

        # 3. 节气农事
        season_db = self._load_json("seasonal_tips.json")
        for item in season_db:
            month = item.get("month", 0)
            terms = "、".join(item.get("solar_terms", []))
            crop_items = []
            for crop, advice in item.get("crop_management", {}).items():
                crop_items.append(f"{crop}：{advice}")
            all_chunks.append({
                "text": f"【{month}月】节气：{terms}。季节：{item.get('season', '')}。"
                        f"农谚：{item.get('proverb', '')}。"
                        f"总体建议：{item.get('general_advice', '')}。"
                        f"防灾提醒：{item.get('disaster_prevention', '')}。"
                        f"作物管理：{'；'.join(crop_items)}",
                "source": f"seasonal/{month}月",
                "category": "season",
            })

        # 4. 城市→作物映射
        city_db = self._load_json("city_crop_map.json")
        # 按省份分组，减少 chunks 数量
        province_crops = {}
        for city, info in city_db.items():
            prov = info.get("province", "未知")
            region = info.get("region", "未知")
            crops = info.get("crops", [])
            key = f"{prov}|{region}"
            if key not in province_crops:
                province_crops[key] = {"cities": [], "crops": set()}
            province_crops[key]["cities"].append(city)
            province_crops[key]["crops"].update(crops)
        for key, val in province_crops.items():
            prov, region = key.split("|")
            all_chunks.append({
                "text": f"【{prov}】位于{region}地区。主要城市：{'、'.join(val['cities'][:5])}。"
                        f"推荐种植：{'、'.join(val['crops'])}",
                "source": f"city_map/{prov}",
                "category": "city",
            })

        # 5. 去重
        seen = set()
        unique_chunks = []
        for c in all_chunks:
            key = c["text"][:80]
            if key not in seen:
                seen.add(key)
                unique_chunks.append(c)

        self._chunks = unique_chunks

        # 向量化并存入 ChromaDB
        texts = [c["text"] for c in unique_chunks]
        metadatas = [{"source": c.get("source", ""), "category": c.get("category", ""),
                      "crop": c.get("crop", "")} for c in unique_chunks]
        ids = [f"chunk_{i}" for i in range(len(unique_chunks))]

        # 分批次 embedding（避免 OOM）
        batch_size = 64
        all_embeddings = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            embeddings = self.model.encode(batch, normalize_embeddings=True, show_progress_bar=False)
            all_embeddings.extend(embeddings.tolist())

        # 创建集合
        self.collection = self.client.create_collection(
            name="agri_knowledge",
            metadata={"description": "农业知识库（作物/区域/节气）"},
        )
        self.collection.add(
            embeddings=all_embeddings,
            documents=texts,
            metadatas=metadatas,
            ids=ids,
        )
        self._ready = True

    def query(self, query_text, top_k=5, category=None):
        """
        语义检索：自然语言查询 → 返回相关知识片段

        参数:
            query_text: 查询文本（如"湖南水稻当前有什么病虫害风险"）
            top_k: 返回最相关的 k 条
            category: 按类别过滤（crop/disease/pest/region/season/city）
        返回:
            [{"text": ..., "score": ..., "source": ..., "category": ...}, ...]
        """
        if not self._ready or not self.collection:
            return []

        try:
            # 生成查询向量
            q_emb = self.model.encode([query_text], normalize_embeddings=True)[0].tolist()

            # 搜索
            where = {"category": category} if category else None
            results = self.collection.query(
                query_embeddings=[q_emb],
                n_results=top_k * 2,  # 多取一些用于重排序
                where=where,
                include=["documents", "metadatas", "distances"],
            )

            # 组装结果
            items = []
            if results["documents"] and results["documents"][0]:
                for i in range(len(results["documents"][0])):
                    doc = results["documents"][0][i]
                    meta = results["metadatas"][0][i] if results["metadatas"] else {}
                    dist = results["distances"][0][i] if results["distances"] else 0
                    # ChromaDB 距离 → 相似度分数
                    score = 1.0 - min(dist, 1.0)
                    items.append({
                        "text": doc,
                        "score": round(score, 4),
                        "source": meta.get("source", ""),
                        "category": meta.get("category", ""),
                        "crop": meta.get("crop", ""),
                    })

            # 按分数排序取 top_k
            items.sort(key=lambda x: x["score"], reverse=True)
            return items[:top_k]

        except Exception as e:
            print(f"⚠️ 向量检索异常: {e}")
            return []

    def query_for_prompt(self, city, month=None, query_hint=""):
        """
        综合检索 → 格式化文本（用于 LLM prompt）

        参数:
            city: 城市名
            month: 月份（默认当前）
            query_hint: 额外查询提示
        """
        month = month or datetime.now().month
        parts = []
        seen_texts = set()

        # 1. 按城市检索区域知识
        results = self.query(f"{city} 农业 种植 气候", top_k=2, category="region")
        for r in results:
            key = r["text"][:60]
            if key not in seen_texts:
                seen_texts.add(key)
                parts.append(r["text"])

        # 2. 按月份检索农事建议
        results = self.query(f"{month}月 农事 管理 节气", top_k=2, category="season")
        for r in results:
            key = r["text"][:60]
            if key not in seen_texts:
                seen_texts.add(key)
                parts.append(r["text"])

        # 3. 检索该城市的推荐作物
        city_info = self._get_city_crops(city)
        if city_info:
            for crop in city_info.get("crops", [])[:3]:
                results = self.query(f"{crop} {month}月 管理 病害 防治", top_k=3, category="crop")
                for r in results[:2]:
                    key = r["text"][:60]
                    if key not in seen_texts:
                        seen_texts.add(key)
                        parts.append(r["text"])

                # 检索病害
                for cat in ["disease", "pest"]:
                    results = self.query(f"{crop} 常见病害 防治", top_k=2, category=cat)
                    for r in results[:2]:
                        key = r["text"][:80]
                        if key not in seen_texts:
                            seen_texts.add(key)
                            parts.append(r["text"])

        # 4. 额外的自然语言查询
        if query_hint:
            results = self.query(query_hint, top_k=3)
            for r in results:
                key = r["text"][:60]
                if key not in seen_texts:
                    seen_texts.add(key)
                    parts.append(r["text"])

        # 格式化输出
        if not parts:
            return ""

        result = "【知识库语义检索】\n"
        for i, p in enumerate(parts[:12], 1):  # 最多12条
            result += f"📖 {p}\n\n"
        return result.strip()

    def _get_city_crops(self, city):
        """获取城市信息"""
        city_db = self._load_json("city_crop_map.json")
        return city_db.get(city, {})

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


# ==================== 测试 ====================
if __name__ == "__main__":
    vr = VectorRetriever()
    vr.load(force_rebuild=False)

    if vr.is_ready():
        for query in ["长沙水稻病虫害", "兰州玉米管理", "7月农事建议"]:
            print(f"\n{'='*50}")
            print(f"🔍 查询: {query}")
            print(f'{"="*50}')
            results = vr.query(query, top_k=3)
            for r in results:
                print(f"  [{r['score']:.3f}] {r['text'][:120]}...")
        print("\n✅ 向量检索测试完成")
    else:
        print("⚠️ 向量检索不可用")
