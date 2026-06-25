"""
Prompt 模板包
—— 算法人员维护，Agent通过此模块加载所有Prompt模板
"""

from .extract_info import EXTRACT_SYSTEM_PROMPT, EXTRACT_USER_PROMPT
from .qa_prompt import QA_SYSTEM_PROMPT, QA_USER_PROMPT
from .summary_prompt import SUMMARY_SYSTEM_PROMPT

__all__ = [
    "EXTRACT_SYSTEM_PROMPT", "EXTRACT_USER_PROMPT",
    "QA_SYSTEM_PROMPT", "QA_USER_PROMPT",
    "SUMMARY_SYSTEM_PROMPT",
]
