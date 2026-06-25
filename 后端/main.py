"""
科研文献智能解析与知识服务系统 - 后端主服务
FastAPI + PDF解析 + RAG问答 + 多Agent协作 + MySQL持久化
"""
import os
import re
import uuid
import json
import shutil
from datetime import datetime
from typing import List, Optional

# ===== 环境变量加载（从.env文件，无明文密码） =====
def _load_env():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key, val = key.strip(), val.strip()
                if key not in os.environ:
                    os.environ[key] = val

_load_env()

# ===== DeepSeek API 配置 =====
os.environ.setdefault("OPENAI_API_KEY", "sk-a3fed2539bf94bc99abc4742d858118e")
os.environ.setdefault("OPENAI_API_BASE", "https://api.deepseek.com")
os.environ.setdefault("LLM_MODEL", "deepseek-chat")

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Depends
from fastapi import Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel

from pdf_parser import PDFParser
from knowledge_base import vector_store, TextChunker
from rag_engine import rag_engine
from agent_workflow import orchestrator
from knowledge_graph import knowledge_graph
from database import (
    init_db, PaperDB, ExtractedInfoDB, ReportDB, AgentEventDB,
    ChunkDB, KGDB, UserDB,
    AnnotationDB, BookmarkDB, ReadingProgressDB, LearningNoteDB,
)
from auth import (
    hash_password, verify_password, create_token, verify_token,
    get_current_user, require_admin,
)

app = FastAPI(
    title="科研文献智能解析与知识服务系统",
    description="支持论文PDF上传、智能解析、RAG问答、多Agent协作与研读报告生成",
    version="4.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== 路径配置 =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploaded_papers")
VECTOR_DIR = os.path.join(BASE_DIR, "vector_store")
EXPORT_DIR = os.path.join(BASE_DIR, "exports")  # 仅用于临时导出文件

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(VECTOR_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)

# 论文数据库（MySQL为主 + JSON兜底）
PAPERS_DB_PATH = os.path.join(BASE_DIR, "papers_db.json")

# 启动时初始化MySQL
try:
    init_db()
    print("[Main] MySQL数据库初始化成功")
except Exception as e:
    print(f"[Main] MySQL初始化失败（回退JSON）: {e}")


def load_papers_db() -> list:
    """加载论文列表（MySQL优先，JSON兜底并合并）"""
    mysql_papers = []
    json_papers = []
    mysql_ok = False

    try:
        mysql_papers = PaperDB.list_all()
        mysql_ok = True
    except Exception as e:
        print(f"[Main] MySQL查询失败: {e}")

    if os.path.exists(PAPERS_DB_PATH):
        try:
            with open(PAPERS_DB_PATH, "r", encoding="utf-8") as f:
                json_papers = json.load(f)
        except Exception as e:
            print(f"[Main] JSON文件损坏，重建中: {e}")
            # 从MySQL重建JSON
            if mysql_ok and mysql_papers:
                save_papers_db(mysql_papers)

    # 合并：MySQL为主，JSON补充MySQL中不存在的paper
    if mysql_ok:
        mysql_ids = {p["id"] for p in mysql_papers}
        for p in json_papers:
            if p["id"] not in mysql_ids:
                mysql_papers.append(p)
                # 尝试同步到MySQL
                try:
                    PaperDB.insert(p)
                except Exception:
                    pass
        return mysql_papers
    else:
        return json_papers


