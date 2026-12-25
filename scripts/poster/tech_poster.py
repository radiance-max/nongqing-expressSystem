#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""农事指导海报 · 精美版"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from scripts.poster.base_poster import BasePoster
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
POSTER_DIR = os.path.join(BASE_DIR, "posters")
os.makedirs(POSTER_DIR, exist_ok=True)

FD = "C:\\Windows\\Fonts"

F_TITLE      = ImageFont.truetype(f"{FD}/STXINGKA.TTF", 64)
F_PLAN       = ImageFont.truetype(f"{FD}/msyhbd.ttc", 48)
F_SECTION    = ImageFont.truetype(f"{FD}/Dengb.ttf", 36)
F_BODY       = ImageFont.truetype(f"{FD}/Deng.ttf", 32)
F_METRIC_VAL = ImageFont.truetype(f"{FD}/Dengb.ttf", 52)
F_METRIC_LBL = ImageFont.truetype(f"{FD}/Deng.ttf", 26)
F_META       = ImageFont.truetype(f"{FD}/Deng.ttf", 24)
F_FOOTER     = ImageFont.truetype(f"{FD}/Deng.ttf", 22)

C_DARK   = (20, 75, 40)
C_GREEN  = (40, 130, 65)
C_LIGHT  = (90, 185, 115)
C_BG     = (237, 247, 238)
C_CARD   = (255, 255, 255)
C_TEXT   = (45, 45, 40)
C_GRAY   = (135, 135, 130)
C_GOLD   = (200, 165, 50)
C_RED    = (200, 60, 50)

CW, CH = 1080, 1920


def _calc_lines(draw, text, font, max_width):
    if not text: return [], 0
    bbox = draw.textbbox((0, 0), "测", font=font)
    lh = bbox[3] - bbox[1]
    lines = []
    for para in text.split("\n"):
        if not para.strip(): lines.append(""); continue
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
        else: draw.text((x, cy), line, font=font, fill=color)
        cy += lh + line_gap
    return cy


def _block_h(draw, text, font, max_width, line_gap=8):
    lines, lh = _calc_lines(draw, text, font, max_width)
    if not lines: return 0
    return lh * len(lines) + line_gap * (len(lines) - 1)


