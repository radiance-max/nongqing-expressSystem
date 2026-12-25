#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农事智能决策引擎
基于气象、政策、病虫害、资金多重联动测算，生成多套可量化对比的农事方案
——补足"官方只给单一操作"的短板
"""
import json
import os
import math
import sys
from datetime import datetime

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))
sys.path.insert(0, PROJECT_ROOT)

from config import DATA_CACHE_DIR


class DecisionEngine:
    """农事智能决策引擎"""

    # 基础成本单价（元/亩）
    COST_UNIT = {
        "灌溉": 60,
        "施肥": 150,
        "病虫害防治": 120,
        "除草": 80,
        "松土": 50,
        "覆膜": 130,
        "保温": 200,
        "通风": 30,
        "修剪": 70,
        "采收": 100,
        "补种": 180,
        "防冻": 160,
        "遮阳": 90,
        "增氧": 40,
        "消毒": 60,
    }

    # 病虫害风险等级对应防治成本系数
    PEST_COST_MULTIPLIER = {
        "低": 0.5,
        "中": 1.0,
        "高": 1.8,
    }

    def __init__(self, city="兰州"):
        self.city = city
        self.data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
        self.weather_data = None
        self.forecast_data = []
        self.policy_data = None
        self.warning_data = None
        self.guide_data = None

        # 分析结果缓存
        self.temp_num = 15
        self.weather_cond = "晴"
        self.pest_risk_level = "低"
        self.policy_impact = {}
        self._load_data()

    # ======================== 数据加载 ========================

    def _read_json(self, filepath):
        if not filepath or not os.path.exists(filepath):
            return None
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _latest_file(self, directory, prefix=""):
        if not os.path.exists(directory):
            return None
        files = [f for f in os.listdir(directory)
                 if f.startswith(prefix) and f.endswith(".json")]
        if not files:
            return None
        return os.path.join(directory, sorted(files)[-1])

    def _fetch_live_weather(self):
        """从 Open-Meteo API 获取实时天气数据（免费，无需 API Key）"""
        try:
            from scripts.crawler.openmeteo_forecast import fetch_7day_forecast, wmo_to_chinese
            om = fetch_7day_forecast(self.city)
            if not om:
                return None

            current_weather = wmo_to_chinese(
                om.get("current_weather_code", 0),
                om.get("current_is_day", 1)
            )
            raw_temp = om.get("current_temp")
            if raw_temp is None and om.get("highs"):
                raw_temp = om["highs"][0]

            weather_data = {
                "city": self.city,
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
            return weather_data
        except Exception as e:
            print(f"⚠️ 决策引擎实时天气获取失败 ({self.city}): {e}")
            return None

    def _load_data(self):
        """加载数据：优先本地缓存（今日数据），无缓存或过期才调API"""
        # 天气：先检查本地缓存（今日数据直接复用，避免重复调API）
        wf = self._latest_file(self.data_dir, f"weather_{self.city}")
        cached = self._read_json(wf) if wf else None
        if cached:
            cache_date = cached.get("date", "").replace("-", "").split(" ")[0]
            today = datetime.now().strftime("%Y%m%d")
            if cache_date == today:
                self.weather_data = cached
                rt = cached.get("realtime", {})
                print(f"✅ 决策引擎使用缓存天气: {self.city} "
                      f"{rt.get('weather','?')} {rt.get('temperature','?')}")
            else:
                cached = None  # 非今日数据，重新获取

        # 缓存不可用时，从 Open-Meteo 获取实时数据
        if not cached:
            live_weather = self._fetch_live_weather()
            if live_weather:
                self.weather_data = live_weather
                print(f"✅ 决策引擎使用实时天气: {self.city} "
                      f"{live_weather['realtime']['weather']} {live_weather['realtime']['temperature']}")
            else:
                wf = self._latest_file(self.data_dir, f"weather_{self.city}")
                self.weather_data = self._read_json(wf)
                if self.weather_data:
                    print(f"⚠️ 决策引擎降级到缓存天气: {self.city}")

        # 解析天气数据
        if self.weather_data:
            rt = self.weather_data.get("realtime", {})
            self.weather_cond = rt.get("weather", "晴")
            temp_str = rt.get("temperature", "15℃")
            try:
                self.temp_num = float(temp_str.replace("℃", ""))
            except:
                self.temp_num = 15
            self.forecast_data = self.weather_data.get("7d_forecast", [])

        # 预警
        wnf = self._latest_file(self.data_dir, f"warning_{self.city}")
        self.warning_data = self._read_json(wnf)

        # 政策
        policy_dir = os.path.join(self.data_dir, "agri_policies")
        if os.path.exists(policy_dir):
            pfs = sorted([f for f in os.listdir(policy_dir) if f.endswith(".json")])
            if pfs:
                self.policy_data = self._read_json(os.path.join(policy_dir, pfs[-1]))

        # 农事指导
        guide_dir = os.path.join(self.data_dir, "nongshi_guide")
        if os.path.exists(guide_dir):
            gfs = sorted([f for f in os.listdir(guide_dir)
                          if f.startswith(f"农事指导_{self.city}") and f.endswith(".json")])
            if gfs:
                self.guide_data = self._read_json(os.path.join(guide_dir, gfs[-1]))

    # ======================== 风险研判 ========================

    def _calc_pest_risk(self):
        """病虫害风险研判（基于温湿度）"""
        t = self.temp_num
        # 低温 + 高湿 → 病害高风险
        if t < 5:
            return "中", "低温高湿易引发灰霉病、霜霉病等真菌病害，根系活力下降"
        elif 5 <= t < 15:
            return "低", "温度偏低不利于病虫害大规模爆发，但仍需预防"
        elif 15 <= t < 25:
            return "中", "温湿适宜，蚜虫/红蜘蛛进入活跃期，需定期监测"
        elif 25 <= t < 32:
            return "高", "高温高湿环境极易爆发红蜘蛛、蚜虫、白粉病"
        else:
            return "高", "极端高温抑制部分虫害，但日灼病/生理性病害风险升高"

    def _calc_weather_risk(self):
        """气象风险研判"""
        t = self.temp_num
        w = self.weather_cond

        risks = []
        score = 0  # 0-100, 越高越风险

        # 温度风险
        if t < -5:
            risks.append("极端低温冻害风险")
            score += 35
        elif t < 0:
            risks.append("低温霜冻风险")
            score += 25
        elif t < 5:
            risks.append("轻度低温风险")
            score += 10
        elif t > 35:
            risks.append("极端高温热害风险")
            score += 30
        elif t > 30:
            risks.append("高温干旱风险")
            score += 15

        # 天气风险
        severe_weather = {"暴雨": 40, "大雪": 45, "大雨": 25, "雷阵雨": 20,
                          "暴雪": 50, "雨夹雪": 20, "雾": 5}
        score += severe_weather.get(w, 0)
        if w in severe_weather:
            risks.append(f"{w}天气需防范")

        # 预警叠加
        if self.warning_data and self.warning_data.get("warning_type"):
            risks.append(f"⚠️ {self.warning_data['warning_type']}({self.warning_data.get('warning_level','')})")
            score += 20

        # 7天预报风险
        cold_days = 0
        hot_days = 0
        rain_days = 0
        for day in self.forecast_data:
            tr = day.get("temp_range", "")
            try:
                parts = tr.replace("℃", "").split("~")
                low = int(parts[0])
                high = int(parts[1])
                if low < 0:
                    cold_days += 1
                if high > 35:
                    hot_days += 1
            except:
                pass
            wd = day.get("weather_day", "")
            if wd in ("暴雨", "大雨", "暴雪", "大雪"):
                rain_days += 1

        if cold_days >= 3:
            risks.append(f"未来{cold_days}天持续低温")
            score += 15
        if hot_days >= 3:
            risks.append(f"未来{hot_days}天持续高温")
            score += 15
        if rain_days >= 2:
            risks.append(f"近期{rain_days}天有强降水")
            score += 20

        # 定级
        if score >= 60:
            level = "高"
        elif score >= 30:
            level = "中"
        else:
            level = "低"

        return level, score, risks

    def _calc_policy_impact(self):
        """政策影响研判"""
        impact = {"subsidy": 0, "regulation": "", "opportunity": ""}

        if not self.policy_data:
            impact["note"] = "暂未获取到最新政策数据"
            return impact

        content_text = json.dumps(self.policy_data, ensure_ascii=False)
        diff = self.policy_data.get("diff_analysis", {})

        # 补贴检测
        subsidy_keywords = ["补贴", "补助", "资金", "奖励"]
        subsidy_found = [kw for kw in subsidy_keywords if kw in content_text]
        if subsidy_found:
            impact["subsidy"] = 1  # 有补贴利好
            # 尝试提取具体补贴金额
            import re
            matches = re.findall(r'(\d+)\s*元', content_text)
            impact["subsidy_detail"] = matches

        # 新增政策内容检测
        new_items = diff.get("新增内容", [])
        if new_items:
            impact["opportunity"] = "、".join(new_items)[:100]

        # 限制性政策
        restrict_keywords = ["限制", "禁止", "取消", "减少"]
        if any(kw in content_text for kw in restrict_keywords):
            impact["regulation"] = "存在限制性政策调整"

        impact["title"] = self.policy_data.get("title", "")
        impact["publish_time"] = self.policy_data.get("publish_time", "")

        return impact

    def _calc_funding_estimate(self):
        """资金需求基线估算"""
        t = self.temp_num
        baseline = 500  # 基础管理成本元/亩/月

        # 温度调节成本
        if t < 0:
            baseline += 200  # 防冻
        elif t < 5:
            baseline += 120  # 保温
        elif t > 30:
            baseline += 150  # 降温/遮阳

        # 病虫害成本
        pest_level, _ = self._calc_pest_risk()
        baseline += int(120 * self.PEST_COST_MULTIPLIER.get(pest_level, 1.0))

        # 灌溉成本
        if self.weather_cond in ("晴", "多云"):
            baseline += 80  # 需灌溉
        elif self.weather_cond in ("暴雨", "大雨", "中雨"):
            baseline += 40  # 需排涝

        return baseline

    # ======================== 方案生成 ========================

    # 区域农事策略矩阵（算法核心：按气候区差异化决策）
    REGION_STRATEGIES = {
        "西北": {
            "water": "极度缺水，必须节水灌溉",
            "temp_desc": "大陆性气候，昼夜温差大，耐寒耐热",
            "soil_focus": "偏碱性土壤，有机质偏低，需增施有机肥",
            "key_risks": ["水资源短缺", "春季风沙", "冻害"],
            "irrigation_mode": "膜下滴灌、覆膜保墒",
            "heat_op": ("遮阳降温", "覆膜+遮阳网双重降温保墒，膜下滴灌保持水分"),
            "warm_op": ("节水灌溉", "膜下滴灌或沟灌，严禁大水漫灌，建议夜间灌溉"),
            "cool_op": ("覆膜保墒", "地膜覆盖保墒增温，防风蚀"),
            "cold_op": ("防寒护苗", "秸秆/地膜双层覆盖防冻，温室加温"),
            "rain_op": ("集雨补灌", "收集雨水补充灌溉，修建水窖集雨"),
        },
        "华北": {
            "water": "水资源紧缺，推广节水农业",
            "temp_desc": "温带半湿润，四季分明，冬小麦越冬需防护",
            "soil_focus": "潮土褐土为主，部分盐碱化需改良",
            "key_risks": ["春季干旱", "干热风", "地下水超采"],
            "irrigation_mode": "滴灌水肥一体化",
            "heat_op": ("抗旱保墒", "滴灌水肥一体化，早晚灌溉防干热风"),
            "warm_op": ("节水灌溉", "冬小麦拔节-抽穗期需水量大，推广滴灌"),
            "cool_op": ("春耕追肥", "冬小麦返青期追施拔节肥，保穗数"),
            "cold_op": ("越冬防寒", "冬小麦浇越冬水，覆盖秸秆防冻"),
            "rain_op": ("排涝防渍", "夏季暴雨及时排涝，防止倒伏"),
        },
        "东北": {
            "water": "春旱严重，夏秋多雨",
            "temp_desc": "寒冷漫长，无霜期短，抢积温是关键",
            "soil_focus": "黑土地肥沃，需保护性耕作防退化",
            "key_risks": ["春季干旱", "低温冷害", "初霜冻早"],
            "irrigation_mode": "坐水种、滴灌",
            "heat_op": ("抗旱灌溉", "玉米大喇叭口期需水关键期，滴灌补水"),
            "warm_op": ("中耕追肥", "玉米/水稻追施穗肥，促进产量形成"),
            "cool_op": ("抢墒播种", "春播抢墒，采用坐水种技术保全苗"),
            "cold_op": ("防早霜", "叶面喷施磷酸二氢钾促早熟，防初霜"),
            "rain_op": ("排涝降渍", "夏季强降水及时排水，防止渍涝"),
        },
        "华南": {
            "water": "降水充沛但季节不均，秋冬易旱",
            "temp_desc": "高温高湿，全年可耕作",
            "soil_focus": "砖红壤强酸性，需改良酸化土壤",
            "key_risks": ["台风", "暴雨洪涝", "高温热害"],
            "irrigation_mode": "排水为主，干旱季补水",
            "heat_op": ("防暑降温", "双季稻早晚灌溉降温，果园覆盖保湿"),
            "warm_op": ("水肥管理", "双季稻分蘖期浅水勤灌，追施分蘖肥"),
            "cool_op": ("冬种备耕", "晚稻收获后准备冬种蔬菜/油菜"),
            "cold_op": ("防寒护果", "热带果树防低温，覆盖树盘或烟熏"),
            "rain_op": ("排水防涝", "疏通排水沟，台风来临前加固果树"),
        },
        "华东": {
            "water": "梅雨渍涝→伏旱交替",
            "temp_desc": "亚热带季风，四季分明",
            "soil_focus": "水稻土为主，酸性偏多",
            "key_risks": ["梅雨渍涝", "台风", "伏天高温干旱"],
            "irrigation_mode": "排水+灌溉双配套",
            "heat_op": ("抗旱灌溉", "伏天高温期稻田灌深水降温，防热害"),
            "warm_op": ("水浆管理", "水稻拔节孕穗期浅水勤灌，适时晒田"),
            "cool_op": ("春耕春管", "油菜追施苔肥，早稻育秧管理"),
            "cold_op": ("防冻护苗", "越冬作物清沟排水，覆盖防冻"),
            "rain_op": ("梅雨排涝", "疏通三沟（厢沟/腰沟/围沟），防渍害"),
        },
        "华中": {
            "water": "雨量充沛，梅雨渍涝+伏旱",
            "temp_desc": "四季分明，雨热同季",
            "soil_focus": "红壤水稻土为主，偏酸性",
            "key_risks": ["梅雨渍涝", "伏旱", "稻飞虱"],
            "irrigation_mode": "排灌分家",
            "heat_op": ("抗旱保苗", "晚稻灌溉保水，柑橘园覆盖保湿防日灼"),
            "warm_op": ("水肥调控", "中稻晒田控蘖，追施穗肥促大穗"),
            "cool_op": ("春耕备播", "早稻育秧，油菜菌核病防治"),
            "cold_op": ("防冻除雪", "大棚加固除雪，油菜培土防冻"),
            "rain_op": ("防涝降湿", "清沟排水，降低田间湿度防病害"),
        },
        "西南": {
            "water": "降水充沛但分布不均，季节性干旱",
            "temp_desc": "立体气候，垂直差异大",
            "soil_focus": "紫色土、山地土壤薄，需培肥地力",
            "key_risks": ["季节性干旱", "山洪", "冰雹"],
            "irrigation_mode": "集雨节灌",
            "heat_op": ("防旱保苗", "玉米/烤烟灌溉抗旱，山地集雨补灌"),
            "warm_op": ("追肥培土", "玉米大喇叭口期追肥培土，防倒伏"),
            "cool_op": ("春播春种", "水稻育秧，玉米播种，注意倒春寒"),
            "cold_op": ("防冻保温", "高海拔地区大棚保温，果园防霜冻"),
            "rain_op": ("防洪排涝", "山地果园开排水沟，防范山洪泥石流"),
        },
    }

    def generate_plans(self):
        """
        算法驱动：按城市所在区域气候 + 实时温度 + 推荐作物动态生成方案
        返回: {"plans": [...], "comparison": {...}, "factors": {...}}
        """
        pest_level, pest_desc = self._calc_pest_risk()
        weather_level, weather_score, weather_risks = self._calc_weather_risk()
        policy_impact = self._calc_policy_impact()
        funding_baseline = self._calc_funding_estimate()

        self.pest_risk_level = pest_level
        self.policy_impact = policy_impact

        t = self.temp_num
        w = self.weather_cond

        # ===== 知识库：获取区域策略 + 城市作物 =====
        region_strategy = {}
        city_crops = []
        region_name = ""
        try:
            from scripts.knowledge_retriever import KnowledgeRetriever
            kr = KnowledgeRetriever()
            region_name = kr.get_region_by_city(self.city)
            region_strategy = self.REGION_STRATEGIES.get(region_name, self.REGION_STRATEGIES["华北"])
            city_crops = kr.get_recommended_crops(self.city)[:3]
        except Exception:
            region_strategy = self.REGION_STRATEGIES["华北"]
        crop_a = city_crops[0] if len(city_crops) > 0 else "作物"
        crop_b = city_crops[1] if len(city_crops) > 1 else "经济作物"
        crop_c = city_crops[2] if len(city_crops) > 2 else "蔬菜"
        crops_text = "、".join(city_crops) if city_crops else "主要作物"

        # ===== 气象条件判定 =====
        is_hot = t >= 28
        is_warm = 15 <= t < 28
        is_cool = 5 <= t < 15
        is_cold = t < 5
        is_rainy = w in ("暴雨", "大雨", "中雨", "小雨", "雷阵雨")
        is_dry = w in ("晴", "多云")
        is_snow = w in ("雪", "大雪", "小雪", "雨夹雪")

        # ===== 根据区域+温度选择操作模板 =====
        if is_cold:
            base_op = region_strategy["cold_op"]
        elif is_cool:
            base_op = region_strategy["cool_op"]
        elif is_warm:
            base_op = region_strategy["warm_op"]
        else:  # hot
            base_op = region_strategy["heat_op"]
        rain_op = region_strategy["rain_op"]
        irrigation_mode = region_strategy["irrigation_mode"]
        key_risk = region_strategy["key_risks"][0]

        # ===== 方案一：稳产保供 =====
        plan_a_ops = []
        plan_a_cost = 0
        plan_a_pest_cost = int(120 * self.PEST_COST_MULTIPLIER.get(pest_level, 1.0))

        # 核心操作（按区域气候 + 温度）
        plan_a_ops.append((base_op[0], f"{crop_a}：{base_op[1]}", self.COST_UNIT.get(base_op[0], 80)))
        plan_a_cost += self.COST_UNIT.get(base_op[0], 80)

        if is_hot:
            plan_a_ops.append(("灌溉降温", f"{crop_a}增加灌溉频次，采用{irrigation_mode}，预防高温热害", self.COST_UNIT["灌溉"]))
            plan_a_cost += self.COST_UNIT["灌溉"]
            if is_dry:
                plan_a_ops.append(("遮阳覆盖", f"{crop_b}覆盖遮阳网或秸秆，减少地表蒸发", self.COST_UNIT["遮阳"]))
                plan_a_cost += self.COST_UNIT["遮阳"]
        elif is_warm:
            plan_a_ops.append(("水肥管理", f"{crop_a}追施平衡肥，{irrigation_mode}保持土壤湿度", self.COST_UNIT["施肥"]))
            plan_a_cost += self.COST_UNIT["施肥"]
            if is_rainy:
                plan_a_ops.append(("排水降湿", f"{crop_a}清沟排水，降低田间湿度防病害", self.COST_UNIT["通风"]))
                plan_a_cost += self.COST_UNIT["通风"]
        elif is_cool:
            plan_a_ops.append(("增温促长", f"{crop_a}覆膜增温，追施速效肥促进生长", self.COST_UNIT["施肥"]))
            plan_a_cost += self.COST_UNIT["施肥"] + self.COST_UNIT["覆膜"]
        else:
            plan_a_ops.append(("防寒加温", f"{crop_a}大棚加温或覆盖防寒帘，避免冻害", self.COST_UNIT["保温"]))
            plan_a_cost += self.COST_UNIT["保温"]

        # 病虫害
        if pest_level == "高":
            plan_a_ops.append(("强化植保", f"重点防治{crop_a}病虫害，优先生物防治+低毒药剂", self.COST_UNIT["病虫害防治"] * 1.5))
            plan_a_cost += int(self.COST_UNIT["病虫害防治"] * 0.5)
        elif pest_level == "中":
            plan_a_ops.append(("预防施药", f"{crop_a}喷施保护性杀菌剂，预防为主", self.COST_UNIT["病虫害防治"]))
        else:
            plan_a_ops.append(("常规监测", f"定期巡查{crop_a}，发现零星病虫及时处理", self.COST_UNIT["病虫害防治"] * 0.5))
            plan_a_cost -= int(plan_a_pest_cost * 0.3)

        # 政策补贴
        subsidy_note = ""
        if policy_impact.get("subsidy"):
            subsidy_note = f"可申领政策补贴，降低实际成本"
            plan_a_cost -= 80

        # ===== 保产率算法：按天气/病虫/温度动态计算 =====
        def _calc_yield(base, weather_lv, pest_lv, temp, rainy, snowy):
            rate = base
            if weather_lv == "高": rate -= 12
            elif weather_lv == "中": rate -= 4
            if pest_lv == "高": rate -= 8
            elif pest_lv == "中": rate -= 3
            if temp < -5 or temp > 35: rate -= 8
            elif temp < 0 or temp > 32: rate -= 3
            if rainy: rate -= 2
            if snowy: rate -= 5
            return max(40, min(98, rate))

        plan_a_yield = _calc_yield(95, weather_level, pest_level, t, is_rainy, is_snow)
        plan_b_yield = _calc_yield(120, weather_level, pest_level, t, is_rainy, is_snow)

        plans = []
        plans.append({
            "id": "plan_a",
            "name": f"{self.city}稳产保供方案",
            "strategy": f"基于{region_name}气候特点，保障{crops_text}稳产，{region_strategy['water']}",
            "timeline": {
                "短期(1-7天)": [op[1] for op in plan_a_ops],
                "中期(1-4周)": [f"持续监测{crop_a}生长状态", f"根据天气调整{irrigation_mode}策略", "定期巡查病虫害"],
                "长期(1-3月)": ["制定下一季种植计划", "评估本季投入产出比", "储备农资应对极端天气"]
            },
            "operations": [{"name": op[0], "desc": op[1], "cost": op[2]} for op in plan_a_ops],
            "cost_estimate": {
                "total": plan_a_cost + plan_a_pest_cost,
                "unit": "元/亩",
                "breakdown": {op[0]: op[2] for op in plan_a_ops},
                "subsidy_note": subsidy_note if subsidy_note else None
            },
            "risk_assessment": {
                "weather_risk": weather_level,
                "pest_risk": pest_level,
                "market_risk": "低",
                "overall": "低" if weather_level == "低" and pest_level != "高" else "中",
            },
            "expected_benefit": {
                "yield_rate": f"{plan_a_yield-3}%-{plan_a_yield}%",
                "stability": "高",
                "note": f"稳产保供，适合{region_name}{crops_text}种植区"
            },
            "pros": ["操作成熟风险可控", f"适配{region_name}气候条件", "投入适中资金压力小"],
            "cons": ["产量天花板较低", "对极端天气弹性不足"]
        })

        # ===== 方案二：积极扩产 =====
        plan_b_ops = []
        plan_b_cost = 0

        if is_hot:
            plan_b_ops.append(("补种改种", f"补种耐热品种（如耐热{crop_c}），提高复种指数", self.COST_UNIT["补种"]))
            plan_b_ops.append(("高频水肥", f"{crop_a}早晚灌溉+叶面追肥，维持生长势", self.COST_UNIT["灌溉"] * 2 + self.COST_UNIT["施肥"]))
            plan_b_cost += self.COST_UNIT["补种"] + self.COST_UNIT["灌溉"] * 2 + self.COST_UNIT["施肥"]
        elif is_warm:
            plan_b_ops.append(("扩种套种", f"{crop_a}行间套种速生{crop_c}，提高复种指数", self.COST_UNIT["补种"]))
            plan_b_ops.append(("精准施肥", f"{crop_a}水肥一体化滴灌，追施高钾促产肥", self.COST_UNIT["灌溉"] + self.COST_UNIT["施肥"]))
            plan_b_cost += self.COST_UNIT["补种"] + self.COST_UNIT["灌溉"] + self.COST_UNIT["施肥"]
        elif is_cool:
            plan_b_ops.append(("提早定植", f"利用回暖期提早移栽{crop_a}，抢上市窗口", self.COST_UNIT["补种"]))
            plan_b_ops.append(("增施基肥", f"{crop_a}增施腐熟有机肥+复合肥，培肥地力", self.COST_UNIT["施肥"] * 1.5))
            plan_b_cost += int(self.COST_UNIT["补种"] * 0.8) + int(self.COST_UNIT["施肥"] * 1.5)
        else:
            plan_b_ops.append(("设施增温", f"{crop_a}大棚双层覆盖+热风炉辅助增温", self.COST_UNIT["保温"] * 2))
            plan_b_ops.append(("育苗准备", f"温室提前培育{crop_b}苗，抢占春季市场", self.COST_UNIT["补种"]))
            plan_b_cost += self.COST_UNIT["保温"] * 2 + self.COST_UNIT["补种"]

        # 区域特色扩产操作
        if region_name == "西北":
            plan_b_ops.append(("覆膜保墒", f"全膜双垄沟播技术，最大限度保蓄降水", self.COST_UNIT["覆膜"]))
            plan_b_cost += self.COST_UNIT["覆膜"]
        elif region_name == "东北":
            plan_b_ops.append(("深松整地", "深松打破犁底层，提高土壤蓄水保肥能力", self.COST_UNIT["松土"]))
            plan_b_cost += self.COST_UNIT["松土"]
        elif region_name in ("华南", "华东", "华中"):
            plan_b_ops.append(("排水系统", f"完善{crop_a}田间排水系统，应对暴雨季节", self.COST_UNIT["通风"]))
            plan_b_cost += self.COST_UNIT["通风"]

        if policy_impact.get("subsidy"):
            plan_b_ops.append(("政策对接", f"申请{region_name}农业补贴，降低扩产资金压力", 30))
            plan_b_cost += 30

        plan_b_ops.append(("防灾储备", f"针对{key_risk}提前准备应对方案，储备农资", 50))
        plan_b_cost += 50

        plans.append({
            "id": "plan_b",
            "name": f"{self.city}积极扩产方案",
            "strategy": f"基于{region_name}光热资源，通过增加投入获取{crops_text}更高产出",
            "timeline": {
                "短期(1-7天)": [op[1] for op in plan_b_ops],
                "中期(1-4周)": [f"加强{crop_a}水肥管理", "密切监控病虫害", "关注天气及时调整"],
                "长期(1-3月)": ["提前对接销售渠道", "测算扩产投入产出比", "评估来年种植结构调整"]
            },
            "operations": [{"name": op[0], "desc": op[1], "cost": op[2]} for op in plan_b_ops],
            "cost_estimate": {
                "total": plan_b_cost + plan_a_pest_cost,
                "unit": "元/亩",
                "breakdown": {op[0]: op[2] for op in plan_b_ops},
                "subsidy_note": f"预计可申领补贴约80-150元/亩" if policy_impact.get("subsidy") else None
            },
            "risk_assessment": {
                "weather_risk": weather_level,
                "pest_risk": pest_level,
                "market_risk": "中",
                "overall": "中" if weather_level != "高" else "高",
            },
            "expected_benefit": {
                "yield_rate": f"{plan_b_yield-5}%-{plan_b_yield}%",
                "stability": "中",
                "note": f"较高投入对应较高产出，适合{region_name}规模种植户"
            },
            "pros": ["产量提升空间大", f"利用{region_name}光热资源优势", "政策补贴可对冲成本"],
            "cons": ["资金需求较大", "极端天气损失风险高", "对管理技术要求较高"]
        })

        # ===== 方案三：防灾减损 =====
        if weather_level == "高" or (self.warning_data and self.warning_data.get("warning_type")):
            plan_c_ops = []
            plan_c_cost = 0

            plan_c_name = f"应对{region_name}主要风险方案"
            if self.warning_data and self.warning_data.get("warning_type"):
                plan_c_name = f"应对{self.warning_data['warning_type']}方案"

            plan_c_ops.append(("风险提示", f"当前{region_name}主要风险：{'、'.join(region_strategy['key_risks'][:2])}", 0))

            if is_cold or is_cool:
                plan_c_ops.append(("防冻增温", f"{crop_a}增设热风炉/增温块，覆盖防寒帘", self.COST_UNIT["防冻"]))
                plan_c_cost += self.COST_UNIT["防冻"]
            if is_rainy:
                plan_c_ops.append(("排涝准备", f"清理沟渠，准备抽水泵，转移低洼地段{crop_a}", 80))
                plan_c_cost += 80
            if is_dry and is_hot:
                plan_c_ops.append(("抗旱浇水", f"{crop_a}紧急灌溉，覆盖保墒减少蒸发", self.COST_UNIT["灌溉"]))
                plan_c_cost += self.COST_UNIT["灌溉"]
            if pest_level == "高":
                plan_c_ops.append(("应急植保", f"{crop_a}灾后及时喷施杀菌剂+叶面肥", self.COST_UNIT["病虫害防治"]))
                plan_c_cost += self.COST_UNIT["病虫害防治"]

            plan_c_ops.append(("保险报案", "如有农业保险，及时联系定损报案", 0))

            plans.append({
                "id": "plan_c",
                "name": plan_c_name,
                "strategy": f"针对{region_name}主要气候风险，降低{crops_text}灾害损失",
                "timeline": {
                    "应急响应(0-24h)": [op[1] for op in plan_c_ops],
                    "恢复期(1-2周)": [f"{crop_a}灾后及时排涝/清淤", "补施速效肥恢复长势", "补种短生育期作物"],
                    "重建期(2-4周)": ["评估损失制定恢复计划", "修复受损设施", "申请保险理赔/救助"]
                },
                "operations": [{"name": op[0], "desc": op[1], "cost": op[2]} for op in plan_c_ops],
                "cost_estimate": {
                    "total": plan_c_cost,
                    "unit": "元/亩",
                    "note": "防灾成本远低于灾后损失，建议优先保障"
                },
                "risk_assessment": {
                    "weather_risk": "高",
                    "pest_risk": pest_level,
                    "market_risk": "低",
                    "overall": "高（已采取应对措施）",
                },
                "expected_benefit": {
                    "yield_rate": f"{max(40, plan_a_yield-25)}%-{max(50, plan_a_yield-10)}%",
                    "stability": "有措施可提升20-30%保产率",
                    "note": "防灾目标是保本而非盈利"
                },
                "pros": [f"针对性防范{region_name}主要风险", "大幅降低灾害损失", "保险+救助降低损失"],
                "cons": ["仍会有一定减产", "防灾投入增加成本", "部分作物可能无法完全恢复"]
            })

        # ===== 方案对比 =====
        comparison = self._build_comparison(plans, weather_level, pest_level)

        factors = {
            "city": self.city,
            "analysis_time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "current_weather": self.weather_cond,
            "current_temperature": f"{self.temp_num}℃",
            "weather_risk": {"level": weather_level, "score": weather_score, "details": weather_risks},
            "pest_risk": {"level": pest_level, "desc": pest_desc},
            "region": region_name,
            "crops": crops_text,
            "policy": {
                "title": policy_impact.get("title", "暂无"),
                "subsidy": "有补贴利好" if policy_impact.get("subsidy") else "暂无明确补贴",
                "opportunity": policy_impact.get("opportunity", ""),
            },
            "funding_baseline": {"per_mu": funding_baseline, "unit": "元/亩"},
            "has_warning": bool(self.warning_data and self.warning_data.get("warning_type")),
        }

        return {"plans": plans, "comparison": comparison, "factors": factors}

    def _build_comparison(self, plans, weather_level, pest_level):
        """构建方案量化对比"""
        if len(plans) < 2:
            return {"rows": [], "recommendation": ""}

        # 对比维度
        rows = [
            {
                "dimension": "💰 投入成本(元/亩)",
                "values": {p["id"]: f"{p['cost_estimate']['total']}元" for p in plans},
                "unit": "越低越优"
            },
            {
                "dimension": "📈 预期保产率",
                "values": {p["id"]: p["expected_benefit"]["yield_rate"] for p in plans},
                "unit": "越高越优"
            },
            {
                "dimension": "⚠️ 综合风险",
                "values": {p["id"]: p["risk_assessment"]["overall"] for p in plans},
                "unit": "越低越优"
            },
            {
                "dimension": "🎯 操作复杂度",
                "values": {},
                "unit": "星级"
            },
            {
                "dimension": "📋 政策匹配度",
                "values": {},
                "unit": "星级"
            },
        ]

        for p in plans:
            # 操作复杂度：根据操作数量估算
            op_count = len(p["operations"])
            if op_count <= 3:
                rows[3]["values"][p["id"]] = "⭐⭐"
            elif op_count <= 5:
                rows[3]["values"][p["id"]] = "⭐⭐⭐"
            else:
                rows[3]["values"][p["id"]] = "⭐⭐⭐⭐"

            # 政策匹配度
            if self.policy_impact.get("subsidy"):
                if "积极" in p["name"]:
                    rows[4]["values"][p["id"]] = "⭐⭐⭐⭐"
                else:
                    rows[4]["values"][p["id"]] = "⭐⭐⭐"
            else:
                rows[4]["values"][p["id"]] = "⭐⭐"

        # 推荐决策
        recommendation = self._recommend(plans, weather_level, pest_level)

        return {"rows": rows, "recommendation": recommendation}

    def _recommend(self, plans, weather_level, pest_level):
        """综合推荐决策"""
        if weather_level == "高":
            # 高风险 → 推荐防灾方案
            for p in plans:
                if "防灾" in p["name"] or "应对" in p["name"]:
                    return {
                        "plan_id": p["id"],
                        "plan_name": p["name"],
                        "reason": f"当前气象风险等级为「{weather_level}」，"
                                  f"建议优先执行防灾减损方案，待天气好转后再评估转入稳产或扩产方案",
                        "conditions": "密切关注气象预警，及时响应"
                    }

        # 正常天气 → 根据病虫害和资金情况推荐
        if pest_level == "高":
            for p in plans:
                if "稳产" in p["name"]:
                    return {
                        "plan_id": p["id"],
                        "plan_name": p["name"],
                        "reason": f"当前病虫害风险为「{pest_level}」，"
                                  f"建议以稳产方案为主，加强植保防控，避免扩产增加管理复杂度",
                        "conditions": "加强田间监测，每3天巡查一次"
                    }

        # 条件良好 → 推荐积极扩产
        for p in plans:
            if "积极" in p["name"] or "扩产" in p["name"]:
                return {
                    "plan_id": p["id"],
                    "plan_name": p["name"],
                    "reason": f"当前气象和病虫害风险均处于可控范围，"
                              f"建议采用积极扩产方案以获取更高收益",
                    "conditions": "做好资金规划，对接政策补贴申请"
                }

        # 兜底
        return {
            "plan_id": plans[0]["id"],
            "plan_name": plans[0]["name"],
            "reason": "综合当前条件，建议优先执行该方案",
            "conditions": "定期查看数据看板更新"
        }


# ===== 快捷调用 =====
def generate_decision(city="兰州"):
    """生成决策数据的快捷函数"""
    engine = DecisionEngine(city)
    return engine.generate_plans()


if __name__ == "__main__":
    result = generate_decision("兰州")
    print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
    print("\n... (truncated)")