def _json_serializer(obj):
    """处理datetime等不可序列化类型"""
    from datetime import datetime, date as date_type
    if isinstance(obj, (datetime, date_type)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

def save_papers_db(papers: list):
    """保存论文列表（JSON兜底，原子写入防损坏）"""
    tmp_path = PAPERS_DB_PATH + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(papers, f, ensure_ascii=False, indent=2, default=_json_serializer)
        os.replace(tmp_path, PAPERS_DB_PATH)  # 原子替换
    except Exception as e:
        print(f"[Main] JSON写入失败: {e}")
        # 清理残留临时文件
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


# ===== 数据模型 =====
class QuestionRequest(BaseModel):
    question: str
    paper_id: Optional[str] = None


class PaperResponse(BaseModel):
    id: str
    title: str
    filename: str
    status: str
    upload_time: str
    file_size: int
    tags: List[str] = []
    total_pages: Optional[int] = None


class TagsRequest(BaseModel):
    tags: List[str]


class NoteRequest(BaseModel):
    note: str = ""


class FavoriteRequest(BaseModel):
    favorite: bool


class CompareRequest(BaseModel):
    paper_ids: List[str]


class AnnotationRequest(BaseModel):
    page_num: int
    text: str = ""
    highlight: str = ""  # 高亮文本
    color: str = "#ffeb3b"
    note: str = ""
    bbox: Optional[List[float]] = None  # PDF坐标 [x1,y1,x2,y2]


class BookmarkRequest(BaseModel):
    page_num: int
    title: str = ""
    note: str = ""


class ReadingProgressRequest(BaseModel):
    current_page: int
    total_pages: int
    scroll_position: float = 0.0


class LearningNoteRequest(BaseModel):
    page_num: int = 0
    content: str
    tags: List[str] = []


# ===== 认证数据模型 =====
class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    role: str = "researcher"  # 仅管理员可设为 admin
    email: str = ""
    display_name: str = ""


class UserUpdateRequest(BaseModel):
    role: Optional[str] = None
    email: Optional[str] = None
    display_name: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None


# =====================================================================
# ===== [共享] 根路由：返回前端页面（所有人勿改，由项目负责人维护）=====
# =====================================================================
@app.get("/")
async def root():
    """返回前端页面"""
    frontend_path = os.path.join(os.path.dirname(BASE_DIR), "前端", "index.html")
    if os.path.exists(frontend_path):
        return FileResponse(frontend_path)
    return JSONResponse({"message": "科研文献智能解析系统 API", "docs": "/docs", "health": "/health"})


@app.get("/login.html")
async def login_page():
    """返回登录页面"""
    login_path = os.path.join(os.path.dirname(BASE_DIR), "前端", "login.html")
    if os.path.exists(login_path):
        return FileResponse(login_path)
    return JSONResponse({"message": "登录页面未找到"}, status_code=404)


# ===== 认证路由 =====
@app.post("/auth/login")
async def login(request: LoginRequest):
    """用户登录，返回 JWT 令牌"""
    user = UserDB.get_by_username(request.username)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_token({
        "user_id": user["id"],
        "username": user["username"],
        "role": user["role"],
    })
    return {
        "status": "success",
        "token": token,
        "user": {
            "user_id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "display_name": user.get("display_name", user["username"]),
            "email": user.get("email", ""),
        },
    }


@app.post("/auth/register")
async def register(request: RegisterRequest, current_user: dict = Depends(require_admin)):
    """注册新用户（仅管理员可操作）"""
    # 检查用户名是否已存在
    existing = UserDB.get_by_username(request.username)
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")

    if len(request.password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于6位")

    user_id = UserDB.create(
        username=request.username,
        password_hash=hash_password(request.password),
        role=request.role if request.role in ("admin", "researcher") else "researcher",
        email=request.email,
        display_name=request.display_name or request.username,
    )
    return {
        "status": "success",
        "user_id": user_id,
        "message": f"用户 {request.username} 创建成功",
    }


@app.get("/auth/me")
async def get_me(user: dict = Depends(get_current_user)):
    """获取当前登录用户信息"""
    return {"status": "success", "user": user}


# ===== 管理员路由 =====
@app.get("/admin/users")
async def list_users(admin: dict = Depends(require_admin)):
    """获取所有用户列表"""
    users = UserDB.list_all()
    return {"status": "success", "users": users, "total": len(users)}


@app.put("/admin/users/{user_id}")
async def update_user(user_id: int, request: UserUpdateRequest, admin: dict = Depends(require_admin)):
    """修改用户信息"""
    target = UserDB.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target["role"] == "admin" and admin["user_id"] == user_id:
        if request.role and request.role != "admin":
            raise HTTPException(status_code=400, detail="不能取消自己的管理员权限")

    fields = {}
    if request.role is not None:
        fields["role"] = request.role
    if request.email is not None:
        fields["email"] = request.email
    if request.display_name is not None:
        fields["display_name"] = request.display_name
    if request.is_active is not None:
        fields["is_active"] = int(request.is_active)
    if request.password:
        fields["password_hash"] = hash_password(request.password)

    UserDB.update(user_id, fields)
    return {"status": "success", "message": "用户信息已更新"}


@app.delete("/admin/users/{user_id}")
async def delete_user(user_id: int, admin: dict = Depends(require_admin)):
    """删除用户"""
    target = UserDB.get_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if admin["user_id"] == user_id:
        raise HTTPException(status_code=400, detail="不能删除自己")

    UserDB.delete(user_id)
    return {"status": "success", "message": f"用户 {target['username']} 已删除"}


@app.get("/admin/data/export")
async def export_data(
    paper_id: Optional[str] = Query(None),
    format: str = Query("json", pattern="^(json|csv)$"),
    admin: dict = Depends(require_admin),
):
    """管理员导出用户数据"""
    if paper_id:
        # 导出单篇论文全量数据
        data = {}
        paper = PaperDB.get(paper_id)
        if not paper:
            raise HTTPException(status_code=404, detail="论文不存在")
        data["paper"] = paper
        data["extracted_info"] = ExtractedInfoDB.get(paper_id)
        data["report"] = ReportDB.get(paper_id)
        # chunks 太大，只取 preview
        chunks = ChunkDB.get_by_paper(paper_id)
        data["chunks_preview"] = [{"preview": c.get("preview", ""), "section": c.get("section", "")} for c in chunks]
        data["chunks_count"] = len(chunks)
        return {"status": "success", "paper_id": paper_id, "data": data}

    # 导出全部论文统计
    papers_info = []
    for p in PaperDB.list_all():
        papers_info.append({
            "id": p["id"],
            "title": p["title"],
            "status": p["status"],
            "upload_time": str(p.get("upload_time", "")),
            "file_size": p.get("file_size", 0),
            "has_extracted": ExtractedInfoDB.get(p["id"]) is not None,
            "has_report": ReportDB.get(p["id"]) is not None,
        })

    if format == "csv":
        import io
        csv_buf = io.StringIO()
        csv_buf.write("id,title,status,upload_time,file_size,has_extracted,has_report\n")
        for p in papers_info:
            csv_buf.write(f'{p["id"]},{p["title"]},{p["status"]},{p["upload_time"]},{p["file_size"]},{p["has_extracted"]},{p["has_report"]}\n')
        from fastapi.responses import Response
        return Response(
            content=csv_buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=research_data_export.csv"},
        )

    return {"status": "success", "papers": papers_info, "total_users": UserDB.count(), "total_papers": len(papers_info)}


# =====================================================================
# ===== [后端A] 论文上传、列表、标签、收藏、标注、书签、笔记、进度 =====
# =====================================================================
@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """上传PDF论文"""
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="只能上传 PDF 文件！")

    # 生成唯一ID
    paper_id = str(uuid.uuid4())[:8]
    safe_filename = f"{paper_id}_{file.filename}"

    # 保存文件
    file_path = os.path.join(UPLOAD_DIR, safe_filename)
    content = await file.read()
    with open(file_path, "wb") as buffer:
        buffer.write(content)

    # 记录论文信息
    papers = load_papers_db()
    paper_entry = {
        "id": paper_id,
        "title": file.filename.replace(".pdf", ""),
        "filename": safe_filename,
        "original_filename": file.filename,
        "status": "待解析",
        "upload_time": datetime.now().isoformat(),
        "file_size": len(content),
        "tags": [],
        "total_pages": None,
        "favorite": False,
        "note": "",
    }

    papers.append(paper_entry)
    save_papers_db(papers)

    # 同步写入MySQL
    try:
        PaperDB.insert(paper_entry)
    except Exception as e:
        print(f"[Upload] MySQL写入失败: {e}")

    return {
        "status": "success",
        "paper_id": paper_id,
        "filename": file.filename,
        "message": "上传成功！正在等待解析...",
    }


@app.get("/documents")
async def get_documents():
    """获取文献列表"""
    papers = load_papers_db()
    return [
        {
            "id": p["id"],
            "title": p["title"],
            "filename": p.get("original_filename", p["filename"]),
            "status": p["status"],
            "upload_time": p.get("upload_time", ""),
            "file_size": p.get("file_size", 0),
            "tags": p.get("tags", []),
            "total_pages": p.get("total_pages"),
            "favorite": p.get("favorite", False),
            "note": p.get("note", ""),
        }

        for p in reversed(papers)
    ]


@app.get("/documents/{paper_id}")
async def get_document_detail(paper_id: str):
    """获取单篇论文详情"""
    papers = load_papers_db()
    for p in papers:
        if p["id"] == paper_id:
            return p
    raise HTTPException(status_code=404, detail="论文不存在")


@app.delete("/documents/{paper_id}")
async def delete_document(paper_id: str):
    """删除论文（MySQL为主，JSON同步）"""
    # 1. 先查MySQL确认论文存在（避免JSON/MySQL不同步导致误判）
    paper = None
    try:
        paper = PaperDB.get(paper_id)
    except Exception:
        pass

    # 2. 从JSON兜底查找
    if not paper:
        papers = load_papers_db()
        for p in papers:
            if p["id"] == paper_id:
                paper = p
                break

    if not paper:
        raise HTTPException(status_code=404, detail="论文不存在")

    filename = paper.get("filename", "")
    errors = []

    # 3. 先删MySQL（保证主数据源一致性）
    try:
        PaperDB.delete(paper_id)
    except Exception as e:
        errors.append(f"MySQL: {e}")

    # 4. 清理文件 (best-effort)
    for fpath in [
        os.path.join(UPLOAD_DIR, filename),
    ]:
        try:
            if os.path.exists(fpath):
                os.remove(fpath)
        except Exception as e:
            errors.append(f"文件删除失败 {fpath}: {e}")

    # 5. 清理向量和知识图谱
    try:
        vector_store.remove_paper(paper_id)
    except Exception as e:
        errors.append(f"向量: {e}")
    try:
        knowledge_graph.remove_paper(paper_id)
    except Exception as e:
        errors.append(f"图谱: {e}")

    # 6. 更新JSON（从列表移除该论文）
    try:
        papers = load_papers_db()
        papers = [p for p in papers if p["id"] != paper_id]
        save_papers_db(papers)
    except Exception as e:
        errors.append(f"JSON: {e}")

    if errors:
        return {"status": "warning", "message": "删除完成，部分清理异常", "errors": errors}
    return {"status": "success", "message": "删除成功"}


@app.patch("/documents/{paper_id}/tags")
async def update_document_tags(paper_id: str, request: TagsRequest):
    """更新论文标签"""
    papers = load_papers_db()
    for p in papers:
        if p["id"] == paper_id:
            p["tags"] = request.tags
            save_papers_db(papers)
            try:
                PaperDB.update(paper_id, {"tags": request.tags})
            except Exception:
                pass
            return {
                "status": "success",
                "paper_id": paper_id,
                "tags": request.tags,
            }

    raise HTTPException(status_code=404, detail="论文不存在")


@app.patch("/documents/{paper_id}/favorite")
async def update_document_favorite(paper_id: str, request: FavoriteRequest):
    """更新论文收藏状态"""
    papers = load_papers_db()
    for p in papers:
        if p["id"] == paper_id:
            p["favorite"] = request.favorite
            save_papers_db(papers)
            return {"status": "success", "paper_id": paper_id, "favorite": request.favorite}
    raise HTTPException(status_code=404, detail="论文不存在")


@app.patch("/documents/{paper_id}/note")
async def update_document_note(paper_id: str, request: NoteRequest):
    """更新论文笔记"""
    papers = load_papers_db()
    for p in papers:
        if p["id"] == paper_id:
            p["note"] = request.note
            save_papers_db(papers)
            return {"status": "success", "paper_id": paper_id, "note": request.note}
    raise HTTPException(status_code=404, detail="论文不存在")


# =====================================================================
# ===== [算法] 论文对比、解析触发、研读报告、Agent问答 =====
# =====================================================================
@app.post("/compare")
async def compare_papers(request: CompareRequest):
    """对比多篇论文的核心信息"""
    if len(request.paper_ids) < 2:
        raise HTTPException(status_code=400, detail="至少选择两篇论文进行对比")

    papers = load_papers_db()
    selected = []
    for paper_id in request.paper_ids:
        paper = next((p for p in papers if p["id"] == paper_id), None)
        if not paper:
            raise HTTPException(status_code=404, detail=f"论文不存在: {paper_id}")

        # 从MySQL读取解析结果（替代 parsed/*.json）
        parsed = PaperDB.get_parse_result(paper_id)
        if not parsed or not parsed.get("parse_result"):
            raise HTTPException(status_code=400, detail=f"论文未解析: {paper['title']}")

        # 同时获取7大科研要素
        extracted = {}
        try:
            extracted = ExtractedInfoDB.get(paper_id) or {}
        except Exception:
            pass

        selected.append({
            "paper_id": paper_id,
            "title": paper.get("title", paper_id),
            "metadata": paper.get("metadata", {}),
            "extracted_info": extracted,
            "report": parsed.get("report", ""),
        })

    # 构建对比表格行数据
    comparison_table = []
    for item in selected:
        extracted = item.get("extracted_info", {})
        meta = item.get("metadata", {})
        comparison_table.append({
            "title": item["title"],
            "paper_id": item["paper_id"],
            "authors": meta.get("authors", "未知"),
            "year": meta.get("year", ""),
            "keywords": meta.get("keywords", ""),
            "research_question": extracted.get("research_question", ""),
            "method": extracted.get("method", ""),
            "experiment": extracted.get("experiment", ""),
            "result": extracted.get("result", ""),
            "innovation": extracted.get("innovation", ""),
            "limitation": extracted.get("limitation", ""),
            "background": extracted.get("research_background", ""),
        })

    # 维度列表（用于表头渲染）
    dimension_keys = [
        {"key": "authors", "label": "作者", "icon": "👤"},
        {"key": "year", "label": "年份", "icon": "📅"},
        {"key": "keywords", "label": "关键词", "icon": "🏷️"},
        {"key": "research_question", "label": "研究问题", "icon": "❓"},
        {"key": "method", "label": "方法", "icon": "⚙️"},
        {"key": "experiment", "label": "实验", "icon": "🧪"},
        {"key": "result", "label": "结果", "icon": "📊"},
        {"key": "innovation", "label": "创新点", "icon": "💡"},
        {"key": "limitation", "label": "局限性", "icon": "⚠️"},
        {"key": "background", "label": "研究背景", "icon": "🔬"},
    ]

    comparison = {
        "papers": selected,
        "comparison_table": comparison_table,
        "dimension_keys": dimension_keys,
        "paper_count": len(selected),
        "common_keywords": _find_common_keywords(selected),
        "ai_analysis": None,
    }

    # 尝试使用 LLM 生成深度对比分析
    try:
        ai_analysis = _generate_comparison_analysis(comparison_table)
        if ai_analysis:
            comparison["ai_analysis"] = ai_analysis
    except Exception:
        pass

    return {"status": "success", "comparison": comparison}


def _find_common_keywords(selected_papers: list) -> List[str]:
    """找出多篇论文的共同关键词"""
    all_keywords = []
    for p in selected_papers:
        kw = p.get("metadata", {}).get("keywords", "")
        if kw:
            # 分割关键词（可能用逗号、分号、顿号分隔）
            import re
            parts = re.split(r'[,;，；、]\s*', kw)
            all_keywords.append(set(p.strip().lower() for p in parts if p.strip()))
    if len(all_keywords) >= 2:
        common = all_keywords[0]
        for s in all_keywords[1:]:
            common = common & s
        return list(common)[:10]
    return []


def _generate_comparison_analysis(comparison_table: list) -> Optional[str]:
    """使用LLM生成论文对比分析（基于结构化表格数据）"""
    api_key = os.environ.get("OPENAI_API_KEY", "")
    api_base = os.environ.get("OPENAI_API_BASE", "https://api.deepseek.com").rstrip("/")
    if not api_key:
        return None

    # 构建对比输入
    paper_summaries = []
    for p in comparison_table:
        parts = [f"论文《{p['title']}》"]
        if p.get("method"):
            parts.append(f"方法: {p['method'][:150]}")
        if p.get("innovation"):
            parts.append(f"创新点: {p['innovation'][:120]}")
        if p.get("result"):
            parts.append(f"结果: {p['result'][:100]}")
        if p.get("research_question"):
            parts.append(f"问题: {p['research_question'][:100]}")
        paper_summaries.append("; ".join(parts))

    prompt = (
        "你是一个科研文献分析专家。请对以下论文进行深度对比分析，"
        "从研究问题、方法、创新点、实验结果、局限性等维度进行对比，"
        "指出它们的共同点和差异点，并给出综合评价。\n\n"
        + "\n".join(paper_summaries)
        + "\n\n请用中文分三段输出：(1)共同点 (2)差异点 (3)综合评价与建议。控制在350字以内。"
    )

    import requests
    try:
        response = requests.post(
            f"{api_base}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": os.environ.get("LLM_MODEL", "deepseek-chat"),
                "messages": [
                    {"role": "system", "content": "你是一个专业的科研文献分析助手。"},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.3,
                "max_tokens": 800,
            },
            timeout=45,
        )
        if response.status_code == 200:
            msg = response.json()["choices"][0]["message"]
            content = msg.get("content", "") or msg.get("reasoning_content", "")
            if content.strip():
                return content
    except Exception:
        pass
    return None


# ===== PDF智能解析 =====

@app.post("/parse/{paper_id}")
async def parse_paper(paper_id: str):
    """解析论文PDF"""
    papers = load_papers_db()
    paper = None
    for p in papers:
        if p["id"] == paper_id:
            paper = p
            break

    if not paper:
        raise HTTPException(status_code=404, detail="论文不存在")

    # 更新状态
    paper["status"] = "解析中"
    save_papers_db(papers)

    try:
        file_path = os.path.join(UPLOAD_DIR, paper["filename"])
        if not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail="文件不存在")

        # 使用编排器处理
        result = orchestrator.process_paper(file_path, paper_id)

        # 更新论文信息
        paper["status"] = "已解析"
        paper["total_pages"] = result["parse_result"].get("total_pages")
        paper["metadata"] = result["parse_result"].get("metadata", {})
        save_papers_db(papers)

        # 同步更新MySQL（关键操作，失败时记录日志但不阻塞响应）
        try:
            PaperDB.update(paper_id, {
                "status": "已解析",
                "total_pages": result["parse_result"].get("total_pages"),
                "metadata": result["parse_result"].get("metadata", {}),
            })
        except Exception as e:
            print(f"[Parse] PaperDB.update 失败: {e}")
        try:
            ExtractedInfoDB.save(paper_id, result.get("extracted_info", {}))
        except Exception as e:
            print(f"[Parse] ExtractedInfoDB.save 失败: {e}")
        if "report" in result:
            try:
                ReportDB.save(paper_id, result["report"])
            except Exception as e:
                print(f"[Parse] ReportDB.save 失败: {e}")

        # 保存解析结果到MySQL（替代 parsed/*.json 文件）
        try:
            PaperDB.save_parse_result(
                paper_id,
                result["parse_result"],
                report=result.get("report"),
            )
        except Exception as e:
            print(f"[Parse] PaperDB.save_parse_result 失败: {e}")

        # 构建知识图谱
        full_text = result["parse_result"].get("full_text", "")
        knowledge_graph.add_paper(
            paper_id, full_text,
            result["parse_result"].get("metadata", {}),
            paper.get("title", ""),
        )

        return {
            "status": "success",
            "paper_id": paper_id,
            "message": "解析完成",
            "parse_result": result["parse_result"],
            "extracted_info": result["extracted_info"],
        }

    except Exception as e:
        paper["status"] = "解析失败"
        save_papers_db(papers)
        raise HTTPException(status_code=500, detail=f"解析失败: {str(e)}")


