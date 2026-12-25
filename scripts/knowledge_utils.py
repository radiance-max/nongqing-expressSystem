#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农业知识库公共加载工具。

作用：
1. 合并基础作物库与扩展作物库；
2. 解析区域作物别名，减少 city_crop_map 与 crop_knowledge 的断链。
"""
import json
import os


BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "knowledge_base"))


def load_json_file(filename, default=None):
    """加载知识库目录中的 JSON 文件。"""
    path = os.path.join(BASE_DIR, filename)
    if not os.path.exists(path):
        return {} if default is None else default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {} if default is None else default


def load_crop_database():
    """合并基础作物库与扩展作物库。"""
    base_db = load_json_file("crop_knowledge.json", {})
    ext_db = load_json_file("crop_knowledge_extended.json", {})
    merged = {}
    if isinstance(base_db, dict):
        merged.update(base_db)
    if isinstance(ext_db, dict):
        merged.update(ext_db)
    return merged


def load_crop_aliases():
    """加载作物别名映射。"""
    aliases = load_json_file("crop_aliases.json", {})
    return aliases if isinstance(aliases, dict) else {}


def resolve_crop_name(crop_name, crop_db=None, aliases=None):
    """将作物别名解析为知识库中的标准作物名。"""
    crop_db = crop_db or load_crop_database()
    aliases = aliases or load_crop_aliases()

    current = crop_name
    visited = set()
    while current in aliases and current not in visited:
        visited.add(current)
        current = aliases[current]

    return current if current in crop_db else crop_name
