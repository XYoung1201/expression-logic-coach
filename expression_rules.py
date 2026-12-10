"""Text-level expression constraints, checked against the learner's own words.

Every flag cites a contiguous, verbatim excerpt of the answer, says what it costs
the listener and names one concrete repair. The checks are deterministic, so the
local coach and every online model show the same constraint list for the same text.

Training rules this module keeps:
* One round has at most one logic focus (from the coach) and one wording focus
  (from here). Other flags are shown as "本轮不必改" and never become tasks.
* A flag is an observation about this text, never a score, a trait or a judgement
  of ability. Passing a check is reported only when the check applies.
* Words inside quotation marks or reported speech are someone else's words and
  are not held against the speaker.
"""
from dataclasses import dataclass
import re


SENTENCE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?")
CLAUSE_SPLIT = re.compile(r"[，,、。！？!?；;：:\n]+")
QUOTED = re.compile(r'「[^」]*」|“[^”]*”|‘[^’]*’|"[^"]*"|『[^』]*』')
REPORTED = re.compile(r"(?:有人|同事|对方|他|她|他们|评委|店长|老师|家长|大家)(?:却|曾|总|也)?(?:说|认为|觉得|问|讲|提到)[，,：:]?")

# A vague judgement is acceptable when the same sentence also names the standard.
VAGUE = re.compile(r"更好|更有效|更合适|效果好|效果不好|差不多|尽快|尽早|优化一下|推进一下|处理一下|有点问题|有问题|问题不大|有帮助|挺好|还行|不太行|比较好|很重要")
STANDARD = re.compile(r"[0-9０-９零一二三四五六七八九十两百千万]+(?:分钟|小时|天|周|份|个|人|次|%|％|元|页|题|位|项)|比(?:原来|之前|上次|现在|.{1,6})(?:多|少|快|慢|高|低)|按|标准|指标|因为|由于|依据|根据|也就是|具体是|比如|例如|今天|明天|本周|周[一二三四五六日]|[上下]午|之前|以前")
ABSOLUTE = re.compile(r"一定|肯定|绝对|必然|所有人|所有的|大家都|人人|每个人都|总是|从来|永远|完全|全都|毫无|根本")
ABSOLUTE_SOFTENED = re.compile(r"不一定|不肯定|未必|不完全|并不总是|不是所有|不是每个|不见得|并非")
DANGLING = re.compile(r"^(?:这个|那个|这样|那样|这些|那些|它们?|他们|她们|这件事|那件事|这边|那边)")
HEDGE = re.compile(r"可能|也许|大概|或许|好像|似乎|估计|应该是|我觉得|我感觉|我认为")
FILLER = re.compile(r"然后|就是说|那个那个|嗯+|呃+|反正|怎么说呢|其实吧")

LONG_SENTENCE = 100
LONG_CLAUSE = 45
CLAUSE_RUN = re.compile(r"[^，,、。！？!?；;：:\n]+")
MIN_CHARS = 10
BUDGET = {"word": 150, "scene": 400}


@dataclass(frozen=True)
class Rule:
    id: str
    label: str        # name of the constraint, phrased as the goal
    why: str          # cost to the listener when the constraint is broken
    fix: str          # one concrete repair action


RULES = {
    "absolute": Rule("absolute", "范围不夸大",
                     "绝对化的词把结论推到了所有人、所有时候，听者会先质疑范围，而不是听你的理由。",
                     "把它收回到你实际看到或问到的人、时间和次数。"),
    "vague": Rule("vague", "判断有标准",
                  "这是一个判断，听者找不到据以核对它的标准或事实。",
                  "在同一句里补一个能核对的标准：数量、时间、和什么比，或一个具体例子。"),
    "dangling": Rule("dangling", "指代说清楚",
                     "开口就用代词，听者还不知道它指哪件事。",
                     "第一次提到时直接说出那件事或那个人的名称。"),
    "hedge": Rule("hedge", "确定与待定分开",
                  "含糊的词堆在一起，听者分不清哪些已经确认、哪些还只是猜测。",
                  "先说已经确认的事实，再用一句话单独交代还不确定的部分。"),
    "long": Rule("long", "一句一意",
                 "这句话太长，口头说出来时听者很难一次跟住其中的关系。",
                 "在关系转换处断开，拆成两句，每句只交代一层意思。"),
    "filler": Rule("filler", "少用口头填充",
                   "填充词反复出现，冲淡了句与句之间真正的关系。",
                   "删掉填充词，或换成能说明关系的词，如「所以」「但是」「接着」。"),
    "length": Rule("length", "篇幅合任务",
                   "篇幅与这道题的口头任务不相称。",
                   "保留听者决定下一步所需的信息，其余删去或留到追问时再说。"),
}
PRIORITY = ("absolute", "vague", "dangling", "hedge", "long", "filler", "length")
VERDICTS = {
    "demonstrated": "已说清",
    "bounded": "基本说清",
    "partial": "部分说清",
    "gap": "有缺口",
    "unclear": "待判断",
    "unassessed": "请自行对照",
    "explore": "探索阶段",
}
VERDICT_BY_LABEL = {"已说清": "demonstrated", "部分说清": "partial", "有缺口": "gap", "待判断": "unclear"}


