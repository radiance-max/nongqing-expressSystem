import sys
import os

# 获取项目根目录（假设 test_warning.py 在 tests/ 下）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_ROOT)

# 现在就可以正常导入了
from scripts.poster.warning_poster import WarningPoster

# 测试数据
warning_data = {
    "title": "暴雨红色预警",
    "level": "红色预警",
    "time": "2026-02-06 12:00生效",
    "tip": "预计未来3小时将出现强降雨，农田需立即排水，暂停所有露天农事活动！"
}

# 生成预警海报
poster = WarningPoster()
poster_path = poster.create_warning_poster(warning_data, city="上海")
print(f"测试完成：海报已生成至 {poster_path}")