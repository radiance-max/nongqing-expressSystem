#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
天气爬虫模块：对接心知天气免费版API（seniverse.com）+ 数据入库
仅解析免费版返回的字段，避免缺失字段报错
新增：不同天气对应精准的农事活动建议
"""
import requests
import json
import time
import os
import sys
from datetime import datetime

# 强制将项目根目录加入Python搜索路径（绝对路径）
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
sys.path.insert(0, PROJECT_ROOT)

# ========== 导入项目配置 ==========
from config import (
    SENIVERSE_API_KEY,
    SENIVERSE_BASE_URL,
    SENIVERSE_DEFAULT_PARAMS,
    CRAWLER_SLEEP_TIME,
    CRAWLER_TIMEOUT,
    DATA_CACHE_DIR
)


def init_dir():
    """初始化数据缓存目录"""
    if not os.path.exists(DATA_CACHE_DIR):
        os.makedirs(DATA_CACHE_DIR)


# 核心新增：天气类型对应农事建议字典（可根据需求扩展）
WEATHER_AGRI_TIPS = {
    "晴": "今日日照充足，抓紧开展除草追肥和病虫害防治。{主粮}及时灌溉保墒，{经济}中耕培土防倒伏。建议早晚浇水避免高温伤根，露天晾晒正当时。",

    "多云": "云量适中光照柔和，适合{主粮}育苗移栽和田间整地。{经济}可追肥促生长，{果蔬}大棚适时揭膜通风。墒情正常按需灌溉即可。",

    "阴": "无暴晒适合{果蔬}移栽定植和{经济}嫁接等精细活。注意田间通风降湿防病害，及时摘除老叶病叶。暂停灌溉防沤根，加强病虫巡查。",

    "小雨": "墒情改善有利{主粮}补种移栽，{经济}可趁雨追肥吸收好。注意清沟防积水，{果蔬}暂停采摘。露天农药暂停喷施防冲刷，转做农具检修。",

    "中雨": "田间作业暂停，集中疏通排水沟渠降低地下水位。{主粮}注意排涝防渍，{经济}开沟排水防烂根。备好水泵，雨后松土透气防病害。",

    "大雨": "严禁露天作业！加固大棚围栏防倒伏，低洼地块提前挖排水沟。{经济}及时排水，{果蔬}抢收可上市部分。转移畜禽到安全地带。",

    "暴雨": "停止一切户外活动确保人员安全！防范农田内涝和山体滑坡。抢收已成熟{主粮}，转移畜禽到高地。灾后排涝消毒防疫，联系保险定损。",

    "雪": "大棚加盖保温膜防冻，{主粮}覆盖秸秆防寒。{经济}摇雪防压断，畜禽舍加厚垫料。清理大棚积雪防坍塌，储备饲料燃料度寒。",

    "雨夹雪": "气温低注意防冻，加固大棚骨架防积雪压塌。清理{主粮}田间积水防结冰伤根，{经济}覆盖秸秆保暖。畜禽增加能量饲料。",

    "雾": "暂停喷药防药害，大棚中午揭膜换气降湿防灰霉病。{果蔬}注意高湿诱发病害，暂停灌溉控湿。注意交通安全，建议10时后作业。",

    "小雪": "大棚双层覆膜保温，{主粮}秸秆覆盖防冻。趁冬剪清理{经济}病虫枝，{果蔬}施足越冬肥。检修农机具，制定来年种植计划。",

    "大雪": "大棚加固防压塌，露地{果蔬}抢收入库。畜禽舍增加供暖备足饲料。雪停后及时清雪排水，注意用电防火安全。",

    "雷阵雨": "暂停田间作业防雷击！雷前加固{主粮}支架防倒伏，畜禽归圈防惊吓。雨后及时排涝补施速效肥，检查电路损毁情况。",

    "大风": "暂停高空农事和高秆{主粮}作业。加固大棚和{经济}支柱防倒伏，畜禽归圈防风。暂停灌溉，严禁野外焚烧，风后检查设施损毁。",

    "浮尘/扬沙": "关闭大棚通风口防沙尘，露天作业暂停。叶面喷水冲洗{主粮}沙尘恢复光合，畜禽紧闭门窗。做好个人防护佩戴口罩护目镜。",
}

# 内存缓存：同一城市60秒内不再重复请求API
_weather_cache = {}
_WEATHER_CACHE_TTL = 60


def fetch_seniverse_weather(city="兰州"):
    """
    抓取心知天气免费版核心数据（仅解析实际返回的字段）+ 存入数据库
    """
    # 内存缓存检查：60秒内同一城市直接返回缓存
    now_ts = datetime.now().timestamp()
    if city in _weather_cache:
        cached_time, cached_data = _weather_cache[city]
        if now_ts - cached_time < _WEATHER_CACHE_TTL:
            print(f"✅ 使用天气缓存（{city}，{int(now_ts-cached_time)}秒前）")
            return cached_data

    init_dir()

    # 校验API Key
    if not SENIVERSE_API_KEY or SENIVERSE_API_KEY == "你的心知天气API Key":
        print("❌ 请先在config.py中填写心知天气API Key（公钥）！")
        return None

    # 1. 实时天气接口（免费版仅返回基础字段）
    realtime_url = f"{SENIVERSE_BASE_URL}now.json"
    realtime_params = {
        "key": SENIVERSE_API_KEY,
        "location": city,
        **SENIVERSE_DEFAULT_PARAMS
    }

    # 2. 7日预报接口（免费版字段简化）
    daily_url = f"{SENIVERSE_BASE_URL}daily.json"
    daily_params = {
        "key": SENIVERSE_API_KEY,
        "location": city,
        **SENIVERSE_DEFAULT_PARAMS,
        "start": 0,
        "days": 7
    }

    try:
        # 调用实时天气接口
        time.sleep(CRAWLER_SLEEP_TIME)
        realtime_res = requests.get(
            realtime_url,
            params=realtime_params,
            timeout=CRAWLER_TIMEOUT
        ).json()

        # 校验核心字段
        if "results" not in realtime_res or len(realtime_res["results"]) == 0:
            print(f"❌ 心知天气API返回异常：{realtime_res.get('status', '未知错误')}")
            return None

        # 调用7日预报接口
        time.sleep(CRAWLER_SLEEP_TIME)
        daily_res = requests.get(
            daily_url,
            params=daily_params,
            timeout=CRAWLER_TIMEOUT
        ).json()

        # ========== 仅解析免费版实际返回的字段 ==========
        realtime_data = realtime_res["results"][0]["now"]
        location_data = realtime_res["results"][0]["location"]

        # 基础天气数据（适配海报程序）
        weather_data = {
            # 基础信息
            "city": location_data["name"],  # 城市名
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "update_time": realtime_res["results"][0]["last_update"],
            # 实时天气（仅保留免费版有返回的字段）
            "realtime": {
                "weather": realtime_data["text"],  # 晴/雨/阴
                "temperature": f"{realtime_data['temperature']}℃",  # 实时气温
                "weather_code": realtime_data["code"]  # 天气编码（备用）
            },
            # 7日预报（仅解析免费版返回的字段）
            "7d_forecast": [],
            # 新增：标注数据来源，方便入库
            "data_source": "心知天气免费版API"
        }

        # 解析7日预报（兼容免费版字段）
        if "results" in daily_res and len(daily_res["results"]) > 0:
            for day in daily_res["results"][0].get("daily", []):
                weather_data["7d_forecast"].append({
                    "date": day.get("date", ""),
                    "weather_day": day.get("text_day", "未知"),
                    "weather_night": day.get("text_night", "未知"),
                    "temp_range": f"{day.get('low', '0')}~{day.get('high', '0')}℃"
                })

        # ========== 用 Open-Meteo 免费 API 补充 7 天预报（心知免费版仅 3 天） ==========
        try:
            from scripts.crawler.openmeteo_forecast import merge_forecast_into_weather
            weather_data = merge_forecast_into_weather(weather_data, city)
        except ImportError as e:
            print(f"⚠️ Open-Meteo 模块未加载: {e}")
        except Exception as e:
            print(f"⚠️ Open-Meteo 预报补充失败: {e}")

        # 本地缓存
        cache_file = os.path.join(
            DATA_CACHE_DIR,
            f"weather_{city}_{datetime.now().strftime('%Y%m%d')}.json"
        )
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(weather_data, f, ensure_ascii=False, indent=2)

        print(f"✅ 天气数据抓取成功（{city}）")
        print(f"📌 实时天气：{weather_data['realtime']['weather']} {weather_data['realtime']['temperature']}")
        _weather_cache[city] = (datetime.now().timestamp(), weather_data)
        return weather_data

    except requests.exceptions.Timeout:
        print("❌ 心知天气API调用超时")
    except requests.exceptions.ConnectionError:
        print("❌ 无法连接到心知天气服务器")
    except Exception as e:
        print(f"❌ 心知天气抓取异常：{str(e)[:60]}")
        try:
            print(f"API原始返回：{json.dumps(realtime_res, ensure_ascii=False, indent=2)[:200]}")
        except:
            pass

    # ===== 心知天气不可用时，用 Open-Meteo 兜底 =====
    print(f"⏳ 尝试用 Open-Meteo 获取 {city} 数据...")
    try:
        from scripts.crawler.openmeteo_forecast import fetch_7day_forecast, wmo_to_chinese
        om = fetch_7day_forecast(city)
        if om:
            weather_data = {
                "city": city,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "update_time": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                "realtime": {
                    "weather": om["weathers"][0],
                    "temperature": f"{om['highs'][0]}℃",
                    "weather_code": om["weather_codes"][0],
                },
                "7d_forecast": [
                    {
                        "date": om["dates"][i],
                        "weather_day": om["weathers"][i],
                        "weather_night": om["weathers"][i],
                        "temp_range": f"{om['lows'][i]}~{om['highs'][i]}℃",
                    }
                    for i in range(len(om["dates"]))
                ],
                "data_source": "Open-Meteo (fallback)",
            }

            # 保存缓存
            init_dir()
            cache_file = os.path.join(
                DATA_CACHE_DIR,
                f"weather_{city}_{datetime.now().strftime('%Y%m%d')}.json"
            )
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(weather_data, f, ensure_ascii=False, indent=2)

            print(f"✅ Open-Meteo 兜底成功（{city}）：{weather_data['realtime']['weather']} {weather_data['realtime']['temperature']}，预报{len(om['dates'])}天")
            _weather_cache[city] = (datetime.now().timestamp(), weather_data)
            return weather_data
    except Exception as e2:
        print(f"❌ Open-Meteo 也失败：{str(e2)[:60]}")

    print(f"❌ {city}天气数据获取完全失败")
    return None


def get_today_weather(city="兰州"):
    """
    快捷获取当日核心天气数据（供海报程序调用）
    核心修改：根据天气类型匹配精准的农事建议
    """
    weather_data = fetch_seniverse_weather(city)
    if not weather_data:
        return None

    # 获取当前天气类型
    current_weather = weather_data["realtime"]["weather"]
    # 匹配农事建议（无匹配则用兜底文案）
    agri_tip = WEATHER_AGRI_TIPS.get(
        current_weather,
        f"今日{current_weather}，建议根据实际墒情、作物生长情况合理安排农事活动；注意关注天气变化，提前做好防灾减灾准备。"
    )

    today_weather = {
        "city": weather_data["city"],
        "date": weather_data["date"].split(" ")[0],
        "weather": current_weather,
        "temperature": weather_data["realtime"]["temperature"],
        "agri_tip": agri_tip  # 替换为精准的农事建议
    }
    return today_weather


# 测试调用
if __name__ == '__main__':
    test_weather = get_today_weather("兰州")
    if test_weather:
        print("\n📌 当日核心天气数据（供海报使用）：")
        for key, value in test_weather.items():
            print(f"   {key}：{value}")