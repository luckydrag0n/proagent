# 🎓 Advisor Intel Agent

> **Evidence-Backed PhD Advisor Intelligence & Lab Comparison Workbench**  
> 面向 PhD 申请者的四层并发导师深度情报搜集与横向对比工作台 — 无需 GPU，全链路强制原始链接证据链，拒绝幻觉。

[![Live Demo](https://img.shields.io/badge/Live%20Demo-advisor--intel--agent.onrender.com-2563EB?style=flat-square)](https://advisor-intel-agent.onrender.com/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async%20SSE-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React%20%2B%20Vite-Tailwind%20v4-38BDF8?style=flat-square&logo=react&logoColor=white)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Single%20Container-2496ED?style=flat-square&logo=docker&logoColor=white)](Dockerfile)

> ### 🚀 在线直接使用（无需部署，打开即用）
> **👉 [https://advisor-intel-agent.onrender.com/](https://advisor-intel-agent.onrender.com/)**  
> 输入导师姓名与学校（主页 URL 与个人背景均非必填），10–30 秒生成带原始链接证据链的调研报告、横向对比表与 PNG 分享卡片。  
> *(托管于 Render 免费实例：若长时间无人访问，首次打开需等待约 30–50 秒冷启动唤醒。)*

---

## ✨ 为什么做这个项目？

在 PhD 申请与套磁阶段，手动翻几十位导师的 Google Scholar、实验室主页、NSF 经费和社区口碑往往耗时数周，且极易踩中信息不对称的坑：
- 导师的经典高引论文是 4 年前的方向，**最近 18 个月研究重心已经彻底漂移**；
- 看起来论文产出很高，实际 **70% 一作集中在 1–2 位资深博后手里**；
- 导师近期去工业界大厂或创业公司担任高管，**指导精力大幅稀释**；
- 实验室经费即将到期，或者主页早已写明 `Not taking students`。

**Advisor Intel Agent** 通过并发调用免费学术、科研经费、网页解析与开放搜索数据源，在 **10–30 秒内**自动汇总每位目标导师的多维真实情报，并输出带**可点击原始链接证据链**的结构化调研报告、横向对比 Matrix、组内核心学生画像以及可直接改写的英文套磁切入点。

---

## 🔍 核心特性

### 1. 四层异步并发数据管线（单层异常自动降级）
| 数据层 | 数据源（主用 → 自动兜底） | 提取的高价值信号 |
| :--- | :--- | :--- |
| **Layer 1 · 学术与转向** | OpenAlex API → Semantic Scholar + arXiv | 总引用、h-index、近 24 个月新论文、历史高引 vs. 近期新作对比、**学生一作分布结构**（内置理论 CS/数学字母序署名检测） |
| **Layer 2 · 经费余粮** | 美国 NSF Award Search 官方 API（PI + Co-PI） | 未结题 Active Grants 数量、资助总金额、最晚到期时间与 Funding Runway；**非美国高校自动跳过避免误报** |
| **Layer 3 · 主页与生态** | Firecrawl → Jina Reader → 本地 HTML 解析 | 多候选自动发现主页与 `Lab / People / Alumni / Prospective` 子页面；提取**导师真实头像**、**全套学术外链（个人/Lab/Scholar/GitHub/X/邮箱）**、显式招生声明与赞助商 |
| **Layer 4 · 暗流与动态** | Tavily Search → `ddgs` 零配置兜底 | 强院校关联校验的工业界双聘/创业动态、跳槽新闻与 Reddit (`r/gradadmissions`) / X 讨论，**自动拦截中文拼音同名高管干扰** |

### 2. 程序化防幻觉证据链（Anti-Hallucination Evidence Pool）
- 所有四层采集事实先进入编号证据池（`[E1]`, `[E2]`, ...），绑定不可伪造的原始 URL。
- LLM 生成严格 Pydantic JSON 时只能引用证据池编号，后端逐条校验并自动回填真实链接，从机制上杜绝编造 URL；公开记录缺失的字段严格标注「未检索到公开记录」。

### 3. 科研级工作台与一键导出
- **单人深度调研 & 批量 CSV 导入**：支持一次性并发调研多位导师，SSE 实时推送各层采集进度灯。
- **个性化 Research Fit & 套磁切入点**：可选输入个人研究背景，生成 1–10 分匹配评估、Green/Red Flags，以及锚定近 12–18 月真实论文的英文 **Cold Email Hooks**。
- **组内明星学生与研究转向可视化**：交叉匹配近两年高频一作与 `People` 页面，展示组内核心学生卡片、`历史 → 近期` 方向演变标签及导师职级/组规模画像。
- **多格式导出**：一键导出单人 **Markdown 报告**、多人 **UTF-8 CSV 对比表**，以及 2x 高清 **PNG 导师情报分享卡片**。
- **本地 SQLite 双层缓存**：分离原始抓取缓存与合成报告，修改个人研究背景时秒级复用原始数据重新匹配。

---

## 🏗️ 系统架构

```text
Input: Advisor List (Name + Institution + Optional URL) + Optional Applicant Background
  │
  ▼ Stage 0: Entity Normalization (150+ Global University Aliases) & SQLite Cache Check
  │
  ▼ Stage 1: Concurrent 4-Layer Async Collectors (Real-time SSE Progress Stream)
  ├── L1 Academic      ── OpenAlex / Semantic Scholar / arXiv + Authorship Concentration
  ├── L2 Funding       ── US NSF Award Search (PI & Co-PI) [Auto-skipped for non-US]
  ├── L3 Homepage/Lab  ── Multi-candidate Discovery + Avatar/Links/People Sniffer
  └── L4 Web Signals   ── Tavily / ddgs + Strict Target-Institution Namesake Filter
  │
  ▼ Stage 2: Numbered EvidencePool [E1..En] + OpenAI-Compatible Structured Synthesis
  │          (Deterministic URL Hydration + Zero-Hallucination Validation)
  │
  ▼ Stage 3: SQLite Persistence → Sortable Matrix / Detail Drawer / MD · CSV · PNG Export
```

---

## 🚀 快速开始（本地运行）

### 环境要求
- Python `3.11+`
- Node.js `20+`

### 1. 克隆项目并配置环境变量

```bash
git clone https://github.com/luckydrag0n/proagent.git
cd proagent
cp .env.example .env
```

编辑 `.env`，**仅需配置一个 OpenAI-compatible 的 `LLM_API_KEY` 即可运行**（支持 DeepSeek、OpenAI、Google Gemini、OpenRouter 或本地兼容服务；即使留空也会自动降级为确定性规则汇总模式）：

```env
# 示例：使用 DeepSeek（性价比高、原生兼容 OpenAI 接口）
LLM_API_KEY=sk-your-key
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat

# 强烈推荐配置的免费增强 Key（均无需信用卡）
OPENALEX_API_KEY=   # https://openalex.org/ 免费注册即享 $1/天独立额度
TAVILY_API_KEY=     # https://app.tavily.com/ 免费档 1,000 credits/月
```

### 2. 启动后端（FastAPI）

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. 启动前端（React + Vite）

另开一个终端窗口：

```bash
cd frontend
npm install
npm run dev
```

打开浏览器访问 `http://localhost:5173` 即可使用。

---

## 🐳 Docker 与云端一键部署

仓库内置前后端合一的多阶段 [Dockerfile](Dockerfile)（自动构建 React 静态产物并由 FastAPI 统一托管，内置单 IP 每小时限流防刷与全局缓存共享）。

### 本地 Docker 运行

```bash
docker build -t advisor-intel-agent .
docker run -p 7860:7860 --env-file .env advisor-intel-agent
```

随后访问 `http://localhost:7860`。

### Render 一键部署（Blueprint）

1. Fork 本仓库并在 [Render](https://render.com) 选择 **New + → Blueprint**，关联你的仓库。
2. Render 会自动读取 [render.yaml](render.yaml)，在环境变量面板填入 `LLM_API_KEY`（及可选的 `OPENALEX_API_KEY`、`TAVILY_API_KEY`、`ADMIN_TOKEN`）即可完成上线。

---

## ⚙️ 环境变量说明

| 变量名 | 必填 | 默认值 | 说明 |
| :--- | :---: | :--- | :--- |
| `LLM_API_KEY` | 推荐 | 空 | OpenAI-compatible 模型密钥（留空时自动降级为规则汇总模式） |
| `LLM_BASE_URL` | 否 | `https://api.openai.com/v1` | 模型接口地址（Docker 默认为 `https://api.deepseek.com/v1`） |
| `LLM_MODEL` | 否 | `gpt-4o-mini` | 模型名称（Docker 默认为 `deepseek-chat`） |
| `OPENALEX_API_KEY` | 推荐 | 空 | OpenAlex 免费账号密钥（\$1/天独立额度，避免共享 IP 429） |
| `TAVILY_API_KEY` | 推荐 | 空 | Tavily 免费搜索密钥（1,000 次/月，未配置时回退 `ddgs`） |
| `JINA_API_KEY` | 否 | 空 | Jina Reader 提速密钥（未配置时自动回退本地 HTML 解析） |
| `FIRECRAWL_API_KEY` | 否 | 空 | 可选网页解析增强 |
| `RATE_LIMIT_PER_HOUR` | 否 | `20` | 公网部署单 IP 每小时调研上限（设为 `0` 关闭限流） |
| `MAX_BATCH_SIZE` | 否 | `15` | 单次批量提交最大导师数 |
| `ADMIN_TOKEN` | 否 | 空 | 设置后解锁私有搜索统计看板 `/api/admin/dashboard?token=...` |

---

## 🧪 测试与采集器验证

```bash
# 运行后端单元测试
PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/ -v

# 单独测试四层采集器（支持传入任意教授姓名与学校）
backend/.venv/bin/python backend/scripts/verify_collectors.py "Kaiming He" "MIT"
```

---

## 📂 目录结构

```text
proagent/
├── Dockerfile                   # 前后端合一生产级多阶段镜像
├── render.yaml                  # Render Blueprint 一键部署配置
├── .env.example                 # 环境变量与模型预设模板
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI 入口与 SPA 静态托管
│   │   ├── config.py            # Pydantic Settings 配置管理
│   │   ├── schemas.py           # 四层数据、证据池与结构化报告模型
│   │   ├── db.py                # SQLite 异步缓存与搜索统计层
│   │   ├── rate_limit.py        # 滑动窗口 IP 防刷限流
│   │   ├── exporters.py         # Markdown 报告 & UTF-8 BOM CSV 导出
│   │   ├── collectors/          # OpenAlex/arXiv、NSF、Homepage/Avatar、Web Signals
│   │   ├── agent/               # 编号证据池校验、LLM 汇总、异步 SSE 管线
│   │   └── routers/advisors.py  # REST / SSE / Avatar Proxy / Admin Analytics API
│   ├── scripts/verify_collectors.py
│   └── tests/test_core.py
└── frontend/                    # React + TypeScript + Vite + Tailwind CSS v4
    └── src/
        ├── api/client.ts
        ├── types/advisor.ts
        └── components/          # InputPanel, ProgressFeed, CompareTable, AdvisorDrawer, ShareCardModal
```

---

## 🗺️ Roadmap

- [x] 四层并发采集与优雅降级（OpenAlex / arXiv / NSF / Jina+Local / Tavily+ddgs）
- [x] 编号证据池程序化防幻觉与中文拼音同名消歧
- [x] 导师头像、全套学术外链、组内明星学生与研究转向标签
- [x] Markdown / CSV / 2x PNG 情报卡片导出
- [ ] 基于单导师证据链的多轮对话追问 & 一键生成完整英文套磁邮件
- [ ] NIH RePORTER / 欧洲 ERC 等更多科研经费数据库支持
- [ ] 云端持久化数据库适配（Supabase / Turso）

---

## ⚠️ Disclaimer

本工具所有分析均基于公开可访问的学术数据库、联邦经费记录及个人/实验室公开主页。由于学术数据库可能存在同名合并或更新延迟，请在正式套磁与申请前点击报告中的原始证据链接进行二次核实。
