# quick_test.py - 修复版
import os
import sys

print("=" * 60)
print("快速项目测试 - 修复版")
print("=" * 60)

# 修正：获取项目根目录（tests的父目录）
current_file = os.path.abspath(__file__)  # tests/quick_test.py
tests_dir = os.path.dirname(current_file)  # tests目录
project_root = os.path.dirname(tests_dir)  # 项目根目录
src_dir = os.path.join(project_root, "src")  # src目录

print(f"当前文件: {current_file}")
print(f"tests目录: {tests_dir}")
print(f"项目根目录: {project_root}")
print(f"src目录: {src_dir}")

# 添加src目录到路径
sys.path.insert(0, src_dir)

# 检查关键文件是否存在
files_to_check = [
    ("src/__init__.py", os.path.join(project_root, "src", "__init__.py")),
    ("src/main.py", os.path.join(project_root, "src", "main.py")),
    ("src/crawlers/weather_crawler.py", os.path.join(project_root, "src", "crawlers", "weather_crawler.py")),
    ("src/crawlers/base_crawler.py", os.path.join(project_root, "src", "crawlers", "base_crawler.py")),
]

print("\n检查文件存在性:")
for display_path, full_path in files_to_check:
    exists = os.path.exists(full_path)
    status = "✅ 存在" if exists else "❌ 不存在"
    print(f"{display_path:40} {status}")
    if not exists:
        print(f"    实际路径: {full_path}")

# 其余代码保持不变...