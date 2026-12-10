"""Published course material drawn from the standalone skill's Markdown sources."""

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
REFERENCES = ROOT / "references"
CARD_SOURCES = tuple(f"scenarios-{number:02}" for number in range(1, 15)) + (
    "scenarios-work", "scenarios-world",
)
PLAN_STEPS = {
    "standard": {
        "120": "recall retell reason first break feedback retry transfer reflect",
        "60": "recall input outline first break retry transfer reflect",
        "30": "scene first feedback retry transfer reflect",
        "15": "prepare first feedback retry reflect",
    },
    "evening": {
        "120": "recall reason first break retry transfer work reflect",
        "60": "recall first retry transfer work reflect",
        "30": "first feedback retry work-or-transfer reflect",
        "15": "first feedback retry reflect",
    },
}
STEP_GUIDANCE = {
    "recall": "不看旧稿，复述一项已经练过的重点。首次按基线题作答。",
    "input": "读一段用户提供的材料或明确标注的模拟事实简报。准备复述时，先遮住材料。",
    "outline": "只写几个用于组织首答的关键词。",
    "first": "按题面自行口述。选文字时，可以提交保留口语原样的转写。",
    "break": "自行休息，准备好了再继续。",
    "scene": "确认此次练习的场合和听众。",
    "prepare": "阅读事实与表达目标，按自己的方式准备。",
    "feedback": "对照原话，确定最影响当轮目标的一处缺口。",
    "retry": "根据当前反馈，用自己的话重讲。保留改变判断的事实和条件。",
    "transfer": "换新材料继续练同一能力，先独立作答。",
    "work": "把当晚情境转成可检查的行动计划，按工作卡安排一个下一步。",
    "work-or-transfer": "从独立新题和执行检查中选一个作为本次检验。",
    "reflect": "根据实际完成的样本留一个可保留的动作、一个待改点和下次任务。",
}


def read_reference(name):
    return (REFERENCES / f"{name}.md").read_text(encoding="utf-8")


def heading(markdown):
    return re.search(r"^# (.+)$", markdown, re.MULTILINE).group(1)


def section(markdown, title, level=2):
    marker = "#" * level
    pattern = rf"^{marker} {re.escape(title)}\n(.*?)(?=^#{{1,{level}}} |\Z)"
    return re.search(pattern, markdown, re.MULTILINE | re.DOTALL).group(1).strip()


def table_rows(markdown):
    rows = [line.strip()[1:-1].split("|") for line in markdown.splitlines() if line.startswith("|")]
    return [tuple(cell.strip() for cell in row) for row in rows[2:]]


