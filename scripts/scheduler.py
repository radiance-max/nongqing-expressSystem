#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农讯智绘 · 自动化调度系统
基于 APScheduler 实现：
  1. 每日定时抓取气象、政策数据
  2. 定时生成每日农事海报
  3. 微信自动推送
  4. 二十四节气农事提醒
"""
import os
import sys
import json
import logging
from datetime import datetime, date

# 确保项目根目录在路径中
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import DATA_CACHE_DIR

# ======================== 二十四节气 ========================

# 节气名称与农事建议（按时间顺序）
SOLAR_TERMS = [
    {
        "name": "立春",
        "month": 2, "day": 4,
        "advice": "立春一年端，春耕早筹划。做好春播准备，检修农机具，备足种子化肥。",
        "tips": ["大棚蔬菜加强通风降湿", "果树修剪整枝", "准备春播物资"]
    },
    {
        "name": "雨水",
        "month": 2, "day": 19,
        "advice": "雨水时节，春灌保墒。冬小麦返青需水，及时浇灌返青水。",
        "tips": ["小麦追施返青肥", "油菜清沟排水", "注意倒春寒防范"]
    },
    {
        "name": "惊蛰",
        "month": 3, "day": 6,
        "advice": "惊蛰万物苏，病虫始萌动。加强病虫害监测，做好春播育苗。",
        "tips": ["水稻浸种催芽", "蔬菜育苗移栽", "全面开展春防"]
    },
    {
        "name": "春分",
        "month": 3, "day": 21,
        "advice": "春分昼夜平，春管正当时。加强麦田管理，适时追肥浇水。",
        "tips": ["小麦拔节肥水管理", "果树花期管理", "春播作物播种"]
    },
    {
        "name": "清明",
        "month": 4, "day": 5,
        "advice": "清明时节种瓜点豆。气温回升快，抓紧春播春种。",
        "tips": ["玉米花生播种", "茶叶采摘", "果树疏花疏果"]
    },
    {
        "name": "谷雨",
        "month": 4, "day": 20,
        "advice": "谷雨前后种瓜点豆。雨水增多，做好田间排涝准备。",
        "tips": ["水稻育秧管理", "棉花播种", "大棚作物防高温"]
    },
    {
        "name": "立夏",
        "month": 5, "day": 6,
        "advice": "立夏麦挑旗，农忙序幕起。加强夏收作物后期管理。",
        "tips": ["小麦灌浆期管理", "水稻移栽", "果园夏季修剪"]
    },
    {
        "name": "小满",
        "month": 5, "day": 21,
        "advice": "小满小满麦粒渐满。小麦灌浆关键期，防倒伏防干热风。",
        "tips": ["小麦防倒伏", "春玉米追肥", "蔬菜防高温"]
    },
    {
        "name": "芒种",
        "month": 6, "day": 6,
        "advice": "芒种忙忙种，抢收又抢种。夏收夏种双抢季节。",
        "tips": ["小麦及时收获", "水稻插秧", "夏玉米播种"]
    },
    {
        "name": "夏至",
        "month": 6, "day": 21,
        "advice": "夏至已至，高温多雨。加强病虫害防治，做好防汛准备。",
        "tips": ["水稻分蘖期管理", "果园抗旱", "设施农业遮阳降温"]
    },
    {
        "name": "小暑",
        "month": 7, "day": 7,
        "advice": "小暑温风至，田间管理忙。加强秋收作物水肥管理。",
        "tips": ["水稻拔节孕穗", "玉米授粉期管理", "高温季节防疫病"]
    },
    {
        "name": "大暑",
        "month": 7, "day": 23,
        "advice": "大暑炎热极，防暑又防汛。做好抗旱排涝两手准备。",
        "tips": ["灌溉保墒防干旱", "台风暴雨防范", "畜禽防暑降温"]
    },
    {
        "name": "立秋",
        "month": 8, "day": 7,
        "advice": "立秋三场雨，夏衣高挂起。秋收作物进入产量形成关键期。",
        "tips": ["水稻灌浆期管理", "果树秋施基肥", "秋菜播种"]
    },
    {
        "name": "处暑",
        "month": 8, "day": 23,
        "advice": "处暑暑气止，秋收备战时。加强后期田间管理，适时收获。",
        "tips": ["晚稻水浆管理", "玉米适时收获", "果园防裂果"]
    },
    {
        "name": "白露",
        "month": 9, "day": 8,
        "advice": "白露秋风夜，一夜凉一夜。秋收作物陆续成熟，做好收获准备。",
        "tips": ["水稻黄熟期排水", "秋收机械检修", "冬种作物准备"]
    },
    {
        "name": "秋分",
        "month": 9, "day": 23,
        "advice": "秋分秋忙，颗粒归仓。全面展开秋收，适时播种冬小麦。",
        "tips": ["秋粮收获晾晒", "冬小麦播种", "果园采摘销售"]
    },
    {
        "name": "寒露",
        "month": 10, "day": 8,
        "advice": "寒露霜降晚秋忙，颗粒归仓莫慌张。秋收扫尾，秋种收尾。",
        "tips": ["晚稻收获", "油菜移栽", "设施农业保温准备"]
    },
    {
        "name": "霜降",
        "month": 10, "day": 23,
        "advice": "霜降杀百草，防冻要趁早。做好越冬作物防寒防冻准备。",
        "tips": ["大棚加固保温", "果树树干涂白", "露地蔬菜及时收获"]
    },
    {
        "name": "立冬",
        "month": 11, "day": 7,
        "advice": "立冬万物藏，农事不停歇。加强冬管，开展冬季农田建设。",
        "tips": ["冬小麦越冬管理", "冬季积肥", "农田水利修缮"]
    },
    {
        "name": "小雪",
        "month": 11, "day": 22,
        "advice": "小雪地封严，冬管正当时。做好越冬作物防寒、温室保温工作。",
        "tips": ["温室大棚保温", "果树冬季修剪", "养殖场保暖"]
    },
    {
        "name": "大雪",
        "month": 12, "day": 7,
        "advice": "大雪兆丰年，农闲人不闲。加强设施农业保温防雪。",
        "tips": ["清除大棚积雪", "加强畜禽保暖", "农田冬灌"]
    },
    {
        "name": "冬至",
        "month": 12, "day": 22,
        "advice": "冬至数九寒，农闲备耕忙。开展技术培训，做好来年规划。",
        "tips": ["越冬作物防冻", "农机具保养", "制定来年种植计划"]
    },
    {
        "name": "小寒",
        "month": 1, "day": 6,
        "advice": "小寒冰上走，温室保丰收。加强设施农业管理，保障蔬菜供应。",
        "tips": ["温室增温补光", "柑橘类防冻", "畜牧防寒保暖"]
    },
    {
        "name": "大寒",
        "month": 1, "day": 20,
        "advice": "大寒一年终，迎春备耕中。做好年终总结，规划春耕生产。",
        "tips": ["积造农家肥", "良种选购", "农机具检修"]
    },
]


def get_current_solar_term():
    """
    获取当前最近的节气
    返回: {"name": "立春", "advice": "...", "tips": [...]}
    """
    today = datetime.now()
    current_md = today.month * 100 + today.day

    # 按日期排序找最近的（包含当天 + 下一个）
    nearest = None
    nearest_diff = 999

    for st in SOLAR_TERMS:
        st_md = st["month"] * 100 + st["day"]
        # 计算日期差（跨年处理）
        diff = st_md - current_md
        if diff < -200:  # 下一年
            diff += 1200
        if 0 <= diff < nearest_diff:
            nearest_diff = diff
            nearest = st

    # 如果下一个比当前更近（即将到来），也提示
    next_term = None
    for i, st in enumerate(SOLAR_TERMS):
        if st["name"] == nearest["name"]:
            next_term = SOLAR_TERMS[(i + 1) % len(SOLAR_TERMS)]
            break

    return {
        "current": nearest,
        "next": next_term,
        "days_to_next": nearest_diff,
        "date": today.strftime("%Y-%m-%d"),
    }


# ======================== 预设城市列表 ========================
# 每天自动处理的城市
DEFAULT_CITIES = ["兰州", "北京", "上海", "广州", "长沙", "成都", "哈尔滨", "乌鲁木齐"]


# ======================== 调度任务函数 ========================

def daily_crawl(cities=None):
    """每日数据抓取任务"""
    if cities is None:
        cities = DEFAULT_CITIES

    from scripts.crawler.weather_crawler import fetch_seniverse_weather
    from scripts.crawler.warning_crawler import fetch_amap_warning
    from scripts.crawler.policy_crawler import main as fetch_policy

    print(f"\n{'='*50}")
    print(f"⏰ 【定时任务】开始每日数据抓取 ({datetime.now().strftime('%Y-%m-%d %H:%M')})")
    print(f"{'='*50}")

    # 1. 抓取政策（国家政策，只需一次）
    try:
        fetch_policy()
        print("✅ 政策数据已抓取")
    except Exception as e:
        print(f"❌ 政策抓取失败: {e}")

    # 2. 逐个城市抓取气象数据
    for city in cities:
        try:
            data = fetch_seniverse_weather(city)
            if data:
                fc = len(data.get("7d_forecast", []))
                rt = data.get("realtime", {})
                print(f"✅ {city}: {rt.get('weather','?')} {rt.get('temperature','?')} | {fc}天预报")
            else:
                print(f"⚠️ {city}: 天气数据为空（API可能限流）")
        except Exception as e:
            print(f"❌ {city}: 抓取异常 - {str(e)[:40]}")

        # 3. 抓取预警
        try:
            fetch_amap_warning(city)
        except Exception:
            pass

    print(f"✅ 每日数据抓取完成\n")
    return True


def daily_poster(cities=None):
    """每日海报生成任务"""
    if cities is None:
        cities = DEFAULT_CITIES

    from scripts.poster.weather_poster import WeatherPoster
    from scripts.poster.policy_poster import PolicyPoster
    from scripts.poster.tech_poster import TechPoster
    from scripts.crawler.weather_crawler import fetch_seniverse_weather

    # 本地辅助函数（避免 from web_app import ... 导致模块二次加载）
    def _get_latest_policy():
        pdir = os.path.join(PROJECT_ROOT, "data", "agri_policies")
        if not os.path.exists(pdir): return None
        files = sorted([f for f in os.listdir(pdir) if f.endswith(".json")])
        if not files: return None
        with open(os.path.join(pdir, files[-1]), "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_poster(img, city, ptype):
        static_dir = os.path.join(PROJECT_ROOT, "static", "posters")
        os.makedirs(static_dir, exist_ok=True)
        fname = f"{ptype}_{city}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        path = os.path.join(static_dir, fname)
        img.save(path, "PNG")
        return f"/static/posters/{fname}"

    print(f"\n{'='*50}")
    print(f"⏰ 【定时任务】开始每日海报生成 ({datetime.now().strftime('%Y-%m-%d %H:%M')})")
    print(f"{'='*50}")

    generated = []

    for city in cities:
        try:
            # 天气海报
            weather_data = fetch_seniverse_weather(city)
            if weather_data:
                weather_type = weather_data.get("realtime", {}).get("weather", "晴")
                poster = WeatherPoster(weather_type=weather_type)
                image = poster.create_weather_poster(weather_data, city)
                url = _save_poster(image, city, "weather")
                generated.append({"city": city, "type": "weather", "url": url})
                print(f"✅ {city} 天气海报已生成")

            # 政策海报（只有全国性质）
            if city == cities[0]:
                policy_data = _get_latest_policy()
                if policy_data:
                    poster = PolicyPoster()
                    image = poster.create_policy_poster(policy_data, "全国")
                    url = _save_poster(image, "全国", "policy")
                    generated.append({"city": "全国", "type": "policy", "url": url})
                    print(f"✅ 政策海报已生成")

            # 农事指导海报
            from scripts.crawler.tech_crawler import fetch_nqt_all_guide
            tech_data = fetch_nqt_all_guide(city)
            if tech_data:
                poster = TechPoster()
                image = poster.create_tech_poster(tech_data, city)
                url = _save_poster(image, city, "tech")
                generated.append({"city": city, "type": "tech", "url": url})
                print(f"✅ {city} 指导海报已生成")
        except Exception as e:
            print(f"⚠️ {city} 海报生成异常: {str(e)[:40]}")

    print(f"✅ 每日海报生成完成（共{len(generated)}张）\n")
    return generated


def daily_wechat_push(cities=None):
    """每日微信自动推送"""
    if cities is None:
        cities = DEFAULT_CITIES

    try:
        from wechat_api import get_access_token, upload_poster_to_wechat, create_news_material, send_preview

        token = get_access_token()
        if not token:
            print("❌ 微信推送失败：无法获取Access Token")
            return False

        # 遍历城市推送
        for city in cities[:3]:  # 每日推送前3个城市（避免频率限制）
            # 查找最新的海报
            poster_dir = "static/posters"
            if not os.path.exists(poster_dir):
                continue

            posters = sorted([f for f in os.listdir(poster_dir)
                              if f.endswith(".png") and city in f and "weather" in f])
            if not posters:
                continue

            latest_poster = posters[-1]
            media_id = upload_poster_to_wechat(latest_poster)
            if media_id:
                print(f"✅ {city} 海报已上传微信 (media_id: {media_id[:10]}...)")
                try:
                    # 创建图文素材并预览发送
                    from wechat_api import WECHAT_APPID
                    send_preview(token, WECHAT_APPID, media_id)
                    print(f"✅ {city} 已推送至微信预览")
                except Exception as e:
                    print(f"⚠️ {city} 推送异常: {e}")
            else:
                print(f"⚠️ {city} 海报上传微信失败")

        print(f"✅ 微信推送完成\n")
        return True

    except ImportError as e:
        print(f"ℹ️ 微信模块未配置，跳过推送: {e}")
        return False
    except Exception as e:
        print(f"❌ 微信推送异常: {e}")
        return False


def daily_solar_term_check():
    """每日节气检测与提醒"""
    term_info = get_current_solar_term()
    term = term_info["current"]

    if term:
        print(f"\n📅 【节气提醒】今日节气: {term['name']}")
        print(f"  → {term['advice'][:40]}...")

        # 如果距离节气 <= 3天，输出提醒
        if term_info["days_to_next"] <= 3:
            print(f"  ⏰ {term['name']}将至（{term_info['days_to_next']}天后），请提前准备：")
            for tip in term["tips"]:
                print(f"    · {tip}")

        return term_info
    return None


# ======================== 调度器管理 ========================

class SchedulerManager:
    """调度器管理器"""

    def __init__(self):
        self.scheduler = None
        self.running = False

    def start(self, app=None):
        """启动调度器"""
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            from apscheduler.triggers.cron import CronTrigger

            self.scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
            self.running = True

            # === 任务1: 每日6:00 数据爬取 ===
            self.scheduler.add_job(
                daily_crawl,
                CronTrigger(hour=6, minute=0, timezone="Asia/Shanghai"),
                id="daily_crawl",
                name="每日数据抓取",
                replace_existing=True,
            )

            # === 任务2: 每日6:30 海报生成 ===
            self.scheduler.add_job(
                daily_poster,
                CronTrigger(hour=6, minute=30, timezone="Asia/Shanghai"),
                id="daily_poster",
                name="每日海报生成",
                replace_existing=True,
            )

            # === 任务3: 每日7:00 微信推送 ===
            self.scheduler.add_job(
                daily_wechat_push,
                CronTrigger(hour=7, minute=0, timezone="Asia/Shanghai"),
                id="daily_wechat",
                name="每日微信推送",
                replace_existing=True,
            )

            # === 任务4: 每日8:00 节气检测 ===
            self.scheduler.add_job(
                daily_solar_term_check,
                CronTrigger(hour=8, minute=0, timezone="Asia/Shanghai"),
                id="daily_solar_term",
                name="每日节气检测",
                replace_existing=True,
            )

            # 启动时立即执行一次节气检测
            daily_solar_term_check()

            self.scheduler.start()
            print(f"✅ 调度器已启动（Asia/Shanghai）")
            print(f"  · 06:00 → 每日数据抓取")
            print(f"  · 06:30 → 每日海报生成")
            print(f"  · 07:00 → 每日微信推送")
            print(f"  · 08:00 → 每日节气检测")
            return True

        except Exception as e:
            print(f"❌ 调度器启动失败: {e}")
            self.running = False
            return False

    def stop(self):
        """停止调度器"""
        if self.scheduler:
            self.scheduler.shutdown(wait=False)
            self.running = False
            print("⏹ 调度器已停止")

    def get_jobs(self):
        """获取所有任务状态"""
        if not self.scheduler:
            return []
        jobs = []
        for job in self.scheduler.get_jobs():
            next_run = job.next_run_time.strftime("%Y-%m-%d %H:%M") if job.next_run_time else "无"
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run": next_run,
            })
        return jobs

    def get_solar_term(self):
        """获取当前节气信息（供前端API调用）"""
        return get_current_solar_term()


# 全局调度器实例
scheduler_manager = SchedulerManager()


# ======================== 快捷函数 ========================

def run_once_crawl(city="兰州"):
    """手动触发一次单城市爬取"""
    print(f"🔄 手动触发: {city} 数据爬取")
    return daily_crawl([city])


def run_once_poster(city="兰州"):
    """手动触发一次单城市海报生成"""
    return daily_poster([city])


# ======================== 测试 ========================
if __name__ == "__main__":
    # 测试节气
    term = get_current_solar_term()
    print(f"当前节气: {term['current']['name']}")
    print(f"建议: {term['current']['advice']}")
    print(f"距离下一个节气: {term['days_to_next']}天")

    # 测试启动调度器
    sched = SchedulerManager()
    sched.start()

    # 运行3秒后停止
    import time
    time.sleep(3)
    jobs = sched.get_jobs()
    print(f"\n已注册任务: {len(jobs)}")
    for j in jobs:
        print(f"  · {j['name']} → 下次执行: {j['next_run']}")
    sched.stop()
