"""
============================================================
API 契约定义 —— 前端 / 后端 / 算法 的接口约定
============================================================
⚠️ 此文件由项目负责人维护，修改前必须在全员群里通知。
⚠️ 前端可基于此文件写 mock 数据并行开发。
⚠️ 后端必须返回与此契约一致的 JSON 字段。
⚠️ 算法产出的结构化数据必须符合此格式。

v5.0 更新：所有解析数据存储在MySQL中（parse_result_json / report_json列），
不再依赖 parsed/*.json 文件。API响应格式不变，仅存储方式变更。
============================================================
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


# ========================================================================
# 1. 论文 (Papers)
# ========================================================================

class PaperInfo(BaseModel):
    """论文列表项 —— 前端「文献管理」列表用"""
    id: str = Field(..., description="论文唯一ID，8位hex")
    title: str = Field(..., description="论文标题")
    filename: str = Field(..., description="原始文件名")
    status: str = Field(..., description="状态: 待解析 / 解析中 / 已解析 / 解析失败")
    upload_time: str = Field(..., description="上传时间 ISO格式")
    file_size: int = Field(..., description="文件大小(字节)")
    tags: List[str] = Field(default_factory=list, description="用户自定义标签")
    total_pages: Optional[int] = Field(None, description="PDF总页数，解析后填充")
    favorite: bool = Field(False, description="是否收藏")
    note: str = Field("", description="用户备注")


class PaperDetail(PaperInfo):
    """论文详情 —— 前端「详情弹窗」用"""
    original_filename: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None


class TagsRequest(BaseModel):
    """更新标签"""
    tags: List[str]


class NoteRequest(BaseModel):
    """更新备注"""
    note: str = ""


class FavoriteRequest(BaseModel):
    """更新收藏"""
    favorite: bool


# ========================================================================
# 2. 解析结果 —— 后端B产出，算法消费
# ========================================================================

class SectionInfo(BaseModel):
    """论文章节"""
    heading: str = Field(..., description="章节标题")
    content: str = Field(..., description="章节文本")
    level: int = Field(1, description="层级 1=一级标题")
    page_start: int = Field(0, description="起始页码")
    page_end: int = Field(0, description="结束页码")


class FigureInfo(BaseModel):
    """图表信息"""
    id: str = ""
    number: Optional[int] = None
    caption: str = ""
    page: int = 0
    bbox: Optional[List[float]] = None


class PaperMetadata(BaseModel):
    """PDF元数据 —— pdf_parser.py 产出"""
    title: str = ""
    authors: List[str] = Field(default_factory=list)
    doi: str = ""
    journal: str = ""
    year: Optional[int] = None
    keywords: List[str] = Field(default_factory=list)


class ParsedPaper(BaseModel):
    """PDF解析完整结果"""
    paper_id: str
    full_text: str = ""
    sections: List[SectionInfo] = Field(default_factory=list)
    figures: List[FigureInfo] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)
    metadata: PaperMetadata = Field(default_factory=PaperMetadata)


# ========================================================================
# 3. 文本块 (Chunks) —— RAG向量检索用
# ========================================================================

class TextChunk(BaseModel):
    """语义文本块"""
    id: str = Field(..., description="块ID")
    paper_id: str = Field(..., description="所属论文ID")
    chunk_index: int = Field(..., description="块序号")
    text_content: str = Field(..., description="文本内容")
    preview: str = Field(..., description="前200字预览")
    section: str = Field("", description="所属章节标题")


# ========================================================================
# 4. 智能问答 (QA) —— 算法 + 后端B
# ========================================================================

class QuestionRequest(BaseModel):
    """用户提问"""
    question: str = Field(..., description="用户问题")
    paper_id: Optional[str] = Field(None, description="限定论文ID，null=跨论文")


class SourceInfo(BaseModel):
    """引用来源"""
    title: str = ""
    section: str = ""
    chunk_preview: str = ""


class QuestionResponse(BaseModel):
    """AI回答"""
    answer: str = Field(..., description="回答内容")
    intent: str = Field("", description="意图标签")
    sources: List[SourceInfo] = Field(default_factory=list, description="引用来源")
    paper_id: Optional[str] = None
    model: str = ""


# ========================================================================
# 5. 研读报告 (Report) —— 算法产出，前端B展示
# ========================================================================

class ExtractedInfo(BaseModel):
    """7大科研要素 —— 算法Agent提取"""
    research_background: str = Field("", description="研究背景")
    research_question: str = Field("", description="研究问题")
    method: str = Field("", description="研究方法")
    experiment: str = Field("", description="实验设计")
    result: str = Field("", description="研究结果")
    innovation: str = Field("", description="创新点")
    limitation: str = Field("", description="局限性")


class ReportContent(BaseModel):
    """研读报告完整内容"""
    content: str = Field("", description="Markdown格式的报告全文")
    keywords: List[str] = Field(default_factory=list)
    summary: str = ""


class ReportData(BaseModel):
    """研读报告 —— 前端B「研读报告」页用"""
    paper_id: str
    title: str = ""
    authors: List[str] = Field(default_factory=list)
    extracted: ExtractedInfo = Field(default_factory=ExtractedInfo)
    report_json: ReportContent = Field(default_factory=ReportContent)
    version: str = "1.0"
    generated_at: str = ""


# ========================================================================
# 6. 文献对比 (Compare) —— 算法
# ========================================================================

class CompareRequest(BaseModel):
    """对比请求"""
    paper_ids: List[str] = Field(..., min_length=2, max_length=3)


class DimensionItem(BaseModel):
    """对比维度"""
    key: str
    label: str
    icon: str = ""


class CompareTableRow(BaseModel):
    """对比表格中的一篇论文"""
    title: str
    research_background: str = ""
    research_question: str = ""
    method: str = ""
    experiment: str = ""
    result: str = ""
    innovation: str = ""
    limitation: str = ""


class CompareResult(BaseModel):
    """对比结果 —— 前端B「文献对比」页用"""
    ai_analysis: str = Field("", description="AI深度对比分析文本")
    common_keywords: List[str] = Field(default_factory=list)
    dimension_keys: List[DimensionItem] = Field(default_factory=list)
    comparison_table: List[CompareTableRow] = Field(default_factory=list)


# ========================================================================
# 7. 知识图谱 (Knowledge Graph) —— 算法 + 后端B
# ========================================================================

class KGNode(BaseModel):
    """图谱节点"""
    id: str
    name: str
    type: str = Field(..., description="paper / method / dataset / metric / field / concept")
    count: int = Field(0, description="出现频次")


class KGEdge(BaseModel):
    """图谱边"""
    source: str
    target: str
    relation_type: str = ""
    label: str = ""
    paper_id: str = ""


class KnowledgeGraphData(BaseModel):
    """知识图谱数据 —— 前端B「知识图谱」页用"""
    nodes: List[KGNode] = Field(default_factory=list)
    edges: List[KGEdge] = Field(default_factory=list)
    stats: Dict[str, Any] = Field(default_factory=dict)


# ========================================================================
# 8. Agent事件日志 —— 前端B「AI对话」面板
# ========================================================================

class AgentEvent(BaseModel):
    """单个Agent事件"""
    agent_name: str = Field(..., description="Agent名称: ParserAgent / ExtractorAgent 等")
    event_type: str = Field("log", description="log / warning / error / thinking")
    event_data: Dict[str, Any] = Field(default_factory=dict)
    created_at: str = ""


class AgentHistory(BaseModel):
    """Agent历史 —— 前端B调试面板用"""
    paper_id: str
    events: List[AgentEvent] = Field(default_factory=list)
    messages: List[Dict[str, Any]] = Field(default_factory=list)


# ========================================================================
# 9. 用户认证 (Auth)
# ========================================================================

class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str = Field(..., min_length=6)
    role: str = "researcher"
    email: str = ""
    display_name: str = ""


class UserInfo(BaseModel):
    """用户信息"""
    user_id: int
    username: str
    role: str
    display_name: str = ""
    email: str = ""


class LoginResponse(BaseModel):
    status: str = "success"
    token: str
    user: UserInfo


# ========================================================================
# 10. 在线阅读器 (Reader) —— 前端A
# ========================================================================

class AnnotationRequest(BaseModel):
    """创建标注"""
    page_num: int
    text: str = ""
    highlight: str = ""
    color: str = "#ffeb3b"
    note: str = ""
    bbox: Optional[List[float]] = None


class Annotation(BaseModel):
    """标注数据"""
    id: str
    page_num: int
    text: str
    highlight: str
    color: str
    note: str
    bbox: Optional[List[float]] = None
    created_at: str = ""


class BookmarkRequest(BaseModel):
    """创建书签"""
    page_num: int
    title: str = ""
    note: str = ""


class Bookmark(BaseModel):
    """书签数据"""
    id: str
    page_num: int
    title: str
    note: str
    created_at: str = ""


class ReadingProgressRequest(BaseModel):
    """更新阅读进度"""
    current_page: int
    total_pages: int
    scroll_position: float = 0.0


class ReadingProgress(BaseModel):
    """阅读进度"""
    current_page: int
    total_pages: int
    scroll_position: float
    percentage: float
    last_read_at: Optional[str] = None
    time_spent_seconds: int = 0
    completed: bool = False


class LearningNoteRequest(BaseModel):
    """创建学习笔记"""
    page_num: int = 0
    content: str
    tags: List[str] = Field(default_factory=list)


class LearningNote(BaseModel):
    """学习笔记数据"""
    id: str
    page_num: int
    content: str
    tags: List[str]
    created_at: str = ""
    updated_at: str = ""


# ========================================================================
# 11. API 端点汇总 (仅供参考，实际路由以 main.py 为准)
# ========================================================================

"""
=== 论文管理 ===
POST   /upload                          → 上传PDF
GET    /documents                       → 论文列表
GET    /documents/{paper_id}            → 论文详情
DELETE /documents/{paper_id}            → 删除论文
POST   /parse/{paper_id}               → 解析论文
PUT    /documents/{paper_id}/tags       → 更新标签 { tags: [...] }
PUT    /documents/{paper_id}/favorite   → 收藏/取消 { favorite: bool }
PUT    /documents/{paper_id}/note       → 更新备注 { note: str }

