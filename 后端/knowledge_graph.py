"""
知识图谱构建模块 - 从论文中抽取实体与关系，构建学术知识图谱
"""
import os
import json
import re
from typing import List, Dict, Any, Optional
from collections import defaultdict


class EntityExtractor:
    """从论文文本中抽取学术实体"""

    # 常见方法学术语模式
    METHOD_PATTERNS = [
        r'(CNN|RNN|LSTM|Transformer|BERT|GPT|ResNet|GAN|VAE|Diffusion\s*Model)',
        r'(SVM|Random\s*Forest|XGBoost|KNN|Decision\s*Tree)',
        r'(Reinforcement\s*Learning|Deep\s*Learning|Machine\s*Learning)',
        r'(Self-Attention|Cross-Attention|Multi-Head\s*Attention)',
        r'(Fine-tuning|Prompt\s*Engineering|Chain-of-Thought)',
        r'(Graph\s*Neural\s*Network|GNN|GCN|GAT)',
        r'(知识图谱|知识蒸馏|迁移学习|对比学习|自监督学习)',
        r'(MoE|LoRA|P-Tuning|Adapter|Prefix\s*Tuning)',
    ]

    DATASET_PATTERNS = [
        r'(ImageNet|CIFAR-\d+|MNIST|COCO|Pascal\s*VOC)',
        r'(SQuAD|GLUE|SuperGLUE|MMLU|HumanEval|MBPP)',
        r'(WMT\d*|TED|LibriSpeech|Common\s*Voice)',
        r'(PubMed|WikiText|BookCorpus|OpenWebText)',
        r'(C-Eval|CMMLU|AGIEval|GSM8K|MATH)',
        r'([A-Z][a-z]+-\d+[Kk]?\s*dataset)',
    ]

    METRIC_PATTERNS = [
        r'(Accuracy|Precision|Recall|F1[\s-]*Score|BLEU[\s-]*\d*)',
        r'(ROUGE[\s-]*\d*|METEOR|CIDEr|Perplexity|PPL)',
        r'(mAP|IoU|AUC|ROC|MSE|RMSE|MAE)',
        r'(Top-\d+\s*Accuracy|Pass@\d+|HumanEval\s*Score)',
        r'(推理速度|参数量|FLOPs|Latency|Throughput)',
    ]

    FIELD_PATTERNS = [
        r'(NLP|自然语言处理|Computer\s*Vision|计算机视觉)',
        r'(Speech|语音|Reinforcement\s*Learning|强化学习)',
        r'(Bioinformatics|生物信息|Medical\s*Imaging|医学影像)',
        r'(Robotics|机器人|Autonomous\s*Driving|自动驾驶)',
        r'(Graph|图|Multimodal|多模态|Knowledge\s*Graph)',
    ]

    def extract_all(self, text: str, metadata: Dict = None) -> Dict[str, List[Dict]]:
        """从文本中抽取所有实体"""
        entities = {
            "methods": self._extract_patterns(text, self.METHOD_PATTERNS, "method"),
            "datasets": self._extract_patterns(text, self.DATASET_PATTERNS, "dataset"),
            "metrics": self._extract_patterns(text, self.METRIC_PATTERNS, "metric"),
            "fields": self._extract_patterns(text, self.FIELD_PATTERNS, "field"),
            "authors": self._extract_authors(metadata),
        }
        return entities

    def _extract_patterns(self, text: str, patterns: List[str], entity_type: str) -> List[Dict]:
        """基于正则模式抽取实体"""
        found = {}
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                name = match.group(0).strip()
                if name and len(name) > 1:
                    key = name.lower()
                    if key not in found:
                        found[key] = {
                            "name": name,
                            "type": entity_type,
                            "count": 0,
                        }
                    found[key]["count"] += 1
        return sorted(found.values(), key=lambda x: x["count"], reverse=True)[:15]

    def _extract_authors(self, metadata: Dict = None) -> List[Dict]:
        """从元数据中提取作者"""
        if not metadata:
            return []
        authors_str = metadata.get("authors", "")
        if not authors_str:
            return []
        authors = []
        for part in re.split(r'[,;，；]', authors_str):
            name = part.strip()
            if name and len(name) > 1:
                authors.append({"name": name, "type": "author", "count": 1})
        return authors[:20]


class RelationExtractor:
    """从实体和文本中抽取关系"""

    def extract(self, text: str, entities: Dict[str, List[Dict]], paper_id: str, paper_title: str) -> List[Dict]:
        """抽取实体间关系"""
        relations = []

        # paper -> method
        for m in entities.get("methods", []):
            relations.append({
                "source": paper_id,
                "target": m["name"],
                "relation": "uses_method",
                "label": "使用",
            })

        # paper -> dataset
        for d in entities.get("datasets", []):
            relations.append({
                "source": paper_id,
                "target": d["name"],
                "relation": "evaluates_on",
                "label": "评估于",
            })

        # paper -> metric
        for m in entities.get("metrics", []):
            relations.append({
                "source": paper_id,
                "target": m["name"],
                "relation": "achieves",
                "label": "达到",
            })

        # author -> paper
        for a in entities.get("authors", []):
            relations.append({
                "source": a["name"],
                "target": paper_id,
                "relation": "authored_by",
                "label": "作者",
            })

        # paper -> field
        for f in entities.get("fields", []):
            relations.append({
                "source": paper_id,
                "target": f["name"],
                "relation": "belongs_to",
                "label": "属于",
            })

        # Co-occurrence: method <-> dataset (appear in same paper)
        methods = [m["name"] for m in entities.get("methods", [])]
        datasets = [d["name"] for d in entities.get("datasets", [])]
        for method in methods[:5]:
            for dataset in datasets[:5]:
                relations.append({
                    "source": method,
                    "target": dataset,
                    "relation": "applied_on",
                    "label": "应用于",
                })

        return relations


