"""Public exercise fields and continuity rules shared by both coaching paths."""
from dataclasses import dataclass
from training_curriculum import get_lesson


STAGES = ("first", "retry", "transfer")
MODES = ("guided", "adaptive", "open")
TASKS = ("scene", "word")
MAX_ANSWER_LENGTH = 4000
MAX_FEEDBACK_LENGTH = 1500
MAX_NEXT_LENGTH = 1200
COMPLETION = "本轮完成。"


@dataclass(frozen=True)
class Exercise:
    scene: dict
    teacher: dict
    term: dict
    stage: str
    answer: str
    history: list
    provider: str
    mode: str
    task: str
    transfer_variant: str = "base"
    support: dict | None = None

    @property
    def lesson(self):
        return get_lesson(self)

    @property
    def word_prompt(self):
        return self.term.get("challenge") if self.task == "word" else None

    @property
    def transfer_prompt(self):
        lesson = self.lesson
        if lesson:
            return lesson.transfer_prompt
        if self.task == "word" and self.term.get("transfer"):
            return self.term["transfer"]
        return self.scene["transfer"]

    @property
    def shown_transfer_prompt(self):
        # A paused exercise can contain a question from an older curriculum.
        if self.stage == "transfer" and self.history:
            return self.history[-1].get("next") or self.transfer_prompt
        return self.transfer_prompt


def checked_string(value, field, limit, *, required=True):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{field} 须为不超过 {limit} 字的文本。")
    value = value.strip()
    if required and not value:
        raise ValueError(f"请填写 {field}。")
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ValueError(f"{field} 含无效字符。")
    return value


def checked_answer(value):
    answer = checked_string(value, "答复", MAX_ANSWER_LENGTH)
    if not any(character.isalnum() for character in answer):
        raise ValueError("请用文字提交这轮表达。")
    return answer


def checked_support(value):
    if (not isinstance(value, dict) or value.keys() != {"hint", "example"}
            or any(type(flag) is not bool for flag in value.values())):
        raise ValueError("support 需要 hint 和 example 两个布尔值。")
    return {"hint": value["hint"], "example": value["example"]}
