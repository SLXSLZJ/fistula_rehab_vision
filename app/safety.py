"""安全声明与训练前安全问卷（需求文档 4、11.10、12.4）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

DISCLAIMER = (
    "本系统仅用于内瘘术后功能锻炼动作辅助识别、训练计数和依从性记录，"
    "不能替代医生、护士或超声检查对动静脉内瘘状态的医学评估。"
)

# 需求文档第 4 节：不得宣称的功能
PROHIBITED_CLAIMS = [
    "判断内瘘是否成熟",
    "判断内瘘是否可以穿刺",
    "判断内瘘血流量是否充足",
    "判断是否存在血栓",
    "判断是否感染",
    "判断内瘘是否通畅",
    "替代医护人员制定康复方案",
]

SAFETY_REMINDER = (
    "如出现疼痛、麻木、发凉、发紫、出血，请立即停止训练。"
    "本系统不能判断内瘘是否通畅，请按医生建议进行训练。"
)


@dataclass
class SafetyQuestion:
    question_id: str
    text: str
    # 回答 True 表示「存在异常」
    abnormal_answer: bool = True


@dataclass
class SafetyQuestionnaire:
    """训练前安全问卷（需求文档 11.10）。"""

    questions: List[SafetyQuestion] = field(default_factory=lambda: [
        SafetyQuestion("pre_pain", "今天内瘘侧手臂是否明显疼痛？"),
        SafetyQuestion("pre_numbness", "手指是否发凉、发紫或麻木？"),
        SafetyQuestion("pre_bleeding_or_exudate", "伤口是否有出血、渗液或明显红肿？"),
        SafetyQuestion("pre_thrill_abnormal", "是否感觉内瘘震颤明显减弱或消失？"),
        SafetyQuestion("doctor_allowed_training", "医生是否允许你今天进行功能锻炼？"),
    ])
    # 默认全部「无异常」（False=未出现异常）
    answers: dict = field(default_factory=dict)

    def answer(self, question_id: str, value: bool) -> None:
        self.answers[question_id] = value

    def has_abnormal(self) -> bool:
        """是否存在异常回答。"""
        for q in self.questions:
            # doctor_allowed_training 语义相反：False 表示「不允许」→ 异常
            if q.question_id == "doctor_allowed_training":
                if self.answers.get(q.question_id, True) is False:
                    return True
            else:
                if self.answers.get(q.question_id, False) is True:
                    return True
        return False

    def stop_recommendation(self) -> str:
        return "建议暂停训练，并联系医生、护士或透析中心。"

    def to_record(self) -> dict:
        rec = {}
        for q in self.questions:
            rec[q.question_id] = bool(self.answers.get(q.question_id, False))
        return rec
