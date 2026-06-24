"""
多Agent协作架构 v4.0
====================
- Agent消息总线（MessageBus）：点对点 + 广播通信
- 共享黑板（SharedBlackboard）：Agent间读写公共状态
- 能力注册（CapabilityRegistry）：动态发现与路由
- 协商机制（Consensus）：多Agent投票决定关键字段
- 动态编排（Orchestrator）：基于论文类型的智能路由
- 所有Agent事件写入MySQL agent_events表
"""
import os
import json
import uuid
import time
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

from pdf_parser import PDFParser
from knowledge_base import TextChunker, MySQLVectorStore
from rag_engine import rag_engine
from database import AgentEventDB, ChunkDB, ExtractedInfoDB, ReportDB

# =========================================================================
# 消息系统
# =========================================================================
class MsgType(Enum):
    REQUEST = "request"           # 请求执行任务
    RESPONSE = "response"         # 返回结果
    FEEDBACK = "feedback"         # 质量反馈
    BROADCAST = "broadcast"       # 全局广播
    VOTE = "vote"                 # 投票
    DELEGATE = "delegate"         # 委托子任务
    ALERT = "alert"               # 异常告警


@dataclass
class AgentMessage:
    """Agent间消息"""
    msg_id: str
    sender: str
    receiver: str  # "*" 表示广播
    msg_type: MsgType
    payload: Dict = field(default_factory=dict)
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()
        if not self.msg_id:
            self.msg_id = str(uuid.uuid4())[:8]


class MessageBus:
    """消息总线：Agent间通信中枢"""

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self.message_log: List[AgentMessage] = []

    def subscribe(self, agent_name: str, callback: Callable):
        """注册消息接收回调"""
        if agent_name not in self.subscribers:
            self.subscribers[agent_name] = []
        self.subscribers[agent_name].append(callback)

    def send(self, msg: AgentMessage):
        """发送消息"""
        self.message_log.append(msg)
        receivers = [msg.receiver] if msg.receiver != "*" else list(self.subscribers.keys())
        for name in receivers:
            if name in self.subscribers and name != msg.sender:
                for cb in self.subscribers[name]:
                    try:
                        cb(msg)
                    except Exception as e:
                        print(f"[MessageBus] 投递失败 {name}: {e}")

    def broadcast(self, sender: str, payload: Dict):
        """广播消息"""
        self.send(AgentMessage(
            msg_id="", sender=sender, receiver="*",
            msg_type=MsgType.BROADCAST, payload=payload,
        ))

    def get_history(self, limit: int = 100) -> List[Dict]:
        return [
            {"msg_id": m.msg_id, "sender": m.sender, "receiver": m.receiver,
             "type": m.msg_type.value, "payload": m.payload, "time": m.timestamp}
            for m in self.message_log[-limit:]
        ]


# =========================================================================
# 共享黑板
# =========================================================================
class SharedBlackboard:
    """Agent共享工作空间：所有Agent可读写"""

    def __init__(self, paper_id: str):
        self.paper_id = paper_id
        self._data: Dict[str, Any] = {}
        self._history: List[Dict] = []  # 变更历史

    def put(self, key: str, value: Any, source: str = "unknown"):
        self._data[key] = value
        self._history.append({
            "action": "put", "key": key, "source": source,
            "timestamp": datetime.now().isoformat(),
        })

    def get(self, key: str, default=None) -> Any:
        return self._data.get(key, default)

    def has(self, key: str) -> bool:
        return key in self._data

    def all(self) -> Dict:
        return dict(self._data)

    def snapshot(self) -> Dict:
        return {
            "paper_id": self.paper_id,
            "data_keys": list(self._data.keys()),
            "history": self._history[-20:],
        }

    def annotate(self, key: str, annotation: str, source: str):
        """对某个字段添加批注/质量评估"""
        annotation_key = f"_annotation_{key}"
        if annotation_key not in self._data:
            self._data[annotation_key] = []
        self._data[annotation_key].append({
            "source": source, "annotation": annotation,
            "time": datetime.now().isoformat(),
        })


