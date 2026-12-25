#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农情快讯项目主程序：集成所有爬虫模块，实事求是生成海报
适配：政策爬虫/农事指导爬虫/高德预警爬虫/心知天气爬虫
"""
import os
import json
from datetime import datetime

# ====================== 导入所有爬虫模块 ======================
# 天气爬虫（心知天气）
from scripts.crawler.weather_crawler import fetch_seniverse_weather, get_today_weather
# 政策爬虫
from scripts.crawler.policy_crawler import main as fetch_policy_data  # 政策爬虫主函数
# 农事指导爬虫（技术指导）
from scripts.crawler.tech_crawler import fetch_nqt_all_guide
# 预警爬虫（高德地图）
from scripts.crawler.warning_crawler import fetch_amap_warning

# ====================== 导入海报模块（修复导入逻辑） ======================
# 逐个导入，避免一个类失败导致全部禁用
POSTER_ENABLE = True
try:
    from scripts.poster.weather_poster import WeatherPoster
except ImportError as e:
    print(f"⚠️  天气海报模块导入失败：{e}")
    WeatherPoster = None
    POSTER_ENABLE = False

try:
    from scripts.poster.policy_poster import PolicyPoster
except ImportError as e:
    print(f"⚠️  政策海报模块导入失败：{e}")
    PolicyPoster = None
    POSTER_ENABLE = False

try:
    from scripts.poster.tech_poster import TechPoster
except ImportError as e:
    print(f"⚠️  技术海报模块导入失败：{e}")
    TechPoster = None
    POSTER_ENABLE = False

try:
    from scripts.poster.warning_poster import WarningPoster
except ImportError as e:
    print(f"⚠️  预警海报模块导入失败：{e}")
    WarningPoster = None
    POSTER_ENABLE = False

if not POSTER_ENABLE:
    print("⚠️  部分海报模块未实现，仅生成可用的海报")


# ====================== 辅助函数：保存数据 ======================
def save_weather_data(weather_data, data_dir="./data"):
    """保存天气数据（适配心知天气爬虫）"""
    if not os.path.exists(data_dir):
        os.makedirs(data_dir)
    cache_file = os.path.join(
        data_dir,
        f"weather_{datetime.now().strftime('%Y%m%d')}.json"
    )
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(weather_data, f, ensure_ascii=False, indent=2)
    print(f"💾 天气数据已保存至：{cache_file}")
    return cache_file  # 返回保存路径，方便后续读取


def get_latest_policy_data(policy_dir="./data/agri_policies"):
    """读取最新政策数据（适配政策海报字段要求）"""
    if not os.path.exists(policy_dir):
        return None
    policy_files = [f for f in os.listdir(policy_dir) if f.endswith(".json")]
    if not policy_files:
        return None
    latest_policy_file = sorted(policy_files)[-1]
    with open(os.path.join(policy_dir, latest_policy_file), "r", encoding="utf-8") as f:
        policy_data = json.load(f)
    # 适配政策海报的字段映射（核心修复）
    return {
        "title": policy_data.get("title", "最新农业政策"),
        "publish_time": policy_data.get("publish_time", policy_data.get("date", "未知时间")),  # 修正字段名：publish_time
        "diff_analysis": policy_data.get("diff_analysis", {"新增内容": []}),  # 补充政策差异字段
        "core": policy_data.get("content", policy_data.get("core", "政策核心内容"))
    }


# ====================== 主流程函数 ======================
def main(city_name="兰州", city_code="620100"):
    """
    主流程：抓取数据 → 按需生成海报
    :param city_name: 城市名称（如兰州）
    :param city_code: 高德城市编码（如兰州620100）
    """
    print("=" * 60)
    print("🚀 农情快讯项目 - 全自动化流程启动（实事求是版）")
    print(f"📍 目标城市：{city_name} | 城市编码：{city_code}")
    print("=" * 60)

    # 存储各环节数据路径/结果，方便后续生成海报
    weather_file_path = ""
    latest_policy_data = None
    tech_guide_data = None
    warning_info_data = None
    # 记录生成的海报路径
    generated_posters = []

    # ---------------------- 第一步：抓取天气数据（核心） ----------------------
    print("\n【第一步：抓取心知天气数据】")
    weather_raw_data = fetch_seniverse_weather(city=city_name)
    if not weather_raw_data:
        print("❌ 流程终止：未获取到天气数据")
        return

    # 保存天气原始数据并记录路径
    weather_file_path = save_weather_data(weather_raw_data)
    # 获取当日核心天气（供海报使用，已是真实数据）
    today_weather = get_today_weather(city=city_name)
    today_weather_type = today_weather["weather"]
    print(f"✅ 抓取到{city_name}今日天气：{today_weather_type} | {today_weather['temperature']}")

    # ---------------------- 第二步：生成并保存天气海报 ----------------------
    print("\n【第二步：生成天气海报（按真实天气匹配背景）】")
    if POSTER_ENABLE and WeatherPoster:
        try:
            # 直接使用真实的today_weather（无需读取文件，避免重复）
            weather_poster = WeatherPoster(weather_type=today_weather_type)
            # 核心修改：调用save方法而非create方法
            poster_path = weather_poster.save_weather_poster(today_weather, city_name)
            if poster_path:
                generated_posters.append(poster_path)
                print(f"✅ 天气海报生成并保存完成：{poster_path}")
            else:
                print(f"⚠️  天气海报生成失败")
        except Exception as e:
            print(f"⚠️  天气海报生成失败：{e}")
            # 打印详细报错，方便调试
            import traceback
            traceback.print_exc()
    else:
        print("\n【第二步：跳过天气海报生成（模块未导入）】")

    # ---------------------- 第三步：抓取政策数据 + 生成保存政策海报 ----------------------
    print("\n【第三步：抓取农业政策数据】")
    try:
        # 调用政策爬虫主函数（返回政策数据）
        fetch_policy_data()  # 政策爬虫内部已完成数据保存
        # 读取最新政策数据（适配政策海报字段）
        latest_policy_data = get_latest_policy_data()
        if latest_policy_data:
            print(f"✅ 抓取到最新政策：{latest_policy_data['title']}")

            # 生成并保存政策海报
            if POSTER_ENABLE and PolicyPoster:
                try:
                    policy_poster = PolicyPoster()
                    # 核心修改：调用save方法而非create方法
                    poster_path = policy_poster.save_policy_poster(latest_policy_data, city_name)
                    if poster_path:
                        generated_posters.append(poster_path)
                        print(f"✅ 政策海报生成并保存完成：{poster_path}")
                    else:
                        print(f"⚠️  政策海报生成失败")
                except Exception as e:
                    print(f"⚠️  政策海报生成失败：{e}")
                    import traceback
                    traceback.print_exc()
            else:
                print("ℹ️  政策海报模块未导入，跳过生成")
        else:
            print("ℹ️  政策目录为空，跳过政策海报生成")
    except Exception as e:
        print(f"⚠️  政策数据抓取失败：{e}，跳过政策海报生成")
        import traceback
        traceback.print_exc()

    # ---------------------- 第四步：抓取农事指导（技术） + 生成保存技术海报 ----------------------
    print("\n【第四步：抓取农事指导（技术）数据】")
    tech_guide_data = fetch_nqt_all_guide()  # 农事指导爬虫主函数（真实数据）
    if tech_guide_data:
        print(f"✅ 抓取到农事指导数据：包含{len(tech_guide_data.get('种植养殖指导', {}).get('种植指导', []))}条种植指导")

        # 生成并保存技术海报
        if POSTER_ENABLE and TechPoster:
            try:
                tech_poster = TechPoster()
                # 核心修改：调用save方法而非create方法
                poster_path = tech_poster.save_tech_poster(tech_guide_data, city_name)
                if poster_path:
                    generated_posters.append(poster_path)
                    print(f"✅ 技术海报生成并保存完成：{poster_path}")
                else:
                    print(f"⚠️  技术海报生成失败")
            except Exception as e:
                print(f"⚠️  技术海报生成失败：{e}")
                import traceback
                traceback.print_exc()
    else:
        print("ℹ️  未抓取到农事指导数据，跳过技术海报生成")

    # ---------------------- 第五步：抓取预警数据 + 生成保存预警海报 ----------------------
    print("\n【第五步：抓取高德地图气象预警数据】")
    warning_info_data = fetch_amap_warning(city=city_name)  # 真实预警数据
    if warning_info_data:
        print(f"✅ 抓取到{city_name}预警：{warning_info_data['warning_type']}（{warning_info_data['warning_level']}）")

        # 生成并保存预警海报
        if POSTER_ENABLE and WarningPoster:
            try:
                warning_poster = WarningPoster()
                # 核心修改：调用save方法而非create方法
                poster_path = warning_poster.save_warning_poster(warning_info_data, city_name)
                if poster_path:
                    generated_posters.append(poster_path)
                    print(f"✅ 预警海报生成并保存完成：{poster_path}")
                else:
                    print(f"⚠️  预警海报生成失败")
            except Exception as e:
                print(f"⚠️  预警海报生成失败：{e}")
                import traceback
                traceback.print_exc()
    else:
        print("ℹ️  未抓取到预警数据，跳过预警海报生成")

    # ---------------------- 流程总结 ----------------------
    print("\n" + "=" * 60)
    print("🎉 全流程执行完成！核心结果汇总：")
    print(f"📌 天气数据：✅ 已抓取（{today_weather_type}）")
    print(f"📌 政策数据：{'✅ 已抓取' if latest_policy_data else '❌ 未抓取'}")
    print(f"📌 农事指导：{'✅ 已抓取' if tech_guide_data else '❌ 未抓取'}")
    print(f"📌 预警数据：{'✅ 已抓取' if warning_info_data else '❌ 未抓取'}")

    # 海报生成结果细化
    poster_names = []
    for path in generated_posters:
        if "天气海报" in path:
            poster_names.append("天气海报")
        elif "政策海报" in path:
            poster_names.append("政策海报")
        elif "技术海报" in path:
            poster_names.append("技术海报")
        elif "预警海报" in path:
            poster_names.append("预警海报")

    if POSTER_ENABLE:
        print(f"📌 海报生成：✅ 已生成（{','.join(poster_names) if poster_names else '无可用海报'}）")
        if generated_posters:
            print(f"📌 海报保存路径：{os.path.abspath('posters')}")
    else:
        print(f"📌 海报生成：❌ 暂跳过（模块未实现）")
    print("=" * 60)


# ====================== 启动入口 ======================
if __name__ == '__main__':
    # 可修改城市参数：如 main(city_name="北京", city_code="110000")
    main(city_name="兰州", city_code="620100")