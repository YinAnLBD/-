"""
知识库构建模块 v4.0 - MySQL持久化版：语义分块 + 元数据富化 + 质量过滤 + MySQL向量存储 + 混合检索
"""
import os
import json
import hashlib
import re
import numpy as np
from typing import List, Dict, Any, Optional
from pathlib import Path


class TextChunker:
    """文本分块器 v2.0"""

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_semantic(
        self,
        text: str,
        sections: List[Dict] = None,
        metadata: Dict = None,
    ) -> List[Dict]:
        """
        按语义段落分块，可选注入章节和元数据信息。
        核心策略：以 \n\n 为自然段落边界，合并短段落、拆分长段落。
        """
        chunks = []

        # 预处理：按段落分割
        raw_paragraphs = text.split('\n\n')
        paragraphs = []
        for para in raw_paragraphs:
            clean = para.strip()
            if not clean:
                continue
            # 过滤纯标点/空白/分页符
            if re.match(r'^[\s\d\W_]+$', clean):
                continue
            # 过滤明显噪声行 (页眉页脚)
            if self._is_noise(clean):
                continue
            paragraphs.append(clean)

        if not paragraphs:
            return chunks

        # 合并短段落为有意义的块
        current_chunk = ""
        current_char_count = 0
        section_ctx = self._find_nearest_section(0, sections) if sections else ""

        for i, para in enumerate(paragraphs):
            para_len = len(para)

            # 更新章节上下文
            if sections:
                para_pos = text.find(para) if para in text else -1
                if para_pos >= 0:
                    new_ctx = self._find_nearest_section(para_pos, sections)
                    if new_ctx:
                        section_ctx = new_ctx

            if current_char_count + para_len < self.chunk_size:
                current_chunk += para + "\n\n"
                current_char_count += para_len + 2
            else:
                # 当前块已满，保存
                if current_chunk.strip():
                    chunks.append(self._build_chunk(
                        current_chunk.strip(), section_ctx, metadata
                    ))
                # 新块开始（含重叠：保留上一块的最后一个段落）
                current_chunk = para + "\n\n"
                current_char_count = para_len + 2

        # 保存最后一块
        if current_chunk.strip():
            chunks.append(self._build_chunk(
                current_chunk.strip(), section_ctx, metadata
            ))

        # 质量过滤
        chunks = [c for c in chunks if self._is_quality_chunk(c)]

        return chunks

    def _build_chunk(self, text: str, section: str, metadata: Dict = None) -> Dict:
        """构建富元数据的分块"""
        chunk_meta = {"type": "semantic_segment"}

        if section:
            chunk_meta["section"] = section
        if metadata:
            if metadata.get("title"):
                chunk_meta["paper_title"] = metadata["title"]
            if metadata.get("authors"):
                chunk_meta["authors"] = metadata["authors"]
            if metadata.get("keywords"):
                chunk_meta["keywords"] = metadata["keywords"]
            if metadata.get("doi"):
                chunk_meta["doi"] = metadata["doi"]

        # 用文本前60字符作为预览标题
        preview = text[:80].replace('\n', ' ').strip()
        if len(text) > 80:
            preview += "..."

        return {
            "text": text,
            "metadata": chunk_meta,
            "preview": preview,
        }

    def _find_nearest_section(self, char_pos: int, sections: List[Dict]) -> str:
        """找到给定字符位置最近的章节标题"""
        best = ""
        for sec in sections:
            if sec.get("char_offset", 0) <= char_pos:
                best = sec.get("title", "")
            else:
                break
        return best

    def _is_noise(self, text: str) -> bool:
        """判断是否为噪声段落"""
        noise_patterns = [
            r'^[A-Z](\s+[A-Z]){2,}$',                # 分散字符: A B S T R A C T
            r'^\d+$',                                   # 纯数字页码
            r'^Page \d+',                               # Page 5
            r'^[-\s_=]{10,}$',                         # 分隔线
            r'^contents lists? available',              # 期刊导航
            r'^journal home ?page',
            r'^www\.sciencedirect',
            r'^© \d{4}',                               # 版权信息
            r'^All rights reserved',
            r'^This is a preprint',
        ]
        text_lower = text.lower().strip()
        for pat in noise_patterns:
            if re.match(pat, text, re.IGNORECASE):
                return True
        # 过短且无实际内容
        if len(text) < 15 and not re.search(r'[\u4e00-\u9fff]', text):
            return True
        return False

    def _is_quality_chunk(self, chunk: Dict) -> bool:
        """质量过滤：丢弃无意义的分块"""
        text = chunk.get("text", "")
        # 太短（<30字符且无中文字）
        if len(text) < 30 and not re.search(r'[\u4e00-\u9fff]', text):
            return False
        # 纯参考文献列表
        ref_ratio = len(re.findall(r'\[\d+\]', text)) / max(len(text), 1)
        if ref_ratio > 0.05 and len(text) < 300:
            return False
        return True


