"""
测试修复后的爬虫 - 修正版
"""
import sys
import os
from pathlib import Path

# 获取项目根目录的绝对路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent  # tests的父目录就是项目根目录
SRC_DIR = PROJECT_ROOT / "src"

# 添加src目录到Python路径
sys.path.insert(0, str(SRC_DIR))

print(f"项目根目录: {PROJECT_ROOT}")
print(f"源代码目录: {SRC_DIR}")
print(f"Python路径: {sys.path}")

try:
    from crawlers.weather_crawler import WeatherCrawler
    print("✅ 成功导入WeatherCrawler")

    def test_weather_crawler():
        print("\n测试天气爬虫修复...")

        crawler = WeatherCrawler()

        # 测试获取天气数据
        print("尝试获取北京天气...")
        weather_data = crawler.get_city_weather("北京")

        if weather_data:
            print(f"✅ 成功获取 {len(weather_data)} 天天气数据")
            for day in weather_data:
                print(f"  {day['date']}: {day['weather']} {day['temperature']}")
        else:
            print("⚠️ 未获取到天气数据，可能是页面解析问题")
            print("这很正常，我们需要调试选择器")

    if __name__ == "__main__":
        test_weather_crawler()

except ImportError as e:
    print(f"❌ 导入失败: {e}")
    print("\n尝试列出src目录内容：")
    if SRC_DIR.exists():
        for item in SRC_DIR.iterdir():
            print(f"  {item.name}")
    else:
        print(f"目录不存在: {SRC_DIR}")