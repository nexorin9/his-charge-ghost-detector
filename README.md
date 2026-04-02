# HIS收费幽灵对冲检测器

用图异常检测算法识别跨科室收费对冲模式，检测「挂A科收B科费用」等幽灵收费痕迹，输出资金流向异常报告，帮助医院财务科和纪检部门发现收费漏洞。

## 项目概述

本项目针对医院收费系统中的「幽灵对冲」现象——即同一笔费用在多个科室之间循环流转形成闭环，实际并未真正结算——采用图异常检测算法进行识别。通过构建科室-收费项二部图，检测其中的环状流转模式，发现潜在的收费漏洞和资金异常流动。

## 核心功能

- **图异常检测**：基于 networkx 构建科室-收费项二部图
- **环检测算法**：DFS 遍历识别跨科室收费环
- **异常分类**：完全对冲、部分对冲、疑似对冲三级分类
- **LLM 归因报告**：生成可读性高的差异归因说明
- **多格式输出**：支持 HTML 报告、JSON 结构化输出、CSV 导出
- **CLI 交互界面**：TypeScript/Node.js CLI，支持详细模式

## 技术栈

- **Python 3.10+**：核心算法、数据处理
  - networkx：图构建与环检测
  - pandas：数据处理
  - jinja2：HTML 报告模板
- **Node.js/TypeScript**：CLI 交互界面
- **LLM API**：归因报告生成（支持 OpenAI / Claude 格式）

## 目录结构

```
his-charge-ghost-detector/
├── src/his_charge_ghost/     # Python 核心模块
│   ├── __init__.py
│   ├── data_loader.py        # 数据加载（CSV/JSON）
│   ├── data_generator.py     # 模拟数据生成器
│   ├── graph_builder.py      # 科室-收费项二部图构建
│   ├── cycle_detector.py     # DFS 环检测算法
│   ├── anomaly_classifier.py # 异常分类（完全/部分/疑似对冲）
│   ├── llm_reporter.py       # LLM 归因报告生成
│   └── html_reporter.py      # HTML 可视化报告
├── cli/                      # TypeScript CLI
│   ├── index.ts              # CLI 主入口（his-ghost 命令）
│   └── main.ts               # CLI 模块
├── tests/                    # 单元测试 + 端到端测试
│   ├── test_data_loader.py
│   ├── test_graph_builder.py
│   ├── test_cycle_detector.py
│   └── test_e2e.py
├── data/sample/              # 示例数据（CSV/JSON）
├── output/                   # 报告输出目录
├── run.py                    # Python CLI 入口脚本
├── requirements.txt          # Python 依赖
└── package.json              # Node.js 依赖
```

## 安装

### Python 环境

```bash
pip install -r requirements.txt
```

### Node.js 环境

```bash
npm install
```

### LLM API 配置

```bash
cp .env.example .env
# 编辑 .env，填入 OPENAI_API_KEY 或 ANTHROPIC_API_KEY
```

## 使用方法

### 生成示例数据

```bash
python -m his_charge_ghost.data_generator --output data/sample
```

### 运行检测（Python 入口）

```bash
# 默认 HTML 报告
python run.py --input data/sample/charges.csv

# 详细模式
python run.py --input data/sample/charges.csv --verbose

# JSON 输出
python run.py --input data/sample/charges.csv --format json --output results.json

# CSV 导出
python run.py --input data/sample/charges.csv --format csv --output anomalies.csv

# 同时生成 HTML + JSON + CSV
python run.py --input data/sample/charges.csv --format all

# 带 LLM 归因报告（需配置 API 密钥）
python run.py --input data/sample/charges.csv --format all --no-llm
```

### 运行检测（Node.js CLI 入口）

```bash
# 编译 TypeScript CLI（如尚未编译）
npx tsc

# 使用 his-ghost 命令
npx ts-node cli/index.ts --input data/sample/charges.csv --verbose
# 或编译后
./cli/index.js --input data/sample/charges.csv --verbose
```

### CLI 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--input`, `-i` | 输入收费数据文件（CSV/JSON） | 必填 |
| `--output`, `-o` | 输出报告路径 | `./output/report.html` |
| `--format`, `-f` | 输出格式：`html`、`json`、`csv`、`all` | `html` |
| `--threshold`, `-t` | 对冲金额阈值 | `1000` |
| `--min-amount` | 最小对冲金额 | `500` |
| `--min-cycle-length` | 最小环长度 | `3` |
| `--min-score` | 最小对冲评分 | `30` |
| `--min-ratio` | 最小对冲比率 | `0.3` |
| `--max-length` | 最大环长度 | `8` |
| `--hospital` | 医院名称（报告标题用） | `某医院` |
| `--no-llm` | 禁用 LLM 归因报告 | `false` |
| `-v, --verbose` | 详细输出模式 | `false` |

## 输出示例

检测完成后，默认在 `output/report.html` 生成包含以下内容的 HTML 报告：

- **封面与统计摘要**：检测时间、医院名称、收费记录总数、涉及金额
- **异常汇总表**：幽灵对冲模式列表，含类型、风险等级、总金额、净金额、对冲比率
- **资金流向图**：以 ASCII/HTML 可视化展示环状流转路径
- **科室关联图**：涉及异常流转的科室之间的关系网络
- **归因分析**（需配置 LLM API 密钥）：LLM 生成的可能原因说明

如使用 `--format all`，将同时生成：

- `report.html` — HTML 可视化报告
- `report.json` — 结构化 JSON 数据（含所有环和异常记录）
- `report.csv` — 异常记录 CSV 导出（便于导入 Excel 进一步分析）
- `report.md` — LLM 归因分析报告（如未禁用）

## 适用场景

- 医院财务科日常审计
- 纪检部门异常收费调查
- 医院信息科收费系统自查
- 等级评审前收费合规性检查

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
