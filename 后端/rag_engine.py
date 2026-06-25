"""
RAG 问答模块 - 检索增强生成，支持多轮对话

文件归属：
  [后端B] retrieve() 函数 —— 向量检索逻辑
  [算法]  其余所有函数 —— 问题改写、意图识别、LLM生成、多轮对话
"""
import os
import json
from typing import List, Dict, Any, Optional
from knowledge_base import vector_store


class RAGEngine:
    """RAG检索增强问答引擎"""

    def __init__(self):
        self.conversation_history = []
        self.max_history = 10

    # ===== [算法] 以下函数：问题改写、意图识别、答案生成、LLM调用 =====

    def _rewrite_question(self, question: str, history: List[Dict] = None) -> str:
        """问题改写：结合历史上下文优化问题"""
        if not history:
            return question

        # 简单的问题改写：如果问题指代不清，补充上下文
        context = history[-1].get("answer", "") if history else ""
        if any(w in question for w in ["它", "这个", "那个", "上述", "该方法", "这个模型"]):
            if context:
                return f"{question}（参考上文：{context[:100]}）"
        return question

    def _extract_intent(self, question: str) -> str:
        """意图识别"""
        question_lower = question.lower()
        if any(w in question_lower for w in ["是什么", "什么是", "定义", "解释"]):
            return "definition"
        elif any(w in question_lower for w in ["怎么", "如何", "方法", "步骤"]):
            return "method"
        elif any(w in question_lower for w in ["为什么", "原因", "为何"]):
            return "reason"
        elif any(w in question_lower for w in ["对比", "区别", "不同", "差异"]):
            return "comparison"
        elif any(w in question_lower for w in ["总结", "概括", "摘要"]):
            return "summary"
        else:
            return "general"

    # ===== [后端B] 以下函数：向量检索 =====

    def retrieve(self, question: str, top_k: int = 5, paper_id: Optional[str] = None) -> List[Dict]:
        """检索相关文档片段（后端B维护）"""
        return vector_store.search(question, top_k=top_k, paper_id=paper_id)

    def generate_answer(self, question: str, retrieved_docs: List[Dict]) -> Dict:
        """生成答案（基于检索结果 + LLM）"""
        # 构建上下文
        context_parts = []
        sources = []
        for i, doc in enumerate(retrieved_docs):
            context_parts.append(f"[片段{i+1}] {doc['text']}")
            sources.append({
                "text": doc["text"][:100] + "...",
                "score": doc.get("score", 0),
            })

        context = "\n".join(context_parts)

        # 尝试使用LLM生成答案
        answer = self._call_llm(question, context)

        if not answer:
            # 回退：基于检索结果的简单拼接
            answer = self._fallback_answer(question, retrieved_docs)

        return {
            "question": question,
            "answer": answer,
            "sources": sources,
            "intent": self._extract_intent(question),
        }

    def _call_llm(self, question: str, context: str) -> Optional[str]:
        """调用大语言模型生成答案"""
        # 尝试多种LLM接口
        llm_apis = [
            self._call_openai_api,
            self._call_dashscope_api,
        ]

        for api in llm_apis:
            try:
                result = api(question, context)
                if result:
                    return result
            except Exception:
                continue

        return None

    def _call_openai_api(self, question: str, context: str) -> Optional[str]:
        """调用OpenAI兼容API (DeepSeek)"""
        api_key = os.environ.get("OPENAI_API_KEY", "")
        api_base = os.environ.get("OPENAI_API_BASE", "https://api.deepseek.com")

        if not api_key:
            return None

        # 确保URL包含 /v1 路径
        base_url = api_base.rstrip("/")
        if not base_url.endswith("/v1"):
            base_url += "/v1"

        import requests
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": os.environ.get("LLM_MODEL", "gpt-3.5-turbo"),
                "messages": [
                    {"role": "system", "content": "你是一个科研文献分析助手。请基于提供的论文片段回答问题。如果片段信息不足，请如实说明。"},
                    {"role": "user", "content": f"论文片段：\n{context}\n\n问题：{question}"}
                ],
                "temperature": 0.3,
                "max_tokens": 1024,
            },
            timeout=30,
        )
        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        return None

    def _call_dashscope_api(self, question: str, context: str) -> Optional[str]:
        """调用阿里云通义千问API"""
        api_key = os.environ.get("DASHSCOPE_API_KEY", "")
        if not api_key:
            return None

        import requests
        response = requests.post(
            "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "qwen-turbo",
                "input": {
                    "messages": [
                        {"role": "system", "content": "你是一个科研文献分析助手。"},
                        {"role": "user", "content": f"论文片段：\n{context}\n\n问题：{question}"}
                    ]
                },
                "parameters": {"temperature": 0.3, "max_tokens": 1024}
            },
            timeout=30,
        )
        if response.status_code == 200:
            return response.json()["output"]["text"]
        return None

    def _fallback_answer(self, question: str, retrieved_docs: List[Dict]) -> str:
        """回退方案：基于检索结果的简单回答"""
        if not retrieved_docs:
            return "未找到相关论文内容，请尝试上传更多论文或换个问题。"

        # 提取最相关的片段
        best_doc = retrieved_docs[0]
        text = best_doc["text"]

        # 尝试提取与问题相关的句子
        sentences = text.replace('\n', ' ').split('。')
        relevant_sentences = []
        question_words = set(question.lower().split())

        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            sent_words = set(sent.lower().split())
            overlap = len(question_words & sent_words)
            if overlap > 0:
                relevant_sentences.append((sent, overlap))

        if relevant_sentences:
            relevant_sentences.sort(key=lambda x: x[1], reverse=True)
            top_sentences = [s[0] for s in relevant_sentences[:3]]
            answer = "根据论文内容：\n" + "\n".join(f"- {s}。" for s in top_sentences)
        else:
            answer = f"根据论文内容：\n{text[:300]}..."

        # 添加来源信息
        if len(retrieved_docs) > 1:
            answer += f"\n\n（共检索到 {len(retrieved_docs)} 个相关片段）"

        return answer

    def chat(self, question: str, paper_id: Optional[str] = None) -> Dict:
        """多轮对话接口"""
        # 问题改写
        rewritten = self._rewrite_question(question, self.conversation_history)

        # 检索
        retrieved = self.retrieve(rewritten, paper_id=paper_id)

        # 生成答案
        result = self.generate_answer(rewritten, retrieved)

        # 记录对话历史
        self.conversation_history.append({
            "question": question,
            "answer": result["answer"],
        })
        if len(self.conversation_history) > self.max_history:
            self.conversation_history = self.conversation_history[-self.max_history:]

        return result

    def clear_history(self):
        """清空对话历史"""
        self.conversation_history = []


# 全局RAG引擎实例
rag_engine = RAGEngine()