class KnowledgeGraph:
    """知识图谱管理器"""

    def __init__(self, store_dir: str = None):
        self.store_dir = store_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "graph_store"
        )
        os.makedirs(self.store_dir, exist_ok=True)
        self.entities: Dict[str, Dict] = {}
        self.relations: List[Dict] = []
        self.paper_nodes: Dict[str, Dict] = {}
        self.entity_extractor = EntityExtractor()
        self.relation_extractor = RelationExtractor()
        self.load()

    def add_paper(self, paper_id: str, text: str, metadata: Dict = None, title: str = ""):
        """将一篇论文添加到知识图谱"""
        entities = self.entity_extractor.extract_all(text, metadata)

        # 添加论文节点
        self.paper_nodes[paper_id] = {
            "id": paper_id,
            "name": title or metadata.get("title", paper_id),
            "type": "paper",
            "entity_count": sum(len(v) for v in entities.values()),
        }

        # 合并实体
        for entity_type, entity_list in entities.items():
            for ent in entity_list:
                key = f"{entity_type}:{ent['name'].lower()}"
                if key in self.entities:
                    self.entities[key]["count"] += ent["count"]
                    if paper_id not in self.entities[key].get("papers", []):
                        self.entities[key].setdefault("papers", []).append(paper_id)
                else:
                    self.entities[key] = {
                        "id": key,
                        "name": ent["name"],
                        "type": entity_type,
                        "count": ent["count"],
                        "papers": [paper_id],
                    }

        # 抽取关系
        relations = self.relation_extractor.extract(text, entities, paper_id, title)
        self.relations.extend(relations)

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

        self.save()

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
        added_entities = set()
        for key, ent in self.entities.items():
            etype = ent["type"]
            # Normalize: handle both singular and plural forms
            if etype in ("methods", "method"):
                cat_type = "method"
            elif etype in ("datasets", "dataset"):
                cat_type = "dataset"
            elif etype in ("metrics", "metric"):
                cat_type = "metric"
            elif etype in ("fields", "field"):
                cat_type = "field"
            elif etype in ("authors", "author"):
                cat_type = "author"
            else:
                continue
            nodes.append({
                "id": key,
                "name": ent["name"][:25],
                "type": cat_type,
                "symbolSize": min(20 + ent["count"] * 3, 45),
                "category": self._cat(cat_type),
                "count": ent["count"],
            })
            added_entities.add(key)

        # 关系边
        seen_edges = set()
        for rel in self.relations:
            src = rel["source"]
            tgt = rel["target"]
            edge_key = f"{src}|{rel['relation']}|{tgt}"
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)

            # 检查源和目标是否在节点中
            src_in_nodes = src in self.paper_nodes
            tgt_in_nodes = any(
                n["id"] == tgt or n["id"] == f"{rel.get('target_type', 'method')}:{tgt.lower()}"
                for n in nodes
            )

            # 查找实际节点ID
            tgt_id = None
            for n in nodes:
                if n["id"] == tgt or n["name"] == tgt:
                    tgt_id = n["id"]
                    break
                # 检查 entity key (尝试单数和复数形式)
                for etype in ["method", "methods", "dataset", "datasets", "metric", "metrics", "field", "fields", "author", "authors"]:
                    if n["id"] == f"{etype}:{tgt.lower()}":
                        tgt_id = n["id"]
                        break
                if tgt_id:
                    break

            if src_in_nodes and tgt_id:
                edges.append({
                    "source": src,
                    "target": tgt_id,
                    "label": rel["label"],
                    "relation": rel["relation"],
                })

        return {
            "nodes": nodes,
            "edges": edges,
            "stats": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "papers": len(self.paper_nodes),
                "methods": sum(1 for e in self.entities.values() if e["type"] == "method"),
                "datasets": sum(1 for e in self.entities.values() if e["type"] == "dataset"),
                "metrics": sum(1 for e in self.entities.values() if e["type"] == "metric"),
            }
        }

    def _cat(self, entity_type: str) -> int:
        _map = {"paper": 0, "method": 1, "dataset": 2, "metric": 3, "field": 4, "author": 5}
        return _map.get(entity_type, 6)

    def _find_entity_node_id(self, name: str) -> Optional[str]:
        for key, ent in self.entities.items():
            if ent["name"].lower() == name.lower():
                return key
        return None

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
        self.entities = {}
        self.relations = []
        self.paper_nodes = {}
        self.save()

    def rebuild_from_papers(self, papers_db: list, parsed_dir: str):
        """从已有论文数据库重建知识图谱"""
        self.clear()
        for paper in papers_db:
            if paper.get("status") == "已解析":
                parsed_path = os.path.join(parsed_dir, f"{paper['id']}.json")
                if os.path.exists(parsed_path):
                    with open(parsed_path, "r", encoding="utf-8") as f:
                        parsed = json.load(f)
                    text = parsed.get("parse_result", {}).get("full_text", "")
                    if not text:
                        # fallback: from extracted info
                        text = " ".join(str(v) for v in parsed.get("extracted_info", {}).values() if v)
                    metadata = parsed.get("parse_result", {}).get("metadata", {})
                    self.add_paper(
                        paper["id"],
                        text,
                        metadata,
                        paper.get("title", ""),
                    )
        return len(self.paper_nodes)


# 全局知识图谱实例
knowledge_graph = KnowledgeGraph()
