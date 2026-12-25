#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
农讯智绘 · 一键启动
"""
import os, sys, threading, time as _time
from datetime import datetime

project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 直接导入 web_app（它会创建 app）
from web_app import app

# ===== 后台调度器（纯线程，直接在此文件运行） =====
def _scheduler_loop(stop_event):
    from scripts.scheduler import daily_crawl, daily_poster, daily_wechat_push, daily_solar_term_check
    jobs = [
        (6, 0, daily_crawl, "每日数据抓取"),
        (6, 30, daily_poster, "每日海报生成"),
        (7, 0, daily_wechat_push, "每日微信推送"),
        (8, 0, daily_solar_term_check, "每日节气检测"),
    ]
    # 启动时执行一次节气检测
    try:
        daily_solar_term_check()
    except: pass
    while not stop_event.is_set():
        now = datetime.now()
        for h, m, fn, name in jobs:
            if h == now.hour and m == now.minute and now.second < 15:
                print(f"⏰ [{name}]")
                try: fn()
                except Exception as e: print(f"  ❌ {e}")
        _time.sleep(25)

stop = threading.Event()
t = threading.Thread(target=_scheduler_loop, args=(stop,), daemon=True)
t.start()
print("✅ 调度器已启动")
print("  · 06:00 → 每日数据抓取  · 06:30 → 每日海报生成")
print("  · 07:00 → 每日微信推送  · 08:00 → 每日节气检测")

# 写入文件标志（Windows Temp 目录，所有进程共享）
_flag_path = os.path.join(os.environ.get('TMP', 'C:/Temp'), '.nongqing_scheduler_flag')
with open(_flag_path, 'w') as _f:
    _f.write('1')
print(f"  → 标志文件: {_flag_path}")

# ===== 启动 Web =====
print(f"🚀 http://127.0.0.1:5000")

# ===== 可选：启动时测试微信推送（取消注释即可使用） =====
# try:
#     from wechat_api import send_text_msg, send_image_msg, upload_poster_to_wechat
#     from config import WECHAT_PUSH_USER_LIST
#     img_id = upload_poster_to_wechat("weather_poster.png")
#     if img_id and WECHAT_PUSH_USER_LIST:
#         for openid in WECHAT_PUSH_USER_LIST:
#             send_text_msg("【农讯智绘】系统已启动，今日农情推送测试", openid)
#             send_image_msg(img_id, openid)
#         print("✅ 启动推送完成")
# except Exception as e:
#     print(f"⚠️ 启动推送跳过: {e}")

app.run(host="0.0.0.0", port=5000, threaded=True, debug=False)
