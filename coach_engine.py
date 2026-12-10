import os
import re
import time

from coach_protocol import (
    COMPLETION, MAX_FEEDBACK_LENGTH, MAX_NEXT_LENGTH, MODES, STAGES, TASKS,
    Exercise, checked_answer, checked_string, checked_support,
)
from expression_rules import build_review
from coach_prompts import FeedbackFormatError, model_messages, validate_output
from logic_feedback import coach_logic
from providers import (
    InvalidProviderOutput, LOCAL_PROVIDER, PROVIDERS, ProviderAuthError, ProviderError, send_request,
)
from training_curriculum import public_training


CLAUSES = re.compile(r"[，、,。！？!?；;\n]+")
SPOKEN_LINES = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]*")
VAGUE_WORDS = re.compile(r"更好|更有效|差不多|尽快|优化一下|推进一下|有点问题|有问题|有帮助")
REFERENCE = re.compile(r"这个|那个|这样|那些|他们|它们|这件事")
CERTAINTY = re.compile(r"一定|肯定|绝对|所有人|总是|应该|没什么")
SUPPORT = re.compile(r"因为|所以|依据|根据|记录|结果|例如|比如|[0-9０-９]+")
CONDITION = re.compile(r"如果|除非|只要|否则|当……|前提|在.{1,12}时")
MODEL_ATTEMPTS = 3  # the first answer plus up to two rewrites when a rule is broken
REWRITE_WINDOW = 25
USER_KEY = re.compile(r"[!-~]{8,256}")
ACTION = re.compile(r"^(?:(?:我|我们)(?:的建议是|建议|会|打算)|建议|接下来|请|先把)")


def segments(text):
    parts = [item.strip() for item in CLAUSES.split(text)]
    return [part for part in parts if any(character.isalnum() for character in part)]


def spoken_lines(text):
    lines = (match.group().strip() for match in SPOKEN_LINES.finditer(text))
    return [line for line in lines if any(character.isalnum() for character in line)]


def first_match(parts, pattern):
    return next((part for part in parts if pattern.search(part)), None)