def _own_words(answer):
    """Blank out quoted and reported speech without shifting character offsets."""
    masked = QUOTED.sub(lambda m: "　" * len(m.group()), answer)
    return re.sub(REPORTED.pattern + r"[^。！？!?；;\n]*", lambda m: "　" * len(m.group()), masked)


def _clause_at(text, index):
    """The clause of `text` that contains position `index`, trimmed."""
    start = max((m.end() for m in CLAUSE_SPLIT.finditer(text, 0, index)), default=0)
    stop = CLAUSE_SPLIT.search(text, index)
    stop = stop.start() if stop else len(text)
    return start, stop


def _excerpt(answer, start, stop):
    quote = answer[start:stop].strip()
    if len(quote) > 120:
        quote = quote[:120]
    return quote if any(c.isalnum() for c in quote) else ""


def sentences(answer):
    return [m for m in SENTENCE.finditer(answer) if any(c.isalnum() for c in m.group())]


def _sentence_at(text, index):
    return next((m.group() for m in SENTENCE.finditer(text) if m.start() <= index < m.end()), "")


def _vague(answer, own):
    # The standard may come in the next clause of the same sentence.
    for match in VAGUE.finditer(own):
        if STANDARD.search(_sentence_at(own, match.start())):
            continue
        start, stop = _clause_at(own, match.start())
        return _excerpt(answer, start, stop), match.group()
    return None


def _absolute(answer, own):
    for match in ABSOLUTE.finditer(own):
        start, stop = _clause_at(own, match.start())
        clause = own[start:stop]
        if ABSOLUTE_SOFTENED.search(clause) or re.search(r"[吗？?]$", clause.strip()):
            continue
        return _excerpt(answer, start, stop), match.group()
    return None


def _dangling(answer, own):
    first = next(iter(sentences(own)), None)
    if first is None:
        return None
    text = first.group().lstrip("　 ")
    match = DANGLING.match(text)
    if not match:
        return None
    offset = first.start() + (len(first.group()) - len(first.group().lstrip("　 ")))
    start, stop = _clause_at(own, offset)
    return _excerpt(answer, start, stop), match.group()


def _hedge(answer, own):
    found = list(HEDGE.finditer(own))
    if len(found) < 3:
        return None
    # Quote the shortest span that holds three hedges, so the excerpt stays readable.
    best = min(((found[i].start(), found[i + 2].end()) for i in range(len(found) - 2)), key=lambda s: s[1] - s[0])
    if best[1] - best[0] > 120:
        start, stop = _clause_at(own, found[0].start())
        return _excerpt(answer, start, stop), f"{len(found)} 处"
    start = _clause_at(own, best[0])[0]
    return _excerpt(answer, start, best[1]), f"{len(found)} 处"


def _long(answer, own):
    for match in sentences(own):
        body = match.group().strip("　 ")
        for clause in CLAUSE_RUN.finditer(match.group()):
            if len(clause.group().strip("　 ")) > LONG_CLAUSE:
                start = match.start() + clause.start()
                return _excerpt(answer, start, start + 60), f"连续 {len(clause.group())} 字无停顿"
        if len(body) > LONG_SENTENCE:
            return _excerpt(answer, match.start(), match.start() + 60), f"一句 {len(body)} 字"
    return None


def _filler(answer, own):
    found = list(FILLER.finditer(own))
    if len(found) < 3:
        return None
    start, stop = _clause_at(own, found[1].start())
    return _excerpt(answer, start, stop), f"{len(found)} 处"


