# 科研文献智能解析与知识服务系统 v4.0

基于 **FastAPI + Vue 3 + MySQL + 多Agent协作** 的学术文献智能解析平台。

## 核心特性

- **多Agent协作架构** — 解析/抽取/知识库/报告/问答 5个Agent通过消息总线通信，黑板共享状态
- **MySQL持久化** — 论文、向量、知识图谱、Agent日志全部存储于MySQL，配置文件读取密码
- **PDF深度解析** — 支持章节/图表/参考文献结构化提取
- **AI信息抽取** — DeepSeek LLM + 规则双引擎，提取7维核心字段
- **结构化研读报告** — ECharts雷达图评分 + AI动态建议 + 章节/图表索引
- **多维度文献对比** — 10维对比表格 + 共同关键词高亮 + AI三段式分析
- **RAG智能问答** — 基于BGE向量检索 + LLM生成，支持多轮对话
- **知识图谱** — 自动抽取实体关系，ECharts交互式可视化
- **阅读辅助** — PDF在线批注、书签、阅读进度、学习笔记
- **引用导航** — 引用定位与页码跳转

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI 0.104 |
| 前端 | Vue 3 CDN + ECharts 5 + PDF.js |
| 多Agent | 消息总线 + 黑板模式 + 能力注册 |
| 向量存储 | MySQL BLOB + FAISS (可选) + BGE Embedding |
| LLM | DeepSeek Chat API |
| 数据库 | MySQL 8.0+ (PyMySQL + DBUtils连接池) |
| PDF解析 | PyMuPDF / pdfplumber |

## 快速启动

### 1. 环境准备

```bash
# 安装依赖
cd 后端
pip install -r requirements.txt

# 确保MySQL服务已启动（默认localhost:3306）
```

### 2. 配置

编辑 `后端/.env`：

```
OPENAI_API_KEY=sk-your-key
OPENAI_API_BASE=https://api.deepseek.com
LLM_MODEL=deepseek-chat

MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=research_papers
```

### 3. 启动

```bash
cd 后端
python main.py
```

访问 `http://localhost:8000` 打开前端页面，`http://localhost:8000/docs` 查看API文档。

## 多Agent架构

```
                     MessageBus (消息总线)
                    /    |    |    |    \
              Parse → Extract → KB → QA → Report
                  \    |    |    |    /
                SharedBlackboard (共享黑板)
                         |
                   MySQL (持久化)
```

- **ParseAgent**: PDF解析 → 写黑板(文本/章节/元数据)
- **ExtractAgent**: LLM+规则抽取 → 自我评估质量 → 低质量时请求QAAgent评审
- **KBAgent**: 语义分块 → 向量化 → MySQL存储
- **QAAgent**: RAG问答 + 接收评审委托
- **ReportAgent**: 结构化报告 + AI建议 + 雷达图评分
- **AgentOrchestrator**: 动态创建Agent实例 + 消息总线 + 黑板管理 + MySQL事件日志

## API概览 (36个核心端点)

| 模块 | 方法 | 路径 | 说明 |
|------|------|------|------|
| 论文 | POST | `/upload` | 上传PDF |
| 论文 | GET | `/documents` | 文献列表 |
| 论文 | DELETE | `/documents/{id}` | 删除论文(M+SQL+向量+图谱) |
| 论文 | PATCH | `/documents/{id}/tags` | 更新标签 |
| 论文 | PATCH | `/documents/{id}/favorite` | 收藏/取消 |
| 论文 | PATCH | `/documents/{id}/note` | 更新笔记 |
| 解析 | POST | `/parse/{id}` | 触发多Agent解析 |
| 问答 | POST | `/ask` | 通用问答 |
| 问答 | POST | `/ask/{id}` | 指定论文问答 |
| 问答 | POST | `/chat/clear` | 清空对话 |
| 报告 | GET | `/report/{id}` | 获取结构化研读报告 |
| 报告 | GET | `/report/{id}/export?format=txt/md/docx` | 导出报告 |
| 对比 | POST | `/compare` | 多论文对比 |
| 图谱 | GET | `/graph` | 知识图谱数据 |
| 图谱 | GET | `/graph/paper/{id}` | 论文子图 |
| 图谱 | POST | `/graph/rebuild` | 重建图谱 |
| 知识库 | GET | `/knowledge-base/stats` | 统计信息 |
| 知识库 | POST | `/knowledge-base/rebuild` | 重建知识库 |
| 图表 | GET | `/figures/{id}` | 论文图表列表 |
| PDF | GET | `/papers/{id}/pdf` | 在线PDF阅读 |
| 引用 | GET | `/papers/{id}/citations` | 引用列表+导航 |
| 批注 | GET/POST/DELETE | `/papers/{id}/annotations` | 批注CRUD |
| 书签 | GET/POST/DELETE | `/papers/{id}/bookmarks` | 书签CRUD |
| 进度 | GET/POST | `/papers/{id}/reading-progress` | 阅读进度 |
| 笔记 | GET/POST/PUT/DELETE | `/papers/{id}/learning-notes` | 学习笔记CRUD |
| Agent | GET | `/agent/history/{id}` | Agent协作历史 |
| Agent | GET | `/agent/stats` | 编排器统计 |
| 系统 | GET | `/health` | 健康检查(含MySQL状态) |

## 数据库Schema (10张表)

| 表名 | 说明 | 关键字段 |
|------|------|---------|
| `papers` | 论文元数据 | id, title, status, tags(JSON), metadata_json |
| `chunks` | 文本块+向量 | embedding(MEDIUMBLOB), text_content, section |
| `extracted_info` | 七维抽取信息 | research_background ~ limitation |
| `reports` | 结构化报告 | report_json(JSON) |
| `kg_entities` | 知识图谱实体 | id, name, entity_type, papers_json |
| `kg_relations` | 图谱关系 | source_id, target_id, relation_type |
| `agent_events` | Agent协作日志 | agent_name, event_type, event_data(JSON) |
| `user_annotations` | PDF批注 | page_num, highlight, bbox_json |
| `user_bookmarks` | 书签 | page_num, title |
| `reading_progress` | 阅读进度 | current_page, percentage, time_spent_sec |
| `learning_notes` | 学习笔记 | content, tags_json |

## 项目结构

```
科研文献解析/
├── 后端/
│   ├── .env                    # 环境变量（密码不硬编码）
│   ├── main.py                 # FastAPI主服务 (36 API)
│   ├── database.py             # MySQL连接池 + Schema + CRUD
│   ├── agent_workflow.py       # 多Agent协作架构
│   ├── knowledge_base.py       # MySQL向量存储 + FAISS
│   ├── knowledge_graph.py      # 知识图谱构建
│   ├── rag_engine.py           # RAG问答引擎
│   ├── pdf_parser.py           # PDF解析器
│   └── requirements.txt        # 依赖清单
├── 前端/
│   └── index.html              # Vue 3 SPA
├── 文档/
│   └── 系统功能说明.md
└── README.md
```

## 版本历史

- **v4.0** — 多Agent协作架构(消息总线+黑板)，MySQL持久化，Agent事件日志
- **v3.0** — 结构化研读报告(雷达图+AI建议)，可视化对比表格
- **v2.0** — 知识图谱、批注/书签/阅读进度、多维度对比
- **v1.0** — 基础PDF解析 + RAG问答 + 报告生成