def coach_first(exercise):
    scene, teacher, term = exercise.scene, exercise.teacher, exercise.term
    listener = "词卡情境中的听众" if exercise.word_prompt else scene["listener"]
    social = scene.get("group") == "social"
    parts = segments(exercise.answer)
    word = term["word"]
    term_part = next((part for part in parts if word in part), None)
    vague_part = first_match(parts, VAGUE_WORDS)
    certainty_part = first_match(parts, CERTAINTY)
    support_part = first_match(parts, SUPPORT)
    teacher_id = teacher["id"]

    if teacher_id == "lin":
        lines = spoken_lines(exercise.answer)
        reference_line = first_match(lines, REFERENCE)
        question = next((line for line in lines if line.endswith(("？", "?")) and len(line) >= 6), None)
        anchor = question or reference_line or max(lines, key=len)
        reference = REFERENCE.search(anchor)
        if reference:
            reference = reference.group()
            echo = f"我想先弄清你说的「{reference}」指哪件事。"
            focus = f"用具体的人或事替换「{reference}」"
        elif social:
            echo = "我听到你在跟我接话，我也想知道你自己想到了哪件事。"
            focus = "从你实际想到的一件小事开口，让对方有话可接"
        else:
            echo = "这一点我听到了。你现在最希望我明白哪件事？"
            focus = "补一句听众此刻最需要听懂的信息"
        observation = f"模拟听众（{listener}）：听到「{anchor[:120]}」，我可能会回应：「{echo}」"
        prompt = f"请重讲一遍，{focus}。"
    elif teacher_id == "qiao":
        anchor = certainty_part or term_part or parts[-1]
        probe = term.get("probe") if exercise.word_prompt else scene.get("probe")
        if probe:
            observation = f"「{anchor[:120]}」是你目前的回应。接下来练的是现场多了一条信息时，你怎样把话接下去。"
            prompt = f"按这个变化重讲一句。{probe}"
        elif social:
            observation = "我会听你这一句在当下能不能接住对方，也留出对方回应的空间。"
            prompt = "请重讲一遍，开口时回应眼前这次交谈里最具体的一件事。"
        elif certainty_part:
            marker = CERTAINTY.search(anchor).group()
            observation = f"「{marker}」在提醒我，这里有个需要当场说明的判断。"
            prompt = "请重讲一遍，说清这句判断在什么条件下会改变。"
        else:
            observation = f"我从「{anchor[:120]}」听到了一部分回应。临场可以先给听者一条能用的信息。"
            prompt = "请重讲一遍，把对方眼下最用得上的一句放到开头。"
    elif teacher_id == "shen":
        anchor = term_part or vague_part or parts[0]
        if term_part and re.search(rf"{re.escape(word)}\s*(?:就是|是指|指)\s*{re.escape(word)}", exercise.answer):
            observation = f"你用「{word}」解释了同一个词，听者还缺一个可以拿来辨认的特征。"
        elif not exercise.word_prompt:
            observation = f"听「{anchor[:120]}」时，我会找一个能让{listener}分辨你说的是哪种情况的细节。"
        elif term_part:
            observation = f"你用了「{word}」，听众需要一条线索来分辨它和相近的说法。"
        else:
            observation = f"我先借这句检查「{word}」的边界，看看它说的是哪种情况。"
        if exercise.word_prompt:
            prompt = f"请重讲一遍，用一个具体情形说清什么时候可以叫作「{word}」。"
        else:
            prompt = "请在同一场景重讲一遍，用一个具体细节说清你这句话指的情况。"
    elif vague_part:
        anchor = vague_part
        marker = VAGUE_WORDS.search(anchor).group()
        observation = f"「{marker}」是一个判断。{listener}需要听见判断所依据的标准。"
        prompt = f"请重讲一遍，为「{marker}」补一个可以核对的标准。"
    elif support_part:
        anchor = support_part
        observation = f"这句话里有可供听众追踪的依据或推理线索。对{listener}来说，听懂它支持哪个判断很重要。"
        prompt = "请重讲一遍，把这条线索和它支持的判断接成一句话。"
    else:
        anchor = term_part or parts[0]
        if exercise.word_prompt:
            observation = "我先从这句找主线，看看听众能不能辨认你最想表达的意思。"
        else:
            observation = f"我先从这句找主线。面对{listener}，这次可以围绕「{scene['focus'].rstrip('。')}」。"
        prompt = "请重讲一遍，开头先说你最希望听众记住的那一句。"

    if exercise.mode == "guided" or (exercise.mode == "adaptive" and len(exercise.answer) < 12):
        observation += f"想不到开头时，可以回想「{word}」的意思，再找一个眼前情境里的具体细节。"
    return {"quote": anchor[:120], "feedback": f"{teacher['name']}：{observation}", "next": prompt}


def coach_retry(exercise):
    prior = exercise.history[0]["answer"]
    current = segments(exercise.answer)
    added = next((part for part in current if part not in prior), None)

    if exercise.answer == prior:
        quote = current[0][:120]
        comparison = "首答和重讲两版文字相同。"
    elif not added:
        quote = current[0][:120]
        comparison = "重讲保留了首答原有的说法，可以核对的是句子取舍或顺序。"
    else:
        quote = added[:120]
        comparison = f"首答里没有「{quote}」这段说法，重讲时你把它说出来了。"

    name = exercise.teacher["name"]
    if exercise.word_prompt:
        bridge = "下一题换一个场景，观察你刚才的说法在新听众面前还需要保留什么。"
    else:
        listener = exercise.scene["listener"]
        focus = exercise.scene["focus"].rstrip("。")
        bridge = f"这是对{listener}说的这一版。下一题会换个场景，继续检验「{focus}」。"
    return {
        "quote": quote,
        "feedback": f"{name}：{comparison}{bridge}",
        "next": exercise.transfer_prompt,
    }


