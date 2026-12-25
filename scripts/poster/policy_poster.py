#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""政策海报 · 精美版"""
import os
import sys
import random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from scripts.poster.base_poster import BasePoster
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
POLICY_BG_DIR = os.path.join(TEMPLATE_DIR, "policy_bg")
POSTER_SAVE_DIR = os.path.join(BASE_DIR, "posters")
os.makedirs(POSTER_SAVE_DIR, exist_ok=True)

FD = "C:\\Windows\\Fonts"

# ========== 字体 ==========
def _load_font(path, size):
    try: return ImageFont.truetype(path, size)
    except: return ImageFont.load_default(size=size)

F_TITLE      = _load_font(f"{FD}/STXINGKA.TTF", 68)      # 标题：行楷
F_SUBTITLE   = _load_font(f"{FD}/STXINGKA.TTF", 46)      # 副标题
F_SECTION    = _load_font(f"{FD}/msyhbd.ttc", 38)         # 章节标题
F_BODY       = _load_font(f"{FD}/Deng.ttf", 36)           # 正文：等线（清晰现代）
F_BODY_SMALL = _load_font(f"{FD}/Deng.ttf", 32)           # 小正文
F_META       = _load_font(f"{FD}/Deng.ttf", 26)           # 元信息
F_FOOTER     = _load_font(f"{FD}/Deng.ttf", 24)           # 底部

# ========== 颜色 ==========
C_PRIMARY  = (140, 30, 40)     # 深红
C_PRIMARY2 = (175, 50, 55)     # 中红
C_ACCENT   = (195, 155, 75)    # 金色
C_ACCENT2  = (230, 205, 150)   # 浅金
C_BG       = (250, 246, 240)   # 米白底
C_CARD     = (255, 255, 255)   # 白色卡片
C_TEXT     = (55, 50, 45)      # 深灰
C_TEXT2    = (145, 135, 125)   # 浅灰
C_CHANGE   = (160, 110, 60)    # 棕色（旧版调整）

CW, CH = 1080, 1920


def get_policy_bg():
    os.makedirs(POLICY_BG_DIR, exist_ok=True)
    files = [f for f in os.listdir(POLICY_BG_DIR) if f.lower().endswith((".jpg", ".png"))]
    if not files: return None
    return os.path.join(POLICY_BG_DIR, random.choice(files))


def _calc_lines(draw, text, font, max_width):
    if not text: return [], 0
    bbox = draw.textbbox((0, 0), "测", font=font)
    lh = bbox[3] - bbox[1]
    lines = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append(""); continue
        line = ""
        for ch in para:
            test = line + ch
            if draw.textlength(test, font=font) > max_width:
                lines.append(line); line = ch
            else: line = test
        if line: lines.append(line)
    return lines, lh