=== 智能问答 ===
POST   /qa                              → 提问 { question, paper_id? }

=== 研读报告 ===
GET    /report/{paper_id}               → 获取报告
GET    /report/{paper_id}/export        → 导出报告 ?format=docx|txt

=== 文献对比 ===
POST   /compare                         → 对比 { paper_ids: [...] }

=== 知识图谱 ===
GET    /graph                           → 全图谱数据
POST   /graph/rebuild                   → 重建图谱
GET    /graph/paper/{paper_id}          → 单论文子图

=== 在线阅读器 ===
GET    /papers/{paper_id}/pdf           → PDF文件流
GET    /papers/{paper_id}/annotations   → 标注列表
POST   /papers/{paper_id}/annotations   → 创建标注
DELETE /papers/{paper_id}/annotations/{annotation_id} → 删除标注
GET    /papers/{paper_id}/bookmarks     → 书签列表
POST   /papers/{paper_id}/bookmarks     → 创建书签
DELETE /papers/{paper_id}/bookmarks/{bookmark_id}     → 删除书签
GET    /papers/{paper_id}/reading-progress   → 阅读进度
POST   /papers/{paper_id}/reading-progress   → 更新进度
GET    /papers/{paper_id}/learning-notes     → 学习笔记列表
POST   /papers/{paper_id}/learning-notes     → 创建笔记
PUT    /papers/{paper_id}/learning-notes/{note_id} → 更新笔记
DELETE /papers/{paper_id}/learning-notes/{note_id} → 删除笔记

=== 用户认证 ===
POST   /auth/login                     → 登录
POST   /auth/register                  → 注册(管理员)
GET    /auth/me                        → 当前用户信息

=== 系统管理 ===
GET    /admin/users                    → 用户列表
PUT    /admin/users/{user_id}          → 修改用户
DELETE /admin/users/{user_id}          → 删除用户
GET    /admin/data/export              → 数据导出 ?paper_id=&format=json|csv

=== Agent ===
GET    /agent/history/{paper_id}       → Agent事件历史
GET    /agent/stats                    → Agent统计

=== 知识库 ===
GET    /knowledge-base/stats           → 知识库统计
POST   /knowledge-base/rebuild         → 重建知识库

=== 图表 ===
GET    /figures/{paper_id}             → 论文图表列表
"""