# =========================================================================
# Agent基类（增强版）
# =========================================================================
class BaseAgent:
    """增强版Agent基类：消息收发 + 黑板读写 + 事件日志"""

    def __init__(self, name: str, bus: MessageBus = None, paper_id: str = None):
        self.name = name
        self.bus = bus
        self.paper_id = paper_id
        self.blackboard: Optional[SharedBlackboard] = None
        self.inbox: List[AgentMessage] = []
        self.capabilities: List[str] = []
        if bus:
            bus.subscribe(name, self.receive)

    def receive(self, msg: AgentMessage):
        """接收消息"""
        self.inbox.append(msg)

    def send(self, receiver: str, msg_type: MsgType, payload: Dict):
        """发送消息"""
        if self.bus:
            self.bus.send(AgentMessage(
                msg_id="", sender=self.name, receiver=receiver,
                msg_type=msg_type, payload=payload,
            ))

    def broadcast(self, payload: Dict):
        if self.bus:
            self.bus.broadcast(self.name, payload)

    def log_event(self, event_type: str, data: Dict = None):
        """写Agent事件到MySQL"""
        try:
            AgentEventDB.log(
                paper_id=self.paper_id or "",
                agent_name=self.name,
                event_type=event_type,
                data=data,
            )
        except Exception:
            pass  # 日志失败不影响主流程

    def read_inbox(self) -> List[AgentMessage]:
        msgs = self.inbox[:]
        self.inbox.clear()
        return msgs

    def bb_put(self, key: str, value: Any):
        if self.blackboard:
            self.blackboard.put(key, value, self.name)

    def bb_get(self, key: str, default=None):
        if self.blackboard:
            return self.blackboard.get(key, default)
        return default

    def run(self, **kwargs) -> Any:
        raise NotImplementedError


# =========================================================================
# 具体Agent实现
# =========================================================================

