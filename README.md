# Advisor Intel Agent — PhD 导师深度情报搜集工作台

无需 GPU 算力，本地一键并发采集免费学术/经费/网页/动态四层数据源，在数分钟内为每一位目标 PhD 导师生成**带严格原始链接证据链**的深度调研报告、横向对比表（Matrix）和可复制的套磁切入点（Cold Email Hooks）。

---

## 核心特性

1. **四层异步并发数据管线（单层失败自动降级，绝不中断）**
   - **Layer 1 学术活跃度与研究转向**：OpenAlex API（主）+ arXiv API（近 6–24 个月最新预印本补充/兜底）+ Semantic Scholar（备用）。确定性计算总引用/h-index、近 24 月论文、历史高引代表作与新作对比素材，以及**学生一作分布结构**（内置字母序署名检测，避免理论 CS/数学误判）。
   - **Layer 2 科研经费与招生底气**：美国 NSF Award Search 官方公开 API（同时查 PI 与 Co-PI），计算 Active Grants 数量、总金额、最晚到期时间与 Funding Runway，并显式标注 NSF 覆盖边界。
   - **Layer 3 实验室生态与主页抓取**：支持手动提供主页 URL 或自动搜索定位；通过 Firecrawl → Jina Reader (`r.jina.ai`) → 本地 `httpx + BeautifulSoup + html2text` 三级回退抓取主页，并自动嗅探 `Lab / People / Alumni / Prospective` 最多 4 个核心页面，定向抽取招生声明与 Sponsors/Gift 资助信息。
   - **Layer 4 暗流动态与双聘舆情**：优先使用 Tavily Search API，未配置 Key 时零配置自动回退 `ddgs`（原 `duckduckgo-search`），排查工业界兼职/创业高管、跳槽换校及 Reddit / X 讨论。
2. **程序化防幻觉证据链（Evidence Pool）**
   - 所有采集结果先进入编号证据池（`[E1]`, `[E2]`, ...），绑定不可伪造的真实 URL。
   - LLM 汇总时只能引用证据池中存在的编号，后端校验并回填真实链接，从机制上杜绝编造 URL；缺失信息明确标注“未检索到公开记录”。
3. **个性化匹配与科研工作台 UI**
   - 输入个人研究背景后自动生成 **Research Fit 评分（1–10 分）**、Green/Red Flags 与锚定近 12–18 月论文的英文 **Cold Email Hooks**。
   - 支持单人深度调研、批量粘贴 / CSV 上传、SSE 实时抓取进度流、可排序/筛选的横向对比 Matrix、单导师详情抽屉（支持纠错重跑）、以及一键导出 **Markdown 报告 / CSV 对比表**。
   - 本地 SQLite 缓存：分离原始抓取缓存（默认 TTL 7 天）与报告记录，修改个人背景时可秒级复用原始数据重新匹配。

---

## 快速开始

### 1. 配置 `.env`

```bash
cp .env.example .env
```

编辑 `.env`：
- **最低运行要求**：只需填入一个 OpenAI-compatible 的 `LLM_API_KEY`（支持 OpenAI、DeepSeek、Gemini、OpenRouter 等，`.env.example` 内已附各家预设配置）。
- **即使不填 `LLM_API_KEY`**：系统也会自动降级为确定性规则汇总模式，依然完整展示四层真实采集数据与证据链。

#### 强烈建议注册的免费 API（无需信用卡，体验质变）

| 服务 | 免费额度（2026） | 注册地址 | 说明 |
| :--- | :--- | :--- | :--- |
| **OpenAlex** | **\$1 / 天** 独立额度（无 Key 共享 IP 仅 \$0.10/天） | [openalex.org](https://openalex.org/) | 2026 年 2 月起 OpenAlex 已废弃 `mailto` polite pool，全面切换为免费 API Key；强烈建议 30 秒免费注册填入 `OPENALEX_API_KEY` |
| **Tavily** | **1,000 credits / 月**（Researcher 免费档） | [app.tavily.com](https://app.tavily.com/) | 比免 Key 的 `ddgs` 稳定得多，大幅提升主页自动发现与 Reddit/X 暗流检索召回率 |
| **Jina Reader** | 免 Key 20 RPM（可选注册拿 `JINA_API_KEY` 提速） | [jina.ai/reader](https://jina.ai/reader/) | 云服务器 IP 若被匿名限流，后端已内置本地 HTML 解析自动兜底 |
| **NSF / arXiv** | 完全公开免 Key | — | 开箱即用 |

### 2. 启动后端（Python 3.11+）

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

后端健康检查：`http://localhost:8000/api/health`

### 3. 启动前端（Node.js 20+）

另开一个终端：

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 `http://localhost:5173` 即可使用。

---

## 单独验证四层采集器与单元测试

```bash
# 使用真实 CS 教授测试 4 个异步采集器
backend/.venv/bin/python backend/scripts/verify_collectors.py "Aviral Kumar" "CMU"
backend/.venv/bin/python backend/scripts/verify_collectors.py "Sergey Levine" "UC Berkeley"

# 运行后端单元测试
PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/ -v
```

---

## 项目结构

```text
proagent/
├── .env.example                 # 环境变量与模型预设模板
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI 入口与生命周期
│   │   ├── config.py            # Pydantic Settings
│   │   ├── schemas.py           # 全链路强类型 Pydantic 模型
│   │   ├── db.py                # SQLite 异步缓存 (raw_intel_cache + advisor_reports)
│   │   ├── exporters.py         # Markdown 报告 & UTF-8 BOM CSV 对比表导出
│   │   ├── collectors/          # 四层异步采集器 (openalex, nsf, homepage, web_signals)
│   │   ├── agent/               # 编号证据池、LLM 结构化汇总、SSE 并发管线
│   │   └── routers/advisors.py  # REST + SSE 流式 API
│   ├── scripts/verify_collectors.py
│   └── tests/test_core.py
└── frontend/                    # React + Vite + TypeScript + Tailwind CSS
```
