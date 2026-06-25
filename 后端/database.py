"""
MySQL 数据库连接与操作模块
============================
- 连接池管理（PyMySQL + DBUtils）
- 自动建表（Schema 迁移）
- ORM 风格 CRUD 封装
"""
import os
import json
import struct
import uuid
import hashlib
from datetime import datetime
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor
from dbutils.pooled_db import PooledDB

# =========================================================================
# 配置读取（从环境变量，无明文密码）
# =========================================================================
def _load_env():
    """从 .env 文件加载环境变量（若尚未设置）"""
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

MYSQL_CONFIG = {
    "host": os.environ.get("MYSQL_HOST", "localhost"),
    "port": int(os.environ.get("MYSQL_PORT", "3306")),
    "user": os.environ.get("MYSQL_USER", "root"),
    "password": os.environ.get("MYSQL_PASSWORD", ""),
    "database": os.environ.get("MYSQL_DATABASE", "research_papers"),
    "charset": "utf8mb4",
}

# =========================================================================
# 连接池
# =========================================================================
_pool: Optional[PooledDB] = None

def _get_pool() -> PooledDB:
    global _pool
    if _pool is None:
        _pool = PooledDB(
            creator=pymysql,
            maxconnections=10,
            mincached=2,
            blocking=True,
            **MYSQL_CONFIG,
            cursorclass=DictCursor,
        )
    return _pool


@contextmanager
def get_conn():
    """获取数据库连接上下文"""
    pool = _get_pool()
    conn = pool.connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_cursor(conn=None):
    """获取字典游标"""
    if conn:
        return conn.cursor()
    pool = _get_pool()
    conn = pool.connection()
    return conn.cursor()