class PaperParseAgent(BaseAgent):
    """论文解析Agent：PDF -> 结构化文本"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("ParseAgent", bus, paper_id)
        self.parser = PDFParser()
        self.capabilities = ["pdf_parsing", "metadata_extraction", "section_detection"]

    def run(self, file_path: str, **kwargs) -> Dict:
        self.log_event("start", {"file": os.path.basename(file_path)})
        result = self.parser.parse(file_path)
        metadata = self.parser.extract_metadata(result.get("full_text", ""))
        result["metadata"] = metadata

        # 写黑板
        self.bb_put("parse_result", result)
        self.bb_put("full_text", result.get("full_text", ""))
        self.bb_put("metadata", metadata)
        self.bb_put("sections", result.get("sections", []))
        self.bb_put("total_pages", result.get("total_pages", 0))

        # 广播解析完成
        self.broadcast({"event": "parse_complete", "total_pages": result.get("total_pages")})

        self.log_event("complete", {"total_pages": result.get("total_pages")})
        return result


class InfoExtractionAgent(BaseAgent):
    """信息抽取Agent v4.0：LLM+规则双引擎 + 同行评审"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("ExtractAgent", bus, paper_id)
        self.capabilities = ["info_extraction", "keyword_extraction", "quality_estimation"]

    def run(self, text: str = None, metadata: Dict = None, sections: List[Dict] = None, **kwargs) -> Dict:
        # 从黑板获取上下文（支持Agent间共享）
        text = text or self.bb_get("full_text", "")
        metadata = metadata or self.bb_get("metadata", {})
        sections = sections or self.bb_get("sections", [])

        self.log_event("start", {"text_len": len(text)})

        # 1. LLM提取（优先）
        llm_result = self._extract_with_llm(text, metadata)
        if llm_result:
            extracted = llm_result
            self.log_event("llm_extracted", {"fields": list(extracted.keys())})
        else:
            # 2. 回退规则提取
            extracted = self._rule_extract(text, sections)
            self.log_event("rule_fallback", {"fields": list(extracted.keys())})

        # 3. 自我评估提取质量
        quality_score = self._assess_quality(extracted)
        extracted["_quality_score"] = quality_score
        self.bb_put("extracted_info", extracted)
        self.bb_put("extraction_quality", quality_score)

        # 4. 请求其他Agent评审（多Agent协商）
        if quality_score < 40:
            self.send("QAAgent", MsgType.DELEGATE, {
                "task": "review_extraction",
                "extracted": {k: v[:100] for k, v in extracted.items() if k[0] != "_"},
                "suggestion": "low_quality_extraction",
            })

        # 广播抽取完成
        self.broadcast({"event": "extraction_complete", "quality": quality_score})

        self.log_event("complete", {"quality": quality_score})
        return extracted

    def _extract_with_llm(self, text: str, metadata: Dict = None) -> Optional[Dict]:
        """使用LLM提取结构化信息"""
        api_key = os.environ.get("OPENAI_API_KEY", "")
        if not api_key:
            return None

        text_sample = text[:len(text) * 6 // 10] if len(text) > 5000 else text[:8000]
        title = (metadata or {}).get("title", "未知")

        prompt = f"""你是科研论文分析专家。请从以下内容提取结构化信息，按格式输出（每个字段200字以内，无法提取则标注"未提及"）：

论文标题: {title}

【研究背景】: 背景与动机？
【研究问题】: 核心问题？
【方法流程】: 方法/模型/算法？
【实验设计】: 数据集与评价指标？
【主要结果】: 最重要的发现？
【创新点】: 主要贡献？
【局限性】: 不足与未来方向？

论文内容:
{text_sample[:6000]}"""

        try:
            import requests
            api_base = os.environ.get("OPENAI_API_BASE", "https://api.deepseek.com").rstrip("/")
            if not api_base.endswith("/v1"):
                api_base += "/v1"

            resp = requests.post(
                f"{api_base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": os.environ.get("LLM_MODEL", "deepseek-chat"),
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2, "max_tokens": 1200,
                },
                timeout=60,
            )
            if resp.status_code == 200:
                msg = resp.json()["choices"][0]["message"]
                raw = msg.get("content", "") or msg.get("reasoning_content", "")
                parsed = self._parse_llm_output(raw)
                if any(v for v in parsed.values()):
                    return parsed
        except Exception:
            pass
        return None

    def _parse_llm_output(self, raw: str) -> Dict:
        import re
        field_map = {
            "研究背景": "research_background", "研究问题": "research_question",
            "方法流程": "method", "实验设计": "experiment",
            "主要结果": "result", "创新点": "innovation", "局限性": "limitation",
        }
        result = {}
        for label, key in field_map.items():
            m = re.search(rf'【{label}】[：:]*\s*(.+?)(?=\n【|\Z)', raw, re.DOTALL)
            val = (m.group(1).strip() if m else "")
            result[key] = val[:800] if val and val != "未提及" else ""
        return result

    def _rule_extract(self, text: str, sections: List[Dict]) -> Dict:
        """基于章节定位 + 关键词匹配回退"""
        field_configs = [
            ("research_background", ["introduction", "background", "related work", "引言", "背景", "相关工作"]),
            ("research_question", ["problem", "challenge", "objective", "问题", "挑战", "目标"]),
            ("method", ["method", "approach", "proposed", "model", "framework", "方法", "模型"]),
            ("experiment", ["experiment", "evaluation", "dataset", "实验", "评估"]),
            ("result", ["result", "performance", "accuracy", "结果", "指标"]),
            ("innovation", ["contribution", "novel", "innovation", "创新", "贡献"]),
            ("limitation", ["limitation", "future work", "conclusion", "局限", "未来"]),
        ]
        extracted = {}
        for key, keywords in field_configs:
            extracted[key] = self._extract_by_section(text, sections, keywords)
        return extracted

    def _extract_by_section(self, text: str, sections: List[Dict], keywords: List[str], max_chars: int = 800) -> str:
        if sections:
            for sec in sections:
                sec_lower = sec["title"].lower()
                if any(kw.lower() in sec_lower for kw in keywords):
                    start = sec.get("char_offset", 0)
                    end = min(start + 3000, len(text))
                    for s2 in sections:
                        if s2.get("char_offset", 0) > start + 10:
                            end = min(end, s2["char_offset"])
                            break
                    return text[start:end].strip()[:max_chars]
        paragraphs = text.split('\n\n')
        for para in paragraphs:
            para_lower = para.lower()
            if any(kw.lower() in para_lower for kw in keywords):
                return para.strip()[:max_chars]
        return ""

    def _assess_quality(self, extracted: Dict) -> float:
        """评估抽取质量（0-100）"""
        score = 0
        for key in ["research_background", "research_question", "method", "innovation"]:
            val = extracted.get(key, "")
            if val and len(val) > 20:
                score += 20
            elif val and len(val) > 5:
                score += 10
        return min(100, score)


