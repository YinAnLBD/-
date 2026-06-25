# 科研文献智能解析与知识服务系统 —— Git协作与文件归属指南

## 一、分支策略

```
master (只读保护，只有项目负责人能合入)
  |
  +-- dev (集成分支，所有人PR合到这里)
        |
        +-- dev-backend-a    <-- 后端A的开发分支
        +-- dev-backend-b    <-- 后端B的开发分支
        +-- dev-frontend-a   <-- 前端A的开发分支
        +-- dev-frontend-b   <-- 前端B的开发分支
        +-- dev-algorithm    <-- 算法的开发分支
```

### 日常工作流

```bash
# 每天开始：
git checkout dev-backend-a       # 切到自己的分支
git pull origin dev              # 拉取最新集成代码

# 开发完成后：
git add [只add自己负责的文件！]
git commit -m "[后端A] 描述你的改动"
git push origin dev-backend-a

# 在GitHub/Gitee上提Pull Request → dev
# 项目负责人Review后合并到dev
```

### 硬规则

| 规则 | 说明 |
|------|------|
| 禁止push到master | master只有负责人能操作 |
| 禁止push到别人的分支 | `dev-backend-a` 只有后端A推送 |
| 禁止跨模块改文件 | 后端A不改pdf_parser.py，算法不改auth.py |
| 每天拉dev | `git pull origin dev` 至少一次 |
| PR必须Review | 至少一个人看过才能合入dev |
| **禁止提交 `.env` 文件** | 包含API Key，已在.gitignore中 |

---

## 二、文件归属地图（v5.0 - 全部数据MySQL化，无parsed/文件依赖）

### 后端A (13个文件)
```
后端/main.py        [后端A]区域  --- 论文CRUD、用户认证、系统API、健康检查
后端/database.py    独占 --- MySQL连接池、建表、所有CRUD类
后端/auth.py        独占 --- JWT认证、密码哈希、权限中间件
后端/api_contract.py 🔒 独占（唯一编辑者，其他人只读）
后端/requirements.txt 🔒 独占（别人加依赖需在群里说）
后端/.env.example    🔒 独占
后端/papers_db.json  独占 --- JSON兜底
后端/static/         独占 --- 静态资源
后端/templates/      独占 --- 模板
```

### 后端B (8个文件)
```
后端/pdf_parser.py       独占 --- PDF文本/章节/引用/图表解析
后端/knowledge_base.py   独占 --- 文本分块、MySQL向量存储、BGE编码
后端/main.py             [后端B]区域 --- 知识库统计/重建、图谱查询API
后端/rag_engine.py       [后端B]区域 --- retrieve() 向量检索函数
后端/knowledge_graph.py  [后端B]区域 --- 图存储/查询/MySQL同步
后端/vector_store/       独占 --- FAISS索引文件（gitignore）
后端/graph_store/        独占 --- 图谱JSON持久化文件（gitignore）
```

### 前端A (20个文件)
```
前端/package.json         🔒 独占
前端/vite.config.js        🔒 独占
前端/index_vite.html       🔒 独占
前端/src/main.js           独占
前端/src/App.vue           独占
前端/src/router/index.js   [前端A]区域
前端/src/api/index.js      [前端A]区域
前端/src/utils/helpers.js  [前端A]区域
前端/src/assets/styles/    [前端A]区域
前端/src/stores/auth.js    独占
前端/src/stores/papers.js  独占
前端/src/stores/reader.js  独占
前端/src/components/layout/  独占
前端/src/components/common/  独占
前端/src/components/paper/   独占
前端/src/views/PaperList.vue     独占
前端/src/views/PDFReader.vue     独占
前端/src/views/LoginView.vue     独占
前端/src/views/AdminPanel.vue    独占
```

