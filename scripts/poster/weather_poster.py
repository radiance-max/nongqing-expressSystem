#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""天气海报 · 精美版"""
from .base_poster import BasePoster
from scripts.crawler.weather_crawler import WEATHER_AGRI_TIPS
import os
from datetime import datetime
from PIL import ImageFont

# 作物映射表：知识库中的城市作物 → 替换农事建议中的占位符
_weather_crop_map = {}

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
POSTER_DIR = os.path.join(BASE_DIR, "posters")
os.makedirs(POSTER_DIR, exist_ok=True)

# ── 字体配置 ──
FONT_DIR = "C:\\Windows\\Fonts"
F_TITLE = ImageFont.truetype(os.path.join(FONT_DIR, "STXINGKA.TTF"), 66)
F_SUB = ImageFont.truetype(os.path.join(FONT_DIR, "msyhbd.ttc"), 30)
F_BODY = ImageFont.truetype(os.path.join(FONT_DIR, "msyh.ttc"), 34)
F_TIP = ImageFont.truetype(os.path.join(FONT_DIR, "STKAITI.TTF"), 40)
F_SMALL = ImageFont.truetype(os.path.join(FONT_DIR, "msyh.ttc"), 22)
F_BIG = ImageFont.truetype(os.path.join(FONT_DIR, "msyhbd.ttc"), 72)

# ── 配色 ──
C_GREEN = (26, 92, 46)
C_GOLD = (212, 160, 23)
C_DARK = (44, 44, 44)
C_GRAY = (102, 102, 102)
C_LIGHT = (153, 153, 153)
C_WHITE = (255, 255, 255)

WEATHER_LABEL = {"晴":"Sunny","多云":"Cloudy","阴":"Overcast","小雨":"Light Rain","中雨":"Moderate Rain","大雨":"Heavy Rain","暴雨":"Rainstorm","雷阵雨":"T-Storm","雪":"Snow","雾":"Foggy"}


class WeatherPoster(BasePoster):
    def __init__(self, weather_type="晴"):
        super().__init__()

    def create_weather_poster(self, weather_data, city="北京"):
        if not weather_data:
            return None
        rt = weather_data.get("realtime", {})
        weather = rt.get("weather", "晴")
        temp = rt.get("temperature", "20℃")
        label = WEATHER_LABEL.get(weather, weather)
        update = weather_data.get("update_time", "")
        try:
            dt = datetime.fromisoformat(update.replace("Z", "+00:00"))
            date_str = dt.strftime("%Y年%m月%d日")
            time_str = dt.strftime("%H:%M")
        except:
            date_str = datetime.now().strftime("%Y年%m月%d日")
            time_str = datetime.now().strftime("%H:%M")
        # 从知识库获取城市推荐作物 → 替换建议中的通用作物名
        try:
            from scripts.knowledge_retriever import KnowledgeRetriever
            kr = KnowledgeRetriever()
            crops = kr.get_recommended_crops(city)
            region = kr.get_region_by_city(city)
        except Exception:
            crops = []
            region = ""

        # 按区域分配作物角色：主粮、经济作物、果蔬
        if len(crops) >= 3:
            crop_main, crop_eco, crop_veg = crops[0], crops[1], crops[2]
        elif len(crops) == 2:
            crop_main, crop_eco, crop_veg = crops[0], crops[1], "蔬菜"
        elif len(crops) == 1:
            crop_main, crop_eco, crop_veg = crops[0], "经济作物", "蔬菜"
        else:
            crop_main, crop_eco, crop_veg = "作物", "经济作物", "蔬菜"

        tip = WEATHER_AGRI_TIPS.get(weather, "请根据实际情况安排农事活动")
        # 替换占位符
        tip = tip.replace("{主粮}", crop_main).replace("{经济}", crop_eco).replace("{果蔬}", crop_veg)

        cx = 540

        # ── 标题区 ──
        self.draw_text(f"{city}  ·  今日农事天气", (cx, 100), F_TITLE, C_GREEN, 900)

        # ── 装饰分隔线 ──
        self.draw.line([(200, 170), (880, 170)], fill=(180, 210, 180), width=2)
        self.draw.line([(200, 173), (880, 173)], fill=(180, 210, 180), width=1)

        # ── 日期 ──
        self.draw_text(f"{date_str}    更新 {time_str}", (cx, 215), F_SUB, C_GRAY, 800)

        # ── 天气状况 ──
        self.draw_text(f"{label}", (cx, 340), F_BIG, C_GREEN, 600)

        # ── 温度（醒目） ──
        self.draw_text(f"{temp}", (cx, 420), F_BIG, C_GOLD, 400)

        # ── 装饰分隔线 ──
        self.draw.line([(200, 490), (880, 490)], fill=(200, 220, 200), width=1)

        # ── 农事建议标题 ──
        self.draw_text("农事建议", (cx, 530), F_SUB, C_GREEN, 400)

        # ── 建议内容（楷体，一段话） ──
        self.draw_text(tip, (cx, 780), F_TIP, C_DARK, 860)

        # ── 底部 ──
        self.draw_text(f"农讯智绘 · {city}农事天气  |  数据来源：心知天气",
                      (cx, 920), F_SMALL, C_LIGHT, 900)
        return self.image