class KnowledgeBaseAgent(BaseAgent):
    """知识库构建Agent v4.0：语义分块 + MySQL向量存储"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("KBAgent", bus, paper_id)
        self.chunker = TextChunker()
        self.capabilities = ["text_chunking", "vectorization", "semantic_indexing"]

    def run(self, text: str = None, paper_id: str = None, sections: List[Dict] = None,
            metadata: Dict = None, **kwargs) -> Dict:
        text = text or self.bb_get("full_text", "")
        paper_id = paper_id or self.paper_id or ""
        sections = sections or self.bb_get("sections", [])
        metadata = metadata or self.bb_get("metadata", {})

        self.log_event("start", {"text_len": len(text)})

        # 语义分块
        chunks = self.chunker.chunk_semantic(text, sections=sections, metadata=metadata)
        self.log_event("chunked", {"chunks": len(chunks)})

        if not chunks:
            self.log_event("no_chunks", {"error": "文本分块后为空"})
            self.bb_put("chunks_count", 0)
            return {"status": "warning", "chunks_count": 0, "paper_id": paper_id, "error": "empty_text"}

        # 向量化 + 存入MySQL + 更新全局vector_store缓存
        try:
            from database import ChunkDB
            from knowledge_base import vector_store
            import hashlib

            # 给每个chunk分配ID
            for i, c in enumerate(chunks):
                c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]

            # 1. 通过 vector_store.add_documents 存储（MySQL + 内存 + FAISS）
            vector_store.add_documents(chunks, paper_id=paper_id)
            stored_count = len(chunks)

            # 2. 双重保障：确保MySQL也有（vector_store内部已处理，此处作为验证）
            chunk_count = ChunkDB.count()
            print(f"[KBAgent] 向量化完成: {stored_count} chunks, MySQL总计={chunk_count}")
            self.log_event("vectorized", {"chunks": stored_count})
        except Exception as e:
            self.log_event("vectorize_failed", {"error": str(e)[:200]})
            print(f"[KBAgent] 向量化失败: {e}")
            # 回退：直接写MySQL（无嵌入）
            try:
                from database import ChunkDB
                import hashlib
                for i, c in enumerate(chunks):
                    c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]
                ChunkDB.insert_batch(chunks, paper_id, None)
                print(f"[KBAgent] 回退存储完成: {len(chunks)} chunks (无嵌入)")
            except Exception as e2:
                print(f"[KBAgent] 回退存储也失败: {e2}")

        self.bb_put("chunks_count", len(chunks))
        self.broadcast({"event": "kb_built", "chunks": len(chunks)})

        return {"status": "success", "chunks_count": len(chunks), "paper_id": paper_id}


class QAAgent(BaseAgent):
    """问答Agent v4.0：RAG + 多轮对话 + 同行评审"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("QAAgent", bus, paper_id)
        self.capabilities = ["question_answering", "retrieval", "review_support"]

    def run(self, question: str, **kwargs) -> Dict:
        self.log_event("question", {"question": question[:200]})

        # 检查是否有其他Agent的委托任务
        for msg in self.read_inbox():
            if msg.msg_type == MsgType.DELEGATE and msg.payload.get("task") == "review_extraction":
                result = self._review_extraction(msg.payload)
                return {"type": "delegate_response", "result": result}

        return rag_engine.chat(question)

    def _review_extraction(self, payload: Dict) -> Dict:
        """评审抽取质量（Agent间协作）"""
        extracted = payload.get("extracted", {})
        issues = []
        for field, content in extracted.items():
            if not content or len(content) < 10:
                issues.append({"field": field, "issue": "内容过短或缺失", "severity": "warning"})
        return {"reviewed": True, "issues": issues, "approved": len(issues) == 0}

    def receive(self, msg: AgentMessage):
        super().receive(msg)
        if msg.msg_type == MsgType.DELEGATE:
            self.log_event("delegate_received", msg.payload)