### 前端B (10个文件)
```
前端/src/views/ReportView.vue      独占
前端/src/views/QAPanel.vue         独占
前端/src/views/CompareView.vue     独占
前端/src/views/KnowledgeGraph.vue  独占
前端/src/components/chat/           独占
前端/src/components/report/         独占
前端/src/router/index.js            [前端B]区域
前端/src/api/index.js               [前端B]区域
前端/src/utils/helpers.js           [前端B]区域
前端/src/assets/styles/             [前端B]区域(scoped样式)
```

### 算法 (8个文件)
```
后端/agent_workflow.py   独占 --- 多Agent协作框架、消息总线、黑板
后端/prompts/             独占 --- 7大要素/问答/总结Prompt模板
后端/eval/                独占 --- 模型评测脚本
后端/main.py              [算法]区域 --- 论文对比/解析/研读报告/Agent问答API
后端/rag_engine.py        [算法]区域 --- 问题改写/意图识别/LLM生成/多轮对话
后端/knowledge_graph.py   [算法]区域 --- 实体抽取/关系抽取算法
```

### 项目负责人 (3个文件)
```
.gitignore             🔒 独占
BRANCH_STRATEGY.md     🔒 独占（本文档）
前端/index.html        ⚠️ 旧文件，尽快废弃
```

---

## 三、共享文件分区策略

### main.py 分区

```python
# ===== [后端A] 论文CRUD、认证、用户API、健康检查 =====
# ===== [算法] 论文对比、解析触发、研读报告、Agent问答 =====
# ===== [后端B] 知识库统计与重建、图谱查询 =====
# ===== [后端A] PDF文件服务、标注、书签、阅读进度、笔记、引用 =====
```

### rag_engine.py 分区

```python
# ===== [算法] 问题改写、意图识别、答案生成、LLM调用 =====
# ===== [后端B] retrieve() 向量检索函数 =====
```

### knowledge_graph.py 分区

```python
# [算法] 实体抽取、关系抽取
# [后端B] 图存储、MySQL同步、查询
```

---

## 四、关键数据流

```
PDF上传 → 后端A接收
    ↓
PDF解析 → 后端B (pdf_parser.py)
    ↓
存入MySQL → PaperDB.save_parse_result() (parse_result_json + report_json)
    ↓
知识库构建 → 后端B (向量存储)
    ↓
Agent提取 → 算法 (agent_workflow.py → extracted_info表 + reports表)
    ↓
前端展示 → 前端B (ReportView / QAPanel / KnowledgeGraph)
```

**关键变化（v5.0）**：所有数据现在存在MySQL中，不再依赖 `parsed/*.json` 文件。
- `parse_result_json` 列：存储完整解析结果（full_text, sections, pages, figures, references, metadata）
- `report_json` 列：存储研读报告
- `extracted_info` 表：存储7大科研要素
- 用户数据（标注/书签/进度/笔记）全部使用MySQL专用表

---

## 五、冲突场景应对

| 场景 | 风险 | 对策 |
|------|------|------|
| 两人改同一个文件 | 💥 | 各自文件互不踩脚，共享文件有注释墙 |
| 改公共组件 | ⚠️ | 改之前在群里告知 |
| 改api_contract.py | 🔴 | 只有后端A能改，别人提issue |
| 改requirements.txt | 🔴 | 只有后端A能改，别人提PR说明依赖 |
| 改main.py同一区域 | ⚠️ | 注释墙隔离，合并时负责人手动对齐 |
| 两个前端改同一store | 💥 | stores按功能拆分，互不重叠 |

---

## 六、快速初始化（新成员）

```bash
# 1. 克隆仓库
git clone <repo_url>
cd 科研文献解析

# 2. 切到自己的分支
git checkout -b dev-[你的角色] origin/dev

# 3. 后端安装依赖
cd 后端
pip install -r requirements.txt

# 4. 配置环境
cp .env.example .env
# 编辑 .env 填入MySQL密码和API Key

# 5. 前端安装依赖
cd ../前端
npm install

# 6. 启动开发
# 后端: uvicorn main:app --reload --port 8000
# 前端: npm run dev
```