class TechPoster(BasePoster):
    def __init__(self):
        super().__init__()

    def create_tech_poster(self, decision_data, city="北京"):
        if not decision_data: return None
        plans = decision_data.get("plans", [])
        comparison = decision_data.get("comparison", {})
        factors = decision_data.get("factors", {})

        rec = comparison.get("recommendation", {})
        rec_plan_id = rec.get("plan_id", "")
        rec_plan = next((p for p in plans if p["id"] == rec_plan_id), plans[0] if plans else None)
        if not rec_plan: return None

        plan_name = rec_plan.get("name", "推荐方案")
        cost = rec_plan.get("cost_estimate", {}).get("total", "--")
        cost_unit = rec_plan.get("cost_estimate", {}).get("unit", "元/亩")
        yield_rate = rec_plan.get("expected_benefit", {}).get("yield_rate", "--")
        risk = rec_plan.get("risk_assessment", {}).get("overall", "--")
        weather_r = rec_plan.get("risk_assessment", {}).get("weather_risk", "")
        pest_r = rec_plan.get("risk_assessment", {}).get("pest_risk", "")

        timeline = rec_plan.get("timeline", {})
        tl_texts = []
        for period, items in timeline.items():
            if items:
                tl_texts.append(f"{period}：{items[0]}")
        tl_texts = tl_texts[:3]

        pros = rec_plan.get("pros", [])
        cons = rec_plan.get("cons", [])
        reason = rec.get("reason", "")
        weather = factors.get("current_weather", "")
        temp = factors.get("current_temperature", "")
        weather_risk = factors.get("weather_risk", {})
        pest_risk = factors.get("pest_risk", {})
        subsidy_note = rec_plan.get("cost_estimate", {}).get("subsidy_note", "")

        canvas = Image.new("RGB", (CW, CH), C_BG)
        draw = ImageDraw.Draw(canvas)

        # ── 顶部 ──
        draw.rectangle([(0, 0), (CW, 310)], fill=C_DARK)
        draw.rectangle([(0, 308), (CW, 314)], fill=C_GOLD)
        draw.line([(80, 68), (1000, 68)], fill=(70, 140, 95, 80), width=1)

        label = f"● {city} · 农事决策"
        tw = draw.textlength(label, font=F_META)
        draw.text(((CW - tw) // 2, 42), label, font=F_META, fill=(185, 225, 190))
        tw = draw.textlength("今日农事方案", font=F_TITLE)
        draw.text(((CW - tw) // 2, 90), "今日农事方案", font=F_TITLE, fill=(255, 255, 255))
        draw.line([(360, 180), (720, 180)], fill=C_GOLD, width=3)

        wl = f"{weather}  |  {temp}  |  {city}"
        tw = draw.textlength(wl, font=F_META)
        draw.text(((CW - tw) // 2, 205), wl, font=F_META, fill=(185, 225, 190))

        # 风险提示条
        risk_details = []
        if weather_risk:
            rl = weather_risk.get("details", [])
            risk_details.extend(rl[:2])
        if pest_risk:
            risk_details.append(f"病虫害：{pest_risk.get('level','')}")
        if risk_details:
            risk_text = " | ".join(risk_details)
            tw = draw.textlength(risk_text, font=F_META)
            draw.text(((CW - tw) // 2, 238), risk_text, font=F_META, fill=(230, 200, 120))

        # ── 方案名卡片 ──
        cx, cw = 50, CW - 100
        plan_bh = _block_h(draw, plan_name, F_PLAN, 800, 6)
        pn_h = max(70, plan_bh + 40)
        cy = 350
        draw.rounded_rectangle([cx, cy, cx + cw, cy + pn_h], radius=16, fill=C_CARD)
        draw.rounded_rectangle([cx + 8, cy + 14, cx + 14, cy + pn_h - 14], radius=3, fill=C_GREEN)
        _wrap(draw, plan_name, CW // 2, cy + (pn_h - plan_bh) // 2, F_PLAN, C_DARK, 800, 6, "center")

        # ── 三栏指标 ──
        my = cy + pn_h + 28
        mw = (cw - 40) // 3
        mh = 120
        risk_color = C_RED if risk and "高" in str(risk) else C_GOLD if risk and "中" in str(risk) else C_GREEN
        for i, (lbl, val, clr) in enumerate([
            ("投入成本", f"{cost}{cost_unit}", C_TEXT),
            ("预期保产", f"{yield_rate}", C_GREEN),
            ("综合风险", f"{risk}", risk_color),
        ]):
            mx = cx + 12 + i * (mw + 10)
            draw.rounded_rectangle([mx, my, mx + mw, my + mh], radius=14, fill=C_CARD)
            tw = draw.textlength(lbl, font=F_METRIC_LBL)
            draw.text((mx + (mw - tw) // 2, my + 10), lbl, font=F_METRIC_LBL, fill=C_GRAY)
            vs = str(val)
            tw = draw.textlength(vs, font=F_METRIC_VAL)
            draw.text((mx + (mw - tw) // 2, my + 45), vs, font=F_METRIC_VAL, fill=clr)

        # ── 操作时间线 ──
        tly = my + mh + 35
        sec_label = "📋 操作时间线"
        _wrap(draw, sec_label, cx, tly, F_SECTION, C_DARK, 400, 6)
        draw.line([(cx, tly + 46), (cx + 155, tly + 46)], fill=C_GREEN, width=4)
        cur_y = tly + 62

        if tl_texts:
            for idx, t in enumerate(tl_texts):
                clean = t.replace("▸", "").strip()
                bh = _block_h(draw, clean, F_BODY, 920, 6)
                ih = bh + 30
                draw.rounded_rectangle([cx, cur_y, cx + cw, cur_y + ih], radius=12, fill=C_CARD)
                # 序号圆圈
                draw.ellipse([cx + 14, cur_y + (ih - 24) // 2, cx + 38, cur_y + (ih - 24) // 2 + 24], fill=C_GREEN)
                num_text = str(idx + 1)
                tw = draw.textlength(num_text, font=F_METRIC_LBL)
                draw.text((cx + 26 - tw // 2, cur_y + (ih - 24) // 2 + 1), num_text, font=F_METRIC_LBL, fill=(255, 255, 255))
                _wrap(draw, clean, cx + 52, cur_y + 15, F_BODY, C_TEXT, 920, 6)
                cur_y += ih + 14

        # ── 方案评估 ──
        cur_y = cur_y + 20
        if pros or cons:
            sec_label2 = "📊 方案评估"
            _wrap(draw, sec_label2, cx, cur_y, F_SECTION, C_DARK, 400, 6)
            draw.line([(cx, cur_y + 46), (cx + 155, cur_y + 46)], fill=C_GREEN, width=4)
            cur_y += 60

            pros_t = "✅ 优势：  " + "  |  ".join(pros[:3]) if pros else ""
            cons_t = "⚠️ 注意：  " + "  |  ".join(cons[:3]) if cons else ""
            pc_h = _block_h(draw, pros_t, F_BODY, 920, 6) + _block_h(draw, cons_t, F_BODY, 920, 6) + 36
            if not cons: pc_h = _block_h(draw, pros_t, F_BODY, 920, 6) + 28

            draw.rounded_rectangle([cx, cur_y, cx + cw, cur_y + pc_h], radius=14, fill=C_CARD)
            yp = cur_y + 14
            if pros:
                yp = _wrap(draw, pros_t, cx + 28, yp, F_BODY, C_GREEN, 920, 6)
            if cons:
                yp = _wrap(draw, cons_t, cx + 28, yp + 10, F_BODY, C_RED, 920, 6)
            cur_y += pc_h + 28

        # ── 推荐理由 ──
        if reason:
            rt = f"💡 推荐：{reason}"
            rh = _block_h(draw, rt, F_BODY, 920, 6) + 36
            draw.rounded_rectangle([cx, cur_y, cx + cw, cur_y + rh], radius=14, fill=(238, 250, 240))
            draw.rounded_rectangle([cx + 8, cur_y + 12, cx + 14, cur_y + rh - 12], radius=3, fill=C_GOLD)
            _wrap(draw, rt, cx + 32, cur_y + 18, F_BODY, C_DARK, 920, 6)
            cur_y += rh + 30

        # ── 补贴提示 ──
        if subsidy_note:
            sn_y = max(cur_y, 1520)
            tw = draw.textlength(subsidy_note, font=F_META)
            draw.text(((CW - tw) // 2, sn_y), subsidy_note, font=F_META, fill=C_GRAY)

        # ── 底部 ──
        ft_y = CH - 110
        draw.line([(100, ft_y), (CW - 100, ft_y)], fill=(205, 220, 205), width=1)
        tw = draw.textlength(f"农讯智绘 · {city}智能决策", font=F_FOOTER)
        draw.text(((CW - tw) // 2, ft_y + 22), f"农讯智绘 · {city}智能决策", font=F_FOOTER, fill=C_GRAY)
        tw = draw.textlength(datetime.now().strftime("%Y-%m-%d"), font=F_FOOTER)
        draw.text(((CW - tw) // 2, ft_y + 50), datetime.now().strftime("%Y-%m-%d"), font=F_FOOTER, fill=(185, 185, 185))

        self.image = canvas
        self.draw = draw
        return self.image