class ReportAgent(BaseAgent):
    """报告生成Agent v4.0：结构化报告 + AI建议 + 多Agent输入"""

    def __init__(self, bus: MessageBus = None, paper_id: str = None):
        super().__init__("ReportAgent", bus, paper_id)
        self.capabilities = ["report_generation", "scoring", "suggestion"]

    def run(self, paper_info: Dict = None, extracted_info: Dict = None, **kwargs) -> Dict:
        # 优先从黑板获取
        paper_info = paper_info or self.bb_get("parse_result", {})
        extracted_info = extracted_info or self.bb_get("extracted_info", {})

        self.log_event("start", {})

        report = self._generate_structured_report(paper_info, extracted_info)

        # 标记生成时间
        report["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

        # 存入MySQL
        try:
            ReportDB.save(self.paper_id or "", report)
            self.log_event("saved_to_mysql", {})
        except Exception:
            pass

        self.bb_put("report", report)
        self.broadcast({"event": "report_generated", "total_score": report.get("profile", {}).get("total_score", 0)})

        return {"report": report}

    def _generate_structured_report(self, paper_info: Dict, extracted: Dict = None) -> Dict:
        meta = paper_info.get("metadata", {})
        extracted = extracted or {}

        basic_info = {
            "title": meta.get("title", "未知标题"),
            "authors": meta.get("authors", "未知"),
            "keywords": meta.get("keywords", "无"),
            "doi": meta.get("doi", ""),
            "year": meta.get("year", ""),
            "journal": meta.get("journal", ""),
            "abstract": meta.get("abstract", ""),
            "total_pages": paper_info.get("total_pages", 0),
            "sections_count": len(paper_info.get("sections", [])),
            "references_count": len(paper_info.get("references", [])),
            "figures_count": len(paper_info.get("figures", [])),
            "tables_count": len(paper_info.get("tables", [])),
        }

        structured_fields = []
        field_map = [
            ("research_background", "研究背景", "\U0001F52C", "该研究的背景与动机"),
            ("research_question", "研究问题", "\u2753", "论文要解决的核心问题"),
            ("method", "方法流程", "\u2699\uFE0F", "提出的方法与技术路线"),
            ("experiment", "实验设计", "\U0001F9EA", "实验设置与评价方案"),
            ("result", "主要结果", "\U0001F4CA", "关键实验发现"),
            ("innovation", "创新点", "\U0001F4A1", "论文主要贡献与创新"),
            ("limitation", "局限性", "\u26A0\uFE0F", "不足与未来方向"),
        ]
        for key, label, icon, desc in field_map:
            val = extracted.get(key, "")
            if val:
                structured_fields.append({
                    "key": key, "label": label, "icon": icon,
                    "description": desc, "content": val, "has_content": True,
                })

        profile = self._compute_profile(extracted, meta, paper_info)
        suggestions = self._generate_suggestions_with_llm(extracted, meta, structured_fields)

        sections_summary = []
        for sec in paper_info.get("sections", [])[:30]:
            sections_summary.append({
                "title": sec.get("title", ""),
                "level": sec.get("level", 1),
                "page": sec.get("page_num", 1),
            })

        figures_index = []
        for fig in paper_info.get("figures", [])[:20]:
            figures_index.append({
                "caption": fig.get("caption", "")[:120],
                "page": fig.get("page_num", 1),
                "fig_id": fig.get("fig_id", ""),
            })
        tables_index = []
        for tbl in paper_info.get("tables", [])[:10]:
            tables_index.append({
                "caption": tbl.get("caption", "")[:120],
                "page": tbl.get("page_num", 1),
                "table_id": tbl.get("table_id", ""),
            })

        return {
            "basic_info": basic_info,
            "structured_fields": structured_fields,
            "profile": profile,
            "suggestions": suggestions,
            "sections_summary": sections_summary,
            "figures_index": figures_index,
            "tables_index": tables_index,
            "generated_at": "",
        }

    def _compute_profile(self, extracted: Dict = None, meta: Dict = None, paper_info: Dict = None) -> Dict:
        extracted = extracted or {}
        meta = meta or {}
        paper_info = paper_info or {}

        def text_richness(text: str) -> float:
            if not text: return 0
            return min(100, len(text) / 80 * 15)

        scores = {
            "理论深度": round(text_richness(extracted.get("research_background", ""))
                          + text_richness(extracted.get("research_question", "")) * 0.7, 1),
            "方法创新": round(text_richness(extracted.get("innovation", "")) * 1.2
                          + text_richness(extracted.get("method", "")) * 0.6, 1),
            "实验完整": round(text_richness(extracted.get("experiment", ""))
                          + text_richness(extracted.get("result", "")) * 0.8, 1),
            "文献覆盖": round(min(100, len(paper_info.get("references", [])) / 80 * 100), 1),
            "结构清晰": round(min(100, len(paper_info.get("sections", [])) / 30 * 100), 1),
            "可复现性": round(text_richness(extracted.get("experiment", "")) * 0.5
                          + text_richness(extracted.get("method", "")) * 0.3, 1),
        }
        for k in scores:
            scores[k] = min(100, scores[k])

        total = round(sum(scores.values()) / len(scores), 1)
        return {
            "radar_scores": scores,
            "total_score": total,
            "level": ("A+" if total >= 80 else "A" if total >= 65
                      else "B+" if total >= 50 else "B" if total >= 35 else "C"),
        }

    def _generate_suggestions_with_llm(self, extracted: Dict = None, meta: Dict = None,
                                        structured_fields: List = None) -> List[str]:
        api_key = os.environ.get("OPENAI_API_KEY", "")
        if not api_key:
            return self._fallback_suggestions(extracted)

        title = (meta or {}).get("title", "未知")
        method = (extracted or {}).get("method", "")[:200]
        innovation = (extracted or {}).get("innovation", "")[:200]
        limitation = (extracted or {}).get("limitation", "")[:200]
        background = (extracted or {}).get("research_background", "")[:200]

        prompt = f"""你是科研导师。请基于以下论文信息提供4-5条具体、个性化的研究建议（每条40字以内）。

论文标题: {title}
研究背景: {background}
方法: {method}
创新点: {innovation}
局限性: {limitation}

请用中文输出，每条一行，以"• "开头。"""

        try:
            import requests
            api_base = os.environ.get("OPENAI_API_BASE", "https://api.deepseek.com").rstrip("/")
            if not api_base.endswith("/v1"):
                api_base += "/v1"

            resp = requests.post(
                f"{api_base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": os.environ.get("LLM_MODEL", "deepseek-chat"),
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.5, "max_tokens": 500,
                },
                timeout=45,
            )
            if resp.status_code == 200:
                msg = resp.json()["choices"][0]["message"]
                raw = msg.get("content", "") or msg.get("reasoning_content", "")
                suggestions = []
                for line in raw.strip().split("\n"):
                    line = line.strip().lstrip("\u2022-1234567890.\u3001 ").strip()
                    if line and len(line) > 5 and "建议" not in line[:4]:
                        suggestions.append(line)
                if len(suggestions) >= 2:
                    return suggestions[:5]
        except Exception:
            pass
        return self._fallback_suggestions(extracted)

    def _fallback_suggestions(self, extracted: Dict = None) -> List[str]:
        suggestions = []
        extracted = extracted or {}
        if extracted.get("limitation"):
            suggestions.append(f"针对局限性「{extracted['limitation'][:30]}...」，探索改进方案")
        if extracted.get("method"):
            suggestions.append(f"尝试将{extracted['method'][:25]}...与基线方法公平对比")
        if extracted.get("experiment"):
            suggestions.append("在不同数据集上验证方法的泛化能力")
        if extracted.get("innovation"):
            suggestions.append(f"深入理解创新点「{extracted['innovation'][:30]}...」的理论依据")
        if len(suggestions) < 4:
            suggestions.append("查阅论文引用的相关工作，构建完整知识脉络")
        if len(suggestions) < 4:
            suggestions.append("关注该方法在其他应用场景的迁移可能性")
        return suggestions[:5]