def _wrap(draw, text, x, y, font, color, max_width, line_gap=8, align="left"):
    lines, lh = _calc_lines(draw, text, font, max_width)
    cy = y
    for line in lines:
        if not line: cy += font.size // 2; continue
        if align == "center":
            tw = draw.textlength(line, font=font)
            draw.text((x - tw // 2, cy), line, font=font, fill=color)
        else:
            draw.text((x, cy), line, font=font, fill=color)
        cy += lh + line_gap
    return cy


def _block_h(draw, text, font, max_width, line_gap=8):
    lines, lh = _calc_lines(draw, text, font, max_width)
    if not lines: return 0
    return lh * len(lines) + line_gap * (len(lines) - 1)


class PolicyPoster(BasePoster):
    def __init__(self):
        bg = get_policy_bg()
        super().__init__(lower_bg_path=bg)

    def create_policy_poster(self, policy_data, city="北京"):
        try:
            from scripts.llm_policy import simplify_policy
            simplified = simplify_policy(policy_data)
        except Exception:
            simplified = None

        if not simplified:
            simplified = {
                "title": policy_data.get("title", "最新农业政策"),
                "publish_unit": policy_data.get("publish_unit", ""),
                "publish_time": policy_data.get("publish_time", ""),
                "doc_no": policy_data.get("doc_no", ""),
                "summary": "农业政策有更新。",
                "points": [], "changes": [],
            }

        title = simplified["title"]
        unit = simplified["publish_unit"]
        doc_no = simplified["doc_no"]
        pub_time = simplified["publish_time"]
        summary = simplified["summary"]
        points = simplified["points"]
        changes = simplified["changes"]

        canvas = Image.new("RGB", (CW, CH), C_BG)
        draw = ImageDraw.Draw(canvas)

        # ── 顶部渐变 ──
        draw.rectangle([(0, 0), (CW, 340)], fill=C_PRIMARY)
        # 金色装饰线
        draw.rectangle([(0, 338), (CW, 344)], fill=C_ACCENT)
        # 装饰花纹线（顶部细线）
        draw.line([(80, 75), (1000, 75)], fill=(175, 120, 110, 80), width=1)
        draw.line([(80, 80), (1000, 80)], fill=(175, 120, 110, 40), width=1)

        # ── 标题 ──
        city_label = f"● {city}  农业政策"
        tw = draw.textlength(city_label, font=F_META)
        draw.text(((CW - tw) // 2, 45), city_label, font=F_META, fill=C_ACCENT2)

        main_title = "政策信息速递"
        tw = draw.textlength(main_title, font=F_TITLE)
        draw.text(((CW - tw) // 2, 100), main_title, font=F_TITLE, fill=(255, 255, 255))
        draw.line([(360, 195), (720, 195)], fill=C_ACCENT, width=3)

        # 发布信息
        meta_parts = [p for p in [unit, doc_no] if p]
        if meta_parts:
            mt = " | ".join(meta_parts)
            tw = draw.textlength(mt, font=F_META)
            draw.text(((CW - tw) // 2, 220), mt, font=F_META, fill=(200, 185, 175))
        if pub_time:
            tw = draw.textlength(pub_time, font=F_META)
            draw.text(((CW - tw) // 2, 260), pub_time, font=F_META, fill=(200, 185, 175))

        # ── 政策名称卡片 ──
        cx, cw = 50, CW - 100
        tb_h = _block_h(draw, title, F_SUBTITLE, 920, 8)
        card_h = max(85, tb_h + 50)
        cy = 380
        draw.rounded_rectangle([cx, cy, cx + cw, cy + card_h], radius=16, fill=C_CARD)
        _wrap(draw, title, cx + 24, cy + 25, F_SUBTITLE, C_TEXT, 920, 8)

        # ── 核心变化卡片 ──
        sum_text = f"📌 {summary}"
        sb_h = _block_h(draw, sum_text, F_BODY_SMALL, 920, 6)
        sh = max(70, sb_h + 36)
        sy = cy + card_h + 35
        draw.rounded_rectangle([cx, sy, cx + cw, sy + sh], radius=14, fill=(248, 242, 230))
        _wrap(draw, sum_text, cx + 24, sy + 18, F_BODY_SMALL, C_TEXT, 920, 6)

        # ── 主要调整 ──
        cur_y = sy + sh + 45
        if points:
            sec_label = " 主要调整"
            _wrap(draw, sec_label, cx, cur_y, F_SECTION, C_PRIMARY, 400, 6)
            draw.line([(cx, cur_y + 46), (cx + 140, cur_y + 46)], fill=C_ACCENT, width=4)
            cur_y = cur_y + 60

            for point in points[:5]:
                full = point
                bh = _block_h(draw, full, F_BODY, 920, 6)
                ih = bh + 32
                bg_y = cur_y
                # 卡片
                draw.rounded_rectangle([cx, bg_y, cx + cw, bg_y + ih], radius=12, fill=C_CARD)
                _wrap(draw, full, cx + 24, bg_y + 16, F_BODY, C_TEXT, 920, 6)
                cur_y = bg_y + ih + 14

        # ── 旧版调整 ──
        if changes:
            cur_y = max(cur_y, 1300) + 30
            sec_label2 = " 旧版变化"
            _wrap(draw, sec_label2, cx, cur_y, F_SECTION, C_CHANGE, 400, 6)
            draw.line([(cx, cur_y + 46), (cx + 140, cur_y + 46)], fill=C_CHANGE, width=4)
            cur_y = cur_y + 55

            for change in changes[:2]:
                bh = _block_h(draw, change, F_BODY_SMALL, 920, 6)
                ih = bh + 28
                bg_y = cur_y
                draw.rounded_rectangle([cx, bg_y, cx + cw, bg_y + ih], radius=12, fill=(249, 244, 238))
                _wrap(draw, change, cx + 24, bg_y + 14, F_BODY_SMALL, C_CHANGE, 920, 6)
                cur_y = bg_y + ih + 12

        # ── 城市关联信息（按城市/区域定制政策重点） ──
        city_note = f"该政策适用于全国范围，{city}地区农户可关注具体条款与本地农业的关联。"
        region_policy_focus = ""
        try:
            from scripts.knowledge_retriever import KnowledgeRetriever
            kr = KnowledgeRetriever()
            region = kr.get_region_by_city(city)
            crops = kr.get_recommended_crops(city)
            crop_text = "、".join(crops[:3]) if crops else "主要作物"
            region_info = kr.get_region_info(region) if region else {}
            region_policy_focus = region_info.get("policy_focus", "")
            if region:
                pf_text = f"本地区政策重点：{region_policy_focus}。" if region_policy_focus else ""
                city_note = f"📍 {city} · {region}地区，主产{crop_text}。{pf_text}建议关注政策中与本地产业相关的补贴和扶持措施。"
        except Exception:
            pass
        cur_y = max(cur_y, 1400) + 20
        if cur_y + 100 < CH - 150:
            draw.rounded_rectangle([cx, cur_y, cx + cw, cur_y + 95], radius=14, fill=(235, 245, 235))
            _wrap(draw, city_note, cx + 20, cur_y + 18, F_BODY_SMALL, C_TEXT, 880, 6)

        # ── 底部 ──
        by = CH - 130
        draw.line([(100, by), (CW - 100, by)], fill=(210, 205, 195), width=1)
        tw = draw.textlength("详情请咨询当地农业农村局", font=F_FOOTER)
        draw.text(((CW - tw) // 2, by + 22), "详情请咨询当地农业农村局", font=F_FOOTER, fill=C_TEXT2)
        src = f"数据来源：{unit or '农业农村部'}  |  农情快讯"
        tw = draw.textlength(src, font=F_FOOTER)
        draw.text(((CW - tw) // 2, by + 52), src, font=F_FOOTER, fill=(185, 180, 170))

        self.image = canvas
        self.draw = draw
        return self.image

    def save_policy_poster(self, policy_data, city="北京"):
        image = self.create_policy_poster(policy_data, city)
        if not image: return None
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(POSTER_SAVE_DIR, f"{city}_政策海报_{ts}.jpg")
        image.save(path, quality=95)
        return path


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
            ]
        }
    }
    poster = PolicyPoster()
    path = poster.save_policy_poster(test_data, "兰州")
    print(f"📌 政策海报已保存：{path}")