class MySQLVectorStore:
    """MySQL向量存储：使用BGE Embedding + MySQL BLOB存储"""

    _encoder = None
    _embedding_dim = 768

    @classmethod
    def get_encoder(cls):
        """延迟加载BGE模型（单例）"""
        if cls._encoder is None:
            try:
                from sentence_transformers import SentenceTransformer
                cls._encoder = SentenceTransformer('BAAI/bge-small-en-v1.5')
                cls._embedding_dim = cls._encoder.get_sentence_embedding_dimension()
                print(f"[MySQLVectorStore] BGE encoder loaded, dim={cls._embedding_dim}")
            except ImportError:
                cls._encoder = "fallback"
                cls._embedding_dim = 768
                print("[MySQLVectorStore] BGE not available, using fallback")
        return cls._encoder

    @classmethod
    def encode_batch(cls, texts: List[str]) -> List[List[float]]:
        """批量编码文本"""
        encoder = cls.get_encoder()
        if encoder == "fallback":
            return cls._fallback_encode(texts)
        try:
            return encoder.encode(
                texts, normalize_embeddings=True, show_progress_bar=False,
            ).tolist()
        except Exception:
            return cls._fallback_encode(texts)

    @classmethod
    def encode_single(cls, text: str) -> List[float]:
        return cls.encode_batch([text])[0]

    @classmethod
    def _fallback_encode(cls, texts: List[str]) -> List[List[float]]:
        """TF-IDF风格回退编码"""
        import math
        vocab = {}
        all_tokens = []
        for text in texts:
            words = re.findall(r'[a-zA-Z]{2,}', text.lower())
            chinese = re.findall(r'[\u4e00-\u9fff]', text)
            tokens = words + chinese
            all_tokens.append(tokens)
            for t in tokens:
                vocab[t] = vocab.get(t, 0) + 1
        vocab = {t: c for t, c in vocab.items() if c > 1}
        vocab_list = list(vocab.keys())[:cls._embedding_dim]

        vectors = []
        for tokens in all_tokens:
            vec = [0.0] * cls._embedding_dim
            if not vocab_list:
                vectors.append(vec)
                continue
            for token in tokens:
                if token in vocab_list:
                    idx = vocab_list.index(token) % cls._embedding_dim
                    tf = tokens.count(token) / max(len(tokens), 1)
                    idf = math.log(len(texts) / max(vocab.get(token, 1), 1)) + 1
                    vec[idx] += tf * idf
            norm = np.linalg.norm(vec) + 1e-8
            vectors.append((np.array(vec) / norm).tolist())
        return vectors

    @classmethod
    def search(cls, query: str, top_k: int = 5, paper_id: str = None) -> List[Dict]:
        """MySQL向量搜索"""
        from database import ChunkDB, cosine_similarity
        query_vec = cls.encode_single(query)

        if paper_id:
            candidates = ChunkDB.get_by_paper(paper_id)
        else:
            candidates = ChunkDB.get_all_with_embeddings()

        results = []
        for doc in candidates:
            if doc.get("vector") and len(doc["vector"]) > 0:
                sim = cosine_similarity(query_vec, doc["vector"])
                results.append({
                    "text": doc.get("text", ""),
                    "score": sim,
                    "metadata": doc.get("metadata", {}),
                    "paper_id": doc.get("paper_id", ""),
                    "preview": doc.get("preview", ""),
                })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    @classmethod
    def get_stats(cls) -> Dict:
        from database import ChunkDB
        return {"total_chunks": ChunkDB.count(), "store_type": "MySQL"}


