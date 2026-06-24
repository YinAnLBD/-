"""
知识图谱构建模块 - 从MySQL extracted_info结构化数据构建学术知识图谱
仅提取高置信度技术术语：英文缩写、大写术语、括号定义、跨维度关键词
"""
import os
import json
import re
from typing import List, Dict, Any, Optional
from collections import defaultdict


# =========================================================================
# 关键短语提取工具
# 策略：只提取高置信度术语（缩写、英文术语、括号定义）
#       避免从中文叙事文本中提取残缺碎片
# =========================================================================

# 中文功能词/虚词（这些词开头/结尾的片段不是术语）
_CN_FUNC = re.compile(
    r'(^|[\u4e00-\u9fff])('
    r'的|了|是|在|和|与|或|不|但|也|只|仅|很|就|要|会|对|为|从|到|被|把|让|向|'
    r'该|本|我们|他们|其|这|那|这些|那些|可以|能够|具有|一个|一种|'
    r'提出|论文|方法|实验|结果|研究|进行|使用|基于|通过|'
    r'本文|文章|作者|摘要|引言|结论|参考|相关|'
    r'如图|所示|分别|其中|不同|之间|主要|当前|目前|'
    r'此外|然后|接着|最后|最终|同时|并且|因此|所以|'
    r'包括|包含|涉及|涵盖|'
    r'未|缺乏|缺少|尚无|尚无明|'
    r'可|需|应|将|已|已作|已作过|'
    r'该方|为验|'
    r')[\u4e00-\u9fff\s]*'
)


