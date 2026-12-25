# 🚜 农讯智绘 · 智慧农业信息服务平台

> 面向基层农业生产与农技推广场景的农情信息智能化服务平台  
> 多源农情监测 → AI 知识增强决策 → 可视化海报生成 → 多端精准推送  
> 🌐 **Web 端** + 📱 **微信小程序端** + 📢 **公众号推送**

---

## 📋 功能全景

| 模块 | 功能 | 状态 |
|------|------|:----:|
| 📊 **数据看板** | 天气概览、7 天预报图表、预警状态、政策摘要、农事指导 | ✅ |
| 🧠 **智能决策** | LLM + 知识图谱 + RAG 多引擎生成方案，TOPSIS 多目标优化排序 | ✅ |
| 📚 **知识库增强** | 作物知识 / 区域气候 / 节气农事 / 病虫害防治 三层知识注入 | ✅ |
| 🧩 **知识图谱** | NetworkX 实体关系图：作物→病害→防治→药剂 推理链 | ✅ |
| 🔍 **向量 RAG** | ChromaDB + bge-small-zh 语义检索，自然语言查询知识库 | ✅ |
| 📐 **多目标优化** | 7 维度加权评分 + TOPSIS 排序（成本/收益/风险/政策/复杂度/装备） | ✅ |
| 🔧 **装备评估** | 15 种农事操作 × 装备普及率打分 | ✅ |
| 🎨 **海报生成** | 天气海报、预警海报、政策海报、决策指导海报（1080×1920） | ✅ |
| ⏰ **自动调度** | 每日 06:00 爬取 → 06:30 海报 → 07:00 推送 → 08:00 节气 | ✅ |
| 📱 **微信小程序** | 4 个 Tab 页，与 Web 端共用 API | ✅ |
| 📢 **公众号推送** | 图文素材创建 + 预览推送 | ✅ |

---

## 🚀 快速启动

### 环境要求

