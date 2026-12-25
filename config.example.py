# config.example.py - 农情快讯项目配置模板
# 使用方法：复制本文件为 config.py，填入自己申请到的密钥
#   copy config.example.py config.py      (Windows)
#   cp config.example.py config.py        (macOS / Linux)
# config.py 已被 .gitignore 忽略，不会进入版本库
import os
from dotenv import load_dotenv

# ====================== 1. 天气板块配置（心知天气 seniverse.com） ======================
# 心知天气API Key（必填）—— https://www.seniverse.com/ 注册后获取
SENIVERSE_API_KEY = "你的心知天气API Key"
# 心知天气接口基础URL（无需修改）
SENIVERSE_BASE_URL = "https://api.seniverse.com/v3/weather/"
# 心知天气默认参数（无需修改）
SENIVERSE_DEFAULT_PARAMS = {
    "language": "zh-Hans",  # 中文
    "unit": "c"             # 摄氏度
}

# ====================== 2. 预警板块配置（高德地图） ======================
# 高德Web服务API Key —— https://console.amap.com/dev/key/app 申请
AMAP_API_KEY = "你的高德API Key"
# 高德天气预警接口URL（无需修改）
AMAP_WARNING_URL = "https://restapi.amap.com/v3/weather/weatherInfo"

# ====================== 3. 通用配置 - 城市编码映射 ======================
# 城市名称 → 气象编码（可根据需要添加/修改）
# 编码查询：https://www.weather.com.cn/weather1d/101010100.shtml
CITY_CODE_MAP = {
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280101",
    "深圳": "101280601",
    "长沙": "101250101",
    "杭州": "101210101",
    "成都": "101270101",
    "重庆": "101040100"
}

# ====================== 4. 爬虫通用配置 ======================
# 爬虫请求头（模拟浏览器，避免反爬）
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.baidu.com/",
    "Accept-Language": "zh-CN,zh;q=0.9"
}
# 爬虫请求延时（秒），适度避免反爬
CRAWLER_SLEEP_TIME = 0.3
# 爬虫超时时间（秒）
CRAWLER_TIMEOUT = 10

# ====================== 5. 海报生成配置 ======================
# 海报保存根目录（无需修改，会自动创建）
POSTER_SAVE_DIR = "static/posters"
# 数据缓存目录（无需修改，会自动创建）
DATA_CACHE_DIR = "data"
# 海报模板目录（无需修改）
TEMPLATE_DIR = "templates"

# ====================== 6. 日志配置 ======================
# 日志保存路径
LOG_FILE_PATH = "logs/nongqing_express.log"
# 日志级别（DEBUG/INFO/WARNING/ERROR）
LOG_LEVEL = "INFO"

# ====================== 7. 微信公众号配置（测试号一键推送） ======================
# 微信测试号开发者ID，去 https://mp.weixin.qq.com/debug/cgi-bin/sandbox?t=sandbox/login 申请
WECHAT_APPID = "你的测试号APPID"
WECHAT_APPSECRET = "你的测试号AppSecret"
# 微信服务器配置校验Token（自定义，需和测试号后台填的一致）
WECHAT_TOKEN = "nongqing123"
# 推送目标用户OpenID列表（测试号后台用户列表里获取）
WECHAT_PUSH_USER_LIST = []

# 加载环境变量（避免硬编码密码）
load_dotenv()