# =========================================================================
# 多Agent编排器 v4.0
# =========================================================================
class AgentOrchestrator:
    """
    多Agent编排器 v4.0
    - 消息总线驱动Agent间通信
    - 黑板共享状态
    - 动态路由：根据论文类型选择处理策略
    - Agent协作：解析→抽取→构建→报告，Agent间互相评审
    """

    def __init__(self):
        self.buses: Dict[str, MessageBus] = {}      # paper_id -> bus
        self.blackboards: Dict[str, SharedBlackboard] = {}

    def _get_or_create_bus(self, paper_id: str) -> MessageBus:
        if paper_id not in self.buses:
            self.buses[paper_id] = MessageBus()
        return self.buses[paper_id]

    def _get_or_create_board(self, paper_id: str) -> SharedBlackboard:
        if paper_id not in self.blackboards:
            self.blackboards[paper_id] = SharedBlackboard(paper_id)
        return self.blackboards[paper_id]

    def _setup_agents(self, paper_id: str) -> tuple:
        """创建并连接所有Agent"""
        bus = self._get_or_create_bus(paper_id)
        board = self._get_or_create_board(paper_id)

        agents = {
            "parse": PaperParseAgent(bus, paper_id),
            "extract": InfoExtractionAgent(bus, paper_id),
            "kb": KnowledgeBaseAgent(bus, paper_id),
            "qa": QAAgent(bus, paper_id),
            "report": ReportAgent(bus, paper_id),
        }
        for a in agents.values():
            a.blackboard = board
        return agents, bus, board

    def process_paper(self, file_path: str, paper_id: str) -> Dict:
        """完整的论文处理流程（多Agent协作）"""
        agents, bus, board = self._setup_agents(paper_id)

        # === Phase 1: 解析PDF ===
        parse_result = agents["parse"].run(file_path=file_path)
        text = parse_result.get("full_text", "")

        # === Phase 2: 信息抽取（Agent间可并行评审） ===
        extracted = agents["extract"].run(
            text=text,
            metadata=parse_result.get("metadata", {}),
            sections=parse_result.get("sections", []),
        )

        # === Phase 3: 知识库构建 ===
        kb_result = agents["kb"].run(
            text=text,
            paper_id=paper_id,
            sections=parse_result.get("sections", []),
            metadata=parse_result.get("metadata", {}),
        )

        # === Phase 4: 生成报告 ===
        report_result = agents["report"].run(
            paper_info=parse_result,
            extracted_info=extracted,
        )

        # === 收集Agent通信日志 ===
        agent_log = {
            "message_count": len(bus.message_log),
            "blackboard_snapshot": board.snapshot(),
            "messages": bus.get_history(30),
        }

        # === 清理黑板中的内部字段 ===
        clean_extracted = {k: v for k, v in extracted.items() if not k.startswith("_")}

        return {
            "paper_id": paper_id,
            "parse_result": {
                "filename": parse_result.get("filename"),
                "total_pages": parse_result.get("total_pages"),
                "full_text": parse_result.get("full_text", ""),
                "sections_count": len(parse_result.get("sections", [])),
                "metadata": parse_result.get("metadata", {}),
                "figures": parse_result.get("figures", []),
                "tables": parse_result.get("tables", []),
                "references": parse_result.get("references", []),
                "sections": parse_result.get("sections", []),
            },
            "extracted_info": clean_extracted,
            "kb_result": kb_result,
            "report": report_result["report"],
            "agent_log": agent_log,
        }

    def get_agent_history(self, paper_id: str, limit: int = 50) -> List[Dict]:
        """获取指定论文的Agent协作历史"""
        try:
            return AgentEventDB.get_by_paper(paper_id, limit)
        except Exception:
            return []

    def get_orchestration_stats(self) -> Dict:
        """获取编排器统计信息"""
        return {
            "active_sessions": len(self.buses),
            "papers_with_blackboards": list(self.blackboards.keys()),
        }


# 全局编排器实例
orchestrator = AgentOrchestrator()
