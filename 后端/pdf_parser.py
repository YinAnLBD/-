"""
PDF 解析模块 v3.0 - 增强版：分层章节提取、精确参考文献解析、
元数据增强（DOI/作者/机构）、图表精确定位、页码到章节映射
"""
import os
import re
from typing import Optional, Dict, Any, List
from pathlib import Path


class PDFParser:
    """PDF解析器：抽取文本、章节、图表说明和参考文献"""

    def __init__(self):
        self.supported_extensions = {'.pdf'}

    # =========================================================================
    # 主入口
    # =========================================================================
    def parse(self, file_path: str) -> Dict[str, Any]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        filename = os.path.basename(file_path)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in self.supported_extensions:
            raise ValueError(f"不支持的文件格式: {ext}")

        try:
            return self._parse_with_pymupdf(file_path)
        except ImportError:
            try:
                return self._parse_with_pdfplumber(file_path)
            except ImportError:
                return self._parse_basic(file_path)

    # =========================================================================
    # PyMuPDF 解析（主力）
    # =========================================================================
    def _parse_with_pymupdf(self, file_path: str) -> Dict[str, Any]:
        import fitz

        doc = fitz.open(file_path)
        total_pages = len(doc)

        pages = []
        full_text_parts = []

        for page_num in range(total_pages):
            page = doc[page_num]
            text = page.get_text("text")
            blocks = page.get_text("blocks")

            page_data = {
                "page_num": page_num + 1,
                "text": text,
                "blocks": [],
            }

            for block in blocks:
                block_type = "image" if block[6] == 1 else "text"
                page_data["blocks"].append({
                    "type": block_type,
                    "bbox": list(block[:4]),
                    "text": block[4] if block[6] == 0 else "",
                })

            pages.append(page_data)
            full_text_parts.append(text)

        doc.close()

        full_text = "\n".join(full_text_parts)

        # ---- 后处理 ----
        result = {
            "filename": os.path.basename(file_path),
            "total_pages": total_pages,
            "pages": pages,
            "full_text": full_text,
            "sections": self._extract_sections_enhanced(full_text),
            "tables": [],
            "figures": self._extract_figures_enhanced(full_text),
            "references": self._extract_references_enhanced(full_text),
        }

        # 建立页码->章节映射
        result["page_section_map"] = self._build_page_section_map(
            pages, result["sections"]
        )

        return result

    # =========================================================================
    # pdfplumber 回退
    # =========================================================================
    def _parse_with_pdfplumber(self, file_path: str) -> Dict[str, Any]:
        import pdfplumber

        result = {
            "filename": os.path.basename(file_path),
            "total_pages": 0,
            "pages": [],
            "full_text": "",
            "sections": [],
            "tables": [],
            "figures": [],
            "references": [],
        }

        with pdfplumber.open(file_path) as pdf:
            result["total_pages"] = len(pdf.pages)
            full_parts = []
            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                result["pages"].append({
                    "page_num": page_num + 1,
                    "text": text,
                })
                full_parts.append(text)

                tables = page.extract_tables()
                for table in tables:
                    result["tables"].append({
                        "page_num": page_num + 1,
                        "data": table,
                    })

            result["full_text"] = "\n".join(full_parts)

        result["sections"] = self._extract_sections_enhanced(result["full_text"])
        result["references"] = self._extract_references_enhanced(result["full_text"])
        result["figures"] = self._extract_figures_enhanced(result["full_text"])

        return result

    def _parse_basic(self, file_path: str) -> Dict[str, Any]:
        return {
            "filename": os.path.basename(file_path),
            "total_pages": 0,
            "pages": [],
            "full_text": f"[提示] 请安装PyMuPDF或pdfplumber以获取完整解析能力\n文件: {file_path}",
            "sections": [],
            "tables": [],
            "figures": [],
            "references": [],
        }

    # =========================================================================
    # 增强版章节提取 —— 层级结构 + 中英文混合
    # =========================================================================
    def _extract_sections_enhanced(self, text: str) -> List[Dict]:
        """多层级章节标题提取，支持中英文混合模式"""
        sections = []

        # 多级章节正则 (按优先级排列)
        level_patterns = [
            # Level 1: 数字编号 + 标题  e.g. "1. Introduction", "1 引言"
            (re.compile(r'^(\d{1,2})[\.\s]\s*([A-Z][A-Za-z][^\n]{2,80})$', re.MULTILINE), 1),
            # Level 2: 数字.数字 + 标题  e.g. "1.1 Background", "2.3 实验结果"
            (re.compile(r'^(\d{1,2}\.\d{1,2})[\.\s]\s*([^\n]{2,80})$', re.MULTILINE), 2),
            # Level 3: 数字.数字.数字 + 标题  e.g. "1.1.1 Overview"
            (re.compile(r'^(\d{1,2}\.\d{1,2}\.\d{1,2})[\.\s]\s*([^\n]{2,80})$', re.MULTILINE), 3),
            # 英文常见章节标题（单独一行、全大写或首字母大写）
            (re.compile(
                r'^(Abstract|Introduction|Related\s+Work|Background|Preliminaries|'
                r'Methodology|Method|Approach|Proposed\s+Method|Our\s+Method|'
                r'Experiment|Evaluation|Experiments?|Results?|Analysis|Discussion|'
                r'Conclusion|Conclusions?|Future\s+Work|Limitations?|'
                r'Acknowledgments?|References?|Appendix)[\s\.]*$',
                re.MULTILINE | re.IGNORECASE
            ), 1),
            # 中文常见章节标题
            (re.compile(
                r'^(摘要|引言|绪论|前言|背景|相关工作|文献综述|'
                r'方法|方法论|研究方法|本文方法|模型|算法|'
                r'实验|评估|实验结果|结果与分析|讨论|分析|'
                r'结论|总结|未来工作|展望|局限性|不足|'
                r'致谢|参考文献|附录)[\s\.]*$',
                re.MULTILINE
            ), 1),
            # 中文 "第X章" 模式
            (re.compile(r'^(第[一二三四五六七八九十\d]+章)[\s\.]*(.+)?$', re.MULTILINE), 1),
            # 粗体/独立标题行 (短句，无标点结尾，可能是标题)
            (re.compile(r'^([A-Z][A-Za-z\s\-]{3,60})$', re.MULTILINE), 2),
        ]

        found_positions = set()
        lines = text.split('\n')
        line_positions = []  # (char_start, line_index)
        pos = 0
        for i, line in enumerate(lines):
            line_positions.append((pos, i))
            pos += len(line) + 1  # +1 for \n

        for regex, level in level_patterns:
            for match in regex.finditer(text):
                char_start = match.start()
                # 已识别过的位置跳过
                if any(abs(char_start - p) < 5 for p in found_positions):
                    continue

                title = match.group(0).strip()
                # 过滤太短或太长的"标题"
                if len(title) < 2 or len(title) > 120:
                    continue
                # 过滤纯数字或纯标点
                if re.match(r'^[\d\.\s\-_]+$', title):
                    continue

                found_positions.add(char_start)

                # 确定行号
                line_num = 0
                for cs, li in line_positions:
                    if cs <= char_start:
                        line_num = li
                    else:
                        break

                sections.append({
                    "title": title,
                    "level": level,
                    "line_num": line_num,
                    "char_offset": char_start,
                })

        # 按位置排序并去重相邻重复
        sections.sort(key=lambda s: s["char_offset"])
        deduped = []
        for s in sections:
            if deduped and deduped[-1]["title"].lower() == s["title"].lower():
                continue
            # 过滤噪声"章节"（期刊导航、作者名等）
            title = s["title"]
            if self._is_section_noise(title):
                continue
            deduped.append(s)

        return deduped

    def _is_section_noise(self, title: str) -> bool:
        """判断是否为噪声章节标题"""
        noise_patterns = [
            r'^contents lists? available', r'journal home ?page',
            r'^www\.', r'^https?://', r'^doi[: ]',
            r'^article (info|history)', r'^received:', r'^accepted:',
            r'^published:', r'^available online', r'^cross ?mark',
            r'^check for updates', r'^creative commons',
            r'^copyright', r'^all rights reserved',
            r'^[A-Z][a-z]+\s+[A-Z][a-z]+$',  # 纯姓名: "Fuyuan Xiao"
            r'^[A-Z](\s+[A-Z]){3,}$',  # 分散字符: "A B S T R A C T"
            r'^[A-Z][A-Z\s]{5,}$',  # 全大写短句 (期刊名简写)
            r'^\(\d{4}\)',  # (2023)
        ]
        title_lower = title.lower().strip()
        for pat in noise_patterns:
            if re.match(pat, title, re.IGNORECASE):
                return True
        return False

    # =========================================================================
    # 增强版参考文献提取
    # =========================================================================
    def _extract_references_enhanced(self, text: str) -> List[Dict]:
        """精确提取参考文献，支持多种编号格式"""
        references = []

        # ---- 1. 定位参考文献区域 ----
        ref_start = -1
        ref_stop_patterns = [
            r'^References?\s*$', r'^REFERENCES\s*$',
            r'^参考文献\s*$', r'^Bibliography\s*$',
        ]

        lines = text.split('\n')
        for i, line in enumerate(lines):
            line_clean = line.strip()
            for pat in ref_stop_patterns:
                if re.match(pat, line_clean, re.IGNORECASE):
                    ref_start = i + 1  # 下一行开始
                    break
            if ref_start > 0:
                break

        if ref_start < 0:
            return references

        ref_text = '\n'.join(lines[ref_start:])

        # ---- 2. 按编号分割 ----
        # [1], [ 1 ], 1. , (1)
        split_pattern = re.compile(
            r'(?:^|\n)\s*(?:\[\s*(\d+)\s*\]|(\d+)\.\s+|\((\d+)\)\s+)',
            re.MULTILINE
        )

        parts = []
        last_end = 0
        for m in split_pattern.finditer(ref_text):
            if m.start() > last_end:
                # 前一段残留文本（无编号的）
                pass
            ref_num = m.group(1) or m.group(2) or m.group(3)
            parts.append({
                "index": int(ref_num),
                "start": m.end(),
            })
            last_end = m.end()

        # ---- 3. 提取每条参考文献 ----
        for j, part in enumerate(parts):
            start = part["start"]
            end = parts[j + 1]["start"] - 1 if j + 1 < len(parts) else len(ref_text)
            content = ref_text[start:end].strip()
            # 清理换行
            content = re.sub(r'\n+', ' ', content)
            content = re.sub(r'\s{2,}', ' ', content)

            if len(content) > 15:
                references.append({
                    "index": part["index"],
                    "text": content,
                    "authors": self._extract_ref_authors(content),
                    "title_in_ref": self._extract_ref_title(content),
                    "year": self._extract_ref_year(content),
                })

        return references

    def _extract_ref_authors(self, ref_text: str) -> str:
        """从参考文献条目中提取第一作者"""
        # 通常格式: Author, A., Author, B. ...
        m = re.match(r'^([A-Z][a-z]+(?:\s+[A-Z]\.?)?)', ref_text)
        if m:
            return m.group(1)
        # 中文作者: 张三，李四
        m = re.match(r'^([\u4e00-\u9fff]{2,4})', ref_text)
        if m:
            return m.group(1)
        return ""

    def _extract_ref_title(self, ref_text: str) -> str:
        """从参考文献中提取论文/文章标题（引号内或特定模式）"""
        # "Title here"
        m = re.search(r'"([^"]{10,200})"', ref_text)
        if m:
            return m.group(1)
        # 「Title here」
        m = re.search(r'[「「]([^」」]{10,200})[」」]', ref_text)
        if m:
            return m.group(1)
        return ""

    def _extract_ref_year(self, ref_text: str) -> str:
        """从参考文献中提取年份"""
        m = re.search(r'\((19|20)(\d{2})\)', ref_text)
        if m:
            return m.group(1) + m.group(2)
        m = re.search(r'(19|20)(\d{2})', ref_text)
        if m:
            return m.group(1) + m.group(2)
        return ""

    # =========================================================================
    # 增强版图表提取
    # =========================================================================
    def _extract_figures_enhanced(self, text: str) -> List[Dict]:
        """提取论文中的图表编号、标题和所在位置"""
        figures = []

        patterns = [
            # 英文: Figure 1: ..., Fig. 1. ..., Table 1: ...
            re.compile(
                r'(Figure|Fig\.?|Table)\s+(\d+[a-z]?)[\.:\s]+\s*(.+?)(?=\n|$)',
                re.IGNORECASE | re.MULTILINE
            ),
            # 中文: 图1 xxx, 图 1 xxx, 表1 xxx
            re.compile(
                r'(图|表)\s*(\d+[a-z]?)[\.、:：\s]+\s*(.+?)(?=\n|$)',
                re.MULTILINE
            ),
            # Figure 1 单独一行 + 下一行是标题
            re.compile(
                r'^(Figure|Fig\.?|Table)\s+(\d+[a-z]?)\s*$\n^(.+)$',
                re.IGNORECASE | re.MULTILINE
            ),
        ]

        seen = set()
        for pattern in patterns:
            for match in pattern.finditer(text):
                prefix = match.group(1).strip()
                number = match.group(2).strip()
                caption = match.group(3).strip()[:250] if len(match.groups()) >= 3 else ""

                key = f"{prefix}{number}".lower()
                if key in seen:
                    continue
                seen.add(key)

                fig_type = "table" if any(t in prefix.lower() for t in ["table", "表"]) else "figure"
                char_pos = match.start()
                approx_page = self._estimate_page(char_pos, text)

                figures.append({
                    "type": fig_type,
                    "number": f"{prefix} {number}",
                    "caption": caption,
                    "estimated_page": approx_page,
                    "char_offset": char_pos,
                })

        return figures

    def _estimate_page(self, char_pos: int, text: str) -> int:
        """基于字符位置估算页码"""
        if char_pos <= 0:
            return 1
        avg_chars_per_page = 2500
        return max(1, char_pos // avg_chars_per_page + 1)

    # =========================================================================
    # 增强版元数据提取（标题/作者/机构/DOI/摘要/关键词）
    # =========================================================================
    def extract_metadata(self, text: str) -> Dict[str, str]:
        """提取论文元信息"""
        metadata = {
            "title": self._extract_title(text),
            "authors": self._extract_authors_from_text(text),
            "affiliation": self._extract_affiliation(text),
            "abstract": self._extract_abstract(text),
            "keywords": self._extract_keywords(text),
            "doi": self._extract_doi(text),
        }
        return metadata

    def _extract_title(self, text: str) -> str:
        """从文本开头提取论文标题（多策略融合）"""
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        if not lines:
            return ""

        # 噪声关键词
        noise_keywords = [
            'contents lists available', 'journal homepage', 'www.',
            'elsevier', 'springer', 'ieee', 'published', 'cite this',
            'article info', 'article history', 'received:', 'accepted:',
            'received', 'accepted', 'revised', 'available online',
            'crossmark', 'check for updates', 'science direct',
            'creative commons', 'open access', 'copyright',
            'all rights reserved', 'license', 'information sciences',
            'journal of', 'https://doi.org', 'doi:',
            'decision support systems', 'expert systems with applications',
            'pattern recognition letters', 'artificial intelligence',
            'european journal of operational research',
        ]

        # 策略1: 找到作者行，标题在其前面1-3行
        author_idx = -1
        for i, line in enumerate(lines[:25]):
            if self._looks_like_author_line(line):
                author_idx = i
                break

        if author_idx > 0:
            # 从作者行往前找标题候选
            for j in range(author_idx - 1, max(author_idx - 5, -1), -1):
                cand = lines[j].strip()
                if 15 <= len(cand) <= 250:
                    if not any(kw in cand.lower() for kw in noise_keywords):
                        if not self._looks_like_author_line(cand):
                            if not re.match(r'^[\d\s\.\,\;\:\-\(\)\[\]\{\}]+$', cand):
                                if not re.match(r'^[A-Z](\s+[A-Z]){3,}$', cand):
                                    return cand[:300]

        # 策略2: 在前20行中找最像标题的行（中等长度，位置靠前，非噪声）
        candidates = []
        for i, line in enumerate(lines[:20]):
            clean = line.strip()
            if len(clean) < 12 or len(clean) > 250:
                continue
            if any(kw in clean.lower() for kw in noise_keywords):
                continue
            if re.match(r'^[\d\s\.\,\;\:\-\(\)\[\]\{\}©]+$', clean):
                continue
            if '@' in clean or 'http' in clean.lower():
                continue
            if re.match(r'^(Abstract|摘要|Keywords?|关键词|Introduction|引言)', clean, re.IGNORECASE):
                continue
            if re.match(r'^[A-Z](\s+[A-Z]){3,}$', clean):
                continue
            if self._looks_like_author_line(clean):
                continue

            # 加分项：包含学术标题特征词
            score = 0
            if re.search(r'[A-Z][a-z]{3,}', clean):  # 含英文单词
                score += 1
            if re.search(r'[\u4e00-\u9fff]', clean):  # 含中文
                score += 1
            if ':' in clean or '：' in clean:  # 含冒号（常见于标题）
                score += 1
            # 靠前的行加分
            score += max(0, (10 - i)) / 10

            candidates.append((clean, len(clean), i, score))

        if candidates:
            candidates.sort(key=lambda x: (-x[3], -x[1]))
            return candidates[0][0][:300]

        return lines[0][:200] if lines else ""

    def _extract_authors_from_text(self, text: str) -> str:
        """从文本中提取作者列表（支持单作者和多作者）"""
        lines = [l.strip() for l in text.split('\n') if l.strip()]

        # 策略1: 找到看起来像作者的行
        for i, line in enumerate(lines[:30]):
            if self._looks_like_author_line(line):
                # 验证前后行：下一行通常是机构
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if self._looks_like_affiliation(next_line):
                        return self._clean_author_line(line)
                # 或者前一行是标题
                if i > 0:
                    prev_line = lines[i - 1].strip()
                    if 15 <= len(prev_line) <= 250:
                        return self._clean_author_line(line)

        # 策略2: 在标题后的几行中找作者
        title_idx = -1
        title = self._extract_title(text)
        if title:
            for i, line in enumerate(lines[:30]):
                if title[:50] in line:
                    title_idx = i
                    break

        if title_idx >= 0:
            for j in range(title_idx + 1, min(title_idx + 5, len(lines))):
                cand = lines[j].strip()
                if self._looks_like_author_line(cand):
                    return self._clean_author_line(cand)

        return ""

    @staticmethod
    def _clean_author_line(line: str) -> str:
        """清理作者行中的上标注释 (如 a, a,*, b,1)"""
        import re
        # 去除名字后附着的上标注释
        line = re.sub(r'\s+[a-z]\*?\d?(?=,)', '', line)
        line = re.sub(r',\s*\*(?=\s*,)', ',', line)
        line = re.sub(r',\s*\d+(?=\s*$|,)', ',', line)
        line = re.sub(r',\s*,', ',', line)
        line = re.sub(r',\s*$', '', line)
        return line

    def _looks_like_author_line(self, line: str) -> bool:
        """判断一行是否像作者信息"""
        # 排除期刊名等常见误匹配
        journal_names = [
            'information sciences', 'artificial intelligence',
            'machine learning', 'nature', 'science',
            'ieee transactions', 'journal of', 'proceedings of',
            'computer vision', 'pattern recognition',
            'neural information', 'data mining',
        ]
        line_lower = line.lower().strip()
        if any(jn in line_lower for jn in journal_names):
            return False
        # 排除常见章节标题（Abstract/Keywords/Introduction等，它们可能被误匹配为单作者名）
        section_headers = [
            'abstract', 'keywords', 'key words', 'introduction',
            'conclusion', 'conclusions', 'references', 'bibliography',
            'acknowledgment', 'acknowledgements', 'appendix',
            'contents', 'summary', 'preface', 'foreword',
        ]
        if line_lower in section_headers or line_lower.rstrip('.:;') in section_headers:
            return False
        # 排除全数字/符号行（页码等）
        if len(line) < 4:
            return False

        # 预清洗：移除行尾残留和纯数字
        cleaned = re.sub(r'\s+(?:and|&)\s+[A-Z][a-zÀ-ÿ\-]+(?:\s+[A-Z]\.?)?$', '', line)
        cleaned = re.sub(r'\s*[,;]\s*$', '', cleaned)
        if re.match(r'^[\d\s\.\,\;\:\-\(\)\[\]\{\}©]+$', cleaned):
            return False

        # Pattern 1: 简单英文姓名 "Rolf Haenni", "Catherine K. Murphy"
        if re.match(r'^[A-Z][a-zÀ-ÿ\-]{1,20}(?:\s+[A-Z][a-zÀ-ÿ\-\.]{0,20}){1,3}$', cleaned):
            return True

        # Pattern 2: 缩写点格式 "E. Lefevre", "O. Colot"
        if re.match(r'^[A-Z]\.\s*[A-Z][a-zÀ-ÿ\-]{1,20}$', cleaned):
            return True

        # Pattern 3: 多作者格式 (先去除上标注释再匹配)
        # "E. Lefevre a, O. Colot a,*, P. Vannoorenberghe b,1"
        stripped = re.sub(r'\s+[a-z]\*?\d?(?=,)', '', cleaned)  # " a," " b," before commas
        stripped = re.sub(r',\s*\*(?=\s*,)', ',', stripped)       # ",*," -> ","
        stripped = re.sub(r',\s*\d+(?=\s*$|,)', ',', stripped)    # trailing digits like ",1"
        stripped = re.sub(r',\s*,', ',', stripped)                  # double commas
        stripped = re.sub(r',\s*$', '', stripped)                   # trailing comma
        # 每个名字组件: "Rolf Haenni" / "E. Lefevre" / "Catherine K. Murphy"
        comp = r'(?:[A-Z]\.\s*)?[A-Z][a-zÀ-ÿ\-]+(?:\s+[A-Z](?:\.[A-Z][a-zÀ-ÿ\-]+)?)?'
        if re.match(r'^' + comp + r'(?:\s*,\s*' + comp + r')+$', stripped):
            return True

        # Pattern 4: 带数字上标旧格式 "Name*1, Name2"
        if re.match(
            r'^[A-Z][a-zÀ-ÿ\-]+(?:\s+[A-Z]\.?)?[\*†‡§¶\|]?\d?'
            r'(?:,\s*[A-Z][a-zÀ-ÿ\-]+(?:\s+[A-Z]\.?)?[\*†‡§¶\|]?\d?)*$',
            cleaned
        ) and len(cleaned) > 10:
            return True

        # Pattern 5: 中文作者: 2-4字中文名 + 空格/逗号分隔
        if re.match(r'^[\u4e00-\u9fff]{2,4}(?:[\s,，]+[\u4e00-\u9fff]{2,4}){1,15}$', cleaned):
            return True

        return False

    def _looks_like_affiliation(self, line: str) -> bool:
        """判断一行是否像机构信息（使用词边界避免误匹配）"""
        # 使用词边界的长关键词
        long_keywords = [
            'university', 'institute', 'college', 'school of',
            'department of', 'laboratory', 'academy', 'corporation',
            'research', 'center',
            '大学', '学院', '研究所', '实验室', '研究院',
            '中国科学院', '清华大学', '北京大学',
        ]
        line_lower = line.lower()
        for kw in long_keywords:
            if kw.lower() in line_lower:
                return True
        # 短关键词必须是独立单词（词边界）
        short_keywords = ['lab', 'inc', 'ltd']
        for kw in short_keywords:
            if re.search(rf'\b{kw}\b', line_lower):
                return True
        return False

    def _extract_affiliation(self, text: str) -> str:
        """提取作者机构/单位"""
        lines = [l.strip() for l in text.split('\n') if l.strip()]

        # 常见机构关键词
        aff_keywords = [
            'University', 'Institute', 'College', 'School of',
            'Department of', 'Laboratory', 'Lab', 'Center',
            'Research', 'Academy', 'Corporation', 'Inc', 'Ltd',
            'University of', 'ETH', 'MIT', 'Stanford', 'CMU',
            '中国科学院', '清华大学', '北京大学', '浙江大学',
            '大学', '学院', '研究所', '实验室', '研究院',
        ]

        for i, line in enumerate(lines[:30]):
            if len(line) < 10:
                continue
            if any(kw.lower() in line.lower() for kw in aff_keywords):
                # 排除邮箱行
                if '@' not in line:
                    return line

        return ""

    def _extract_abstract(self, text: str) -> str:
        """提取摘要段落（多策略）"""
        # 策略1: 匹配 Abstract 标记后的内容
        m = re.search(
            r'(?:A\s+B\s+S\s+T\s+R\s+A\s+C\s+T|Abstract|摘要|ABSTRACT)[\s:：]*\n?'
            r'(.+?)'
            r'(?=(?:\n\s*(?:Introduction|引言|1\.\s|I\.\s|Keywords?|关键词|Index Terms))|\Z)',
            text, re.DOTALL | re.IGNORECASE
        )
        if m:
            abstract = m.group(1).strip()
            abstract = re.sub(r'\n+', ' ', abstract)
            abstract = re.sub(r'\s{2,}', ' ', abstract)
            # 过滤期刊噪声
            abstract = re.sub(r'^(?:Information Sciences|Available online|Received|Accepted|Published|©|0020-0255|ARTICLE|A R T I C L E|I N F O).*?\d{4}', '', abstract)
            abstract = abstract.strip()
            # 如果提取到的内容以Keywords开头，说明摘要标记后直接是关键词
            if abstract.lower().startswith('keywords') or abstract.lower().startswith('关键词'):
                abstract = ''  # 触发策略2
            elif 80 < len(abstract) < 4000:
                return abstract[:2000]

        # 策略2: 找到Abstract标记，跳过Keywords块，取第一个长段落
        abs_marker = re.search(
            r'(?:A\s+B\s+S\s+T\s+R\s+A\s+C\s+T|Abstract|摘要|A B S T R A C T)',
            text, re.IGNORECASE
        )
        if abs_marker:
            after_marker = text[abs_marker.end():]
            # 跳过Keywords块（关键词可能在多行）
            kw_match = re.match(
                r'\s*(?:Keywords?|关键词|KEY\s*WORDS)[\s:：]*\s*'
                r'((?:(?!\n\s*\n).)+)',  # 匹配直到空行
                after_marker, re.IGNORECASE | re.DOTALL
            )
            if kw_match:
                after_marker = after_marker[kw_match.end():]
            # 取第一个有意义的段落（至少80字符）
            paragraphs = [p.strip() for p in after_marker.split('\n\n') if len(p.strip()) > 80]
            if paragraphs:
                para = paragraphs[0]
                para = re.sub(r'\n+', ' ', para)
                para = re.sub(r'\s{2,}', ' ', para)
                if 80 < len(para) < 4000:
                    return para[:2000]

        # 策略3: 取标题和引言之间的最长段落
        intro_idx = -1
        for pat in [r'\bIntroduction\b', r'\b引言\b', r'^1\.\s', r'^I\.\s']:
            m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
            if m:
                intro_idx = m.start()
                break
        if intro_idx > 0:
            pre_intro = text[:intro_idx]
            paragraphs = [p.strip() for p in pre_intro.split('\n\n') if len(p.strip()) > 80]
            if paragraphs:
                return paragraphs[-1][:2000]

        return ""

    def _extract_keywords(self, text: str) -> str:
        """提取关键词"""
        patterns = [
            re.compile(
                r'(?:Keywords?|关键词|KEY\s*WORDS|Index\s*Terms)[\s:：]+\s*(.+?)(?=\n\n|\n[A-Z]|\Z)',
                re.IGNORECASE | re.DOTALL
            ),
        ]

        for pat in patterns:
            m = pat.search(text)
            if m:
                kw = m.group(1).strip()
                # 清理为逗号分隔
                kw = re.sub(r'[\n•·]', ', ', kw)
                kw = re.sub(r'\s{2,}', ' ', kw)
                if len(kw) < 500:
                    return kw

        return ""

    def _extract_doi(self, text: str) -> str:
        """提取DOI"""
        doi_patterns = [
            r'DOI[: ]*\s*(10\.\d{4,}/[^\s]+)',
            r'doi[: ]*\s*(10\.\d{4,}/[^\s]+)',
            r'(10\.\d{4,}/[^\s]{5,})',
        ]
        for pat in doi_patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                doi = m.group(1).rstrip('.,;:')
                return doi
        return ""

    # =========================================================================
    # 页码-章节映射
    # =========================================================================
    def _build_page_section_map(self, pages: List[Dict], sections: List[Dict]) -> Dict[int, List[str]]:
        """建立每页包含哪些章节的映射"""
        page_map = {}
        cumulative_len = 0

        for page in pages:
            page_num = page["page_num"]
            page_start = cumulative_len
            page_end = cumulative_len + len(page.get("text", ""))
            cumulative_len = page_end + 1

            page_sections = []
            for sec in sections:
                if page_start <= sec.get("char_offset", 0) < page_end:
                    page_sections.append(sec["title"])
            page_map[page_num] = page_sections

        return page_map


# =========================================================================
# 便捷函数
# =========================================================================
def parse_pdf(file_path: str) -> Dict[str, Any]:
    parser = PDFParser()
    return parser.parse(file_path)


def extract_metadata(text: str) -> Dict[str, str]:
    parser = PDFParser()
    return parser.extract_metadata(text)