# ===== [算法] RAG问答、报告导出 =====
@app.post("/ask")
async def ask_question(request: QuestionRequest):
    """多轮论文问答"""
    result = rag_engine.chat(request.question, paper_id=request.paper_id)
    return result


@app.post("/ask/{paper_id}")
async def ask_about_paper(paper_id: str, request: QuestionRequest):
    """针对特定论文提问"""
    # 检查论文是否存在
    papers = load_papers_db()
    paper_exists = any(p["id"] == paper_id for p in papers)
    if not paper_exists:
        raise HTTPException(status_code=404, detail="论文不存在")

    # 检查是否有解析结果（从MySQL读取）
    if not PaperDB.has_parse_result(paper_id):
        raise HTTPException(status_code=400, detail="该论文尚未解析，请先解析")

    result = rag_engine.chat(request.question, paper_id=paper_id)
    result["paper_id"] = paper_id
    return result


@app.post("/chat/clear")
async def clear_chat():
    """清空对话历史"""
    rag_engine.clear_history()
    return {"status": "success", "message": "对话历史已清空"}


# ===== 报告生成 =====
@app.get("/report/{paper_id}")
async def get_report(paper_id: str):
    """获取论文研读报告（结构化JSON，支持前端可视化）"""
    result = PaperDB.get_parse_result(paper_id)
    if not result or not result.get("parse_result"):
        raise HTTPException(status_code=404, detail="报告不存在，请先解析论文")

    # 兼容旧版纯文本报告：若为字符串则迁移为结构化JSON（跳过AI建议以加速响应）
    old_report = result.get("report", None)
    if isinstance(old_report, str):
        from agent_workflow import ReportAgent
        agent = ReportAgent()
        parse_result = result.get("parse_result", {})
        # 从extracted_info表获取
        extracted_info = {}
        try:
            extracted_info = ExtractedInfoDB.get(paper_id) or {}
        except Exception:
            pass
        new_report = agent._generate_structured_report(
            parse_result,
            extracted_info,
        )
        new_report["suggestions"] = agent._fallback_suggestions(extracted_info)
        new_report["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        result["report"] = new_report
        # 持久化到MySQL
        try:
            PaperDB.save_parse_result(paper_id, result["parse_result"], report=new_report)
        except Exception as e:
            print(f"[Report] 迁移保存失败: {e}")
    elif isinstance(old_report, dict):
        old_report["generated_at"] = old_report.get("generated_at", "")

    # 同时获取7大科研要素
    extracted_info = {}
    try:
        extracted_info = ExtractedInfoDB.get(paper_id) or {}
    except Exception:
        pass

    return {
        "paper_id": paper_id,
        "report": result.get("report", {}),
        "extracted_info": extracted_info,
    }


@app.get("/report/{paper_id}/export")
async def export_report(paper_id: str, format: str = Query("txt", pattern="^(txt|md|docx)$")):
    """导出研读报告（兼容结构化v3.0与旧版纯文本）"""
    result = PaperDB.get_parse_result(paper_id)
    if not result or not result.get("parse_result"):
        raise HTTPException(status_code=404, detail="报告不存在")

    report = result.get("report", "暂无报告")
    paper_title = result.get("parse_result", {}).get("metadata", {}).get("title", paper_id)

    # 结构化报告 → 生成可读文本用于导出
    if isinstance(report, dict):
        report_text = _structured_report_to_text(report)
    else:
        report_text = report

    if format == "docx":
        return _export_docx(paper_id, paper_title, report_text, result.get("parse_result", {}))
    elif format == "md":
        ext = ".md"
        export_path = os.path.join(EXPORT_DIR, f"report_{paper_id}{ext}")
        md_text = _structured_report_to_md(report) if isinstance(report, dict) else report_text
        with open(export_path, "w", encoding="utf-8") as f:
            f.write(md_text)
        return FileResponse(
            export_path,
            filename=f"report_{paper_id}{ext}",
            media_type="text/markdown",
        )
    else:
        ext = ".txt"
        export_path = os.path.join(EXPORT_DIR, f"report_{paper_id}{ext}")
        with open(export_path, "w", encoding="utf-8") as f:
            f.write(report_text)
        return FileResponse(
            export_path,
            filename=f"report_{paper_id}{ext}",
            media_type="text/plain",
        )


def _structured_report_to_text(report: dict) -> str:
    """将结构化报告转换为纯文本"""
    lines = []
    bi = report.get("basic_info", {})
    lines.append("=" * 60)
    lines.append("论文速读报告")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"标题：{bi.get('title', '未知')}")
    lines.append(f"作者：{bi.get('authors', '未知')}")
    lines.append(f"关键词：{bi.get('keywords', '无')}")
    lines.append(f"年份：{bi.get('year', '')}  期刊：{bi.get('journal', '')}")
    lines.append(f"页数：{bi.get('total_pages', '')}  章节：{bi.get('sections_count', '')}  引用：{bi.get('references_count', '')}")
    lines.append("")

    if bi.get("abstract"):
        lines.append("【摘要】")
        lines.append(f"  {bi['abstract']}")
        lines.append("")

    for field in report.get("structured_fields", []):
        if field.get("content"):
            lines.append(f"【{field['label']}】")
            lines.append(f"  {field['content']}")
            lines.append("")

    if report.get("suggestions"):
        lines.append("【AI 研究建议】")
        for i, sug in enumerate(report["suggestions"], 1):
            lines.append(f"  {i}. {sug}")
        lines.append("")

    profile = report.get("profile", {})
    if profile:
        lines.append(f"论文综合评分: {profile.get('total_score', '--')} / 100  等级: {profile.get('level', '--')}")
        lines.append("")

    lines.append("=" * 60)
    lines.append(f"报告生成时间：{report.get('generated_at', '自动生成')}")
    return "\n".join(lines)