def _length(answer, task):
    size = len(re.sub(r"\s", "", answer))
    budget = BUDGET["word" if task == "word" else "scene"]
    if size < MIN_CHARS:
        return answer.strip()[:120], f"只有 {size} 字"
    if size > budget:
        first = next(iter(sentences(answer)), None)
        quote = first.group().strip()[:120] if first else answer[:120]
        return quote, f"{size} 字，超过约 {budget} 字"
    return None


def applicable(rule_id, context):
    group = context.get("group")
    objective = context.get("objective")
    if rule_id == "vague" and (group == "social" or objective in ("listening", "narrative", "word-use")):
        return False   # small talk and storytelling use evaluative words naturally
    if rule_id == "hedge" and objective == "causal":
        return False   # tentative causal language is the target behaviour there
    if rule_id == "dangling" and context.get("stage") == "retry":
        return False   # a retry continues an exchange the listener already heard
    return True


CHECKS = {
    "absolute": _absolute, "vague": _vague, "dangling": _dangling,
    "hedge": _hedge, "long": _long, "filler": _filler,
}


def check(answer, context):
    """Return one entry per applicable rule: pass, or flag with quote, why and fix."""
    own = _own_words(answer)
    results = []
    for rule_id in PRIORITY:
        if not applicable(rule_id, context):
            continue
        rule = RULES[rule_id]
        found = _length(answer, context.get("task")) if rule_id == "length" else CHECKS[rule_id](answer, own)
        entry = {"id": rule.id, "label": rule.label, "status": "pass"}
        if found and found[0] and found[0] in answer:
            quote, marker = found
            entry.update(status="flag", quote=quote, marker=marker, why=rule.why, fix=rule.fix)
        results.append(entry)
    return results


def compare(before, after):
    """Which constraints a revision resolved, kept or newly broke.

    Only rules that apply to both versions count: a rule that stops applying
    (e.g. pronouns in a retry) was not "resolved" by the learner.
    """
    shared = {item["id"] for item in before} & {item["id"] for item in after}
    flagged = lambda checks: {item["id"] for item in checks if item["status"] == "flag" and item["id"] in shared}
    old, new = flagged(before), flagged(after)
    order = lambda ids: [rule for rule in PRIORITY if rule in ids]
    return {"resolved": order(old - new), "remaining": order(old & new), "added": order(new - old)}


MEANING_RULES = ("absolute", "vague")


def _overlaps(a, b):
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    return any(a[i:i + 4] in b for i in range(len(a) - 3))


def build_review(exercise, verdict=None, quote=""):
    """Structured, quote-grounded review shown beside the coach's feedback."""
    lesson = exercise.lesson
    context = {
        "task": exercise.task, "stage": exercise.stage, "group": exercise.scene.get("group"),
        "objective": lesson.objective if lesson else None,
    }
    checks = check(exercise.answer, context)
    flags = [item for item in checks if item["status"] == "flag"]
    review = {
        "checks": checks,
        "focus": flags[0]["id"] if flags else None,
        "stats": {
            "chars": len(re.sub(r"\s", "", exercise.answer)),
            "sentences": len(sentences(exercise.answer)),
        },
    }
    # A positive verdict cannot rest on a line whose wording overstates or
    # leaves the judgement uncheckable. Cap it, and say which constraint did it.
    capped = next((item for item in flags if item["id"] in MEANING_RULES and _overlaps(item["quote"], quote)), None)
    if verdict in ("demonstrated", "bounded") and capped:
        verdict = "partial"
        review["capped"] = capped["label"]
        review["cappedMarker"] = capped["marker"]
    if verdict in VERDICTS:
        review["verdict"] = {"kind": verdict, "label": VERDICTS[verdict]}
    if exercise.stage == "retry" and exercise.history:
        prior = check(exercise.history[0]["answer"], {**context, "stage": "first"})
        review["compare"] = compare(prior, checks)
    return review


def prompt_digest():
    """The same constraints, phrased for an online model's instructions."""
    lines = "；".join(f"{rule.label}（{rule.fix}）" for rule in (RULES[i] for i in PRIORITY if i != "length"))
    return ("表达约束：" + lines + "。服务端会逐条检查原话并单独展示；"
            "feedback 至多点出其中一条与本轮最相关的，且必须引用原话，其余不必提。")