# =========================================================================
# 自动建表（Schema 迁移）
# =========================================================================
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS papers (
    id              VARCHAR(16) PRIMARY KEY,
    title           VARCHAR(500) NOT NULL DEFAULT '',
    filename        VARCHAR(500) NOT NULL DEFAULT '',
    original_filename VARCHAR(500) NOT NULL DEFAULT '',
    status          VARCHAR(32) NOT NULL DEFAULT '待解析',
    upload_time     DATETIME DEFAULT CURRENT_TIMESTAMP,
    file_size       BIGINT DEFAULT 0,
    tags            JSON,
    total_pages     INT DEFAULT NULL,
    favorite        TINYINT(1) DEFAULT 0,
    note            TEXT,
    metadata_json   JSON,
    parse_result_json JSON COMMENT '完整解析结果(full_text/sections/pages/figures/references/metadata)',
    report_json     JSON COMMENT '研读报告(结构化JSON)',
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_status (status),
    INDEX idx_upload_time (upload_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chunks (
    id              VARCHAR(32) PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    chunk_index     INT DEFAULT 0,
    text_content    LONGTEXT NOT NULL,
    preview         VARCHAR(200) DEFAULT '',
    section         VARCHAR(300) DEFAULT '',
    embedding       MEDIUMBLOB,
    embedding_dim   INT DEFAULT 768,
    metadata_json   JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_paper_id (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS extracted_info (
    paper_id            VARCHAR(16) PRIMARY KEY,
    research_background TEXT,
    research_question   TEXT,
    method              TEXT,
    experiment          TEXT,
    result              TEXT,
    innovation          TEXT,
    limitation          TEXT,
    raw_json            JSON,
    created_at          DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reports (
    paper_id        VARCHAR(16) PRIMARY KEY,
    report_json     JSON NOT NULL,
    version         VARCHAR(16) DEFAULT '3.0',
    generated_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS kg_entities (
    id              VARCHAR(64) PRIMARY KEY,
    name            VARCHAR(200) NOT NULL DEFAULT '',
    entity_type     VARCHAR(32) NOT NULL DEFAULT 'method',
    count_val       INT DEFAULT 1,
    papers_json     JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_type (entity_type),
    INDEX idx_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS kg_relations (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    source_id       VARCHAR(200) NOT NULL,
    target_id       VARCHAR(200) NOT NULL,
    relation_type   VARCHAR(64) NOT NULL DEFAULT '',
    label           VARCHAR(64) NOT NULL DEFAULT '',
    paper_id        VARCHAR(16),
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_source (source_id),
    INDEX idx_target (target_id),
    INDEX idx_paper (paper_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS agent_events (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16),
    agent_name      VARCHAR(64) NOT NULL DEFAULT '',
    event_type      VARCHAR(32) NOT NULL DEFAULT 'log',
    event_data      JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_paper (paper_id),
    INDEX idx_agent (agent_name),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_annotations (
    id              VARCHAR(16) PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    page_num        INT DEFAULT 0,
    text_content    TEXT,
    highlight       TEXT,
    color           VARCHAR(16) DEFAULT '#ffeb3b',
    note            TEXT,
    bbox_json       JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_paper (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_bookmarks (
    id              VARCHAR(16) PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    page_num        INT DEFAULT 0,
    title           VARCHAR(300) DEFAULT '',
    note            TEXT,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_paper (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS reading_progress (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL UNIQUE,
    current_page    INT DEFAULT 1,
    total_pages     INT DEFAULT 0,
    scroll_position DOUBLE DEFAULT 0,
    percentage      DOUBLE DEFAULT 0,
    time_spent_sec  INT DEFAULT 0,
    completed       TINYINT(1) DEFAULT 0,
    last_read_at    DATETIME,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_paper (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS learning_notes (
    id              VARCHAR(16) PRIMARY KEY,
    paper_id        VARCHAR(16) NOT NULL,
    page_num        INT DEFAULT 0,
    content         TEXT NOT NULL,
    tags_json       JSON,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_paper (paper_id),
    FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    username        VARCHAR(64) NOT NULL UNIQUE,
    password_hash   VARCHAR(256) NOT NULL,
    role            VARCHAR(16) NOT NULL DEFAULT 'researcher',
    email           VARCHAR(128) DEFAULT '',
    display_name    VARCHAR(64) DEFAULT '',
    is_active       TINYINT(1) DEFAULT 1,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_username (username),
    INDEX idx_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


def init_db():
    """初始化数据库表"""
    with get_conn() as conn:
        cur = conn.cursor()
        # 逐条执行建表语句
        for statement in SCHEMA_SQL.strip().split(";"):
            stmt = statement.strip()
            if stmt and not stmt.startswith("--"):
                try:
                    cur.execute(stmt)
                except pymysql.err.OperationalError as e:
                    print(f"[DB] Skip: {str(e)[:80]}")
        cur.close()
        print(f"[DB] MySQL 数据库初始化完成 ({MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']})")


# =========================================================================
# 向量序列化工具
# =========================================================================
def pack_vector(vec: List[float]) -> bytes:
    """将 float 列表打包为 BLOB（float32 小端字节序）"""
    import struct
    return struct.pack(f"<{len(vec)}f", *vec)


def unpack_vector(blob: bytes) -> List[float]:
    """从 BLOB 解包 float 列表"""
    import struct
    n = len(blob) // 4
    return list(struct.unpack(f"<{n}f", blob))


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """计算余弦相似度"""
    import math
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


# =========================================================================
# CRUD 高速封装
# =========================================================================
class PaperDB:
    """论文元数据 CRUD"""

    @staticmethod
    def _normalize(row: Optional[Dict]) -> Optional[Dict]:
        """将数据库列名映射回代码层字段名，datetime → ISO字符串"""
        if row is None:
            return None
        # metadata_json → metadata
        if "metadata_json" in row:
            row["metadata"] = json.loads(row["metadata_json"]) if isinstance(row.get("metadata_json"), str) else (row["metadata_json"] or {})
            del row["metadata_json"]
        # tags JSON字符串 → Python对象
        if isinstance(row.get("tags"), str):
            row["tags"] = json.loads(row["tags"])
        # datetime → ISO字符串（JSON可序列化）
        from datetime import datetime, date as date_type
        for key in ("upload_time", "created_at", "updated_at"):
            val = row.get(key)
            if isinstance(val, (datetime, date_type)):
                row[key] = val.isoformat()
        return row

    @staticmethod
    def list_all() -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM papers ORDER BY upload_time DESC")
            rows = list(cur.fetchall())
            for r in rows:
                PaperDB._normalize(r)
            return rows

    @staticmethod
    def get(paper_id: str) -> Optional[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM papers WHERE id = %s", (paper_id,))
            return PaperDB._normalize(cur.fetchone())

    @staticmethod
    def insert(paper: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO papers (id, title, filename, original_filename, status,
                   upload_time, file_size, tags, total_pages, favorite, note, metadata_json)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE title=VALUES(title), status=VALUES(status),
                   total_pages=VALUES(total_pages), metadata_json=VALUES(metadata_json)""",
                (
                    paper["id"],
                    paper.get("title", ""),
                    paper.get("filename", ""),
                    paper.get("original_filename", ""),
                    paper.get("status", "待解析"),
                    paper.get("upload_time", datetime.now().isoformat()),
                    paper.get("file_size", 0),
                    json.dumps(paper.get("tags", []), ensure_ascii=False),
                    paper.get("total_pages"),
                    paper.get("favorite", False),
                    paper.get("note", ""),
                    json.dumps(paper.get("metadata", {}), ensure_ascii=False),
                ),
            )

    # 代码层字段名 → 数据库列名映射
    _FIELD_MAP = {
        "metadata": "metadata_json",
    }

    @staticmethod
    def update(paper_id: str, fields: Dict):
        if not fields:
            return
        set_clauses = []
        values = []
        for k, v in fields.items():
            if k in ("tags", "metadata"):
                v = json.dumps(v, ensure_ascii=False)
            db_col = PaperDB._FIELD_MAP.get(k, k)
            set_clauses.append(f"{db_col} = %s")
            values.append(v)
        values.append(paper_id)
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(f"UPDATE papers SET {', '.join(set_clauses)} WHERE id = %s", values)

    @staticmethod
    def delete(paper_id: str):
        with get_conn() as conn:
            cur = conn.cursor()
            # 清理无外键约束的关联表
            cur.execute("DELETE FROM agent_events WHERE paper_id = %s", (paper_id,))
            cur.execute("DELETE FROM kg_relations WHERE paper_id = %s", (paper_id,))
            # 从kg_entities的papers_json中移除该论文引用
            cur.execute(
                "SELECT id, papers_json FROM kg_entities WHERE JSON_CONTAINS(papers_json, %s)",
                (json.dumps(paper_id),),
            )
            for row in cur.fetchall():
                papers = json.loads(row["papers_json"]) if row["papers_json"] else []
                papers = [p for p in papers if p != paper_id]
                if papers:
                    cur.execute(
                        "UPDATE kg_entities SET papers_json = %s WHERE id = %s",
                        (json.dumps(papers), row["id"]),
                    )
                else:
                    cur.execute("DELETE FROM kg_entities WHERE id = %s", (row["id"],))
            # CASCADE handles chunks, extracted_info, reports,
            # user_annotations, user_bookmarks, reading_progress, learning_notes
            cur.execute("DELETE FROM papers WHERE id = %s", (paper_id,))

    @staticmethod
    def count() -> int:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS cnt FROM papers")
            return cur.fetchone()["cnt"]

    @staticmethod
    def save_parse_result(paper_id: str, parse_result: Dict, report: Dict = None):
        """保存完整解析结果（替代 parsed/*.json 文件）"""
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """UPDATE papers SET parse_result_json = %s, updated_at = NOW()
                   WHERE id = %s""",
                (json.dumps(parse_result, ensure_ascii=False), paper_id),
            )
            if report is not None:
                cur.execute(
                    """UPDATE papers SET report_json = %s, updated_at = NOW()
                       WHERE id = %s""",
                    (json.dumps(report, ensure_ascii=False), paper_id),
                )

    @staticmethod
    def get_parse_result(paper_id: str) -> Optional[Dict]:
        """获取完整解析结果（替代读取 parsed/*.json）"""
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT parse_result_json, report_json FROM papers WHERE id = %s",
                (paper_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            result = {}
            if row.get("parse_result_json"):
                pr = row["parse_result_json"]
                result["parse_result"] = json.loads(pr) if isinstance(pr, str) else pr
            if row.get("report_json"):
                rp = row["report_json"]
                result["report"] = json.loads(rp) if isinstance(rp, str) else rp
            return result if result else None

    @staticmethod
    def get_parse_result_raw(paper_id: str) -> Optional[Dict]:
        """获取原始JSON数据（含parse_result和report字段，与旧parsed/*.json格式兼容）"""
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT parse_result_json, report_json FROM papers WHERE id = %s",
                (paper_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            result = {}
            if row.get("parse_result_json"):
                pr = row["parse_result_json"]
                result["parse_result"] = json.loads(pr) if isinstance(pr, str) else pr
            if row.get("report_json"):
                rp = row["report_json"]
                result["report"] = json.loads(rp) if isinstance(rp, str) else rp
            # 兼容旧代码也期望 extracted_info 从 parsed 文件读取的场景
            # extracted_info 已经有独立的 extracted_info 表，但为兼容性从 parse_result 中提取
            return result

    @staticmethod
    def has_parse_result(paper_id: str) -> bool:
        """检查是否有解析结果"""
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT 1 FROM papers WHERE id = %s AND parse_result_json IS NOT NULL",
                (paper_id,),
            )
            return cur.fetchone() is not None


class ChunkDB:
    """文本块 + 向量 CRUD"""

    @staticmethod
    def insert_batch(chunks: List[Dict], paper_id: str, embeddings: List[List[float]] = None):
        with get_conn() as conn:
            cur = conn.cursor()
            for i, chunk in enumerate(chunks):
                chunk_id = chunk.get("id", hashlib.md5(chunk["text"].encode()).hexdigest()[:12])
                emb_blob = pack_vector(embeddings[i]) if embeddings and i < len(embeddings) else None
                cur.execute(
                    """INSERT INTO chunks (id, paper_id, chunk_index, text_content, preview,
                       section, embedding, embedding_dim, metadata_json)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON DUPLICATE KEY UPDATE text_content=VALUES(text_content)""",
                    (
                        chunk_id,
                        paper_id,
                        i,
                        chunk.get("text", ""),
                        chunk.get("preview", "")[:200],
                        chunk.get("metadata", {}).get("section", "")[:300],
                        emb_blob,
                        len(embeddings[i]) if embeddings and i < len(embeddings) else 768,
                        json.dumps(chunk.get("metadata", {}), ensure_ascii=False),
                    ),
                )

    @staticmethod
    def get_by_paper(paper_id: str) -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, paper_id, chunk_index, text_content AS text, preview, "
                "section, embedding, embedding_dim, metadata_json "
                "FROM chunks WHERE paper_id = %s ORDER BY chunk_index",
                (paper_id,),
            )
            rows = list(cur.fetchall())
            for r in rows:
                r["metadata"] = json.loads(r.pop("metadata_json", "{}")) if r.get("metadata_json") else {}
                if r.get("embedding"):
                    r["vector"] = unpack_vector(r["embedding"])
                else:
                    r["vector"] = []
            return rows

    @staticmethod
    def get_all_with_embeddings() -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, paper_id, chunk_index, text_content AS text, preview, "
                "section, embedding, embedding_dim, metadata_json "
                "FROM chunks WHERE embedding IS NOT NULL ORDER BY paper_id, chunk_index"
            )
            rows = list(cur.fetchall())
            for r in rows:
                r["metadata"] = json.loads(r.pop("metadata_json", "{}")) if r.get("metadata_json") else {}
                if r.get("embedding"):
                    r["vector"] = unpack_vector(r["embedding"])
                else:
                    r["vector"] = []
            return rows

    @staticmethod
    def delete_by_paper(paper_id: str):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM chunks WHERE paper_id = %s", (paper_id,))

    @staticmethod
    def count() -> int:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS cnt FROM chunks")
            return cur.fetchone()["cnt"]


class ExtractedInfoDB:
    """抽取信息 CRUD"""

    @staticmethod
    def save(paper_id: str, info: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO extracted_info (paper_id, research_background, research_question,
                   method, experiment, result, innovation, limitation, raw_json)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE
                   research_background=VALUES(research_background),
                   research_question=VALUES(research_question),
                   method=VALUES(method), experiment=VALUES(experiment),
                   result=VALUES(result), innovation=VALUES(innovation),
                   limitation=VALUES(limitation), raw_json=VALUES(raw_json)""",
                (
                    paper_id,
                    info.get("research_background", ""),
                    info.get("research_question", ""),
                    info.get("method", ""),
                    info.get("experiment", ""),
                    info.get("result", ""),
                    info.get("innovation", ""),
                    info.get("limitation", ""),
                    json.dumps(info, ensure_ascii=False),
                ),
            )

    @staticmethod
    def get(paper_id: str) -> Optional[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM extracted_info WHERE paper_id = %s", (paper_id,))
            return cur.fetchone()


class ReportDB:
    """研读报告 CRUD"""

    @staticmethod
    def save(paper_id: str, report: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO reports (paper_id, report_json, version, generated_at)
                   VALUES (%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE report_json=VALUES(report_json),
                   version=VALUES(version), generated_at=VALUES(generated_at)""",
                (
                    paper_id,
                    json.dumps(report, ensure_ascii=False),
                    "3.0",
                    report.get("generated_at", datetime.now().isoformat()),
                ),
            )

    @staticmethod
    def get(paper_id: str) -> Optional[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM reports WHERE paper_id = %s", (paper_id,))
            row = cur.fetchone()
            if row and isinstance(row.get("report_json"), str):
                row["report"] = json.loads(row["report_json"])
            return row


class KGDB:
    """知识图谱持久化"""

    @staticmethod
    def save_entity(entity: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO kg_entities (id, name, entity_type, count_val, papers_json)
                   VALUES (%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE count_val=count_val+VALUES(count_val),
                   papers_json=VALUES(papers_json)""",
                (
                    entity["id"],
                    entity["name"],
                    entity["type"],
                    entity.get("count", 1),
                    json.dumps(entity.get("papers", []), ensure_ascii=False),
                ),
            )

    @staticmethod
    def save_relation(rel: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO kg_relations (source_id, target_id, relation_type, label, paper_id)
                   VALUES (%s,%s,%s,%s,%s)""",
                (
                    rel["source"],
                    rel["target"],
                    rel.get("relation", ""),
                    rel.get("label", ""),
                    rel.get("paper_id", ""),
                ),
            )

    @staticmethod
    def load_all_entities() -> Dict[str, Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM kg_entities")
            rows = cur.fetchall()
            result = {}
            for r in rows:
                key = r["id"]
                result[key] = {
                    "id": r["id"],
                    "name": r["name"],
                    "type": r["entity_type"],
                    "count": r["count_val"],
                    "papers": json.loads(r["papers_json"]) if isinstance(r.get("papers_json"), str) else (r.get("papers_json") or []),
                }
            return result

    @staticmethod
    def load_all_relations() -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT source_id, target_id, relation_type AS relation, label, paper_id FROM kg_relations")
            rows = list(cur.fetchall())
            for r in rows:
                r["source"] = r.pop("source_id", "")
                r["target"] = r.pop("target_id", "")
            return rows

    @staticmethod
    def delete_by_paper(paper_id: str):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM kg_relations WHERE paper_id = %s", (paper_id,))

    @staticmethod
    def clear_all():
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM kg_relations")
            cur.execute("DELETE FROM kg_entities")


class AgentEventDB:
    """Agent 协作事件日志"""

    @staticmethod
    def log(paper_id: str, agent_name: str, event_type: str, data: Dict = None):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO agent_events (paper_id, agent_name, event_type, event_data)
                   VALUES (%s,%s,%s,%s)""",
                (paper_id, agent_name, event_type, json.dumps(data or {}, ensure_ascii=False)),
            )

    @staticmethod
    def get_by_paper(paper_id: str, limit: int = 50) -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM agent_events WHERE paper_id = %s ORDER BY created_at DESC LIMIT %s",
                (paper_id, limit),
            )
            return list(cur.fetchall())


class UserDB:
    """用户认证与管理员 CRUD"""

    @staticmethod
    def get_by_username(username: str) -> Optional[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM users WHERE username = %s AND is_active = 1", (username,))
            return cur.fetchone()

    @staticmethod
    def get_by_id(user_id: int) -> Optional[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
            return cur.fetchone()

    @staticmethod
    def create(username: str, password_hash: str, role: str = "researcher",
               email: str = "", display_name: str = "") -> int:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO users (username, password_hash, role, email, display_name)
                   VALUES (%s,%s,%s,%s,%s)""",
                (username, password_hash, role, email, display_name or username),
            )
            return cur.lastrowid

    @staticmethod
    def list_all() -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, username, role, email, display_name, is_active, created_at FROM users ORDER BY id"
            )
            return list(cur.fetchall())

    @staticmethod
    def update(user_id: int, fields: Dict):
        if not fields:
            return
        allowed = {"role", "email", "display_name", "is_active", "password_hash"}
        set_clauses = []
        values = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            set_clauses.append(f"{k} = %s")
            values.append(v)
        if not set_clauses:
            return
        values.append(user_id)
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(f"UPDATE users SET {', '.join(set_clauses)} WHERE id = %s", values)

    @staticmethod
    def delete(user_id: int):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))

    @staticmethod
    def count() -> int:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS cnt FROM users WHERE is_active = 1")
            return cur.fetchone()["cnt"]


class AnnotationDB:
    """用户批注 CRUD（替代 parsed/*_annotations.json）"""

    @staticmethod
    def list_by_paper(paper_id: str) -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, paper_id, page_num, text_content, highlight, "
                "color, note, bbox_json, created_at "
                "FROM user_annotations WHERE paper_id = %s ORDER BY created_at",
                (paper_id,),
            )
            rows = list(cur.fetchall())
            for r in rows:
                r["text"] = r.pop("text_content", "")
                if r.get("bbox_json") and isinstance(r["bbox_json"], str):
                    r["bbox"] = json.loads(r["bbox_json"])
                else:
                    r["bbox"] = r.get("bbox_json")
                r.pop("bbox_json", None)
                if isinstance(r.get("created_at"), datetime):
                    r["created_at"] = r["created_at"].isoformat()
            return rows

    @staticmethod
    def insert(paper_id: str, annotation: Dict):
        anno_id = annotation.get("id", str(uuid.uuid4().hex)[:8])
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO user_annotations (id, paper_id, page_num, text_content,
                   highlight, color, note, bbox_json, created_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    anno_id, paper_id,
                    annotation.get("page_num", 0),
                    annotation.get("text", ""),
                    annotation.get("highlight", ""),
                    annotation.get("color", "#ffeb3b"),
                    annotation.get("note", ""),
                    json.dumps(annotation.get("bbox")) if annotation.get("bbox") else None,
                    annotation.get("created_at", datetime.now().isoformat()),
                ),
            )
        return anno_id

    @staticmethod
    def delete(paper_id: str, annotation_id: str):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM user_annotations WHERE id = %s AND paper_id = %s",
                (annotation_id, paper_id),
            )


class BookmarkDB:
    """用户书签 CRUD（替代 parsed/*_bookmarks.json）"""

    @staticmethod
    def list_by_paper(paper_id: str) -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, paper_id, page_num, title, note, created_at "
                "FROM user_bookmarks WHERE paper_id = %s ORDER BY created_at",
                (paper_id,),
            )
            rows = list(cur.fetchall())
            for r in rows:
                if isinstance(r.get("created_at"), datetime):
                    r["created_at"] = r["created_at"].isoformat()
            return rows

    @staticmethod
    def insert(paper_id: str, bookmark: Dict):
        bm_id = bookmark.get("id", str(uuid.uuid4().hex)[:8])
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO user_bookmarks (id, paper_id, page_num, title, note, created_at)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (
                    bm_id, paper_id,
                    bookmark.get("page_num", 0),
                    bookmark.get("title", ""),
                    bookmark.get("note", ""),
                    bookmark.get("created_at", datetime.now().isoformat()),
                ),
            )
        return bm_id

    @staticmethod
    def delete(paper_id: str, bookmark_id: str):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM user_bookmarks WHERE id = %s AND paper_id = %s",
                (bookmark_id, paper_id),
            )


class ReadingProgressDB:
    """阅读进度 CRUD（替代 parsed/*_progress.json）"""

    @staticmethod
    def get(paper_id: str) -> Optional[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM reading_progress WHERE paper_id = %s",
                (paper_id,),
            )
            row = cur.fetchone()
            if row:
                if isinstance(row.get("last_read_at"), datetime):
                    row["last_read_at"] = row["last_read_at"].isoformat()
                if isinstance(row.get("updated_at"), datetime):
                    row["updated_at"] = row["updated_at"].isoformat()
            return row

    @staticmethod
    def save(paper_id: str, progress: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO reading_progress (paper_id, current_page, total_pages,
                   scroll_position, percentage, time_spent_sec, completed, last_read_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE
                   current_page=VALUES(current_page), total_pages=VALUES(total_pages),
                   scroll_position=VALUES(scroll_position), percentage=VALUES(percentage),
                   time_spent_sec=VALUES(time_spent_sec), completed=VALUES(completed),
                   last_read_at=VALUES(last_read_at)""",
                (
                    paper_id,
                    progress.get("current_page", 1),
                    progress.get("total_pages", 0),
                    progress.get("scroll_position", 0),
                    progress.get("percentage", 0),
                    progress.get("time_spent_seconds", 0),
                    1 if progress.get("completed") else 0,
                    progress.get("last_read_at", datetime.now().isoformat()),
                ),
            )


class LearningNoteDB:
    """学习笔记 CRUD（替代 parsed/*_learning_notes.json）"""

    @staticmethod
    def list_by_paper(paper_id: str) -> List[Dict]:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM learning_notes WHERE paper_id = %s ORDER BY created_at",
                (paper_id,),
            )
            rows = list(cur.fetchall())
            for r in rows:
                if r.get("tags_json") and isinstance(r["tags_json"], str):
                    r["tags"] = json.loads(r["tags_json"])
                else:
                    r["tags"] = r.get("tags_json", [])
                r.pop("tags_json", None)
                for k in ("created_at", "updated_at"):
                    if isinstance(r.get(k), datetime):
                        r[k] = r[k].isoformat()
            return rows

    @staticmethod
    def insert(paper_id: str, note: Dict):
        note_id = note.get("id", str(uuid.uuid4().hex)[:8])
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO learning_notes (id, paper_id, page_num, content, tags_json,
                   created_at, updated_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (
                    note_id, paper_id,
                    note.get("page_num", 0),
                    note.get("content", ""),
                    json.dumps(note.get("tags", []), ensure_ascii=False),
                    note.get("created_at", datetime.now().isoformat()),
                    note.get("updated_at", datetime.now().isoformat()),
                ),
            )
        return note_id

    @staticmethod
    def update(paper_id: str, note_id: str, note: Dict):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                """UPDATE learning_notes SET page_num=%s, content=%s, tags_json=%s,
                   updated_at=%s WHERE id=%s AND paper_id=%s""",
                (
                    note.get("page_num", 0),
                    note.get("content", ""),
                    json.dumps(note.get("tags", []), ensure_ascii=False),
                    datetime.now().isoformat(),
                    note_id, paper_id,
                ),
            )

    @staticmethod
    def delete(paper_id: str, note_id: str):
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM learning_notes WHERE id = %s AND paper_id = %s",
                (note_id, paper_id),
            )
# =========================================================================
# 初始化入口（作为脚本运行时）
# =========================================================================
if __name__ == "__main__":
    print(f"[DB] 连接 {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']} ...")
    init_db()
    print("[DB] 建表完成，连接正常。")