def _extract_key_phrases(text: str, top_n: int = 2) -> List[str]:
    """提取高置信度技术术语。top_n=2 保证每个维度至多2个实体。"""
    if not text or not str(text).strip():
        return []
    text = str(text)

    terms = {}  # term → score

    # ---- 1. 大写缩写 (GQBBA, DFT, CNN) ----
    # 注意：中英文之间没有\b，用(?<![a-zA-Z])...(?![a-zA-Z])代替
    for m in re.finditer(r'(?<![a-zA-Z])([A-Z]{2,8})(?![a-zA-Z])', text):
        acronym = m.group(1)
        if acronym not in ('THE', 'AND', 'FOR', 'ARE', 'NOT', 'BUT', 'ALL',
                           'ONE', 'TWO', 'NEW', 'VIA', 'DUE', 'HAS', 'HAD',
                           'WAS', 'WERE', 'BEEN', 'WILL', 'CAN', 'MAY',
                           'ITS', 'HIS', 'HER', 'OUR', 'THEY', 'THAT', 'THIS'):
            terms[acronym] = terms.get(acronym, 0) + 5  # 缩写权重最高

    # ---- 2. 英文大写开头的技术术语 ----
    for m in re.finditer(r'(?<![a-zA-Z])([A-Z][a-zA-Z]*(?:-[A-Z][a-zA-Z]*)*)(?![a-zA-Z])', text):
        term = m.group(1)
        if len(term) >= 3 and term.isascii() and not term.isupper():
            low = term.lower()
            if low not in {'The', 'This', 'These', 'Those', 'They', 'Their',
                           'That', 'Then', 'Thus', 'Also', 'Only', 'Such',
                           'First', 'Second', 'Third', 'Finally', 'However',
                           'Therefore', 'Moreover', 'Furthermore', 'Based',
                           'Using', 'Proposed', 'Table', 'Figure', 'Section',
                           'Introduction', 'Conclusion', 'Related', 'Abstract'}:
                terms[term] = terms.get(term, 0) + 3

    # ---- 3. 括号中的英文术语定义 (如 "量子X熵（Quantum X-entropy）") ----
    for m in re.finditer(r'[（(]([a-zA-Z][a-zA-Z\-\s]{3,40})[）)]', text):
        en_def = m.group(1).strip()
        if len(en_def) >= 3:
            terms[en_def] = terms.get(en_def, 0) + 4

    # ---- 4. 中英混合术语（中文在前，英文在后，用括号连接） ----
    # 限制中文部分长度2-12字符，从括号前开始
    for m in re.finditer(
        r'([\u4e00-\u9fff][\u4e00-\u9fffa-zA-Z]{1,11})[（(]([a-zA-Z][a-zA-Z\-\s]{2,30})[）)]', text
    ):
        cn_part = m.group(1).strip()
        en_part = m.group(2).strip()
        # 去掉cn_part开头的功能动词前缀
        for prefix in ['提出了', '提出', '基于', '通过', '使用', '构建', '定义', '引入', '采用', '利用', '称为',
                       '当', '若', '如', '与', '而', '并', '但', '且', '或', '以', '从', '由', '对', '将']:
            if cn_part.startswith(prefix) and len(cn_part) > len(prefix) + 1:
                cn_part = cn_part[len(prefix):]
                break
        # 中文部分作为术语
        if len(cn_part) >= 2 and cn_part not in {'该方法', '本方法', '本文', '本节', '一种新', '一种'}:
            terms[cn_part] = terms.get(cn_part, 0) + 4
        # 英文部分
        if len(en_part) >= 3:
            terms[en_part] = terms.get(en_part, 0) + 3
        # 组合术语
        combined = f"{cn_part}({en_part})"
        if len(combined) <= 30:
            terms[combined] = terms.get(combined, 0) + 2

    # ---- 5. 跨维度重复的中文短语（去功能词后的核心短语） ----
    # 去除英文和标点，提取连续中文字段
    cn_only = re.sub(r'[a-zA-Z0-9]+', ' ', text)
    cn_only = re.sub(r'[^\u4e00-\u9fff\s]', ' ', cn_only)
    for chunk in cn_only.split():
        chunk = chunk.strip()
        if len(chunk) >= 4:
            # 去掉开头的功能词
            cleaned = _CN_FUNC.sub('', chunk)
            if len(cleaned) >= 3:
                terms[cleaned] = terms.get(cleaned, 0) + 1

    # ---- 排序 & 过滤 ----
    scored = sorted(terms.items(), key=lambda x: -x[1])

    # 质量过滤：排除看起来像句子碎片的术语
    _bad_start = re.compile(r'^(当|若|如|而|并|但|且|或|以|从|由|对|将|'
                            r'此外|然后|接着|最后|最终|同时|并且|因此|所以|'
                            r'未|缺乏|尚|可|需|应|已|该方|为验|具体|包括|'
                            r'通过|基于|使用|提出|引入|采用|利用|'
                            r'说明|验证|显示|表明|指出|发现|观察)')
    _bad_end = re.compile(r'(了|的|等|是|为|被|向|中|上|下|前|后)$')

    result = []
    for term, score in scored:
        if len(term) < 2:
            continue
        if re.match(r'^[\d\s\.\-,;:!?]+$', term):
            continue
        if len(term) > 40:
            continue
        # 排除中文叙事碎片
        if bool(re.search(r'[\u4e00-\u9fff]', term)):
            if _bad_start.match(term):
                continue
            if _bad_end.search(term) and len(term) < 8:
                continue
            # 排除纯功能词组合
            if len(term) <= 4 and all(c in '的了吗呢吧啊是有着在和与或不但也只仅很就要会对为从到被把让向' for c in term):
                continue
        # 检查是否被已有结果包含
        is_dup = False
        term_low = term.lower()
        for existing in result:
            ex_low = existing.lower()
            if term_low == ex_low:
                is_dup = True
                break
            if term_low in ex_low or ex_low in term_low:
                is_dup = True
                break
        if not is_dup:
            result.append(term)

    return result[:top_n]