def coach_transfer(exercise):
    sentences = spoken_lines(exercise.answer)
    condition = first_match(sentences, CONDITION)
    anchor = (condition or sentences[0])[:120]
    stated_action = first_match(sentences[1:], ACTION)
    if stated_action and not condition and len(exercise.answer) <= 280:
        reordered = [stated_action] + [part for part in sentences if part != stated_action]
        example = "".join(end_sentence(part) for part in reordered)
        difference = "我把你已经说过的行动移到开头，接着交代依据。"
    elif len(exercise.answer) <= 280:
        example = f"我先说重点。{end_sentence(exercise.answer)}"
        difference = "示范用一句开场提示，让听众先把注意力放到你接下来这句话上。"
    else:
        excerpt = condition or next((line for line in sentences if 8 <= len(line) <= 180), None)
        if excerpt and len(excerpt) <= 180:
            example = f"我先说其中一点。{end_sentence(excerpt)}"
            difference = "这里只示范如何拎出原话中的一句，其余信息和条件沿用你刚才的说法。"
        else:
            example = f"先说「{anchor[:25]}」这一段，等我把它的来由和条件讲完，再说下一点。"
            difference = "这里只示范如何引入这段原话。后面的条件和结果仍按你的解释展开。"

    return {
        "quote": anchor,
        "feedback": f"{exercise.teacher['name']}：迁移题里，我留意到「{anchor}」。"
                    f"\n\n参考说法（教练示范，不算你的成绩）\n{example}\n{difference}",
        "next": COMPLETION,
    }


def end_sentence(text):
    return text if text.endswith(("。", "？", "！", ".", "?", "!")) else text.rstrip("；;") + "。"


LOCAL_COACHES = {"first": coach_first, "retry": coach_retry, "transfer": coach_transfer}