class VectorStore:
    """向量存储管理 v4.0 - MySQL为主 + FAISS可选加速"""

    def __init__(self, store_dir: str = None):
        self.store_dir = store_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "vector_store"
        )
        os.makedirs(self.store_dir, exist_ok=True)
        self.index = None
        self.documents = []
        self.embedding_dim = 768
        self._encoder = None
        self._use_mysql = True
        self.load()

    def _get_encoder(self):
        """延迟加载BGE Embedding模型"""
        if self._encoder is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._encoder = SentenceTransformer('BAAI/bge-small-en-v1.5')
                self.embedding_dim = self._encoder.get_sentence_embedding_dimension()
                print(f"[VectorStore] BGE encoder loaded, dim={self.embedding_dim}")
            except ImportError:
                self._encoder = "fallback"
                print("[VectorStore] BGE not available, using fallback encoder")
        return self._encoder

    def _encode(self, texts: List[str]) -> List[List[float]]:
        """将文本编码为向量"""
        encoder = self._get_encoder()
        if encoder == "fallback":
            return MySQLVectorStore._fallback_encode(texts)
        try:
            return encoder.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False,
            ).tolist()
        except Exception as e:
            print(f"[VectorStore] Encode error: {e}, using fallback")
            return self._fallback_encode(texts)

    def _fallback_encode(self, texts: List[str]) -> List[List[float]]:
        """
        改进的回退编码：基于TF-IDF风格的字词频率向量。
        比简单字符哈希有更好的语义区分能力。
        """
        import numpy as np
        import math

        # 构建全局词汇表（英语单词 + 中文字符）
        vocab = {}
        all_tokens = []
        for text in texts:
            # 英文单词
            words = re.findall(r'[a-zA-Z]{2,}', text.lower())
            # 中文字符
            chinese = re.findall(r'[\u4e00-\u9fff]', text)
            tokens = words + chinese
            all_tokens.append(tokens)
            for t in tokens:
                vocab[t] = vocab.get(t, 0) + 1

        # 过滤低频词
        vocab = {t: c for t, c in vocab.items() if c > 1}
        vocab_list = list(vocab.keys())[:self.embedding_dim]

        vectors = []
        for tokens in all_tokens:
            vec = [0.0] * self.embedding_dim
            if not vocab_list:
                vectors.append(vec)
                continue

            # TF-IDF风格权重
            for token in tokens:
                if token in vocab_list:
                    idx = vocab_list.index(token) % self.embedding_dim
                    tf = tokens.count(token) / max(len(tokens), 1)
                    idf = math.log(len(texts) / max(vocab.get(token, 1), 1)) + 1
                    vec[idx] += tf * idf

            # 归一化
            norm = np.linalg.norm(vec) + 1e-8
            vec = (np.array(vec) / norm).tolist()
            vectors.append(vec)

        return vectors

    def add_documents(self, chunks: List[Dict], paper_id: str = None):
        """添加文档块到向量库（MySQL为主 + 内存缓存 + FAISS可选）"""
        texts = [chunk["text"] for chunk in chunks]
        if not texts:
            return

        vectors = self._encode(texts)

        # 1. MySQL存储（主）
        if self._use_mysql:
            try:
                from database import ChunkDB
                for i, c in enumerate(chunks):
                    c["id"] = hashlib.md5(c["text"].encode()).hexdigest()[:12]
                ChunkDB.insert_batch(chunks, paper_id, vectors)
            except Exception as e:
                print(f"[VectorStore] MySQL存储失败，回退内存: {e}")
                self._use_mysql = False

        # 2. 内存缓存
        for i, chunk in enumerate(chunks):
            doc_entry = {
                "id": hashlib.md5(chunk["text"].encode()).hexdigest()[:12],
                "text": chunk["text"],
                "vector": vectors[i],
                "metadata": {
                    **chunk.get("metadata", {}),
                    "paper_id": paper_id,
                },
            }
            if not any(d["id"] == doc_entry["id"] for d in self.documents):
                self.documents.append(doc_entry)

        # 3. FAISS可选加速
        try:
            import faiss
            if self.index is None:
                self.index = faiss.IndexFlatIP(self.embedding_dim)
            vectors_np = np.array(vectors, dtype=np.float32)
            self.index.add(vectors_np)
        except ImportError:
            pass

        self._save()

    def _rebuild_index_from_documents(self):
        """根据内存文档重建FAISS索引"""
        import numpy as np
        try:
            import faiss
            if not self.documents:
                self.index = None
                return
            vectors = np.array([doc["vector"] for doc in self.documents], dtype=np.float32)
            self.index = faiss.IndexFlatIP(self.embedding_dim)
            self.index.add(vectors)
        except ImportError:
            self.index = None

    def remove_paper(self, paper_id: str):
        """删除某篇论文对应的所有向量块（MySQL + 内存）"""
        if self._use_mysql:
            try:
                from database import ChunkDB
                ChunkDB.delete_by_paper(paper_id)
            except Exception:
                pass
        self.documents = [
            doc for doc in self.documents
            if doc.get("metadata", {}).get("paper_id") != paper_id
        ]
        self._rebuild_index_from_documents()
        self._save()

    def search(
        self, query: str, top_k: int = 5,
        paper_id: Optional[str] = None,
        min_score: float = 0.0,
    ) -> List[Dict]:
        """检索（MySQL优先，内存回退）"""
        # 优先MySQL搜索
        if self._use_mysql:
            try:
                return MySQLVectorStore.search(query, top_k, paper_id)
            except Exception:
                pass

        # 内存回退
        candidates = self.get_paper_documents(paper_id) if paper_id else self.documents
        if not candidates:
            return []

        query_vector = self._encode([query])[0]
        results = []
        qv = np.array(query_vector)
        for doc in candidates:
            vec = np.array(doc["vector"])
            cos_sim = float(np.dot(vec, qv) / (np.linalg.norm(vec) * np.linalg.norm(qv) + 1e-8))
            if cos_sim >= min_score:
                results.append({**doc, "score": cos_sim})
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def get_paper_documents(self, paper_id: str) -> List[Dict]:
        """获取某篇论文的所有文档块（MySQL优先）"""
        if self._use_mysql:
            try:
                from database import ChunkDB
                return ChunkDB.get_by_paper(paper_id)
            except Exception:
                pass
        return [
            d for d in self.documents
            if d.get("metadata", {}).get("paper_id") == paper_id
        ]

    def get_stats(self) -> Dict:
        """获取知识库统计信息（MySQL优先，内存回退）"""
        if self._use_mysql:
            try:
                from database import ChunkDB, get_conn
                chunk_count = ChunkDB.count()
                # 统计不重复的 paper_id
                with get_conn() as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(DISTINCT paper_id) AS cnt FROM chunks")
                    paper_count = cur.fetchone()["cnt"]
                return {
                    "total_chunks": chunk_count,
                    "total_papers": paper_count,
                    "has_faiss": self.index is not None,
                    "has_mysql": True,
                }
            except Exception:
                pass
        paper_ids = set()
        for doc in self.documents:
            pid = doc.get("metadata", {}).get("paper_id")
            if pid:
                paper_ids.add(pid)
        return {
            "total_chunks": len(self.documents),
            "total_papers": len(paper_ids),
            "has_faiss": self.index is not None,
            "has_mysql": self._use_mysql,
        }

    def _save(self):
        """持久化保存"""
        index_path = os.path.join(self.store_dir, "index.faiss")
        docs_path = os.path.join(self.store_dir, "documents.json")

        try:
            import faiss
            if self.index is not None:
                faiss.write_index(self.index, index_path)
        except Exception:
            pass

        docs_meta = []
        for doc in self.documents:
            docs_meta.append({
                "id": doc["id"],
                "text": doc["text"],
                "metadata": doc["metadata"],
            })
        with open(docs_path, "w", encoding="utf-8") as f:
            json.dump(docs_meta, f, ensure_ascii=False, indent=2)

    def load(self):
        """加载持久化数据"""
        docs_path = os.path.join(self.store_dir, "documents.json")

        self.index = None
        self.documents = []

        if os.path.exists(docs_path):
            with open(docs_path, "r", encoding="utf-8") as f:
                docs_meta = json.load(f)

            texts = [doc.get("text", "") for doc in docs_meta]
            vectors = self._encode(texts) if texts else []
            for i, doc in enumerate(docs_meta):
                self.documents.append({
                    "id": doc.get("id", hashlib.md5(doc.get("text", "").encode()).hexdigest()[:12]),
                    "text": doc.get("text", ""),
                    "vector": vectors[i] if i < len(vectors) else [0.0] * self.embedding_dim,
                    "metadata": doc.get("metadata", {}),
                })

        if self.documents:
            self._rebuild_index_from_documents()

    def clear(self):
        """清空向量库"""
        self.index = None
        self.documents = []
        self._save()


# 全局向量库实例
vector_store = VectorStore()
