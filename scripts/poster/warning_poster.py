#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
气象预警海报生成模块：适配高德地图预警爬虫数据
"""
import time
import os
import random
from PIL import ImageDraw
from datetime import datetime

# ========== 修复相对导入问题：绝对导入 + 容错 ==========
try:
    # 方式1：作为包内模块运行（main.py调用时）
    from scripts.poster.base_poster import BasePoster, FONT_LARGE, FONT_MEDIUM, FONT_SMALL
except ImportError:
    # 方式2：单独运行该文件（测试时）
    import sys

    # 将项目根目录加入Python路径
    sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    from scripts.poster.base_poster import BasePoster, FONT_LARGE, FONT_MEDIUM, FONT_SMALL

# 项目路径配置（和其他海报模块保持一致）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
WARNING_BG_DIR = os.path.join(TEMPLATE_DIR, "warning_bg")
# 新增：海报保存目录（统一指向项目根目录的posters文件夹）
POSTER_SAVE_DIR = os.path.join(BASE_DIR, "posters")
# 确保保存目录存在（不存在则自动创建）
os.makedirs(POSTER_SAVE_DIR, exist_ok=True)


def get_warning_bg():
    """
    从warning_bg目录选择预警专属背景图
    无匹配图则返回None（会使用base_poster的通用背景）
    """
    # 检查背景目录是否存在，不存在则创建
    os.makedirs(WARNING_BG_DIR, exist_ok=True)

    # 筛选目录下的图片文件
    all_bg = [f for f in os.listdir(WARNING_BG_DIR)
              if f.lower().endswith((".jpg", ".png", ".jpeg"))]

    if not all_bg:
        print(f"⚠️  预警背景目录无图片，将使用通用背景")
        return None

    # 随机选择一张背景图
    select_bg = random.choice(all_bg)
    bg_path = os.path.join(WARNING_BG_DIR, select_bg)
    print(f"✅ 选中预警专属背景图：{select_bg}")
    return bg_path


class WarningPoster(BasePoster):
    """气象预警海报生成类（解决导入失败的核心）"""

    def __init__(self):
        # 获取预警专属背景图（传给父类BasePoster）
        lower_bg_path = get_warning_bg()
        super().__init__(lower_bg_path=lower_bg_path)

    def create_warning_poster(self, warning_data, city="北京"):
        """
        生成预警海报
        :param warning_data: 高德预警爬虫返回的字典数据
        :param city: 城市名称
        :return: PIL.Image对象（失败返回None）
        """
        # 校验输入数据
        if not warning_data:
            print("❌ 无预警数据，无法生成预警海报")
            return None

        # 提取预警核心数据（适配你的爬虫返回格式）
        warn_type = warning_data.get("warning_type", "未知预警")
        warn_level = warning_data.get("warning_level", "未知等级")
        publish_time = warning_data.get("publish_time", "未知时间")
        valid_time = warning_data.get("valid_time", "未知时效")
        defense_guide = warning_data.get("defense_guide", "暂无防御指南")

        # 重新初始化画布和绘图对象（避免背景图失效）
        self.image = self._create_poster_canvas()
        self.draw = ImageDraw.Draw(self.image)

        # 海报文字排版（居中对齐，预警用醒目红色系）
        center_x = 540  # 1080宽度的水平中心

        # 1. 主标题（醒目红色）
        self.draw_text(
            text=f"【{city}气象预警紧急通知】",
            pos=(center_x, 150),
            font=FONT_LARGE,
            color=(255, 0, 0),  # 纯红色
            max_width=900
        )

        # 2. 预警类型+等级（加深红色）
        level_color = {
            "红色": (255, 0, 0),
            "橙色": (255, 165, 0),
            "黄色": (255, 200, 0),
            "蓝色": (0, 100, 255),
            "未知等级": (180, 0, 0)
        }.get(warn_level, (180, 0, 0))

        self.draw_text(
            text=f"预警类型：{warn_type} | 预警等级：{warn_level}",
            pos=(center_x, 250),
            font=FONT_MEDIUM,
            color=level_color,
            max_width=900
        )

        # 3. 发布时间
        self.draw_text(
            text=f"发布时间：{publish_time}",
            pos=(center_x, 350),
            font=FONT_MEDIUM,
            color=(180, 0, 0),
            max_width=900
        )

        # 4. 有效时间
        self.draw_text(
            text=f"有效时间：{valid_time}",
            pos=(center_x, 430),
            font=FONT_MEDIUM,
            color=(180, 0, 0),
            max_width=900
        )

        # 5. 防御指南（核心内容，多行显示）
        self.draw_text(
            text=f"防御指南：{defense_guide}",
            pos=(center_x, 530),
            font=FONT_MEDIUM,
            color=(34, 34, 34),  # 深灰色
            max_width=900
        )

        # 6. 底部提示
        self.draw_text(
            text="请密切关注天气变化，做好防范措施 | 数据来源：高德地图",
            pos=(center_x, 700),
            font=FONT_SMALL,
            color=(80, 80, 80),
            max_width=900
        )

        # 核心修改：返回PIL Image对象（不再仅返回保存路径）
        return self.image

    def save_warning_poster(self, warning_data, city="北京"):
        """
        生成并保存预警海报（新增核心方法）
        :param warning_data: 预警数据字典
        :param city: 城市名称
        :return: 保存的文件路径 | None
        """
        # 先生成海报图片对象
        image = self.create_warning_poster(warning_data, city)
        if not image:
            print("❌ 预警海报生成失败，无法保存")
            return None

        # 生成带时间戳的文件名（格式：城市_预警海报_预警类型_时间戳.jpg）
        warn_type = warning_data.get("warning_type", "未知预警")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = f"{city}_预警海报_{warn_type}_{timestamp}.jpg"
        file_path = os.path.join(POSTER_SAVE_DIR, file_name)

        # 保存海报到指定目录（高质量保存，保证清晰度）
        try:
            image.save(file_path, quality=95)
            print(f"✅ 预警海报已保存至：{file_path}")
            return file_path
        except Exception as e:
            print(f"❌ 保存预警海报失败：{e}")
            return None


# 本地测试（直接运行该文件）
if __name__ == '__main__':
    # 模拟高德预警爬虫返回的数据
    test_warning_data = {
        "city": "兰州",
        "warning_type": "大风",
        "warning_level": "黄色",
        "publish_time": "2026-02-09 14:00:00",
        "valid_time": "2026-02-09 14:00至20:00",
        "defense_guide": "1.关好门窗，加固围板、棚架、广告牌等易被风吹动的搭建物；2.行人尽量少骑自行车，刮风时不要在广告牌、临时搭建物等下面逗留；3.相关部门做好防风准备工作。",
        "update_time": "2026-02-09 14:05:00"
    }

    # 生成并保存测试海报（调用新增的save方法）
    poster = WarningPoster()
    save_path = poster.save_warning_poster(test_warning_data, "兰州")
    if save_path:
        print(f"\n📌 测试预警海报已保存至：{os.path.abspath(save_path)}")