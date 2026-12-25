#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农情快讯Web可视化：集成爬虫+海报生成，无需Vue，纯Python实现
"""
import os
import json
import sys
import threading
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file
import warnings

# 调度器全局引用（模块级，确保所有线程可见）
_scheduler_obj = None

# ========== 导入你现有的模块 ==========
# 配置
from config import DATA_CACHE_DIR
# 爬虫模块
from scripts.crawler.weather_crawler import fetch_seniverse_weather, WEATHER_AGRI_TIPS
from scripts.crawler.warning_crawler import fetch_amap_warning
from scripts.crawler.policy_crawler import main as fetch_policy
from scripts.crawler.tech_crawler import fetch_nqt_all_guide  # 已支持传城市参数
# 海报模块
from scripts.poster.weather_poster import WeatherPoster
from scripts.poster.warning_poster import WarningPoster
from scripts.poster.policy_poster import PolicyPoster
from scripts.poster.tech_poster import TechPoster

# ========== Flask配置 ==========
app = Flask(__name__,
            template_folder="templates",  # 网页模板目录
            static_folder="static")  # 静态文件（海报图片）目录

# 确保静态目录存在
os.makedirs("static/posters", exist_ok=True)
os.makedirs("templates", exist_ok=True)


# ========== 后台调度器（纯线程版，无进程问题） ==========
import time as _time

class BackgroundScheduler:
    """极简后台调度器，使用 threading.Timer 实现"""
    def __init__(self):
        self._jobs = []
        self._running = False

    def add_job(self, func, hour, minute, name=""):
        self._jobs.append({"func": func, "hour": hour, "minute": minute, "name": name})

    def _run_loop(self):
        while self._running:
            now = datetime.now()
            for j in self._jobs:
                # 检查是否到执行时间（每分钟检查一次）
                if j["hour"] == now.hour and j["minute"] == now.minute and now.second < 10:
                    try:
                        print(f"⏰ 执行定时任务: {j['name']}")
                        j["func"]()
                    except Exception as e:
                        print(f"❌ 任务异常 {j['name']}: {e}")
            _time.sleep(30)  # 每30秒检查一次

    def start(self):
        self._running = True
        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()

    def get_jobs(self):
        return [
            {"id": f"{j['hour']:02d}{j['minute']:02d}", "name": j["name"],
             "next_run": f"每天 {j['hour']:02d}:{j['minute']:02d}"}
            for j in self._jobs
        ]


def start_scheduler():
    """初始化后台调度器"""
    try:
        from scripts.scheduler import daily_crawl, daily_poster, daily_wechat_push, daily_solar_term_check

        sched = BackgroundScheduler()
        sched.add_job(daily_crawl, 6, 0, "每日数据抓取")
        sched.add_job(daily_poster, 6, 30, "每日海报生成")
        sched.add_job(daily_wechat_push, 7, 0, "每日微信推送")
        sched.add_job(daily_solar_term_check, 8, 0, "每日节气检测")
        sched.start()

        # 存到模块全局
        global _scheduler_obj
        _scheduler_obj = sched

        # 启动时立即执行节气检测
        daily_solar_term_check()

        print("✅ 调度器已启动")
        print("  · 06:00 → 每日数据抓取")
        print("  · 06:30 → 每日海报生成")
        print("  · 07:00 → 每日微信推送")
        print("  · 08:00 → 每日节气检测")
        return True
    except Exception as e:
        print(f"⚠️ 调度器未启动: {e}")
        return False


# ========== 核心工具函数 ==========

def _ensure_fresh_weather(city, data_dir):
    """
    确保天气数据是最新的：
    1. 如果缓存是今天的 → 直接使用
    2. 如果缓存是昨天的 / 没有缓存 → 从 Open-Meteo 获取实时数据并缓存到磁盘
    """
    today_str = datetime.now().strftime("%Y%m%d")
    weather_file = get_latest_cached_file(data_dir, f"weather_{city}")
    weather_data = read_json_cache(weather_file) if weather_file else None

    if weather_data:
        # 检查缓存日期是否为今天
        cache_date = weather_data.get("date", "").replace("-", "").split(" ")[0]
        if cache_date == today_str:
            # 缓存是今天的且 update_time 在 1 小时内 → 直接用
            try:
                update_ts = weather_data.get("update_time", "")
                if update_ts and "T" in update_ts:
                    update_dt = datetime.strptime(update_ts[:19], "%Y-%m-%dT%H:%M:%S")
                    if (datetime.now() - update_dt).total_seconds() < 3600:
                        return weather_data
            except Exception:
                pass
            # 超过 1 小时也返回，但标记一下来源
            weather_data["_cache_hit"] = True
            return weather_data

    # 缓存过期或没有缓存 → 从 Open-Meteo 获取实时数据
    try:
        from scripts.crawler.openmeteo_forecast import fetch_7day_forecast, wmo_to_chinese
        om = fetch_7day_forecast(city)
        if om:
            current_weather = wmo_to_chinese(om.get("current_weather_code", 0), om.get("current_is_day", 1))
            raw_temp = om.get("current_temp")
            if raw_temp is None:
                raw_temp = om["highs"][0]
            weather_data = {
                "city": city,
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
            # 保存到磁盘，确保下次直接命中缓存
            try:
                cache_file = os.path.join(data_dir, f"weather_{city}_{today_str}.json")
                with open(cache_file, "w", encoding="utf-8") as f:
                    json.dump(weather_data, f, ensure_ascii=False, indent=2)
                print(f"✅ 实时天气已缓存: {city} → {current_weather} {raw_temp}℃")
            except Exception as e:
                print(f"⚠️ 实时天气缓存写入失败: {e}")
            return weather_data
    except Exception as e:
        print(f"⚠️ 实时天气获取失败 ({city}): {e}")

    # 兜底：返回拿到的任何数据（即使过期也比没有好）
    return weather_data


def get_latest_policy():
    """获取最新且有差异分析的政策数据（优先展示有新旧对比的，更真实）"""
    policy_dir = "./data/agri_policies"
    if not os.path.exists(policy_dir):
        return None
    policy_files = sorted([f for f in os.listdir(policy_dir) if f.endswith(".json")])
    if not policy_files:
        return None

    # 优先选中包含 diff_analysis 的政策（新旧对比数据最丰富）
    for f in reversed(policy_files):
        try:
            with open(os.path.join(policy_dir, f), "r", encoding="utf-8") as fp:
                data = json.load(fp)
            if data.get("diff_analysis"):
                print(f"✅ 选中政策海报数据：{data['title']}（含差异分析）")
                return data
        except Exception:
            continue

    # 都没有 diff_analysis，则取最新文件
    with open(os.path.join(policy_dir, policy_files[-1]), "r", encoding="utf-8") as f:
        return json.load(f)


def save_poster(image, city, poster_type):
    """保存海报到静态目录，返回访问路径"""
    poster_name = f"{poster_type}_{city}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    poster_path = os.path.join("static/posters", poster_name)
    image.save(poster_path, "PNG")
    # 统一用正斜杠，避免 Windows 反斜杠导致 URL 异常
    url_path = poster_path.replace("\\", "/")
    return f"/{url_path}"


# ========== 网页路由 ==========
@app.route("/")
def index():
    """封面页：精美平台入口"""
    return render_template("cover.html",
                           current_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

@app.route("/home")
def home():
    """首页：展示所有功能入口"""
    return render_template("index.html",
                           current_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


# ========== 全国行政区划 API ==========

@app.route("/api/provinces", methods=["GET"])
def api_provinces():
    """获取全国省份列表"""
    try:
        from scripts.china_regions import get_provinces
        return jsonify({"code": 200, "data": get_provinces()})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e), "data": []})


@app.route("/api/cities", methods=["GET"])
def api_cities():
    """获取城市列表，可按省份筛选"""
    province = request.args.get("province")
    try:
        from scripts.china_regions import get_cities
        cities = get_cities(province)
        return jsonify({"code": 200, "data": cities})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e), "data": []})


@app.route("/api/city/search", methods=["GET"])
def api_city_search():
    """城市搜索"""
    keyword = request.args.get("q", "")
    try:
        from scripts.china_regions import get_city_suggestions
        results = get_city_suggestions(keyword)
        return jsonify({"code": 200, "data": results})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e), "data": []})


@app.route("/crawl/data", methods=["POST"])
def crawl_data():
    """抓取数据接口（天气/预警/政策/农事指导）"""
    city = request.form.get("city", "兰州")
    try:
        # 1. 抓取各类数据
        weather_data = fetch_seniverse_weather(city)
        # Seniverse 不可用时，用 Open-Meteo 兜底
        if not weather_data:
            print(f"⏳ {city} Seniverse 不可用，尝试 Open-Meteo 实时数据...")
            data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
            weather_data = _ensure_fresh_weather(city, data_dir)
        print("【调试】爬取到的天气数据：", weather_data)

        warning_data = fetch_amap_warning(city)
        fetch_policy()  # 抓取政策（自动缓存）
        tech_data = fetch_nqt_all_guide(city)  # 【修改1】传入城市参数
        policy_data = get_latest_policy()

        # 2. 组装返回数据
        result = {
            "code": 200,
            "msg": "数据抓取成功",
            "data": {
                "city": city,
                "weather": weather_data if weather_data else {"提示": "暂无天气数据"},
                "warning": warning_data if warning_data else {"提示": f"{city}当前无气象预警"},
                "policy": policy_data["title"] if policy_data else "暂无政策数据",
                "tech_guide": tech_data if tech_data else {"提示": "暂无农事指导数据"}
            }
        }
        return jsonify(result)
    except Exception as e:
        return jsonify({"code": 500, "msg": f"抓取失败：{str(e)}", "data": None})

@app.route("/generate/poster", methods=["POST"])
def generate_poster():
    """生成海报接口"""
    city = request.form.get("city", "兰州")
    poster_type = request.form.get("type", "weather")  # weather/warning/policy/tech

    try:
        # 1. 获取对应数据
        if poster_type == "weather":
            weather_data = fetch_seniverse_weather(city)
            if not weather_data:
                data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
                weather_data = _ensure_fresh_weather(city, data_dir)
            if not weather_data:
                return jsonify({"code": 400, "msg": "无天气数据，无法生成海报", "data": None})
            weather_type = weather_data.get("realtime", {}).get("weather", "晴")
            poster = WeatherPoster(weather_type=weather_type)  # 这里传入真实天气类型，也可以不传
            image = poster.create_weather_poster(weather_data, city)

        elif poster_type == "warning":
            warning_data = fetch_amap_warning(city)
            if not warning_data:
                return jsonify({"code": 400, "msg": "无预警数据，无法生成海报", "data": None})
            poster = WarningPoster()
            image = poster.create_warning_poster(warning_data, city)

        elif poster_type == "policy":
            policy_data = get_latest_policy()
            if not policy_data:
                return jsonify({"code": 400, "msg": "无政策数据，无法生成海报", "data": None})
            poster = PolicyPoster()
            image = poster.create_policy_poster(policy_data, city)

        elif poster_type == "tech":
            # 与智能决策Tab使用同一入口（LLM优先→降级规则引擎）
            from scripts.llm_decision import generate_decision as get_decision
            decision_data = get_decision(city)
            if not decision_data or not decision_data.get("plans"):
                return jsonify({"code": 400, "msg": "无决策数据，无法生成海报", "data": None})
            poster = TechPoster()
            image = poster.create_tech_poster(decision_data, city)
        else:
            return jsonify({"code": 400, "msg": "不支持的海报类型", "data": None})

        # 2. 保存海报并返回访问路径
        poster_url = save_poster(image, city, poster_type)
        return jsonify({
            "code": 200,
            "msg": "海报生成成功",
            "data": {"poster_url": poster_url}
        })

    except Exception as e:
        return jsonify({"code": 500, "msg": f"生成失败：{str(e)}", "data": None})


@app.route("/static/posters/<filename>")
def serve_poster(filename):
    """提供海报图片访问"""
    return send_file(os.path.join("static/posters", filename))


# ========== 数据看板 API ==========

def read_json_cache(filepath):
    """安全读取 JSON 缓存文件"""
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def get_latest_cached_file(directory, prefix=""):
    """获取目录中最新的缓存文件"""
    if not os.path.exists(directory):
        return None
    files = [f for f in os.listdir(directory) if f.startswith(prefix) and f.endswith(".json")]
    if not files:
        return None
    latest = sorted(files)[-1]
    return os.path.join(directory, latest)


@app.route("/dashboard/overview", methods=["GET"])
def dashboard_overview():
    """数据看板概览（4个统计卡片 + 基本信息）"""
    city = request.args.get("city", "兰州")
    data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"

    # 1. 天气数据：优先实时数据，缓存兜底（确保不展示过期天气）
    weather_data = _ensure_fresh_weather(city, data_dir)
    weather_info = None
    if weather_data:
        rt = weather_data.get("realtime", {})
        weather_info = {
            "weather": rt.get("weather", "未知"),
            "temperature": rt.get("temperature", "未知"),
            "update_time": weather_data.get("update_time", "未知"),
            "forecast_days": len(weather_data.get("7d_forecast", []))
        }

    # 2. 预警数据
    warning_file = get_latest_cached_file(data_dir, f"warning_{city}")
    warning_data = read_json_cache(warning_file) if warning_file else None
    warning_info = None
    if warning_data and warning_data.get("warning_type"):
        warning_info = {
            "type": warning_data["warning_type"],
            "level": warning_data["warning_level"],
            "publish_time": warning_data["publish_time"],
            "valid_time": warning_data["valid_time"]
        }

    # 3. 政策数据
    policy_dir = os.path.join(data_dir, "agri_policies")
    policy_files = []
    if os.path.exists(policy_dir):
        policy_files = sorted([f for f in os.listdir(policy_dir) if f.endswith(".json")])
    policy_count = len(policy_files)
    latest_policy = None
    if policy_files:
        lp = read_json_cache(os.path.join(policy_dir, policy_files[-1]))
        if lp:
            latest_policy = {
                "title": lp.get("title", ""),
                "publish_time": lp.get("publish_time", ""),
                "diff": lp.get("diff_analysis", None)
            }

    # 4. 农事指导数据
    guide_dir = os.path.join(data_dir, "nongshi_guide")
    guide_files = []
    if os.path.exists(guide_dir):
        guide_files = sorted([f for f in os.listdir(guide_dir) if f.startswith(f"农事指导_{city}") and f.endswith(".json")])
    guide_data = read_json_cache(os.path.join(guide_dir, guide_files[-1])) if guide_files else None
    guide_info = None

    if guide_data:
        # 有缓存 → 用缓存的详细指导内容，但温度和天气从实时数据更新
        idx = guide_data.get("农事气象指数", {})
        rt = weather_data.get("realtime", {}) if weather_data else {}
        guide_info = {
            "temperature": rt.get("temperature", idx.get("温度指数", "未知")),
            "weather": rt.get("weather", idx.get("天气状况", "未知")),
            "plant_guide": guide_data.get("种植养殖指导", {}).get("种植指导", [])[:2],
            "breed_guide": guide_data.get("种植养殖指导", {}).get("养殖指导", [])[:2],
            "disaster_advice": guide_data.get("防灾建议", [])[:2],
        }
    elif weather_data:
        # 无缓存但有天气数据 → 自动生成基础建议
        try:
            from scripts.crawler.tech_crawler import get_general_plant_guide, get_general_breed_guide, get_general_disaster_advice
            rt = weather_data.get("realtime", {})
            temp_str = rt.get("temperature", "15℃")
            temp_num = float(temp_str.replace("℃", ""))
            weather_cond = rt.get("weather", "晴")
            guide_info = {
                "temperature": temp_str,
                "weather": weather_cond,
                "plant_guide": get_general_plant_guide(city, temp_num, weather_cond)[:2],
                "breed_guide": get_general_breed_guide(city, temp_num, weather_cond)[:2],
                "disaster_advice": get_general_disaster_advice(city, temp_num, weather_cond)[:2],
                "source": "auto-generated",
            }
        except Exception:
            pass

    # 5. 数据源状态
    data_status = {
        "weather": {
            "status": "✅ 已获取" if weather_data else "⏳ 未获取",
            "time": weather_data.get("update_time", "-") if weather_data else "-"
        },
        "warning": {
            "status": "✅ 已获取" if warning_data else "⏳ 未获取",
            "time": warning_data.get("update_time", "-") if warning_data else "-"
        },
        "policy": {
            "status": f"✅ {policy_count}条" if policy_count > 0 else "⏳ 未获取",
            "time": latest_policy["publish_time"] if latest_policy else "-"
        },
        "guide": {
            "status": "✅ 已获取" if guide_data else "⏳ 未获取",
            "time": guide_data.get("抓取时间", "-") if guide_data else "-"
        }
    }

    return jsonify({
        "code": 200,
        "data": {
            "city": city,
            "weather": weather_info,
            "warning": warning_info,
            "policy": {"count": policy_count, "latest": latest_policy},
            "guide": guide_info,
            "data_status": data_status
        }
    })


@app.route("/dashboard/weather-trend", methods=["GET"])
def dashboard_weather_trend():
    """7天气温趋势数据（供 ECharts 折线图使用）"""
    city = request.args.get("city", "兰州")
    data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"

    # 用 _ensure_fresh_weather 确保数据是最新的
    weather_data = _ensure_fresh_weather(city, data_dir)

    # 如果天气数据不够7天，直接调 Open-Meteo（确保图表完整）
    if not weather_data or len(weather_data.get("7d_forecast", [])) < 7:
        try:
            from scripts.crawler.openmeteo_forecast import fetch_7day_forecast
            om = fetch_7day_forecast(city)
            if om and len(om["dates"]) >= 7:
                dates = [d[-5:] for d in om["dates"]]
                highs = om["highs"]
                lows = om["lows"]
                weathers = om["weathers"]
                return jsonify({
                    "code": 200,
                    "data": {
                        "city": city,
                        "dates": dates,
                        "highs": highs,
                        "lows": lows,
                        "weathers": weathers,
                        "current_weather": om["weathers"][0],
                        "current_temp": f"{om['highs'][0]}℃"
                    }
                })
        except Exception as e:
            print(f"⚠️ 天气趋势获取失败: {e}")
            pass

    if not weather_data:
        return jsonify({"code": 404, "msg": f"{city}暂无天气数据", "data": None})

    forecast = weather_data.get("7d_forecast", [])
    dates = []
    highs = []
    lows = []
    weathers = []

    for day in forecast:
        dates.append(day.get("date", "")[-5:])  # 只取 MM-DD
        # 解析温度范围 "22~35℃"
        temp_range = day.get("temp_range", "0~0℃")
        try:
            parts = temp_range.replace("℃", "").split("~")
            lows.append(int(parts[0]))
            highs.append(int(parts[1]))
        except:
            lows.append(0)
            highs.append(0)
        weathers.append(day.get("weather_day", "未知"))

    return jsonify({
        "code": 200,
        "data": {
            "city": city,
            "dates": dates,
            "highs": highs,
            "lows": lows,
            "weathers": weathers,
            "current_weather": weather_data.get("realtime", {}).get("weather", "未知"),
            "current_temp": weather_data.get("realtime", {}).get("temperature", "未知")
        }
    })


@app.route("/dashboard/warning-stats", methods=["GET"])
def dashboard_warning_stats():
    """预警统计数据"""
    city = request.args.get("city", "兰州")
    data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
    warning_file = get_latest_cached_file(data_dir, f"warning_{city}")
    warning_data = read_json_cache(warning_file) if warning_file else None

    if not warning_data or not warning_data.get("warning_type"):
        return jsonify({"code": 200, "data": {"has_warning": False, "msg": f"{city}当前无气象预警"}})

    return jsonify({
        "code": 200,
        "data": {
            "has_warning": True,
            "city": city,
            "warning_type": warning_data["warning_type"],
            "warning_level": warning_data["warning_level"],
            "publish_time": warning_data["publish_time"],
            "valid_time": warning_data["valid_time"],
            "defense_guide": warning_data.get("defense_guide", ""),
            "level_color": {
                "红色": "#e74c3c",
                "橙色": "#e67e22",
                "黄色": "#f1c40f",
                "蓝色": "#3498db"
            }.get(warning_data.get("warning_level", ""), "#95a5a6")
        }
    })


@app.route("/dashboard/policy-summary", methods=["GET"])
def dashboard_policy_summary():
    """政策变更摘要"""
    data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
    policy_dir = os.path.join(data_dir, "agri_policies")
    if not os.path.exists(policy_dir):
        return jsonify({"code": 200, "data": {"count": 0, "msg": "暂无政策数据"}})

    files = sorted([f for f in os.listdir(policy_dir) if f.endswith(".json")])
    policies = []
    for f in files:
        data = read_json_cache(os.path.join(policy_dir, f))
        if data:
            policies.append({
                "title": data.get("title", ""),
                "publish_time": data.get("publish_time", ""),
                "doc_no": data.get("doc_no", ""),
                "publish_unit": data.get("publish_unit", ""),
                "diff": data.get("diff_analysis", None)
            })

    return jsonify({
        "code": 200,
        "data": {
            "count": len(policies),
            "policies": policies
        }
    })


@app.route("/dashboard/agri-tips", methods=["GET"])
def dashboard_agri_tips():
    """今日农事建议"""
    city = request.args.get("city", "兰州")
    data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"

    # 从农事指导中提取
    guide_dir = os.path.join(data_dir, "nongshi_guide")
    guide_files = []
    if os.path.exists(guide_dir):
        guide_files = sorted([f for f in os.listdir(guide_dir)
                              if f.startswith(f"农事指导_{city}") and f.endswith(".json")])
    guide_data = read_json_cache(os.path.join(guide_dir, guide_files[-1])) if guide_files else None

    if guide_data:
        return jsonify({
            "code": 200,
            "data": {
                "city": city,
                "weather_index": guide_data.get("农事气象指数", {}),
                "plant_guide": guide_data.get("种植养殖指导", {}).get("种植指导", []),
                "breed_guide": guide_data.get("种植养殖指导", {}).get("养殖指导", []),
                "disaster_advice": guide_data.get("防灾建议", [])
            }
        })

    # 如果没有农事指导数据，尝试从天气数据生成基础建议
    weather_data = _ensure_fresh_weather(city, data_dir)
    if weather_data:
        weather_type = weather_data.get("realtime", {}).get("weather", "晴")
        tip = WEATHER_AGRI_TIPS.get(weather_type, f"今日{weather_type}，请合理安排农事活动。")
        return jsonify({
            "code": 200,
            "data": {
                "city": city,
                "simple_tip": tip,
                "weather": weather_type,
                "temperature": weather_data.get("realtime", {}).get("temperature", "未知")
            }
        })

    return jsonify({"code": 404, "msg": f"{city}暂无数据，请先抓取", "data": None})


# ========== 轻量级 7 天天气 API（直接调 Open-Meteo，无需爬取） ==========

@app.route("/api/weather-7day", methods=["GET"])
def api_weather_7day():
    """即查即用：直接返回 Open-Meteo 7 天预报（同时写入缓存供其他模块复用）"""
    city = request.args.get("city", "兰州")
    try:
        from scripts.crawler.openmeteo_forecast import fetch_7day_forecast, wmo_to_chinese
        om = fetch_7day_forecast(city)
        if not om:
            return jsonify({"code": 404, "msg": f"无法获取{city}天气数据", "data": None})

        # 组装为看板友好的格式（使用实时温度，非预报高温）
        current_weather = wmo_to_chinese(om.get("current_weather_code", 0), om.get("current_is_day", 1))
        raw_temp = om.get("current_temp", om["highs"][0])
        current_temp = f"{raw_temp}℃"
        result = {
            "city": city,
            "current_weather": current_weather,
            "current_temp": current_temp,
            "dates": om["dates"],
            "highs": om["highs"],
            "lows": om["lows"],
            "weathers": om["weathers"],
            "precipitations": om["precipitations"],
        }

        # 写入缓存，确保决策引擎等后续读到同一份数据
        try:
            data_dir = DATA_CACHE_DIR if os.path.exists(DATA_CACHE_DIR) else "./data"
            today_str = datetime.now().strftime("%Y%m%d")
            cache_weather = {
                "city": city,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "update_time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                "realtime": {
                    "weather": current_weather,
                    "temperature": current_temp,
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
            cache_file = os.path.join(data_dir, f"weather_{city}_{today_str}.json")
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(cache_weather, f, ensure_ascii=False, indent=2)
        except Exception as e:
            pass  # 缓存写入失败不影响主流程

        return jsonify({"code": 200, "data": result})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e), "data": None})


# ========== 智能决策 API ==========

@app.route("/decision/plan", methods=["GET"])
def decision_plan():
    """智能决策：生成多套可量化对比的农事方案"""
    city = request.args.get("city", "兰州")
    try:
        # 优先使用 LLM 引擎（本地 deepseek），失败则回退算法引擎
        try:
            from scripts.llm_decision import generate_decision as llm_decision
            result = llm_decision(city)
        except Exception:
            from scripts.decision_engine import generate_decision
            result = generate_decision(city)
        return jsonify({"code": 200, "data": result})
    except Exception as e:
        return jsonify({"code": 500, "msg": f"决策生成失败：{str(e)}", "data": None})


# ========== 调度器 API ==========

@app.route("/api/scheduler/status", methods=["GET"])
def api_scheduler_status():
    from scripts.scheduler import get_current_solar_term
    _jobs = [
        {"id": "0600", "name": "每日数据抓取", "next_run": "06:00"},
        {"id": "0630", "name": "每日海报生成", "next_run": "06:30"},
        {"id": "0700", "name": "每日微信推送", "next_run": "07:00"},
        {"id": "0800", "name": "每日节气检测", "next_run": "08:00"},
    ]
    return jsonify({"code": 200, "data": {"running": True, "jobs": _jobs, "solar_term": get_current_solar_term()}})



@app.route("/api/scheduler/debug", methods=["GET"])
def api_scheduler_debug():
    return {"code": 200, "message": "scheduler_route_works", "data": {"running": True}}
@app.route("/api/scheduler/run-crawl", methods=["POST"])
def api_scheduler_run_crawl():
    """手动触发爬取"""
    city = request.form.get("city", "兰州")
    try:
        from scripts.scheduler import daily_crawl
        daily_crawl([city])
        return jsonify({"code": 200, "msg": f"{city}爬取完成"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@app.route("/api/scheduler/run-poster", methods=["POST"])
def api_scheduler_run_poster():
    """手动触发海报生成"""
    city = request.form.get("city", "兰州")
    try:
        from scripts.scheduler import daily_poster
        daily_poster([city])
        return jsonify({"code": 200, "msg": f"{city}海报生成完成"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@app.route("/api/solar-term", methods=["GET"])
def api_solar_term():
    """当前节气信息"""
    try:
        from scripts.scheduler import get_current_solar_term
        return jsonify({"code": 200, "data": get_current_solar_term()})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e), "data": None})


# ========== 启动Web服务（通过 run.py 启动以附带调度器） ==========
if __name__ == '__main__':
    print("💡 建议通过 run.py 启动: python run.py")
    app.run(host="0.0.0.0", port=5000, debug=False)