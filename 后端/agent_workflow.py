"""
Agent 工作流模块 - 论文解析、信息抽取、问答、报告生成等Agent协作
"""
import os
import json
from typing import List, Dict, Any, Optional
from pdf_parser import PDFParser
from knowledge_base import TextChunker, vector_store
from rag_engine import rag_engine


class BaseAgent:
    """Agent基类"""

    def __init__(self, name: str):
        self.name = name

    def run(self, **kwargs) -> Any:
        raise NotImplementedError


class PaperParseAgent(BaseAgent):
    """论文解析Agent：上传后自动完成解析"""

    def __init__(self):
        super().__init__("论文解析Agent")
        self.parser = PDFParser()

    def run(self, file_path: str, **kwargs) -> Dict:
        result = self.parser.parse(file_path)
        metadata = self.parser.extract_metadata(result.get("full_text", ""))
        result["metadata"] = metadata
        return result


class InfoExtractionAgent(BaseAgent):
    """信息抽取Agent v2.0：提取论文核心结构化字段 (支持LLM增强)"""

    def __init__(self):
        super().__init__("信息抽取Agent")

    def run(self, text: str, metadata: Dict = None, sections: List[Dict] = None, **kwargs) -> Dict:
        # 先尝试LLM提取（质量最高）
        llm_result = self._extract_with_llm(text, metadata)
        if llm_result:
            return llm_result

        # 回退：基于章节定位 + 关键词匹配
        extracted = {
            "research_background": self._extract_by_section(text, sections, ["introduction", "background", "related work", "引言", "背景", "相关工作", "文献综述"], max_chars=800),
            "research_question": self._extract_by_section(text, sections, ["problem", "challenge", "research question", "objective", "motivation", "问题", "挑战", "研究问题", "目标"], max_chars=600),
            "method": self._extract_by_section(text, sections, ["method", "approach", "proposed", "algorithm", "model", "framework", "方法", "模型", "architecture", "methodology", "our method"], max_chars=800),
            "experiment": self._extract_by_section(text, sections, ["experiment", "evaluation", "dataset", "setup", "implementation", "实验", "评估", "设置"], max_chars=600),
            "result": self._extract_by_section(text, sections, ["result", "performance", "accuracy", "comparison", "ablation", "结果", "指标", "对比"], max_chars=600),
            "innovation": self._extract_by_section(text, sections, ["contribution", "novel", "innovation", "main contribution", "our work", "创新", "贡献", "propose", "introduce"], max_chars=600),
            "limitation": self._extract_by_section(text, sections, ["limitation", "future work", "discussion", "conclusion", "局限", "不足", "未来", "future direction"], max_chars=600),
        }
        return extracted

    def _extract_with_llm(self, text: str, metadata: Dict = None) -> Optional[Dict]:
        """使用LLM提取结构化信息（高质量）"""
        api_key = os.environ.get("OPENAI_API_KEY", "")
        if not api_key:
            return None

        # 截取论文前60%内容（足够覆盖核心信息）
        text_sample = text[:len(text) * 6 // 10] if len(text) > 5000 else text[:8000]
        title = (metadata or {}).get("title", "未知")

        prompt = f"""你是一个科研论文分析专家。请仔细阅读以下论文内容，提取结构化信息。

论文标题: {title}

请按以下格式输出（每个字段控制在200字以内，若无法从文中提取则标注"未提及"）：

【研究背景】: 该研究的背景和动机是什么？
【研究问题】: 论文要解决的核心问题是什么？
【方法流程】: 论文提出的方法/模型/算法是什么？
【实验设计】: 实验如何设计？使用了哪些数据集和评价指标？
【主要结果】: 最重要的实验结果是什么？
【创新点】: 论文的主要贡献和创新点是什么？
【局限性】: 论文的局限性或未来工作方向是什么？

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
                    "temperature": 0.2,
                    "max_tokens": 1200,
                },
                timeout=60,
            )
            if resp.status_code == 200:
                msg = resp.json()["choices"][0]["message"]
                raw = msg.get("content", "") or msg.get("reasoning_content", "")
                parsed = self._parse_llm_output(raw)
                # 如果所有字段都为空（推理模型content为空导致），返回None触发回退
                if any(v for v in parsed.values()):
                    return parsed
        except Exception:
            pass
        return None

    def _parse_llm_output(self, raw: str) -> Dict:
        """解析LLM输出的结构化信息"""
        import re
        result = {}
        field_map = {
            "研究背景": "research_background",
            "研究问题": "research_question",
            "方法流程": "method",
            "实验设计": "experiment",
            "主要结果": "result",
            "创新点": "innovation",
            "局限性": "limitation",
        }
        for label, key in field_map.items():
            m = re.search(rf'【{label}】[：:]*\s*(.+?)(?=\n【|\Z)', raw, re.DOTALL)
            if m:
                val = m.group(1).strip()
                if val and val != "未提及":
                    result[key] = val[:800]
                else:
                    result[key] = ""
            else:
                result[key] = ""
        return result

    def _extract_by_section(self, text: str, sections: List[Dict], keywords: List[str], max_chars: int = 600) -> str:
        """基于章节标题定位提取内容"""
        # 方法1: 找到匹配关键词的章节标题，提取该章节内容
        if sections:
            for sec in sections:
                sec_title_lower = sec["title"].lower()
                if any(kw.lower() in sec_title_lower for kw in keywords):
                    # 从章节位置开始提取内容
                    start = sec.get("char_offset", 0)
                    end = min(start + 3000, len(text))
                    content = text[start:end].strip()
                    # 取到下一个章节标题为止
                    next_sec_start = None
                    for s2 in sections:
                        if s2.get("char_offset", 0) > start + 10:
                            next_sec_start = s2["char_offset"]
                            break
                    if next_sec_start and next_sec_start < end:
                        content = text[start:next_sec_start].strip()
                    return content[:max_chars]

        # 方法2: 回退到段落级关键词匹配
        paragraphs = text.split('\n\n')
        for para in paragraphs:
            para_lower = para.lower()
            if any(kw.lower() in para_lower for kw in keywords):
                return para.strip()[:max_chars]

        # 方法3: 部分匹配
        for para in paragraphs:
            para_lower = para.lower()
            words_in_para = set(para_lower.split())
            for kw in keywords:
                if any(kw.lower() in w for w in words_in_para):
                    return para.strip()[:max_chars]

        return ""


class KnowledgeBaseAgent(BaseAgent):
    """知识库构建Agent v2.0：语义分块、富元数据、向量化、存储"""

    def __init__(self):
        super().__init__("知识库构建Agent")
        self.chunker = TextChunker()

    def run(self, text: str, paper_id: str, sections: List[Dict] = None, metadata: Dict = None, **kwargs) -> Dict:
        # 使用增强版语义分块（注入章节和元数据）
        chunks = self.chunker.chunk_semantic(text, sections=sections, metadata=metadata)
        vector_store.add_documents(chunks, paper_id=paper_id)
        return {
            "status": "success",
            "chunks_count": len(chunks),
            "paper_id": paper_id,
        }


class QAAgent(BaseAgent):
    """问答Agent：多轮论文问答"""

    def __init__(self):
        super().__init__("问答Agent")

    def run(self, question: str, **kwargs) -> Dict:
        return rag_engine.chat(question)


class ReportAgent(BaseAgent):
    """报告生成Agent v3.0：生成结构化研读报告（含AI建议、论文画像评分）"""

    def __init__(self):
        super().__init__("报告生成Agent")

    def run(self, paper_info: Dict, extracted_info: Dict = None, **kwargs) -> Dict:
        report = self._generate_structured_report(paper_info, extracted_info)
        return {"report": report}

    def _generate_structured_report(self, paper_info: Dict, extracted: Dict = None) -> Dict:
        """生成结构化研读报告（JSON格式，供前端可视化渲染）"""
        meta = paper_info.get("metadata", {})

        # 基本信息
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

        # 结构化研读字段
        structured_fields = []
        if extracted:
            field_map = [
                ("research_background", "研究背景", "🔬", "该研究的背景与动机"),
                ("research_question", "研究问题", "❓", "论文要解决的核心问题"),
                ("method", "方法流程", "⚙️", "提出的方法与技术路线"),
                ("experiment", "实验设计", "🧪", "实验设置与评价方案"),
                ("result", "主要结果", "📊", "关键实验发现"),
                ("innovation", "创新点", "💡", "论文主要贡献与创新"),
                ("limitation", "局限性", "⚠️", "不足与未来方向"),
            ]
            for key, label, icon, desc in field_map:
                val = extracted.get(key, "")
                if val:
                    structured_fields.append({
                        "key": key,
                        "label": label,
                        "icon": icon,
                        "description": desc,
                        "content": val,
                        "has_content": True,
                    })

        # 论文画像评分（基于提取信息的丰富度与质量）
        profile = self._compute_profile(extracted, meta, paper_info)

        # AI生成建议（调用LLM，不固定）
        suggestions = self._generate_suggestions_with_llm(extracted, meta, structured_fields)

        # 章节结构
        sections_summary = []
        for sec in paper_info.get("sections", [])[:30]:
            sections_summary.append({
                "title": sec.get("title", ""),
                "level": sec.get("level", 1),
                "page": sec.get("page_num", 1),
            })

        # 图表索引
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
        """计算论文画像雷达图评分"""
        extracted = extracted or {}
        meta = meta or {}
        paper_info = paper_info or {}

        # 各维度评分 (0-100)
        def text_richness_score(text: str) -> float:
            if not text: return 0
            return min(100, len(text) / 80 * 15)  # 200字≈37分, 500字≈93分

        scores = {
            "理论深度": round(text_richness_score(extracted.get("research_background", "")) + text_richness_score(extracted.get("research_question", "")) * 0.7, 1),
            "方法创新": round(text_richness_score(extracted.get("innovation", "")) * 1.2 + text_richness_score(extracted.get("method", "")) * 0.6, 1),
            "实验完整": round(text_richness_score(extracted.get("experiment", "")) + text_richness_score(extracted.get("result", "")) * 0.8, 1),
            "文献覆盖": round(min(100, len(paper_info.get("references", [])) / 80 * 100), 1) if paper_info.get("references") else 0,
            "结构清晰": round(min(100, len(paper_info.get("sections", [])) / 30 * 100), 1) if paper_info.get("sections") else 0,
            "可复现性": round(text_richness_score(extracted.get("experiment", "")) * 0.5 + text_richness_score(extracted.get("method", "")) * 0.3, 1),
        }

        # 截断到100
        for k in scores:
            scores[k] = min(100, scores[k])

        total = round(sum(scores.values()) / len(scores), 1)

        return {
            "radar_scores": scores,
            "total_score": total,
            "level": "A+" if total >= 80 else "A" if total >= 65 else "B+" if total >= 50 else "B" if total >= 35 else "C",
        }

    def _generate_suggestions_with_llm(self, extracted: Dict = None, meta: Dict = None, structured_fields: List = None) -> List[str]:
        """使用LLM生成个性化研究建议（非固定内容）"""
        api_key = os.environ.get("OPENAI_API_KEY", "")
        if not api_key:
            return self._fallback_suggestions(extracted)

        # 构建论文摘要信息
        title = (meta or {}).get("title", "未知")
        method = (extracted or {}).get("method", "")[:200]
        innovation = (extracted or {}).get("innovation", "")[:200]
        limitation = (extracted or {}).get("limitation", "")[:200]
        background = (extracted or {}).get("research_background", "")[:200]

        prompt = f"""你是一个科研导师。请基于以下论文信息，为该论文的读者提供4-5条具体、个性化的进一步研究建议。
每条建议控制在40字以内，要具体可操作，不要泛泛而谈。

论文标题: {title}
研究背景: {background}
方法: {method}
创新点: {innovation}
局限性: {limitation}

请用中文输出，每条建议一行，以"• "开头。不要编号。"""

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
                    "temperature": 0.5,
                    "max_tokens": 500,
                },
                timeout=45,
            )
            if resp.status_code == 200:
                msg = resp.json()["choices"][0]["message"]
                raw = msg.get("content", "") or msg.get("reasoning_content", "")
                suggestions = []
                for line in raw.strip().split("\n"):
                    line = line.strip().lstrip("•-1234567890.、 ").strip()
                    if line and len(line) > 5 and "建议" not in line[:4]:
                        suggestions.append(line)
                if len(suggestions) >= 2:
                    return suggestions[:5]
        except Exception:
            pass

        return self._fallback_suggestions(extracted)

    def _fallback_suggestions(self, extracted: Dict = None) -> List[str]:
        """回退建议（基于提取信息动态生成，尽量避免完全固定）"""
        suggestions = []
        extracted = extracted or {}

        if extracted.get("limitation"):
            suggestions.append(f"针对文中提到的局限性「{extracted['limitation'][:30]}...」，可探索改进方案")
        if extracted.get("method"):
            suggestions.append(f"尝试将{extracted['method'][:25]}...与其他基线方法进行公平对比实验")
        if extracted.get("experiment"):
            suggestions.append("在不同数据集上验证方法的泛化能力")
        if extracted.get("innovation"):
            suggestions.append(f"深入理解创新点「{extracted['innovation'][:30]}...」的理论依据")
        if len(suggestions) < 4:
            suggestions.append("查阅论文引用的相关工作，构建完整知识脉络")
        if len(suggestions) < 4:
            suggestions.append("关注该方法在其他应用场景的迁移可能性")

        return suggestions[:5]


class AgentOrchestrator:
    """Agent编排器：协调多个Agent协作"""

    def __init__(self):
        self.parse_agent = PaperParseAgent()
        self.extract_agent = InfoExtractionAgent()
        self.kb_agent = KnowledgeBaseAgent()
        self.qa_agent = QAAgent()
        self.report_agent = ReportAgent()

    def process_paper(self, file_path: str, paper_id: str) -> Dict:
        """完整的论文处理流程"""
        # Step 1: 解析PDF
        parse_result = self.parse_agent.run(file_path=file_path)
        text = parse_result.get("full_text", "")

        # Step 2: 信息抽取 (传入元数据和章节结构)
        extracted = self.extract_agent.run(
            text=text,
            metadata=parse_result.get("metadata", {}),
            sections=parse_result.get("sections", []),
        )

        # Step 3: 构建知识库 (传入章节和元数据)
        kb_result = self.kb_agent.run(
            text=text,
            paper_id=paper_id,
            sections=parse_result.get("sections", []),
            metadata=parse_result.get("metadata", {}),
        )

        # Step 4: 生成报告
        report_result = self.report_agent.run(
            paper_info=parse_result,
            extracted_info=extracted,
        )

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
            "extracted_info": extracted,
            "kb_result": kb_result,
            "report": report_result["report"],
        }


# 全局编排器实例
orchestrator = AgentOrchestrator()