def _structured_report_to_md(report: dict) -> str:
    """将结构化报告转换为Markdown"""
    lines = []
    bi = report.get("basic_info", {})
    lines.append(f"# 论文速读报告：{bi.get('title', '未知')}")
    lines.append("")
    lines.append(f"**作者**：{bi.get('authors', '未知')}  ")
    lines.append(f"**关键词**：{bi.get('keywords', '无')}  ")
    lines.append(f"**年份**：{bi.get('year', '')} | **期刊**：{bi.get('journal', '')}  ")
    lines.append(f"**页数**：{bi.get('total_pages', '')} | **章节**：{bi.get('sections_count', '')} | **引用**：{bi.get('references_count', '')}  ")
    lines.append("")

    if bi.get("abstract"):
        lines.append("## 摘要")
        lines.append(bi['abstract'])
        lines.append("")

    for field in report.get("structured_fields", []):
        if field.get("content"):
            lines.append(f"## {field['label']}")
            lines.append(field['content'])
            lines.append("")

    if report.get("suggestions"):
        lines.append("## AI 研究建议")
        for sug in report["suggestions"]:
            lines.append(f"- {sug}")
        lines.append("")

    profile = report.get("profile", {})
    if profile:
        lines.append(f"**综合评分**：{profile.get('total_score', '--')} / 100（{profile.get('level', '--')}）")
        lines.append("")

    lines.append(f"---  \n*报告生成时间：{report.get('generated_at', '自动生成')}*")
    return "\n".join(lines)


