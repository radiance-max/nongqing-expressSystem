#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Open-Meteo 天气接口集成
免费、无需 API Key，提供 7 天预报
用于补充心知天气免费版只有 3 天预报的不足
"""
import requests

# WMO 天气代码 → 中文描述
WMO_CODES = {
    0: "晴", 1: "晴", 2: "多云", 3: "阴",
    45: "雾", 48: "雾",
    51: "小雨", 53: "中雨", 55: "大雨",
    56: "冻雨", 57: "冻雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪",
    77: "雪",
    80: "阵雨", 81: "阵雨", 82: "阵雨",
    85: "阵雪", 86: "阵雪",
    95: "雷阵雨", 96: "雷阵雨", 99: "雷阵雨",
}

# 白天/夜间区分（18-6点为夜间）
WMO_CODES_NIGHT = {
    0: "晴", 1: "晴", 2: "多云", 3: "阴",
    45: "雾", 48: "雾",
    51: "小雨", 53: "中雨", 55: "大雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    71: "小雪", 73: "中雪", 75: "大雪",
    80: "阵雨", 81: "阵雨", 82: "阵雨",
    95: "雷阵雨", 96: "雷阵雨", 99: "雷阵雨",
}

# 天气 → 图标 emoji（看板展示用）
WEATHER_EMOJI = {
    "晴": "☀️", "多云": "⛅", "阴": "☁️",
    "雾": "🌫️", "小雨": "🌦️", "中雨": "🌧️", "大雨": "🌧️",
    "冻雨": "🌧️", "雪": "❄️", "小雪": "🌨️", "中雪": "🌨️", "大雪": "❄️",
    "阵雨": "🌦️", "阵雪": "🌨️", "雷阵雨": "⛈️",
}


def wmo_to_chinese(code, is_day=1):
    """WMO 天气码 → 中文"""
    mapping = WMO_CODES if is_day else WMO_CODES_NIGHT
    return mapping.get(code, "未知")


def geocode_city(city_name):
    """
    获取城市坐标：优先本地库，缺失时通过 Open-Meteo API 获取
    返回: (lat, lon, display_name) 或 None
    """
    # 1. 优先查本地坐标库（覆盖全部 362 个城市，无需 API 调用）
    try:
        from scripts.city_coords import CITY_COORDS
        if city_name in CITY_COORDS:
            lat, lon = CITY_COORDS[city_name]
            return lat, lon, city_name
    except ImportError:
        pass

    # 2. 本地无数据时通过 API 获取（兜底）
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {
        "name": city_name,
        "count": 1,
        "language": "zh",
        "format": "json"
    }
    try:
        r = requests.get(url, params=params, timeout=8)
        data = r.json()
        if data.get("results"):
            loc = data["results"][0]
            return loc["latitude"], loc["longitude"], loc.get("name", city_name)
    except Exception as e:
        print(f"⚠️ 地理编码失败 ({city_name}): {e}")
    return None


def fetch_7day_forecast(city_name):
    """
    获取城市 7 天预报
    返回: {"dates":[], "highs":[], "lows":[], "weathers":[], "precips":[]} 或 None
    """
    geo = geocode_city(city_name)
    if not geo:
        return None

    lat, lon, display = geo
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,weathercode,precipitation_sum",
        "current_weather": "true",
        "timezone": "Asia/Shanghai",
        "forecast_days": 7,
    }

    try:
        r = requests.get(url, params=params, timeout=10)
        data = r.json()
        daily = data.get("daily", {})
        if not daily or "time" not in daily:
            return None

        # 当前实时温度
        cw = data.get("current_weather", {})
        current_temp = round(cw["temperature"]) if cw.get("temperature") is not None else None

        result = {
            "dates": daily["time"],
            "highs": [round(t) for t in daily["temperature_2m_max"]],
            "lows": [round(t) for t in daily["temperature_2m_min"]],
            "weathers": [wmo_to_chinese(w) for w in daily["weathercode"]],
            "weather_codes": daily["weathercode"],
            "precipitations": daily.get("precipitation_sum", [0] * 7),
            "current_temp": current_temp,
            "current_weather_code": cw.get("weathercode"),
            "current_is_day": cw.get("is_day", 1),
        }
        return result

    except Exception as e:
        print(f"⚠️ 7天预报获取失败 ({city_name}): {e}")
    return None


def merge_forecast_into_weather(weather_data, city_name):
    """
    将 Open-Meteo 7 天预报合并到现有天气数据中
    替换 weather_data 中的 7d_forecast
    """
    if not weather_data:
        return weather_data

    om_data = fetch_7day_forecast(city_name)
    if not om_data:
        print(f"ℹ️ Open-Meteo 7天预报不可用，保留原有数据")
        return weather_data

    # 构建标准格式的预报数据
    forecast = []
    for i in range(len(om_data["dates"])):
        forecast.append({
            "date": om_data["dates"][i],
            "weather_day": om_data["weathers"][i],
            "weather_night": om_data["weathers"][i],
            "temp_range": f"{om_data['lows'][i]}~{om_data['highs'][i]}℃",
            "precipitation": om_data["precipitations"][i],
        })

    weather_data["7d_forecast"] = forecast
    weather_data["forecast_source"] = "Open-Meteo"

    # 如果 Seniverse 没有当前温度，用 Open-Meteo 的当前天气补充
    if "realtime" not in weather_data or not weather_data["realtime"].get("temperature"):
        cw = None
        try:
            geo = geocode_city(city_name)
            if geo:
                lat, lon, _ = geo
                url = "https://api.open-meteo.com/v1/forecast"
                params = {
                    "latitude": lat, "longitude": lon,
                    "current_weather": "true",
                    "timezone": "Asia/Shanghai",
                }
                r = requests.get(url, params=params, timeout=8)
                cw = r.json().get("current_weather")
        except:
            pass

        if cw:
            weather_data["realtime"] = {
                "weather": wmo_to_chinese(cw.get("weathercode", 0), cw.get("is_day", 1)),
                "temperature": f'{round(cw["temperature"])}℃',
                "weather_code": cw.get("weathercode", 0),
            }
            weather_data["update_time"] = cw.get("time", "")

    print(f"✅ 已合并 Open-Meteo 7天预报（{len(forecast)}天）")
    return weather_data


if __name__ == "__main__":
    # 测试
    for city in ["广州", "哈尔滨", "成都", "北京", "乌鲁木齐"]:
        fc = fetch_7day_forecast(city)
        if fc:
            print(f"\n📍 {city} 未来 7 天:")
            for i in range(7):
                print(f"  {fc['dates'][i]}  {fc['weathers'][i]}  {fc['lows'][i]}~{fc['highs'][i]}℃  🌧{fc['precipitations'][i]}mm")
        else:
            print(f"\n❌ {city}: 获取失败")
