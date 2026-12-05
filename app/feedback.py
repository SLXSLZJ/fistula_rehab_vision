"""训练后反馈（需求文档 11.11）。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PostFeedback:
    post_pain_score: float = 0.0      # 疼痛评分 0-10
    post_fatigue_score: float = 0.0   # 疲劳程度 0-10
    post_discomfort: str = ""         # 麻木/发凉/出血等不适（逗号分隔）
    post_notes: str = ""

    def to_record(self) -> dict:
        return {
            "post_pain_score": self.post_pain_score,
            "post_fatigue_score": self.post_fatigue_score,
            "post_discomfort": self.post_discomfort,
            "post_notes": self.post_notes,
        }