@lru_cache(maxsize=1)
def card_library():
    from course_coaching import TRANSFERS

    groups, cards = [], []
    card_pattern = re.compile(r"^## ([SWX]\d{2}) ([^\n]+)\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
    for source in CARD_SOURCES:
        markdown = read_reference(source)
        title = heading(markdown).split(". ", 1)[1]
        groups.append({"id": source, "title": title, "path": f"references/{source}.md"})
        for card_id, name, body in card_pattern.findall(markdown):
            fields = dict(re.findall(r"^\*\*(\w+)\*\*: (.+)$", body, re.MULTILINE))
            card = {"id": card_id, "group": source, "title": name, "objective": TRANSFERS[card_id].objective}
            for key in ("Role", "Audience", "Facts", "Task", "Focus", "Transfer", "Variant"):
                card[key.lower()] = fields[key]
            card["probes"] = fields["Probe"].split("|")
            if card_id.startswith("X"):
                card.update(stakes=fields["Stakes"], success=fields["Success"])
            cards.append(card)
    return groups, {card["id"]: card for card in cards}


def get_card(card_id):
    return deepcopy(card_library()[1].get(card_id))


def step(step_id, title, instruction, **details):
    return {"id": step_id, "title": title, "instruction": instruction, **details}


def plans(standard, evening):
    result = {}
    modes = (("standard", standard, "模式与时间预算"), ("evening", evening, "晚间时长与开场"))
    for mode, markdown, title in modes:
        body = section(markdown, title)
        full_plan = table_rows(body)
        by_duration = {}
        for duration, sequence in PLAN_STEPS[mode].items():
            ids = sequence.split()
            if duration == "120":
                by_duration[duration] = [
                    step(step_id, label, instruction, minutes=int(minutes))
                    for step_id, (label, minutes, instruction) in zip(ids, full_plan, strict=True)
                ]
                continue
            short_plan = re.search(rf"^{duration}分钟：([^。]+)\。", body, re.MULTILINE).group(1)
            durations = re.findall(r"([^、0-9]+)(\d+)", short_plan)
            by_duration[duration] = [
                step(step_id, label, STEP_GUIDANCE[step_id], minutes=int(minutes))
                for step_id, (label, minutes) in zip(ids, durations, strict=True)
            ]
        result[mode] = by_duration
    return result


def weeks(markdown, title, practice_title):
    return [
        {"week": int(number), "focus": focus, "practice": practice, "practiceTitle": practice_title, "evidence": evidence}
        for number, focus, practice, evidence in table_rows(section(markdown, title))
    ]


def schedule(curriculum, evening):
    def row(day, topic, instruction, work=""):
        return {
            "day": int(day), "topic": topic, "instruction": instruction, "work": work,
            "cardIds": re.findall(r"S\d{2}", topic), "workCardIds": re.findall(r"W\d{2}", work),
        }

    standard = [row(day, topic, instruction) for day, topic, instruction in table_rows(section(curriculum, "首两周可直接执行的题表"))]
    night = [row(day, topic, instruction, work) for day, topic, work, instruction in table_rows(section(evening, "前十四次具体安排"))]
    return standard, night


def review_data(curriculum):
    body = section(curriculum, "周测和真人练习")
    allocation = re.search(r"第7日两小时重新分配：([^。]+)", body).group(1)
    return {
        "every": 7,
        "steps": [
            step("old", "旧题独立作答", "按当时的准备时间和模态，独立作答一项已练过的旧题。先保留原样，暂不看反馈。"),
            step("new", "同类新题独立作答", "保持准备时间、材料量、听众类型与难度可比，独立作答一项没练过的同类题。"),
            step("compare", "对照两份样本", "两题都作答后再反馈。只比较共同可观察的表现，分别记录旧题表现、陌生题和已给提示。"),
        ],
        "plan": [
            {"title": title, "minutes": int(minutes)}
            for title, minutes in re.findall(r"([^、0-9]+)(\d+)", allocation)
        ],
    }


FLOW = (
    ("prompt", "出题", "只给场合、听众、题设、一个可观察的训练目标和本轮作答要求。"),
    ("first", "首答", "按自己的方式表达，保留首个实际样本。"),
    ("feedback", "原话反馈", "复述主旨，引用原话，说明影响当前目标的一处关系。"),
    ("probe", "单一追问", "必要时用一个最小对照、反例或替代解释查这一处缺口，等用户回答。"),
    ("retry", "自己重讲", "用户改写或重讲一版，保留原判断成立的条件。"),
    ("compare", "对照两版", "按相同标准检查原缺口是否修复，只依据真实作答。"),
    ("transfer", "陌生题迁移", "换同能力的新材料并撤去原题支架，先收无提示作答。"),
    ("reflect", "收束与续练", "基于题面和作答给参考示范与结构说明，记录完成环节、提示量和下次一个动作。"),
)


def support_data(protocol):
    aids = section(protocol, "追问、卡顿与支架").splitlines()[0]
    modes = section(protocol, "模态、计时与中断")
    return (
        [{"id": level, "instruction": instruction} for level, instruction in re.findall(r"(H\d)：([^。]+)", aids)],
        [
            {"id": mode, "title": label, "instruction": re.search(rf"^{label}：(.+)", modes, re.MULTILINE).group(1)}
            for mode, label in (("text", "文字"), ("audio", "音频"), ("video", "视频"))
        ],
    )


def world_data(markdown):
    return {
        "places": [
            {"title": title, "focus": focus, "related": related}
            for title, focus, related in table_rows(section(markdown, "群岛地图与能力域"))
        ],
        "listeners": [
            {"title": title, "knowledge": knowledge, "goal": goal, "attention": attention, "misreading": misreading, "help": help_}
            for title, knowledge, goal, attention, misreading, help_ in table_rows(section(markdown, "常驻听众图鉴"))
        ],
        "events": [
            {"number": int(number), "event": event, "focus": focus}
            for number, event, focus in table_rows(section(markdown, "事件牌", level=3))
        ],
    }


RESOURCE_CATEGORIES = {
    "课程与记录": ("SKILL", "training-framework", "session-protocol", "evening-program", "curriculum", "scenario-index", "progress", "rubric", "user-guide"),
    "专项训练": ("logic-lab", "concept-lab", "language-lab", "narrative-lab", "work-execution-lab", "thinking-toolkit", "feedback-examples"),
    "群岛与快局": ("world-atlas", "quick-games"),
    "题卡原文": CARD_SOURCES,
    "模板": ("resume-card", "training-log", "evening-resume-card", "work-card", "trap-journal"),
    "依据与验收": ("evidence-and-limits", "reminder-bridge", "qa-cases", "evening-qa", "world-qa"),
}


def resources():
    result = []
    for category, names in RESOURCE_CATEGORIES.items():
        for name in names:
            if name == "SKILL":
                path = ROOT / "SKILL.md"
            elif category == "模板":
                path = ROOT / "assets" / f"{name}.md"
            else:
                path = REFERENCES / f"{name}.md"
            markdown = path.read_text(encoding="utf-8")
            if name == "SKILL":
                markdown = markdown.split("---\n", 2)[2].lstrip()
            result.append({
                "id": name, "title": heading(markdown), "category": category,
                "path": path.relative_to(ROOT).as_posix(), "markdown": markdown,
            })
    return result


NOTICE = (
    "训练设定：社区要办急救体验课，本次只登记18人。请在本周五下午五点前把姓名发给楼栋联络员。"
    "正在社区服务队值班的居民不用登记，仍可参加。活动地点是便民服务站，报名成功后由联络员通知，请勿直接到场占位。"
)
FRAMING = "训练设定：新流程试行后，100单中有90单按时，旧流程是100单中80单按时。"
GAMES = {
    "G01": [
        step("confidence-before", "先估一下把握", "选一个你自认为懂的日常机制。拿不准时就选‘拉链为什么能合上’。请给自己打0到7分。", scale={"min": 0, "max": 7}),
        step("first-link", "说第一环", "从刚才选的机制开始，说清楚刚启动时最先发生了什么。"),
        step("next-link", "接着说一环", "接上刚才那一步，只说接下来发生的一件事。卡住就写出自己说不清的位置。"),
        step("result", "接到结果", "用一句话说明刚才的变化怎样通向最后看到的结果。中间还缺一环时，把断点说出来。"),
        step("confidence-after", "再估一次把握", "现在请给自己重新打0到7分。", scale={"min": 0, "max": 7}),
        step("gap", "记下一个断点", "回看你的解释，记下一处最需要核实或补充的连接。"),
    ],
    "G02": [
        step("read", "读一次通知", "读一遍下面的模拟通知。继续后，先合上材料，再靠记忆复述。", material=NOTICE),
        step("retell", "不看原文转述", "把刚才的通知转述给一位错过消息的邻居。"),
        step("trace", "查一处走样", "对照你刚才的复述和原通知，找一项可能漏掉、改了意思或需要核实的信息。", material=NOTICE),
        step("repair", "重讲抗失真版本", "把通知重讲一遍，用你自己的顺序把上一步发现的关键信息保护好。"),
    ],
    "G04": [
        step("up-one", "往上一层", "训练设定：项目进度受影响，同事只说‘沟通不畅’。用一句话概括这属于哪一类更大的问题。"),
        step("up-two", "再往上一层", "想想上一步所属的大类服务什么目的，把它再往上概括一层。"),
        step("down-one", "往下一层", "回到‘沟通不畅’。说出一种可能看到的具体表现。"),
        step("down-two", "落到一个行为", "用一个虚构的具体时刻，把你刚才说的表现变成能核对的行为。"),
        step("choose", "选适合听众的一层", "听众是港务长·韩，他只听前两句，想知道要他决定什么。选合适的一层说给他听。"),
    ],
    "G07": [
        step("gain", "从获得的结果讲", f"{FRAMING} 用一句话从获得的结果向同事介绍这次试行。"),
        step("loss", "从还没做到的部分讲", f"{FRAMING} 换一个角度，用一句话说说还有多少单没做到。"),
        step("balanced", "放在同一个比较里", f"{FRAMING} 写一句中性说明，保留两面及旧流程的比较基准。"),
        step("listener", "为听众选说法", "听众要决定是否继续试行。你会选刚才的哪个说法给他听？"),
    ],
    "G08": [
        step("steelman", "先复述对方的顾虑", "训练设定：议员·石反对马上关闭旧码头。他说，修新码头可以，但鱼车没替代装卸点前，直接停用会断掉早市的供货。请用自己的话复述石的观点。", check="核对你有没有保留这三个关系：支持修建、暂缓停用、要为鱼车和早市找到可用的替代安排。"),
        step("agree", "指出一个认同点", "想一想石刚才的顾虑，指出其中一个你确实同意的具体点。"),
        step("learn", "说一点从对方学到的事", "你从石的说法里新注意到哪一项可以影响安排的事实或限制？"),
        step("disagree", "表达一处异议", "如果还有分歧，指出你想改变的一个安排。若已一致，可以写下你确认后的安排。"),
    ],
    "G09": [
        step("direct", "说出原来的因果箭头", "训练设定：常去图书馆的学生成绩较好，有人因此说‘图书馆提高成绩’。用口语说出这人的因果方向。"),
        step("common", "补一个共同原因", "接上图书馆这个例子。什么因素可能同时影响去图书馆的频率和成绩？"),
        step("reverse", "试一个反过来的方向", "接上图书馆这个例子。请说一个因果方向反过来的解释。"),
        step("mediator", "补一个中间环节", "如果常去图书馆确实帮到了成绩，你认为中间是通过什么起作用的？"),
        step("test", "选一条先验证", "从刚才的解释中选一条，说出一个实际能收集到的观察，用来检查这条关系。"),
    ],
    "G10": [
        step("failure", "讲一个失败故事", "把你手上的计划带进练习，或用这个训练设定：小组计划三个月后办一场30人的读书活动，场地和到场人数还没确认。想象活动失败了，用两分钟说出发生了什么。"),
        step("reason-one", "找第一项原因", "从刚才的故事里挑一个具体、可检查的原因。"),
        step("signal-one", "为第一项原因找信号", "为刚才的原因写一个能提前查到的现象，并给这个检查定一个时间。"),
        step("reason-two", "找第二项原因", "再挑一个与第一项不同、也能让计划失败的原因。"),
        step("signal-two", "为第二项原因找信号", "为第二个原因写一个早期信号，给这个检查定一个时间。"),
        step("action", "定现在的一个动作", "结合前面的检查点，说出你现在要补的一个动作。"),
    ],
    "G11": [
        step("organizer", "从组织者的视角讲", "训练设定：分享会临时从A室改到B室。组织者接到物业的通知，知道A室临时维修，已在群里通知。请以组织者视角讲30秒。"),
        step("participant", "换成参与者", "同一件事。参与者只看到群里‘请改去B室’，没有看到原因；赶到后发现已开场。请从这位参与者的视角讲30秒。"),
        step("volunteer", "换成现场志愿者", "同一件事。志愿者到B室摆椅子时，听见有人问为什么改房间，但没有看到物业通知。请以志愿者视角讲30秒。"),
        step("recorder", "写记录员版本", "只用三位在场者都能确认的事实写一段记录。"),
        step("interpretation", "补一处解读差异", "回看刚才三个视角，记下一处分歧，并标出它来自哪位在场者的解读。"),
    ],
    "G12": [
        step("weakness", "猜首稿最弱的一项", "提交首稿时，先从主旨、组织、依据、措辞、回应中选一项，记录你认为最需要改的是哪项。"),
        step("confidence", "估听众听准的把握", "你对听者能准确复述你的主旨有几成把握？写下5到10之间的一个数。", scale={"min": 5, "max": 10}),
        step("feedback", "看最弱项是否押中", "拿到实际教练反馈后，对照第一注，记录是否押中。还没拿到就记‘未观察’。"),
        step("listener", "核对是否被听准", "如有模拟回声或经同意的真人反馈，对照对方真实给出的复述，记录是否听准，并注明来源。没有复述就写‘未观察’。"),
    ],
}


def presupposition_steps():
    examples = (
        ("你为什么又没按时交？", "‘又’把过去也发生过迟交当成了双方承认的事。问‘为什么’还把本次迟交当成了前提。"),
        ("你们什么时候停止浪费预算的？", "‘停止’把曾经在浪费预算当成了前提。是否浪费，仍要看明确口径与事实。"),
        ("这个失败的方案是谁定的？", "‘失败的’已经给方案下了判断。当前问题表面上只问谁定的。"),
    )
    steps = []
    for number, (example, check) in enumerate(examples, 1):
        steps.extend((
            step(f"identify-{number}", f"识别第{number}句的预设", f"听到对方问：“{example}”请指出问句当成已经发生的一件事。", check=check),
            step(f"respond-{number}", f"回应第{number}句", f"面对“{example}”说一句不接受未证实前提、也便于继续沟通的回应。"),
        ))
    return steps


def certainty_steps():
    examples = (
        ("有些同学没交。", "10人中有3人没交。", "‘有些’常被听成‘并非全部’。现有名单支持说清3人没交。"),
        ("基本完成。", "12项里有10项已经完成，余下2项还没核对。", "这句话容易让听者以为剩余工作轻微。已知的是10项完成，另外2项还没核对。"),
        ("应该能按时。", "截止是明天下午，一份关键材料还没收到。", "‘应该’容易被听成有较大把握。材料什么时候能到仍不清楚。"),
        ("大家都同意。", "组内有12人，出席讨论的8人都同意。", "同意的人是到会的8人。未到会的4人是否同意仍未知。"),
    )
    steps = []
    for number, (example, facts, check) in enumerate(examples, 1):
        current = f"现在看第{number}句：“{example}”"
        steps.extend((
            step(f"meaning-{number}", "说字面意思", f"{current}请说说字面上表达了什么。"),
            step(f"implication-{number}", "推想听众的理解", f"{current}听众还可能理解出哪一层意思？"),
            step(f"evidence-{number}", "核对证据范围", f"{current}训练设定：{facts}现有证据最多支持什么说法？", check=check),
        ))
    steps.append(step("rewrite", "改写其中一句", "回想刚才四句，选一句写成事实支持、同时便于听众使用的版本。"))
    return steps


def conversation_steps():
    examples = (
        ("同事问‘活动几点开始？’答‘这次活动筹备了三个星期。’", "从字面上看，回答没有给时间，偏离了实际问题。"),
        ("同事问‘会议室订好了吗？’答‘订好了。’但他只提交了申请，还没收到确认。", "只提交申请时，‘订好了’超出了现有依据。"),
        ("同事问‘你能代我开会吗？’答‘我下午两点到三点在上课。’", "这句没有直接说能不能，听者可以结合会议时段推断。时间不清楚时，建议再确认。"),
    )
    steps = []
    for number, (dialogue, check) in enumerate(examples, 1):
        situation = f"训练对话：{dialogue}"
        steps.extend((
            step(f"rule-{number}", "找回应需要改的地方", f"{situation} 这段回答在信息量、依据、切题或清楚程度中，哪里最值得核对？", check=check),
            step(f"intent-{number}", "判断是否有言外之意", f"{situation} 听众在这个情境里有没有办法推断对方真正想表达什么？"),
            step(f"rewrite-{number}", "把一句话改得切题", f"{situation} 改写答话者的一句话。需要补问的事实就直接问。"),
        ))
    return steps


def games(markdown):
    game_steps = {
        **GAMES, "G03": presupposition_steps(), "G05": certainty_steps(), "G06": conversation_steps(),
    }
    result = []
    for game_id, title, focus, minutes, basis in table_rows(section(markdown, "目录")):
        heading_match = re.search(rf"^## ({game_id} .+)$", markdown, re.MULTILINE)
        game_heading = heading_match.group(1)
        body = section(markdown, game_heading)
        fields = dict(re.findall(r"^\*\*(.+?)\*\*：(.+)$", body, re.MULTILINE))
        result.append({
            "id": game_id, "title": title, "focus": focus, "basis": basis,
            "minutes": int(minutes) if minutes.isdecimal() else None, "twoPlayers": "可双人" in game_heading,
            "steps": game_steps[game_id], "scoring": fields["计分"],
            "notes": "\n".join(fields[label] for label in ("揭示", "防偏", "延伸") if label in fields),
        })
    return result


@lru_cache(maxsize=1)
def get_course():
    groups, cards = card_library()
    standard = read_reference("session-protocol")
    evening = read_reference("evening-program")
    curriculum = read_reference("curriculum")
    standard_schedule, evening_schedule = schedule(curriculum, evening)
    scaffolds, modalities = support_data(standard)
    return {
        "groups": groups,
        "cards": list(cards.values()),
        "games": games(read_reference("quick-games")),
        "plans": plans(standard, evening),
        "flow": [step(*item) for item in FLOW],
        "first": {
            "cardId": "S07", "title": "90秒首次基线", "prepareSeconds": 60, "answerSeconds": 90,
            "instruction": "准备一分钟，按题面向负责人做90秒汇报。按自己的方式说。",
        },
        "review": review_data(curriculum),
        "weeks": weeks(curriculum, "十二周能力主线", "有意减少什么"),
        "eveningWeeks": weeks(evening, "十二周双线进阶", "工作与思维切换主线"),
        "schedule": standard_schedule,
        "eveningSchedule": evening_schedule,
        "rotation": [
            {"day": int(day), "topic": topic, "selection": selection, "evidence": evidence}
            for day, topic, selection, evidence in table_rows(section(curriculum, "安排原则与周内轮换"))
        ],
        "resources": resources(),
        "world": world_data(read_reference("world-atlas")),
        "scaffolds": scaffolds,
        "modalities": modalities,
    }