- Python 3.9+
- Windows 10/11
- [Ollama](https://ollama.ai/) + deepseek-r1:1.5b（本地大模型，用于智能决策）

### 安装

```bash
# 1. 进入项目目录
cd D:/pycharm/PythonProject

# 2. 安装依赖
pip install -r requirements.txt

# 3. 安装 RAG / 知识图谱 附加依赖
pip install chromadb networkx sentence-transformers

# 4. 安装本地大模型（智能决策必需）
#    安装 Ollama: https://ollama.ai/ → 下载安装
ollama pull deepseek-r1:1.5b
```

### 启动 Web 端

```bash
# 一键启动（Web 服务 + 后台调度器 + 模型预热）
python run.py
```

浏览器打开 **http://127.0.0.1:5000**

> 如果只想启动 Web 服务：`python web_app.py`

---

## 🧠 智能决策架构（核心亮点）

```
用户请求 "长沙"
    ↓
┌─ 1. 知识检索层 ─────────────────────────────────────┐
│                                                       │
│  JSON 知识库 ──── 区域/作物/节气/病虫害 结构化数据      │
│       +                                               │
│  知识图谱 ────── 实体关系推理：水稻→分蘖期→稻瘟病      │
│       +                                               │
│  向量 RAG ─────── 语义搜索"长沙水稻病虫害" → 防治方案  │
│                                                       │
└─────────────────────── 三层知识注入 LLM Prompt ────────┘
    ↓
┌─ 2. 方案生成层 ──────────────────────────────────────┐
│                                                       │
│  LLM (deepseek-r1:1.5b) 根据知识 + 天气生成候选方案     │
│  返回 JSON: {plans: [...], recommendation: {...}}      │
│                                                       │
└───────────────────────────────────────────────────────┘
    ↓
┌─ 3. 优化决策层 ──────────────────────────────────────┐
│                                                       │
│  多目标优化引擎 (TOPSIS)                               │
│   ┌─────────────────────────────────────────────┐     │
│   │ 维度         权重     plan_a  plan_b  plan_c │     │
│   ├─────────────────────────────────────────────┤     │
│   │ 📈 经济效益   0.25     0.50    0.55    0.45 │     │
│   │ 💰 投入成本   0.20     0.18    0.00    1.00 │     │
│   │ 🌤 气象风险   0.15     1.00    1.00    1.00 │     │
│   │ 🐛 病虫害风险 0.10     0.00    0.00    0.00 │     │
│   │ 📋 政策匹配   0.10     0.30    0.30    0.30 │     │
│   │ 🎯 操作复杂度 0.10     0.85    0.85    1.00 │     │
│   │ 🔧 装备可执行 0.10     0.47    0.51    0.40 │     │
│   ├─────────────────────────────────────────────┤     │
│   │ TOPSIS 评分            0.82    1.00    0.00 │     │
│   └─────────────────────────────────────────────┘     │
│  → 推荐 plan_b（TOPSIS 得分最高）                      │
│                                                       │
└───────────────────────────────────────────────────────┘
    ↓
海报生成 → Web / 小程序 / 公众号
```

---

## 📚 知识库系统

### 三层架构

| 层级 | 技术 | 查询方式 | 数据量 |
|------|------|----------|--------|
| **1. 结构化 JSON** | 文件系统 + 缓存 | 精确键值匹配 | 7 个文件 / 50KB+ |
| **2. 知识图谱** | NetworkX DiGraph | 实体关系推理 | 230 实体 / 523 关系 |
| **3. 向量 RAG** | ChromaDB + bge-small-zh | 语义相似度搜索 | 117 条 / 512 维 |

### 知识库文件

```
scripts/knowledge_base/
├── crop_knowledge.json         作物知识（6种作物：玉米/水稻/小麦/油菜/马铃薯/蔬菜）
│   ├── 物候期（每个作物 4-6 个阶段）
│   ├── 病虫害（主要病害+虫害，含防治药剂）
│   ├── 水肥指导（基肥/追肥用量，灌溉方案）
│   └── 适宜区域
├── regional_knowledge.json     区域知识（7大农业区域）
│   ├── 气候特点 / 土壤特征 / 典型作物
│   ├── 主要风险因素 / 灌溉建议
│   └── 政策重点方向
├── seasonal_tips.json          节气农事（12个月）
│   ├── 节气名称 / 农谚
│   ├── 各作物当前阶段管理建议
│   ├── 畜牧 / 防灾提醒
│   └── 总体农事安排
├── city_crop_map.json          城市→作物映射（60+城市）
│   └── 城市 → {省份, 区域, 推荐作物}
├── province_region_map.json    省份→区域映射（34省份）
└── .rag_index/                 ChromaDB 向量索引（自动生成）
    └── chroma.sqlite3          持久化向量数据库
```

### 知识图谱实体关系

```
         ┌──────────┐
         │  西北地区 │ ←── 兰州位于
         └────┬─────┘
              │ has_crop
         ┌────┴─────┐
         │   玉米   │
         └────┬─────┘
       ┌──────┼──────────┐
       │      │          │
  susceptible  │      has_stage
   to          │          │
   ↓           │          ↓
┌──────┐   susceptible  ┌──────────────┐
│大斑病│←── to ────  │拔节-大喇叭口期│
└──┬───┘   (玉米螟)    └──────────────┘
   │          ↑
prevented     │ pest_of
   by         │
   ↓          │
┌────────┐  ┌──────┐
│苯醚甲环唑│  │玉米螟│
└────────┘  └──────┘
```

### 向量 RAG 查询示例

```
自然语言查询 → 语义匹配 → 返回相关知识

"长沙水稻当前有什么病虫害风险？"
  → 稻瘟病（阴雨高湿、偏施氮肥）→ 三环唑或稻瘟灵预防
  → 纹枯病（高温高湿、密植）→ 苯甲·丙环唑防治
  → 稻飞虱（分蘖-灌浆期）→ 吡蚜酮防治
```

---

## 📐 多目标优化算法

### 7 维度评分体系

| 维度 | 权重 | 评分方式 | 数据来源 |
|------|:----:|----------|----------|
| 📈 经济效益 | 0.25 | 保产率归一化（60%~130% → 0~1） | LLM 输出 |
| 💰 投入成本 | 0.20 | 成本归一化（越低分越高） | 操作成本累加 |
| 🌤 气象风险 | 0.15 | 低=1.0 / 中=0.5 / 高=0.0 | 实时天气 + 预报 |
| 🐛 病虫害风险 | 0.10 | 同气象风险 | 温度/湿度研判 |
| 📋 政策匹配度 | 0.10 | 有补贴+扩产方向=高分 | 最新政策文件 |
| 🎯 操作复杂度 | 0.10 | 操作数越少分越高 | 方案操作列表 |
| 🔧 装备可执行性 | 0.10 | 装备普及率加权平均 | 装备知识库 |

### TOPSIS 排序算法

1. 构建加权归一化决策矩阵
2. 确定正理想解（各维度最优值）和负理想解（各维度最差值）
3. 计算每个方案到正/负理想解的欧氏距离
4. 输出相对接近度（0~1），值越大越优

### 装备可执行性评估

15 种农事操作×装备数据库：

| 操作 | 可用装备 | 普及率 |
|------|----------|:------:|
| 灌溉 | 水泵/水管 · 滴灌系统 · 喷灌机 | 85%·35%·15% |
| 施肥 | 人工工具 · 施肥机 · 无人机 | 90%·40%·8% |
| 病虫害防治 | 手动喷雾器 · 电动喷雾器 · 无人机 | 88%·60%·12% |
| 除草 | 人工锄头 · 除草机 | 92%·30% |
| 松土 | 微耕机 · 拖拉机旋耕 | 50%·25% |

---

## 🌐 Web 端功能详解

### 🎠 平台封面

访问 `http://127.0.0.1:5000/` 进入精美封面页：
- 4 张背景图轮播 + 粒子动画 + 实时时钟
- 键盘 Enter/空格进入主平台

### 📊 数据看板

- 省份→城市级联选择器（覆盖 362 个地级市）
- 4 张统计卡片：天气、预警、政策、农事指导
- 7 天气温趋势图（ECharts）
- 数据源状态实时显示

### 🧠 智能决策 Tab

- **方案卡片**：成本/保产率/风险/时间线/优劣势
- **7 维度对比表**：成本·保产率·气象风险·病虫风险·政策匹配·复杂度·装备
- **TOPSIS 推荐**：算法自动选出最优方案+解释理由
- **装备评估**：每项操作的装备普及率说明

### 🎨 海报生成

4 种手机竖版海报（1080×1920），含天气/预警/政策/决策指导。

---

## 📱 微信小程序端

### 项目结构

```
miniprogram/
├── app.js                   # 全局逻辑 + API 地址
├── app.json                 # 4 个 Tab 页配置
├── utils/api.js             # 后端 API 封装
└── pages/
    ├── index/               # 首页数据看板
    ├── weather/             # 7 天预报
    ├── decision/            # 智能决策
    └── poster/              # 海报生成预览
```

### 运行步骤

1. 修改 `miniprogram/app.js` 中 `API_BASE` 为电脑局域网 IP
2. 微信开发者工具导入 `miniprogram/` 目录
3. 勾选「不校验合法域名」→ 编译

---

## 🔌 API 接口

### 智能决策

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/decision/plan?city=兰州` | **多方案决策**（含优化评分+装备评估） |
| GET | `/api/solar-term` | 当前节气信息 |

**决策接口返回结构**：
```json
{
  "code": 200,
  "data": {
    "plans": [
      {
        "id": "plan_a",
        "name": "玉米抽雄期优化建议",
        "strategy": "加强水肥管理，防治玉米螟",
        "operations": [{"name": "灌溉", "desc": "...", "cost": 60}, ...],
        "cost_estimate": {"total": 630, "unit": "元/亩"},
        "risk_assessment": {"weather_risk": "低", "pest_risk": "高", ...},
        "expected_benefit": {"yield_rate": "85%-95%", ...},
        "optimization": {                            // ← 优化评分
          "weighted_total": 0.624,
          "topsis_score": 0.82,
          "dimension_scores": {"cost": 0.18, ...}
        },
        "equipment_feasibility": {                   // ← 装备评估
          "score": 0.47,
          "details": [
            {"operation": "灌溉", "score": 0.46, "note": "可用水泵/水管（普及率85%）"}
          ]
        },
        "pros": ["...", "..."],
        "cons": ["...", "..."]
      }
    ],
    "comparison": {
      "rows": [
        {"dimension": "💰 投入成本(元/亩)", "values": {"plan_a": "630元", ...}, "unit": "越低越优"},
        {"dimension": "📈 预期保产率", ...},
        {"dimension": "🌤 气象风险", ...},
        {"dimension": "🐛 病虫害风险", ...},
        {"dimension": "📋 政策匹配度", ...},
        {"dimension": "🎯 操作复杂度", ...},
        {"dimension": "🔧 装备可执行性", ...}
      ],
      "recommendation": {
        "plan_id": "plan_a",
        "plan_name": "玉米抽雄期优化建议",
        "reason": "气象风险最优；操作复杂度最优",
        "method": "TOPSIS多目标优化",
        "topsis_score": 0.9756
      },
      "dimension_explain": {
        "economic_benefit": {"name": "经济效益", "weight": 0.25, ...},
        "cost": {"name": "投入成本", "weight": 0.2, ...},
        ...
      }
    },
    "factors": {
      "data_source": "LLM 实时决策",
      "model": "deepseek-r1:1.5b",
      "weather_risk": {"level": "低", ...},
      "pest_risk": {"level": "高", ...},
      ...
    }
  }
}
```

### 数据看板

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/weather-7day?city=兰州` | 7 天实时天气 |
| GET | `/dashboard/overview?city=兰州` | 看板概览 |
| GET | `/dashboard/weather-trend?city=兰州` | 气温趋势 |
| GET | `/dashboard/warning-stats?city=兰州` | 预警数据 |
| GET | `/dashboard/agri-tips?city=兰州` | 农事建议 |
| GET | `/dashboard/policy-summary` | 政策摘要 |

### 数据操作

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/crawl/data` | 抓取最新数据 |
| POST | `/generate/poster` | 生成海报 |
| GET | `/api/scheduler/status` | 调度器状态 |

---

## 🗂️ 项目结构

```
D:/pycharm/PythonProject/
├── run.py                        一键启动
├── web_app.py                    Flask Web 应用
├── config.py                     配置文件
├── requirements.txt              依赖清单
│
├── scripts/
│   ├── llm_decision.py           LLM 决策引擎（知识增强版）
│   ├── decision_engine.py         规则决策引擎（兜底）
│   ├── optimization_engine.py     多目标优化算法（TOPSIS + 7维度评分）
│   ├── knowledge_retriever.py     知识库检索器（JSON + 图谱 + RAG 三合一）
│   ├── knowledge_graph.py         结构化知识图谱（NetworkX, 230实体）
│   ├── rag_vector.py              RAG 向量检索引擎（ChromaDB）
│   ├── scheduler.py               调度任务 + 二十四节气
│   ├── llm_policy.py              政策内容简化引擎
│   ├── china_regions.py           全国 362 个城市数据库
│   ├── city_coords.py             城市坐标映射
│   ├── knowledge_base/            知识库文件
│   │   ├── crop_knowledge.json     作物知识（6种）
│   │   ├── regional_knowledge.json 区域知识（7大区域）
│   │   ├── seasonal_tips.json      节气农事（12个月）
│   │   ├── city_crop_map.json      城市→作物（60+城市）
│   │   ├── province_region_map.json省份→区域
│   │   └── .rag_index/             ChromaDB 向量索引
│   ├── crawler/
│   │   ├── weather_crawler.py      天气爬虫
│   │   ├── warning_crawler.py      预警爬虫
│   │   ├── policy_crawler.py       政策爬虫
│   │   ├── tech_crawler.py         农事指导生成
│   │   └── openmeteo_forecast.py   Open-Meteo 7天预报
│   └── poster/
│       ├── base_poster.py          海报基类
│       ├── weather_poster.py       天气海报
│       ├── warning_poster.py       预警海报
│       ├── policy_poster.py        政策海报
│       └── tech_poster.py          决策指导海报
│
├── templates/
│   ├── cover.html                 平台封面
│   └── index.html                 数据看板主页
│
├── static/
│   ├── cover/                     封面图片
│   └── posters/                   生成的海报
│
├── miniprogram/                   微信小程序
│   ├── app.js / app.json
│   └── pages/
│       ├── index/                 首页
│       ├── weather/               天气
│       ├── decision/              决策
│       └── poster/                海报
│
└── data/                          数据缓存
    ├── weather_*.json             天气缓存
    ├── warning_*.json             预警缓存
    └── agri_policies/             政策数据
```

---

## ⚙️ 配置说明

### 模型配置

编辑 `scripts/llm_decision.py`：

```python
OLLAMA_MODEL = "deepseek-r1:1.5b"   # 可换为 qwen3.5、deepseek-r1:7b 等
OLLAMA_TIMEOUT = 180                 # 超时秒数
```

### API 密钥

复制 `config.example.py` 为 `config.py`（`.gitignore` 已忽略，不会进版本库），再填入自己申请的密钥：

| 配置 | 说明 | 默认值 |
|------|------|--------|
| `SENIVERSE_API_KEY` | 心知天气 Key | 需自行申请 |
| `AMAP_API_KEY` | 高德地图 Key | 需自行申请 |

编辑 `wechat_api.py`：

```python
WECHAT_APPID = "your_appid"
WECHAT_APPSECRET = "your_appsecret"
```

### 优化权重

编辑 `scripts/optimization_engine.py`：

```python
DEFAULT_WEIGHTS = {
    "economic_benefit": 0.25,    # 经济效益
    "cost": 0.20,                # 投入成本
    "weather_risk": 0.15,        # 气象风险
    "pest_risk": 0.10,           # 病虫害风险
    "policy_fit": 0.10,          # 政策匹配度
    "complexity": 0.10,          # 操作复杂度
    "equipment": 0.10,           # 装备可执行性
}
```

---

## 💡 常见问题

**Q: 智能决策用的是什么模型？**
A: 默认使用 `deepseek-r1:1.5b`（通过 Ollama 本地运行，1.1GB）。可换用更大的模型如 `qwen3.5`（6.6GB，需更多内存）。

**Q: 知识图谱和 RAG 需要网络吗？**
A: 知识图谱完全本地运行（NetworkX + JSON），不需要网络。RAG 的 embedding 模型首次需要从 HuggingFace 下载（33MB），之后完全离线。

**Q: 向量检索为什么用 bge-small-zh？**
A: 33MB 轻量模型，针对中文优化，在 CPU 上每次查询仅需 ~0.1 秒。如果 HuggingFace 连不上，已配置国内镜像 `hf-mirror.com`。

**Q: 方案的装备可执行性怎么算的？**
A: 每项操作对应一个装备列表（如灌溉→水泵/滴灌/喷灌），按装备普及率加权平均。未知操作默认 40% 基础分。详情见 `scripts/optimization_engine.py` 中的 `EquipmentDB`。

**Q: 如何添加新的作物知识？**
A: 编辑 `scripts/knowledge_base/crop_knowledge.json`，按现有格式添加条目。然后删除 `.rag_index/` 目录（向量索引会自动重建）。

**Q: 方案的 TOPSIS 评分是什么意思？**
A: 0~1 之间的分数，越接近 1 表示该方案在所有维度上越接近"理想最优方案"。算法会同时考虑 7 个维度的权重，自动找到最佳折衷方案。

**Q: 数据会保存多久？**
A: 天气数据缓存为 JSON 文件保存在 `data/` 目录。如需长期存储，可配置 MySQL 数据库。

---

## 📄 许可证

本项目仅供个人学习和使用。