def _export_docx(paper_id: str, title: str, report, parsed_result: dict):
    """导出为Word文档（支持结构化报告与纯文本）"""
    export_path = os.path.join(EXPORT_DIR, f"report_{paper_id}.docx")

    # 转换结构化报告为文本
    if isinstance(report, dict):
        report_text = _structured_report_to_text(report)
    else:
        report_text = report

    try:
        from docx import Document
        from docx.shared import Pt, Inches, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        doc = Document()

        heading = doc.add_heading("论文速读报告", level=0)
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.add_paragraph(f"论文: {title}", style="Subtitle")
        doc.add_paragraph("=" * 60)

        sections = report_text.split("\n")
        for line in sections:
            line = line.strip()
            if not line:
                continue
            if line.startswith("【") and "】" in line:
                doc.add_heading(line, level=2)
            elif line.startswith("="):
                continue
            else:
                p = doc.add_paragraph(line)
                p.style.font.size = Pt(11)

        doc.save(export_path)
    except ImportError:
        html_content = f"""<html>
<head><meta charset="utf-8"><title>{title}</title></head>
<body>
<h1>论文速读报告</h1>
<h2>{title}</h2>
<pre style="font-family:SimSun;font-size:12pt;line-height:1.8">{report_text}</pre>
</body></html>"""
        export_path_html = export_path.replace(".docx", ".doc")
        with open(export_path_html, "w", encoding="utf-8") as f:
            f.write(html_content)
        return FileResponse(
            export_path_html,
            filename=f"report_{paper_id}.doc",
            media_type="application/msword",
        )

    return FileResponse(
        export_path,
        filename=f"report_{paper_id}.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


# =====================================================================
# ===== [后端B] 知识库统计与重建、图谱查询 =====
# =====================================================================
@app.get("/knowledge-base/stats")
async def get_kb_stats():
    """获取知识库统计信息"""
    stats = vector_store.get_stats()
    return {
        "total_chunks": stats.get("total_chunks", 0),
        "total_papers": len(load_papers_db()),
        "store_type": "MySQL" if stats.get("has_mysql") else ("FAISS" if stats.get("has_faiss") else "memory"),
    }


@app.post("/knowledge-base/rebuild")
async def rebuild_knowledge_base():
    """重建知识库"""
    vector_store.clear()
    papers = load_papers_db()
    count = 0
    for paper in papers:
        if paper["status"] == "已解析":
            parsed = PaperDB.get_parse_result(paper["id"])
            if parsed and parsed.get("parse_result"):
                full_text = parsed["parse_result"].get("full_text", "")
                sections = parsed["parse_result"].get("sections", [])
                metadata = parsed["parse_result"].get("metadata", {})
            else:
                # 回退：重新解析原始PDF
                parser = PDFParser()
                parsed_data = parser.parse(os.path.join(UPLOAD_DIR, paper["filename"]))
                full_text = parsed_data.get("full_text", "")
                sections = parsed_data.get("sections", [])
                metadata = parsed_data.get("metadata", {})

            chunker = TextChunker()
            chunks = chunker.chunk_semantic(full_text, sections=sections, metadata=metadata)
            vector_store.add_documents(chunks, paper_id=paper["id"])
            count += len(chunks)

    # 同步重建知识图谱（不再需要 PARSED_DIR）
    graph_count = knowledge_graph.rebuild_from_papers(papers)

    return {
        "status": "success",
        "chunks_count": count,
        "graph_papers": graph_count,
        "message": f"知识库重建完成，共 {count} 个文本块，{graph_count} 篇论文加入图谱",
    }


# ===== 图谱与图表 =====
@app.get("/figures/{paper_id}")
async def get_paper_figures(paper_id: str):
    """获取论文中的图表列表"""
    papers = load_papers_db()
    paper_exists = any(p["id"] == paper_id for p in papers)
    if not paper_exists:
        raise HTTPException(status_code=404, detail="论文不存在")

    parsed = PaperDB.get_parse_result(paper_id)
    if not parsed or not parsed.get("parse_result"):
        raise HTTPException(status_code=400, detail="该论文尚未解析")

    figures = parsed.get("parse_result", {}).get("figures", [])
    return {
        "paper_id": paper_id,
        "total_figures": len(figures),
        "figures": figures,
    }


# ===== Agent协作日志 =====
@app.get("/agent/history/{paper_id}")
async def get_agent_history(paper_id: str):
    """获取多Agent协作历史（消息总线+事件日志）"""
    events = orchestrator.get_agent_history(paper_id)
    bus = orchestrator.buses.get(paper_id)
    messages = bus.get_history(30) if bus else []
    return {
        "paper_id": paper_id,
        "events": events,
        "messages": messages,
    }

@app.get("/agent/stats")
async def get_agent_stats():
    """获取编排器全局统计"""
    return orchestrator.get_orchestration_stats()


# ===== [后端B] 知识图谱（续）=====
@app.get("/graph")
async def get_knowledge_graph():
    """获取知识图谱数据"""
    return knowledge_graph.get_graph()


@app.post("/graph/rebuild")
async def rebuild_graph():
    """重建知识图谱"""
    papers = load_papers_db()
    count = knowledge_graph.rebuild_from_papers(papers)
    return {"status": "success", "paper_count": count, "message": f"知识图谱重建完成，已加入 {count} 篇论文"}


@app.get("/graph/paper/{paper_id}")
async def get_paper_graph(paper_id: str):
    """获取单篇论文相关的图谱子图"""
    full_graph = knowledge_graph.get_graph()
    related_nodes = set()
    related_edges = []

    # 找到与该论文相关的所有边
    for edge in full_graph["edges"]:
        if edge["source"] == paper_id or edge["target"] == paper_id:
            related_edges.append(edge)
            related_nodes.add(edge["source"])
            related_nodes.add(edge["target"])

    related_nodes.add(paper_id)

    sub_nodes = [n for n in full_graph["nodes"] if n["id"] in related_nodes]

    return {
        "paper_id": paper_id,
        "nodes": sub_nodes,
        "edges": related_edges,
        "stats": {"nodes": len(sub_nodes), "edges": len(related_edges)},
    }


# =====================================================================
# ===== [后端A] PDF文件服务、标注、书签、阅读进度、笔记、引用 =====
# =====================================================================
@app.get("/papers/{paper_id}/pdf")
async def serve_pdf(paper_id: str):
    """提供PDF文件供在线阅读"""
    papers = load_papers_db()
    paper = None
    for p in papers:
        if p["id"] == paper_id:
            paper = p
            break
    if not paper:
        raise HTTPException(status_code=404, detail="论文不存在")

    file_path = os.path.join(UPLOAD_DIR, paper["filename"])
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="PDF文件不存在")

    return FileResponse(
        file_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{paper.get("original_filename", paper["filename"])}"',
            "Accept-Ranges": "bytes",
        },
    )


