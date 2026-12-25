#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
预警爬虫模块：高德地图天气预警接口（免费、稳定）+ 数据入库
"""
import requests
import json
import time
import os
import sys
from datetime import datetime

## 强制将项目根目录加入Python搜索路径（绝对路径）
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
sys.path.insert(0, PROJECT_ROOT)

# ========== 导入项目配置 ==========
from config import (
    AMAP_API_KEY,
    AMAP_WARNING_URL,
    DATA_CACHE_DIR,
    CRAWLER_SLEEP_TIME,
    CRAWLER_TIMEOUT
)


def init_dir():
    """初始化数据缓存目录"""
    if not os.path.exists(DATA_CACHE_DIR):
        os.makedirs(DATA_CACHE_DIR)


def fetch_amap_warning(city="兰州"):
    """
    抓取高德地图气象预警数据 + 存入数据库
    :param city: 城市名称（如兰州）
    :return: 预警字典（无预警返回空字典）
    """
    init_dir()

    # 1. 校验API Key是否填写
    if not AMAP_API_KEY or AMAP_API_KEY == "你的高德API Key":
        print("❌ 请先在config.py中填写高德Web服务API Key！")
        return {}

    # 2. 高德城市编码（从全国行政区划数据库获取）
    try:
        from scripts.china_regions import get_adcode
        city_code = get_adcode(city)
        if not city_code:
            print(f"❌ 未找到{city}的城市编码，请检查城市名称")
            return {}
        print(f"📌 {city} adcode: {city_code}")
    except ImportError:
        # 兜底：使用旧版硬编码映射
        AMAP_CITY_CODE = {
            "兰州": "620100", "北京": "110000", "长沙": "430100",
            "上海": "310000", "广州": "440100", "深圳": "440300",
            "成都": "510100", "重庆": "500000", "杭州": "330100",
            "武汉": "420100", "西安": "610100", "南京": "320100",
            "哈尔滨": "230100", "长春": "220100", "沈阳": "210100"
        }
        city_code = AMAP_CITY_CODE.get(city)
        if not city_code:
            print(f"❌ 未找到{city}的城市编码")
            return {}

    # 3. 预警接口参数
    warning_params = {
        "key": AMAP_API_KEY,
        "city": city_code,
        "extensions": "all"  # 必须传all，才能获取预警信息
    }

    try:
        # 加延时避免触发频率限制
        time.sleep(CRAWLER_SLEEP_TIME)

        # 调用高德预警API
        res = requests.get(
            AMAP_WARNING_URL,
            params=warning_params,
            timeout=CRAWLER_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0"}
        ).json()

        # 4. 校验接口返回（高德用status=1表示成功）
        if res.get("status") != "1":
            print(f"❌ 高德API调用失败：{res.get('info', '未知错误')}")
            return {}

        # 5. 解析预警数据（无预警则返回空）
        forecasts = res.get("forecasts", [])
        if not forecasts or "warning" not in forecasts[0] or len(forecasts[0]["warning"]) == 0:
            print(f"ℹ️ {city} 当前无气象预警")
            return {}

        # 取最新的一条预警
        latest_warning = forecasts[0]["warning"][0]
        parsed_warning = {
            "city": city,
            "warning_type": latest_warning.get("type", "未知预警"),  # 暴雨/大风/寒潮
            "warning_level": latest_warning.get("level", "未知等级"),  # 蓝色/黄色/橙色/红色
            "publish_time": latest_warning.get("pubTime", "未知时间"),  # 发布时间
            "valid_time": latest_warning.get("validTime", "未知时效"),  # 有效时间
            "defense_guide": latest_warning.get("content", "暂无防御指南"),  # 官方防御建议
            "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "data_source": "高德地图天气预警API"  # 新增：标注数据来源，方便入库
        }

        # 6. 本地缓存预警数据（保留原有逻辑）
        cache_file = os.path.join(
            DATA_CACHE_DIR,
            f"warning_{city}_{datetime.now().strftime('%Y%m%d')}.json"
        )
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(parsed_warning, f, ensure_ascii=False, indent=2)

        print(f"✅ 抓取到{city}最新预警：{parsed_warning['warning_type']}（{parsed_warning['warning_level']}）")
        return parsed_warning

    except requests.exceptions.Timeout:
        print("❌ 高德API调用超时，请检查网络")
        return {}
    except Exception as e:
        print(f"❌ 预警抓取异常：{str(e)}")
        return {}


# 测试调用（直接运行该文件）
if __name__ == '__main__':
    test_warning = fetch_amap_warning("兰州")
    if test_warning:
        print("\n📌 兰州最新预警详情：")
        for key, value in test_warning.items():
            print(f"   {key}：{value}")