class Coach:
    def __init__(self, catalog, *, env=None, transport=send_request):
        self.scenes = {scene["id"]: scene for scene in catalog["scenes"]}
        self.teachers = {teacher["id"]: teacher for teacher in catalog["teachers"]}
        self.env = os.environ if env is None else env
        self.transport = transport

    def providers(self):
        return [dict(LOCAL_PROVIDER)] + [provider.public_info(self.env) for provider in PROVIDERS.values()]

    def default_provider(self):
        """The provider new visitors start with: an explicit choice, else the first configured online model."""
        wanted = self.env.get("COACH_DEFAULT_PROVIDER", "").strip()
        if wanted in PROVIDERS and PROVIDERS[wanted].key(self.env):
            return wanted
        return next((pid for pid, provider in PROVIDERS.items() if provider.key(self.env)), "local")

    @staticmethod
    def user_key(payload):
        """A visitor's own key: used for this request only, never stored, logged or echoed."""
        if not isinstance(payload, dict) or payload.get("apiKey") in (None, ""):
            return None
        key = payload["apiKey"]
        if not isinstance(key, str) or not USER_KEY.fullmatch(key.strip()):
            raise ValueError("填写的模型密钥格式无效，请检查后重试。")
        return key.strip()

    def training(self):
        return public_training(self.scenes)

    def parse(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("训练请求须是 JSON 对象。")
        scene_id = checked_string(payload.get("sceneId"), "场景", 80)
        scene = self.scenes.get(scene_id)
        if scene is None:
            from course_coaching import get_course_scene
            scene = get_course_scene(scene_id)
        if scene is None:
            raise ValueError("请选择已有的练习场景。")
        teacher_id = checked_string(payload.get("teacherId"), "教练", 80)
        teacher = self.teachers.get(teacher_id)
        if teacher is None:
            raise ValueError("请选择已有的教练。")
        word = checked_string(payload.get("word"), "练习词", 80)
        term = next((term for term in scene["terms"] if term["word"] == word), None)
        if term is None:
            raise ValueError("请选择当前场景的练习词。")

        stage = payload.get("stage")
        if stage not in STAGES:
            raise ValueError("无法识别该训练阶段。")
        mode = payload.get("mode", "adaptive")
        if mode not in MODES:
            raise ValueError("无法识别该提示模式。")
        task = payload.get("task", "word")
        if task not in TASKS:
            raise ValueError("请选择场景对话或词语练习。")
        variant = payload.get("transferVariant", "base")
        if variant not in ("base", "parallel") or (task == "word" and variant == "parallel"):
            raise ValueError("请选择适用于当前训练的迁移题。")
        support = checked_support(payload["support"]) if "support" in payload else None
        provider = checked_string(payload.get("provider", "local"), "模型来源", 80)
        if provider != "local" and provider not in PROVIDERS:
            raise ValueError("请选择已有的模型来源。")

        answer = checked_answer(payload.get("answer"))
        raw_history = payload.get("history", [])
        required_stages = STAGES[:STAGES.index(stage)]
        if not isinstance(raw_history, list) or len(raw_history) != len(required_stages):
            raise ValueError("请按首答、重讲、迁移的顺序提交。")
        history = []
        for item, prior_stage in zip(raw_history, required_stages):
            if not isinstance(item, dict) or item.get("stage") != prior_stage:
                raise ValueError("历史记录中的训练阶段顺序有误。")
            entry = {"stage": prior_stage, "answer": checked_answer(item.get("answer"))}
            if "feedback" in item:
                entry["feedback"] = checked_string(
                    item["feedback"], "历史反馈", MAX_FEEDBACK_LENGTH, required=False
                )
            if "next" in item:
                entry["next"] = checked_string(item["next"], "历史后续任务", MAX_NEXT_LENGTH, required=False)
            if "support" in item:
                entry["support"] = checked_support(item["support"])
            history.append(entry)
        return Exercise(scene, teacher, term, stage, answer, history, provider, mode, task, variant, support)

    def run(self, payload):
        exercise = self.parse(payload)
        result = self.coach(exercise, self.user_key(payload))
        review = build_review(exercise, result.pop("verdict", None), result.get("quote", ""))
        marker = review.pop("cappedMarker", None)
        if marker and result["source"] == "local" and exercise.stage != "transfer":
            # Keep the text consistent with the capped verdict, in one clause.
            note = f"不过「{marker}」把这句说满了，这一步先记作部分说清。"
            if len(result["feedback"]) + len(note) <= MAX_FEEDBACK_LENGTH:
                result["feedback"] = result["feedback"].split("\n\n", 1)[0] + note + (
                    "\n\n" + result["feedback"].split("\n\n", 1)[1] if "\n\n" in result["feedback"] else "")
        result["review"] = review
        return result

    def coach(self, exercise, user_key=None):
        if exercise.provider == "local":
            return self.local(exercise)

        provider = PROVIDERS[exercise.provider]
        key = user_key or provider.key(self.env)
        if not key:
            return self.local(exercise, f"{provider.name} 尚未配置，已使用本地教练。")
        owner = "你填写的" if user_key else "服务端的"

        instructions, message = model_messages(exercise, provider.model(self.env))
        started = time.monotonic()
        for attempt in range(MODEL_ATTEMPTS):
            # A rewrite only starts while it can still finish inside the proxy's 60 s window.
            if attempt and time.monotonic() - started > REWRITE_WINDOW:
                break
            try:
                request = provider.request(self.env, instructions, message, key=key)
                response = self.transport(request)
                result = validate_output(provider.response_text(response), exercise)
                return {"source": provider.id, **result}
            except FeedbackFormatError as error:
                instructions += f"\n上一次输出需要修正。{error} 请重新生成。"
            except InvalidProviderOutput:
                instructions += "\n上一次未取得有效文本。请按本阶段契约重新生成。"
            except ProviderAuthError:
                return self.local(exercise, f"{provider.name} 拒绝了{owner}密钥，已使用本地教练。")
            except (ProviderError, OSError, ValueError):
                return self.local(exercise, f"{provider.name} 暂时无法完成请求，已使用本地教练。")

        return self.local(exercise, f"{provider.name} 未返回可用的教练反馈，已使用本地教练。")

    @staticmethod
    def local(exercise, fallback=None):
        lesson = exercise.lesson
        reply = coach_logic(exercise, lesson) if lesson else None
        if reply is None:
            reply = LOCAL_COACHES[exercise.stage](exercise)
        result = {"source": "local", **reply}
        if fallback:
            result["fallback"] = fallback
        return result