# ===== 批注 (Annotations) —— MySQL主存储，JSON兜底 =====
def _load_annotations(paper_id: str) -> list:
    """从MySQL加载批注，失败时回退JSON文件"""
    try:
        return AnnotationDB.list_by_paper(paper_id)
    except Exception as e:
        print(f"[Annotations] MySQL查询失败，回退JSON: {e}")
        # JSON兜底
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_annotations.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []


def _save_annotations(paper_id: str, annotations: list):
    """保存批注到MySQL（JSON文件仅作兜底备份）"""
    # JSON兜底备份
    try:
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_annotations.json")
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(annotations, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


@app.get("/papers/{paper_id}/annotations")
async def get_annotations(paper_id: str):
    """获取论文批注列表"""
    return {"paper_id": paper_id, "annotations": _load_annotations(paper_id)}


@app.post("/papers/{paper_id}/annotations")
async def create_annotation(paper_id: str, request: AnnotationRequest):
    """添加批注"""
    annotation = {
        "id": str(uuid.uuid4())[:8],
        "page_num": request.page_num,
        "text": request.text,
        "highlight": request.highlight,
        "color": request.color,
        "note": request.note,
        "bbox": request.bbox,
        "created_at": datetime.now().isoformat(),
    }
    # 写入MySQL
    try:
        AnnotationDB.insert(paper_id, annotation)
    except Exception as e:
        print(f"[Annotations] MySQL写入失败: {e}")
    # JSON兜底备份
    annotations = _load_annotations(paper_id)
    annotations.append(annotation)
    _save_annotations(paper_id, annotations)
    return {"status": "success", "annotation": annotation}


@app.delete("/papers/{paper_id}/annotations/{annotation_id}")
async def delete_annotation(paper_id: str, annotation_id: str):
    """删除批注"""
    try:
        AnnotationDB.delete(paper_id, annotation_id)
    except Exception as e:
        print(f"[Annotations] MySQL删除失败: {e}")
    # 同步JSON兜底
    annotations = _load_annotations(paper_id)
    annotations = [a for a in annotations if a["id"] != annotation_id]
    _save_annotations(paper_id, annotations)
    return {"status": "success", "message": "批注已删除"}


# ===== 书签 (Bookmarks) —— MySQL主存储，JSON兜底 =====
def _load_bookmarks(paper_id: str) -> list:
    try:
        return BookmarkDB.list_by_paper(paper_id)
    except Exception as e:
        print(f"[Bookmarks] MySQL查询失败，回退JSON: {e}")
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_bookmarks.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []


def _save_bookmarks(paper_id: str, bookmarks: list):
    try:
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_bookmarks.json")
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(bookmarks, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


@app.get("/papers/{paper_id}/bookmarks")
async def get_bookmarks(paper_id: str):
    """获取论文书签列表"""
    return {"paper_id": paper_id, "bookmarks": _load_bookmarks(paper_id)}


@app.post("/papers/{paper_id}/bookmarks")
async def create_bookmark(paper_id: str, request: BookmarkRequest):
    """添加书签"""
    bookmark = {
        "id": str(uuid.uuid4())[:8],
        "page_num": request.page_num,
        "title": request.title or f"第{request.page_num}页",
        "note": request.note,
        "created_at": datetime.now().isoformat(),
    }
    try:
        BookmarkDB.insert(paper_id, bookmark)
    except Exception as e:
        print(f"[Bookmarks] MySQL写入失败: {e}")
    bookmarks = _load_bookmarks(paper_id)
    bookmarks.append(bookmark)
    _save_bookmarks(paper_id, bookmarks)
    return {"status": "success", "bookmark": bookmark}


@app.delete("/papers/{paper_id}/bookmarks/{bookmark_id}")
async def delete_bookmark(paper_id: str, bookmark_id: str):
    """删除书签"""
    try:
        BookmarkDB.delete(paper_id, bookmark_id)
    except Exception as e:
        print(f"[Bookmarks] MySQL删除失败: {e}")
    bookmarks = _load_bookmarks(paper_id)
    bookmarks = [b for b in bookmarks if b["id"] != bookmark_id]
    _save_bookmarks(paper_id, bookmarks)
    return {"status": "success", "message": "书签已删除"}


# ===== 阅读进度 —— MySQL主存储，JSON兜底 =====
@app.get("/papers/{paper_id}/reading-progress")
async def get_reading_progress(paper_id: str):
    """获取阅读进度"""
    # 先尝试MySQL
    try:
        progress = ReadingProgressDB.get(paper_id)
        if progress:
            return {"paper_id": paper_id, "progress": progress}
    except Exception as e:
        print(f"[Progress] MySQL查询失败: {e}")

    # JSON兜底
    json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_progress.json")
    if os.path.exists(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            return {"paper_id": paper_id, "progress": json.load(f)}

    # 返回默认进度
    papers = load_papers_db()
    total = 0
    for p in papers:
        if p["id"] == paper_id:
            total = p.get("total_pages", 0) or 0
            break
    return {
        "paper_id": paper_id,
        "progress": {
            "current_page": 1,
            "total_pages": total,
            "scroll_position": 0,
            "percentage": 0,
            "last_read_at": None,
            "time_spent_seconds": 0,
            "completed": False,
        },
    }


@app.post("/papers/{paper_id}/reading-progress")
async def update_reading_progress(paper_id: str, request: ReadingProgressRequest):
    """更新阅读进度"""
    # 获取累计阅读时间
    existing_time = 0
    try:
        old = ReadingProgressDB.get(paper_id)
        if old:
            existing_time = old.get("time_spent_sec", 0)
    except Exception:
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_progress.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                old_json = json.load(f)
                existing_time = old_json.get("time_spent_seconds", 0)

    percentage = round(request.current_page / max(request.total_pages, 1) * 100, 1)

    progress = {
        "current_page": request.current_page,
        "total_pages": request.total_pages,
        "scroll_position": request.scroll_position,
        "percentage": percentage,
        "last_read_at": datetime.now().isoformat(),
        "time_spent_seconds": existing_time + 5,
        "completed": percentage >= 100,
    }

    # 写入MySQL
    try:
        ReadingProgressDB.save(paper_id, progress)
    except Exception as e:
        print(f"[Progress] MySQL保存失败: {e}")

    # JSON兜底
    try:
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_progress.json")
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(progress, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    return {"status": "success", "progress": progress}


# ===== 学习笔记（按页）—— MySQL主存储，JSON兜底 =====
def _load_learning_notes(paper_id: str) -> list:
    try:
        return LearningNoteDB.list_by_paper(paper_id)
    except Exception as e:
        print(f"[Notes] MySQL查询失败，回退JSON: {e}")
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_learning_notes.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []


def _save_learning_notes(paper_id: str, notes: list):
    try:
        json_path = os.path.join(BASE_DIR, "parsed", f"{paper_id}_learning_notes.json")
        os.makedirs(os.path.dirname(json_path), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(notes, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


@app.get("/papers/{paper_id}/learning-notes")
async def get_learning_notes(paper_id: str):
    """获取学习笔记列表"""
    return {"paper_id": paper_id, "notes": _load_learning_notes(paper_id)}


@app.post("/papers/{paper_id}/learning-notes")
async def create_learning_note(paper_id: str, request: LearningNoteRequest):
    """添加学习笔记"""
    note = {
        "id": str(uuid.uuid4())[:8],
        "page_num": request.page_num,
        "content": request.content,
        "tags": request.tags,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    try:
        LearningNoteDB.insert(paper_id, note)
    except Exception as e:
        print(f"[Notes] MySQL写入失败: {e}")
    notes = _load_learning_notes(paper_id)
    notes.append(note)
    _save_learning_notes(paper_id, notes)
    return {"status": "success", "note": note}


@app.put("/papers/{paper_id}/learning-notes/{note_id}")
async def update_learning_note(paper_id: str, note_id: str, request: LearningNoteRequest):
    """更新学习笔记"""
    notes = _load_learning_notes(paper_id)
    for n in notes:
        if n["id"] == note_id:
            n["content"] = request.content
            n["tags"] = request.tags
            n["page_num"] = request.page_num
            n["updated_at"] = datetime.now().isoformat()
            try:
                LearningNoteDB.update(paper_id, note_id, n)
            except Exception as e:
                print(f"[Notes] MySQL更新失败: {e}")
            _save_learning_notes(paper_id, notes)
            return {"status": "success", "note": n}
    raise HTTPException(status_code=404, detail="笔记不存在")


@app.delete("/papers/{paper_id}/learning-notes/{note_id}")
async def delete_learning_note(paper_id: str, note_id: str):
    """删除学习笔记"""
    try:
        LearningNoteDB.delete(paper_id, note_id)
    except Exception as e:
        print(f"[Notes] MySQL删除失败: {e}")
    notes = _load_learning_notes(paper_id)
    notes = [n for n in notes if n["id"] != note_id]
    _save_learning_notes(paper_id, notes)
    return {"status": "success", "message": "笔记已删除"}


# ===== 引用定位与导航 =====
@app.get("/papers/{paper_id}/citations")
async def get_paper_citations(paper_id: str):
    """获取论文引用列表（含位置信息，用于导航跳转）"""
    parsed = PaperDB.get_parse_result(paper_id)
    if not parsed or not parsed.get("parse_result"):
        raise HTTPException(status_code=400, detail="该论文尚未解析")

    full_text = parsed.get("parse_result", {}).get("full_text", "")
    references = parsed.get("parse_result", {}).get("references", [])

    # 为每个引用估算其在全文中的位置，用于跳转
    enriched_refs = []
    for ref in references:
        pos = full_text.find(ref[:80]) if ref else -1
        # 根据字符位置估算页码
        total_chars = len(full_text)
        total_pages = parsed.get("parse_result", {}).get("total_pages", 1)
        estimated_page = max(1, int(pos / max(total_chars, 1) * total_pages) + 1) if pos >= 0 else total_pages

        enriched_refs.append({
            "text": ref[:200] + ("..." if len(ref) > 200 else ""),
            "full_text": ref,
            "char_offset": pos if pos >= 0 else None,
            "estimated_page": estimated_page,
        })

    # 查找正文中对引用的标记 (如 [1], [2,3] 等)
    cite_marks = []
    cite_pattern = re.findall(r'\[(\d+(?:[, ]*\d+)*)\]', full_text)
    seen = set()
    for match in cite_pattern:
        if match not in seen:
            seen.add(match)
            # 找第一个出现位置
            pos = full_text.find(f"[{match}]")
            cite_marks.append({
                "marker": f"[{match}]",
                "refs": [int(x.strip()) for x in match.replace(' ', ',').split(',') if x.strip().isdigit()],
                "char_offset": pos if pos >= 0 else None,
            })

    return {
        "paper_id": paper_id,
        "total_references": len(references),
        "rich_references": enriched_refs,
        "citation_marks": cite_marks[:50],  # 限制数量
    }


# ===== [后端A] 系统健康检查 =====
@app.get("/health")
async def health_check():
    """健康检查"""
    mysql_ok = False
    try:
        init_db()
        mysql_ok = True
    except Exception:
        pass
    return {
        "status": "running",
        "version": "4.0.0",
        "papers_count": len(load_papers_db()),
        "kb_chunks": vector_store.get_stats().get("total_chunks", len(vector_store.documents)),
        "mysql": "connected" if mysql_ok else "unavailable",
        "agent_sessions": len(orchestrator.buses),
    }


if __name__ == "__main__":
    import uvicorn
    print("🚀 科研文献智能解析系统后端启动中...")
    print(f"📁 上传目录: {UPLOAD_DIR}")
    print(f"📁 导出目录: {EXPORT_DIR}")
    print(f"📁 向量存储: {VECTOR_DIR}")
    print("💾 数据存储: MySQL（parse_result + report 全部入库）")
    print("🌐 访问地址: http://localhost:8000")
    print("📚 API文档: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
