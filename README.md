# 科研文献智能解析与知识服务系统

基于 **FastAPI + Vue3 + RAG + Agent** 的科研论文智能解析平台。

## 核心功能

- **PDF 智能解析 (v3.0)**：上传研究论文 PDF，自动提取文本、多级章节、图表定位、参考文献，解析作者/年份/DOI
- **结构化信息抽取 (v2.0)**：LLM (DeepSeek v4-pro) 智能提取 7 个维度 —— 研究背景、研究问题、方法、实验、结果、创新点、局限性
- **向量知识库构建 (v2.0)**：BGE Embedding + FAISS 向量检索，语义分块、富元数据增强、高效检索
- **RAG 智能问答**：基于检索增强生成的多轮对话问答，支持意图识别、来源追溯
- **研读报告生成 (v3.0)**：结构化 JSON 报告 → 前端可视化渲染（论文画像雷达图、信息卡片、AI 研究建议）
- **AI 个性化建议**：基于 LLM 动态生成论文进一步研究建议（非固定模板）
- **文献对比分析 (v3.0)**：可视化对比表格（10 维度 × N 篇论文）+ LLM 深度对比分析
- **知识图谱可视化**：自动抽取方法、数据集、指标、学者实体，ECharts 交互式展示
- **在线阅读器**：PDF 嵌入阅读、批注、书签、学习笔记、阅读进度追踪
- **文献管理**：标签分类、收藏、笔记、全文检索

## 项目结构

```
科研文献解析/
├── 后端/
│   ├── main.py              # FastAPI 主服务（36 条 API 路由全部在此）
│   ├── pdf_parser.py        # PDF 解析模块 v3.0（章节层级/参考文献/图表/元数据）
│   ├── agent_workflow.py    # Agent 工作流（解析、抽取、知识库、问答、报告）
│   ├── knowledge_base.py    # 向量知识库 v2.0（语义分块 + FAISS + BGE）
│   ├── knowledge_graph.py   # 知识图谱（实体抽取 + 关系构建）
│   ├── rag_engine.py        # RAG 问答引擎（意图识别 + LLM + 过滤）
│   ├── requirements.txt     # Python 依赖
│   ├── uploaded_papers/     # 上传的 PDF 文件
│   ├── parsed/              # 解析结果 JSON
│   ├── vector_store/        # FAISS 索引 + 文档存储
│   ├── graph_store/         # 知识图谱持久化
│   └── .env                 # API Key 配置（可选）
├── 前端/
│   └── index.html           # Vue3 单页应用（~100KB，全部前端逻辑）
└── 文档/
    ├── 系统功能说明.md       # 详细功能说明 + API 一览
    └── 项目库文档@科研文献智能解析与知识服务系统.docx  # 原始需求文档
```

## 快速启动

### 1. 安装依赖

```bash
cd 后端
pip install -r requirements.txt
```

> 首次运行时 `sentence-transformers` 会自动下载 BGE 模型（约 400MB）。
> 若网络受限，可设环境变量 `HF_ENDPOINT=https://hf-mirror.com` 使用镜像。

### 2. 配置 API Key

创建 `后端/.env` 文件（或直接修改环境变量）：

```bash
OPENAI_API_KEY=sk-your-deepseek-key     # DeepSeek API Key（必需，否则使用关键词回退）
OPENAI_API_BASE=https://api.deepseek.com # API 端点
LLM_MODEL=deepseek-v4-pro               # 模型名称
```

> 支持兼容 OpenAI 格式接口：DeepSeek / OpenAI / 通义千问 等。

### 3. 启动服务

```bash
cd 后端
python main.py
```

服务默认监听：
- 前端页面：http://localhost:8000
- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health

## 技术栈

| 层级 | 技术 |
|------|------|
| **API 框架** | FastAPI + Uvicorn |
| **PDF 解析** | PyMuPDF (fitz) / pdfplumber |
| **向量检索** | FAISS + BGE Embedding (sentence-transformers) |
| **大模型** | DeepSeek v4-pro (OpenAI 兼容接口) + 通义千问 |
| **前端** | Vue 3 (CDN) + Axios + ECharts |
| **图标** | Font Awesome 6 |
| **导出引擎** | python-docx (DOCX) |

## 全部 API 接口