# =========================================================================
# 知识图谱管理器
# =========================================================================
class KnowledgeGraph:
    """知识图谱管理器 — 基于MySQL extracted_info构建"""

    def __init__(self, store_dir: str = None):
        self.store_dir = store_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "graph_store"
        )
        os.makedirs(self.store_dir, exist_ok=True)
        self.entities: Dict[str, Dict] = {}
        self.relations: List[Dict] = []
        self.paper_nodes: Dict[str, Dict] = {}
        self.load()

    # ===== MySQL 主数据源 =====

    def _get_extracted_info(self, paper_id: str) -> Optional[Dict]:
        """从MySQL读取论文的结构化抽取信息"""
        try:
            from database import ExtractedInfoDB
            return ExtractedInfoDB.get(paper_id)
        except Exception:
            return None

    def _get_paper_meta(self, paper_id: str) -> Optional[Dict]:
        """从MySQL读取论文元数据"""
        try:
            from database import PaperDB
            return PaperDB.get(paper_id)
        except Exception:
            return None

    def build_from_mysql(self, paper_id: str) -> int:
        """基于MySQL extracted_info为单篇论文构建实体和关系。
        返回新增实体数。即使无extracted_info也会添加论文节点。
        """
        paper = self._get_paper_meta(paper_id)
        title = paper.get("title", "") if paper else paper_id

        # 1. 添加论文节点
        self.paper_nodes[paper_id] = {
            "id": paper_id,
            "name": title[:40] if title else paper_id,
            "type": "paper",
        }

        info = self._get_extracted_info(paper_id)
        if not info:
            self.save()
            return 0

        # 2. 从七个维度提取关键短语作为实体
        dimension_labels = {
            "research_background": "研究背景",
            "research_question": "研究问题",
            "method": "方法",
            "experiment": "实验",
            "result": "结果",
            "innovation": "创新点",
            "limitation": "局限性",
        }

        new_entity_count = 0
        for dim_key, dim_label in dimension_labels.items():
            text = info.get(dim_key, "")
            if not text:
                continue
            phrases = _extract_key_phrases(text, top_n=2)
            if not phrases:
                continue
            for phrase in phrases:
                key = f"{dim_key}:{phrase}"
                if key in self.entities:
                    self.entities[key]["count"] += 1
                    if paper_id not in self.entities[key].get("papers", []):
                        self.entities[key].setdefault("papers", []).append(paper_id)
                else:
                    self.entities[key] = {
                        "id": key,
                        "name": phrase,
                        "type": dim_key,
                        "count": 1,
                        "papers": [paper_id],
                    }
                    new_entity_count += 1

        # 3. 构建论文间关系（基于共享实体）
        self._rebuild_cross_paper_relations()

        # 4. 同步写入MySQL
        self._sync_to_mysql()

        self.save()
        return new_entity_count

    def _rebuild_cross_paper_relations(self):
        """基于共享实体重建跨论文关系（共同方法、共同创新点等）"""
        # 清除旧关系，重新计算
        self.relations = []

        # 按论文分组实体
        paper_entities: Dict[str, Dict[str, List[str]]] = defaultdict(lambda: defaultdict(list))
        for key, ent in self.entities.items():
            for pid in ent.get("papers", []):
                paper_entities[pid][ent["type"]].append(ent["name"])

        paper_ids = list(self.paper_nodes.keys())
        for i in range(len(paper_ids)):
            for j in range(i + 1, len(paper_ids)):
                pid_a, pid_b = paper_ids[i], paper_ids[j]
                ents_a = paper_entities.get(pid_a, {})
                ents_b = paper_entities.get(pid_b, {})

                for dim_key in ents_a:
                    shared = set(ents_a.get(dim_key, [])) & set(ents_b.get(dim_key, []))
                    if shared:
                        label_map = {
                            "method": "共同方法",
                            "innovation": "共同创新",
                            "research_background": "共同背景",
                            "research_question": "共同问题",
                            "experiment": "共同实验",
                            "result": "共同结论",
                        }
                        for phrase in list(shared)[:5]:
                            self.relations.append({
                                "source": pid_a,
                                "target": pid_b,
                                "relation": f"shares_{dim_key}",
                                "label": f"{label_map.get(dim_key, dim_key)}: {phrase[:20]}",
                                "paper_id": pid_a,
                            })

    def _sync_to_mysql(self):
        """同步图谱数据到MySQL kg_entities / kg_relations"""
        try:
            from database import KGDB
            KGDB.clear_all()
            for key, ent in self.entities.items():
                KGDB.save_entity(ent)
            for rel in self.relations:
                KGDB.save_relation(rel)
        except Exception:
            pass

    # ===== 兼容旧调用方式的封装 =====

    def add_paper(self, paper_id: str, text: str = "", metadata: Dict = None, title: str = ""):
        """添加论文到知识图谱（优先从MySQL读取，兜底用传入参数）"""
        # 优先从MySQL构建
        result = self.build_from_mysql(paper_id)
        if result > 0:
            return
        # MySQL无数据时，用关键词兜底
        if text:
            self._add_paper_fallback(paper_id, text, metadata, title)

    def _add_paper_fallback(self, paper_id: str, text: str, metadata: Dict = None, title: str = ""):
        """兜底：从原始文本提取关键词构建实体"""
        self.paper_nodes[paper_id] = {
            "id": paper_id,
            "name": title or (metadata or {}).get("title", paper_id)[:40],
            "type": "paper",
        }

        # 简单关键词提取
        for phrase in _extract_key_phrases(text, top_n=8):
            key = f"keyword:{phrase}"
            if key in self.entities:
                self.entities[key]["count"] += 1
                if paper_id not in self.entities[key].get("papers", []):
                    self.entities[key].setdefault("papers", []).append(paper_id)
            else:
                self.entities[key] = {
                    "id": key,
                    "name": phrase,
                    "type": "keyword",
                    "count": 1,
                    "papers": [paper_id],
                }

        self._rebuild_cross_paper_relations()
        self._sync_to_mysql()
        self.save()

    def remove_paper(self, paper_id: str):
        """从图谱中移除论文"""
        self.paper_nodes.pop(paper_id, None)

        # 移除仅属于该论文的实体
        to_remove = []
        for key, ent in self.entities.items():
            papers = ent.get("papers", [])
            if paper_id in papers:
                papers.remove(paper_id)
            if not papers:
                to_remove.append(key)
        for key in to_remove:
            self.entities.pop(key, None)

        # 移除相关关系
        self.relations = [
            r for r in self.relations
            if r.get("source") != paper_id and r.get("target") != paper_id
        ]

        # 同步MySQL
        try:
            from database import KGDB
            KGDB.delete_by_paper(paper_id)
            # 清理无引用实体
            for key in to_remove:
                try:
                    from database import get_conn
                    with get_conn() as conn:
                        cur = conn.cursor()
                        cur.execute("DELETE FROM kg_entities WHERE id = %s", (key,))
                except Exception:
                    pass
        except Exception:
            pass

        self.save()

    # ===== 图谱查询 =====

    def get_graph(self) -> Dict:
        """获取完整图谱数据（前端可视化）"""
        nodes = []
        edges = []

        # 论文节点
        for pid, paper in self.paper_nodes.items():
            nodes.append({
                "id": pid,
                "name": paper["name"][:30],
                "type": "paper",
                "symbolSize": 35,
                "category": 0,
            })

        # 实体节点
        cat_map = {
            "method": 1, "innovation": 2, "research_background": 3,
            "research_question": 3, "experiment": 4, "result": 5,
            "limitation": 6, "keyword": 7,
        }
        for key, ent in self.entities.items():
            etype = ent["type"]
            cat = cat_map.get(etype, 7)
            nodes.append({
                "id": key,
                "name": ent["name"][:25],
                "type": etype,
                "symbolSize": min(15 + ent["count"] * 3, 40),
                "category": cat,
                "count": ent["count"],
            })

        # 关系边（去重）
        seen_edges = set()
        for rel in self.relations:
            src, tgt = rel["source"], rel["target"]
            edge_key = f"{src}|{rel['relation']}|{tgt}"
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)

            # 确保源和目标的节点存在
            src_exists = src in self.paper_nodes or any(n["id"] == src for n in nodes)
            tgt_exists = tgt in self.paper_nodes or any(n["id"] == tgt for n in nodes)

            if src_exists and tgt_exists:
                edges.append({
                    "source": src,
                    "target": tgt,
                    "label": rel.get("label", "")[:20],
                    "relation": rel.get("relation", ""),
                })

        return {
            "nodes": nodes,
            "edges": edges,
            "stats": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "papers": len(self.paper_nodes),
                "entities": len(self.entities),
                "relations": len(self.relations),
            }
        }

    def rebuild_from_papers(self, papers_db: list, parsed_dir: str = ""):
        """从已有论文数据库重建知识图谱（使用MySQL数据）"""
        self.clear()
        count = 0
        for paper in papers_db:
            pid = paper.get("id", "")
            if not pid:
                continue
            n = self.build_from_mysql(pid)
            if n > 0:
                count += 1
            else:
                # MySQL无数据，尝试从parsed JSON兜底
                if parsed_dir:
                    parsed_path = os.path.join(parsed_dir, f"{pid}.json")
                    if os.path.exists(parsed_path):
                        with open(parsed_path, "r", encoding="utf-8") as f:
                            parsed = json.load(f)
                        text = parsed.get("parse_result", {}).get("full_text", "")
                        if text:
                            self._add_paper_fallback(
                                pid, text,
                                parsed.get("parse_result", {}).get("metadata", {}),
                                paper.get("title", ""),
                            )
                            count += 1
        self.save()
        return count

    # ===== 持久化 =====

    def save(self):
        path = os.path.join(self.store_dir, "graph.json")
        data = {
            "entities": self.entities,
            "relations": self.relations,
            "paper_nodes": self.paper_nodes,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load(self):
        path = os.path.join(self.store_dir, "graph.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.entities = data.get("entities", {})
            self.relations = data.get("relations", [])
            self.paper_nodes = data.get("paper_nodes", {})

    def clear(self):
        self.entities.clear()
        self.relations.clear()
        self.paper_nodes.clear()
        try:
            from database import KGDB
            KGDB.clear_all()
        except Exception:
            pass
        self.save()


# 全局知识图谱实例
knowledge_graph = KnowledgeGraph()