### 文献管理
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/upload` | 上传 PDF 论文 |
| GET | `/documents` | 获取文献列表 |
| GET | `/documents/{paper_id}` | 获取单篇论文详情 |
| DELETE | `/documents/{paper_id}` | 删除论文（含文件/向量/图谱） |
| PATCH | `/documents/{paper_id}/tags` | 更新标签 |
| PATCH | `/documents/{paper_id}/favorite` | 切换收藏 |
| PATCH | `/documents/{paper_id}/note` | 更新笔记 |

### 论文解析与对比
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/parse/{paper_id}` | 触发智能解析（Agent 全流程） |
| POST | `/compare` | 多论文对比分析（LLM 深度分析 + 10维表格） |
| GET | `/figures/{paper_id}` | 获取图表列表 |

### 智能问答
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/ask` | 全局 RAG 问答（可选论文范围） |
| POST | `/ask/{paper_id}` | 指定论文问答 |
| POST | `/chat/clear` | 清空对话历史 |

### 研读报告 (v3.0)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/report/{paper_id}` | 获取结构化研读报告（JSON，含画像评分+AI建议） |
| GET | `/report/{paper_id}/export` | 导出报告（?format=txt/md/docx） |

### 知识库与图谱
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/knowledge-base/stats` | 知识库统计（总块数/论文数） |
| POST | `/knowledge-base/rebuild` | 重建知识库 |
| GET | `/graph` | 获取全局知识图谱 |
| POST | `/graph/rebuild` | 重建图谱 |
| GET | `/graph/paper/{paper_id}` | 获取单篇论文子图 |

### PDF 在线阅读（批注 / 书签 / 进度 / 笔记）
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/papers/{paper_id}/pdf` | 获取 PDF 文件 |
| GET | `/papers/{paper_id}/annotations` | 获取批注列表 |
| POST | `/papers/{paper_id}/annotations` | 添加批注 |
| DELETE | `/papers/{paper_id}/annotations/{annotation_id}` | 删除批注 |
| GET | `/papers/{paper_id}/bookmarks` | 获取书签列表 |
| POST | `/papers/{paper_id}/bookmarks` | 添加书签 |
| DELETE | `/papers/{paper_id}/bookmarks/{bookmark_id}` | 删除书签 |
| GET | `/papers/{paper_id}/reading-progress` | 获取阅读进度 |
| POST | `/papers/{paper_id}/reading-progress` | 更新阅读进度 |
| GET | `/papers/{paper_id}/learning-notes` | 获取学习笔记 |
| POST | `/papers/{paper_id}/learning-notes` | 添加笔记 |
| PUT | `/papers/{paper_id}/learning-notes/{note_id}` | 更新笔记 |
| DELETE | `/papers/{paper_id}/learning-notes/{note_id}` | 删除笔记 |
| GET | `/papers/{paper_id}/citations` | 获取参考文献 |
| GET | `/health` | 健康检查 |

## 核心模块版本

| 模块 | 版本 | 关键特性 |
|------|------|----------|
| pdf_parser | v3.0 | 多级章节提取、参考文献按编号分割、图表准确定位、DOI/年份/期刊提取、页码→章节映射 |
| knowledge_base | v2.0 | 语义分块、富元数据增强、去噪过滤、FAISS+BGE 混合检索 |
| agent_workflow | v3.0 | LLM 增强结构化抽取 (7 维度)、章节定位回退、论文画像评分、AI 个性化建议 |
| rag_engine | v1.0 | 意图识别、来源追溯、双 API 支持 (DeepSeek / 千问 / 关键词) |

## 需求文档对照

| 需求项（Word 文档） | 实现状态 |
|---------------------|----------|
| PDF 上传与文献管理 | ✅ 已实现 |
| PDF 智能解析与结构化提取 | ✅ 已实现 (v3.0) |
| 论文核心信息抽取 | ✅ 已实现 (v2.0 LLM) |
| 向量知识库构建 | ✅ 已实现 (v2.0) |
| RAG 智能问答 | ✅ 已实现 |
| 研读报告生成 | ✅ 已实现 (v3.0 结构化+可视化) |
| 研究报告导出 | ✅ 已实现 (TXT/MD/DOCX) |
| 多论文对比分析 | ✅ 已实现 (v3.0 表格+AI分析) |
| 知识图谱可视化 | ✅ 已实现 |
| 关键图表定位 | ✅ 已实现 |
| 在线阅读器与学习笔记 | ✅ 已实现 |
| AI 个性化研究建议 | ✅ 已实现 (v3.0) |
| 文献推荐 | ⏳ 规划中 |
