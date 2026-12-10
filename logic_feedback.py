"""Conservative, text-grounded feedback for the offline coach."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Reading:
    kind: str
    quote: str
    observation: str
    revision: str


def reading(kind, quote, observation, revision):
    return Reading(kind, quote[:120], observation, revision)


def pieces(answer):
    # Keep each piece contiguous in the original. Never return reconstructed quotations.
    return [s.strip() for s in re.split(r"[，,。；;！？!?\n]+", answer)
            if any(c.isalnum() for c in s)]


def asserted_parts(answer):
    # Quoted claims and reported speech are poor evidence of the speaker's own position.
    # Substitute a delimiter so no excerpt can straddle text that was removed.
    answer = re.sub(r'「[^」]*」|“[^”]*”|‘[^’]*’|"[^"]*"', "。", answer)
    report = r"(?:有人|同事|店长|对方|他|她|他们|评委)(?:却|曾|总)?(?:说|认为|断言|觉得|问)"
    answer = re.sub(report + r"[，,：:][^，,。！？!?；;\n]*", "。", answer)
    result = []
    for part in pieces(answer):
        for segment in re.split(r"但(?:是)?|可是|不过|其实我", part):
            segment = segment.strip()
            if not segment or re.search(report, segment):
                continue
            result.append(segment)
    return result


def first(parts, pattern):
    return next((part for part in parts if re.search(pattern, part)), "")


def unclear(answer, action):
    quote = max(pieces(answer), key=len)
    return reading("unclear", quote, "这句可以留作对照。我们先看它具体说到了哪一步。", action)


LIMIT_CAUSE = (r"(?:不能|无法|不足以|不够|还不能|并非|未能|并不能|不能据此|并不足以|不一定|未必|不代表|不赞同|不认同|不认为|不同意|不知道|"
               r"不等于|没有证据|不能排除|还不清楚|说不准|尚不能|还不能排除|不能确定)"
               r".{0,18}(?:说明|证明|断定|确定|认定|推断|是|导致|造成|带来|引起|归因|因果|有关|影响)|"
               r"(?:原因|因果).{0,8}(?:不清楚|不明|未定|待查|不能确定)|"
               r"(?:分不出|分不清|分不开|还不能分开|不能仅凭).{0,22}(?:作用|原因|影响|效果)|"
               r"(?:只能|仅能).{0,8}(?:看出|说|看到).{0,12}(?:相关|同时|一起|同步)")
CAUSE = r"导致|造成|引起|带来(?:了|增长|变化|增加|提升|下降)|归功于|归因于|多亏|才是.{0,8}原因|(?:就是|全是|肯定是|一定是|正是|是因为).{1,20}(?:的功劳|的效果|起了作用|所致|的原因|带来的|造成的|导致的)|(?:就是|肯定是|一定是).{0,15}(?:让|使).{0,20}(?:变多|增加|上升|下降|提高|减少|涨)|(?:所以|说明|证明).{0,16}(?:起了作用|奏效|有效|管用)"
TENTATIVE = r"可能|或许|也许|猜测|怀疑|不排除|假如|如果|是否|是不是|有没有|能否|会不会|未必|不一定"
OBSERVATION = r"(?:都|一起|同步|同时|一同|也)(?:在|有|出现|有所|明显)?(?:上升|下降|增加|增长|变多|变少|提高|变长|涨|升|减少)|同时出现|常一起出现|同期|正好赶上|碰巧|只(?:是|能说).{0,10}相关"

# These pairs distinguish two actual exposures in the classroom cases. Simply saying
# “可能” or “还有其他因素” leaves the alternative unspecified.
SECOND_EXPOSURES = (
    (r"邮件|宣传", r"入口|主页(?:的)?位置|首页改版"),
    (r"促销|折扣|优惠", r"天气|晴天|天晴|开学"),
    (r"短信|还书提醒", r"窗口|延长开放"),
    (r"报名方式|线上报名", r"年龄|岁"),
    (r"晚自习", r"作业量|作业多|作业较多"),
    (r"讨论", r"熟悉的题|换题"),
    (r"会议|例会", r"自动分派"),
    (r"学习时间|学得久", r"补课"),
    (r"复习办法", r"卷子不同|多复习"),
)


def causal(answer, parts, prompt):
    action = "重讲时，点出还可能影响这个结果的一项具体变化。"
    definite = next((p for p in parts if re.search(CAUSE, p) and not re.search(
        f"{LIMIT_CAUSE}|{TENTATIVE}|(?:不|未)(?:会|曾|能|足以)?(?:导致|造成|带来|引起)|(?:不是|并非).{{0,16}}(?:导致|造成|带来)", p)), "")
    limits = first(parts, LIMIT_CAUSE)
    contrast = r"没(?:有)?收到|未收到|没(?:有)?发|未发|不发|不促销|没促销|不做促销|没换|未换|未贴|没贴|有无|发与不发|保持(?:现有|原来)|不改|两种报名方式"
    comparison = first(parts, rf"(?:比较|对比|对照|分别看|比一比|再看).{{0,32}}(?:{contrast})|(?:{contrast}).{{0,32}}(?:比较|对比|对照)")
    if not comparison and first(parts, r"随机分|比较两组|分成两组|最后比"):
        comparison = first(parts, contrast)
    if comparison and not re.search(r"(?:不能|无法|没有|没法)(?:进行)?(?:比较|对比|对照)", comparison):
        return reading("demonstrated", comparison, "你说出了要拿哪些情形作比较，听众能听出怎样进一步检查原因。", "重讲时，只补一句这个比较需要保持什么条件相近。")
    if definite:
        return reading("gap", definite, "这句把变化归给了一个原因。听众还需要知道，怎样把它和同期的变化分开。", action)
    for main, other in SECOND_EXPOSURES:
        if not re.search(main, prompt) or not re.search(other, prompt):
            continue
        alternative = next((p for p in parts if re.search(other, p)
                            and re.search(r"(?:可能|也许|或许|也会|也能|也影响|也让|也带来|也有).{0,20}(?:吸引|方便|影响|增加|变多|上升|访问|客流|人数|人来|人出门|找到|进店|带来|有作用|还书|起作用|难按时交|新增报名)|(?:原因|另一种解释|另一个因素).{0,12}(?:入口|天气|晴天|开学|窗口)", p)
                            and not re.search(r"不可能|不会|没有影响|不影响", p)), "")
        if not alternative:
            for index, part in enumerate(parts[:-1]):
                if (re.search(other, part) and re.search(r"改|换|调整|开学|放晴|多|延长|上限", part)
                        and re.match(r"(?:这|它|也|这也)?(?:可能|或许|也许)(?:让|影响|使|带来|增加|吸引)", parts[index + 1])):
                    start = answer.find(part)
                    end = answer.find(parts[index + 1], start + len(part)) + len(parts[index + 1])
                    if 0 < end - start <= 120:
                        alternative = answer[start:end]
                    break
        if not alternative and (limits or re.search(r"还不能.{0,16}确认原因|不能只归|没法确定|分不出", answer)):
            alternative = next((p for p in parts if re.search(other, p) and re.search(
                r"也变了|也改了|改了|改动|调整|移到|换了|延长|赶上|碰上|恰好|又是晴天", p)), "")
        if alternative:
            return reading("demonstrated", alternative, "这里给了另一个具体的可能原因。听众可以把两种解释放在一起检验。", "重讲时，说出哪两种情况放在一起比，能区分这两个解释。")
    alternative = first(parts, r"(?:也可能是|另一种可能是|还有一种可能是|也可能因为|也许还因为)(?!其他|别的|别的一些|某些|另外|这样|这个|那个).{2,25}(?:增加|减少|改变|调整|改了|换了|变了|搬了|变多|变少|提前|延后|推迟|开学|更新)")
    if alternative:
        return reading("demonstrated", alternative, "你提出了一项具体的替代解释，这项猜想还可以再查。", "重讲时，只说一项能把两种解释分开的观察。")
    denial = first(parts, r"(?:不可能是|绝不是|肯定不是|不是).{0,18}(?:造成|带来|导致|引起)")
    if denial and not limits:
        return reading("gap", denial, "这句把一个原因排除了。现有观察是否足以排除它，还得说清。", action)
    if limits:
        return reading("bounded", limits, "你明确收住了因果结论。听众知道哪些话现在还说不准。", action)
    observed = first(parts, OBSERVATION)
    if observed:
        return reading("bounded", observed, "你说出了同时出现的现象，这一步能支持对变化的描述。", action)
    tentative = next((p for p in parts if re.search(TENTATIVE, p) and re.search(CAUSE, p)), "")
    if tentative:
        return reading("partial", tentative, "你把这个原因说成了猜想，接下来可以让听众知道还有哪种解释值得查。", action)
    return unclear(answer, "重讲时，先只说你从记录里直接看见了什么。")


GROUP = r"(?:全(?:市|校|班|公司|体|部)|所有|每(?:个|家|位|所)|任何|人人|大家都|全都)"
SCOPE_LIMIT = (r"(?:不能|不该|不宜|不足以|不代表|不等于|未必|未能|无法|并非|不是|不一定|难以|没法|不敢|不清楚|尚待).{0,22}"
               r"(?:全|所有|每|任何|大家|推广|外推|代表|推及|其他|其它|别的|夜间|晚上)|"
               r"(?:其他|其它|别的|其余|全市|全校|所有|夜间|晚上).{1,20}(?:不知道|说不准|未调查|不清楚|还没问|未必|不一定|没有数据)")


def scope(answer, parts, prompt):
    action = "请重讲结论，把它限定在实际观察或回答过的人、地点或时段里。"
    limit = first(parts, SCOPE_LIMIT)
    broad = next((p for p in parts if re.search(GROUP, p)
                  and re.search(r"(?:都|一定|肯定|必然|一律).{0,10}(?:适|有|能|会|应|喜|好|支|满|缩|变|赞|同|需要|可|受|推)|(?:可以|足以|应该|能|适合|代表|反映).{0,12}(?:全市|全校|所有|每家)|(?:全市|全校|所有).{1,16}(?:喜欢|满意|适用|支持|一样|有效|缩短|更快)", p)
                  and not re.search(f"{SCOPE_LIMIT}|{TENTATIVE}|(?:还要|先问|想知道|再问|调查|问问|去问).{{0,12}}{GROUP}|(?:受访|参与|来访|到场|回收|被问|这[三两五几]|填卡|填表).{{0,8}}(?:都|所有)|所有(?:受访|参与|到场|回收|填卡|答卷)", p)), "")
    if broad:
        return reading("gap", broad, "这句话把结果推到了更大的人群或范围，却没有交代他们和这次样本哪里相似。", action)
    sample = first(parts, r"(?:这|那|本次|此次|当天|受访|参加|到场|填卡|回收|只(?:问|看|调查|观察|收|能|是)|就这).{0,16}(?:家|位|所|张|份|人|午间|下午|时段|午休|纸质|样本|访客|常客|到访者|参与者)|同一区域|只在.{1,12}(?:试|调查|观察)")
    if sample:
        return reading("demonstrated", sample, "你点出了样本来自哪里，听众有了一条具体的适用边界。", "重讲时，说出若要推广还得听到哪类人的情况。")
    if limit:
        return reading("bounded", limit, "你明确给推广划了界。哪些人或地点真正进了样本，还可以说具体。", action)
    return unclear(answer, action)


def definition(answer, parts, prompt):
    action = "请重讲这一定义，说出遇到具体情形时，你会看哪条可观察的差别来判断。"
    if re.search(r"效率|评价标准|比较两种", prompt):
        unit = first(parts, r"(?:每(?:一|个)?(?:分钟|小时|单位时间)|单位(?:时间|成本)(?:内)?).{0,16}(?:答对|做对|解对|做完|完成|解出|答出)|(?:答对|做对|完成).{0,10}(?:除以|除|跟.{0,6}时间比)")
        if unit:
            return reading("demonstrated", unit, "你把比较用的单位和产出放在了一起，听者可以按同一个口径比较两种办法。", "请按你选的口径重讲一句，说清它能回答哪个问题。")
    if re.search(r"概率|抽中", prompt):
        fraction = first(parts, r"(?:机会|概率|可能性|抽中).{0,15}(?:[一二三四五六七八九十百零点\d]+分之[一二三四五六七八九十百零点\d]+|\d+\s*/\s*\d+|\d+[%％])")
        equal = first(parts, r"(?:机会|可能性|概率).{0,8}(?:一样|相同|相等|均等)|等可能")
        if fraction and equal:
            return reading("demonstrated", fraction, "你在各结果机会相同的条件下，用份数说明了抽中的机会。听者可以回到卡的总数和目标数核对。", "请用同一副卡重讲一句，解释一次抽中的结果能说明什么。")
    conditional = first(parts, r"(?:还得|还需|还要|仍要|还取决于|也得).{0,10}(?:名额|有效证件|出示证件|身份证|空位|额满)")
    if conditional and re.search(r"名额|证件|必须|才能", prompt):
        return reading("demonstrated", conditional, "你说出了办完前一步后仍要检查的另一项条件，听者能据此判断能否继续。", "请重讲一个办完前一步、仍需等一等的情况。")
    boundary = first(parts, r"(?:按|依据|取决于|看的是|就看|关键是|要看|看).{0,22}(?:能否|是否|能不能|是不是).{0,8}(?:进得去|进场|看清|读清|够到|参加|借|归还|使用|共用|走同一)|(?:根据|看谁|按各自的).{0,8}(?:需要|视力|身高|需求)|(?:需要|低视力|看不清|够不到|行动不便|坐轮椅|上不去).{0,20}(?:先|优先|分到|拿到|领|用|进门|参加|给|留)|(?:优先|留给|分给|给).{0,14}(?:低视力|需要放大|看不清|够不到|需要调节)|(?:都能|也能|能不能|能否).{0,8}(?:看清|读清|看见|进场|进门|报名|参加|够到)|(?:得|须|必须|能|要).{0,7}借(?:出|走).{0,10}(?:还|归还)")
    if boundary and not re.search(r"(?:不用|不必|无需|不想|不需要|不会|别)(?:再)?看", boundary):
        return reading("demonstrated", boundary, "你给出了一条能用于实际分辨的条件。听众可以拿另一个例子试它的边界。", "请重讲一个只改变这项条件的情形，说出你的判断会怎样。")
    circular = next((p for p in parts if re.search(r"([\u4e00-\u9fff]{2,6})(?:就是|是指|指的是|意味着)(?:真正的|很|更|要|很有)?\1(?:的意思|地|对待|处理|分配)?$", p)
                     or re.search(r"公平(?:就)?是(?:指|要|做到|讲究)?(?:公平|公正|合理|不偏不倚|一视同仁)(?:公平|合理|公正|地(?:对待|分配|办事))?[的地]?$", p)), "")
    if circular:
        return reading("gap", circular, "解释绕回了原词或近义词。碰到两个很像的例子，听众还是缺一条分辨办法。", action)
    return unclear(answer, action)


def evidence(answer, parts, prompt):
    action = "重讲时，只补一条听众能回到记录、现场或当事人那里核对的具体依据。"
    vague = first(parts, r"更好|更有效|优化一下|尽快|推进一下|问题不大|没什么问题|肯定没问题|差不多|挺好|有问题|有帮助|应该改进")
    sourced = next((p for p in parts if re.search(
        r"(?:记录|登记表|回收表|签到表|名单|进货单|仓储单|门禁|工单|台账|屏幕|到港单|出入库单|仓单|原文|引文).{0,9}(?:显示|记着|写着|列了|写的|记的|列出|标着|上有|是|上记|只有).{2,}|"
        r"(?:装卸工|船长|仓管|志愿者|值班员|负责人|司机|两位同事|一位同学|有人|一人|一位|另一位)(?:回忆|记得|说|看到|提到).{3,}|"
        r"(?:我|由我|我负责|我做的是|我接手后做的是|我只)(?:先|逐一|逐个)?(?:比对|核对|逐位确认|复核).{0,8}(?:名单|签到表|人数|登记表|名字)|"
        r"(?:核对|查过|查了|发现|看见|看到|查到).{0,22}(?:重复|没到|缺|坏|迟到|不同|不一致|未到|只剩|打不开)|"
        r"(?:有|其中|还缺|还差|尚有|还剩|只有|已核对|核对了|收到|确认了)[零一二三四五六七八九十两百\d]+(?:份|张|位|次|人|项|个|小时)|"
        r"[零一二三四五六七八九十两百\d]+(?:份|张|位|次|项|个).{0,8}(?:没收到|缺|不一致|未核|未到|被退回|已核对)", p)
        and not re.search(r"(?:如果|假如|要是|可能|不确定|不清楚|没有|没有证据|不能证明|没查到|不知|没看到|是否).{0,26}(?:记录|表|发现|看到|写|显示|有|缺|收到|核对|重复|次)", p)), "")
    if sourced:
        return reading("demonstrated", sourced, "你交代了一条具体、可回头核对的线索，听众可以据此检查你的判断。", "重讲时，把这项依据究竟支持哪个判断接在它后面。")
    if vague:
        return reading("gap", vague, "这里说了你的判断，听众还找不到可以核对的具体情况。", action)
    return unclear(answer, action)


def vague_preference(answer):
    return bool(re.fullmatch(r".{0,26}[，,。](?:我)?(?:感觉|觉得|因为|反正|就是|我认为|它|这个|这样|会|比较|更|很|好|棒|方便|不错|合适|喜欢|最|了|的|[，,。\s])+", answer))


def choice(answer, parts, prompt):
    action = "请重讲推荐的这一句，说出这次选方案最看重的一个具体标准。"
    parts = [p for p in parts if not re.search(
        r"(?:不必|不用|无需|没必要|不知道|不想|不该|不能)(?:再)?(?:考虑|看|选|推荐)|还没决定", p)]
    decision = first(parts, r"(?:我|我们|建议|决定|暂时|所以)?(?:先选|更愿意选|选用|优先(?:买|用|做|选)|选择?|推荐|宁可|宁愿|我会买|我会用|建议(?:用|买|租)|就先考虑|咱们先商量).{1,}")
    criterion = first(parts, r"(?:优先考虑|优先看|先看|最看重|更看重|取决于|以|考虑到|看哪|要看|主要看).{0,18}(?:复用|重复用|反复用|用几次|使用频率|能用多久|预算|成本|安全|时间|讨论|讨论课|投影|展示|看清)|"
                              r"(?:可以|还能|能|便于|方便|需要|要).{0,8}(?:复用|重复使用|反复用|重复用|再用|讨论|展示|看清|照亮)|"
                              r"(?:下(?:一季|季度|次)|以后|今后|后面).{0,14}(?:还|再|能用)|(?:经常|多数|大多|更多|每次).{0,10}(?:讨论|投影|展示)|"
                              r"(?:更省钱|更省时|成本更低|照明更急|安全优先)|(?:讲解演示|讨论|展示|投影|演示)(?:课)?多就|(?:最要紧|最紧急|最重要).{0,18}(?:站位|走位|安静|休息|避雨)|(?:两家都想|都想赶在).{0,16}(?:雨|睡觉|安静)|(?:上午|午前|晚上).{0,8}(?:轮流|轮着)")
    cost = first(parts, r"(?:放弃|顾不上|暂缓|推迟|牺牲|就得少|先不(?:买|做|租|添)|就不能|就没法|只能放下).{2,}|(?:就|只好|只能).{1,12}(?:留到下次|等下次|晚一点)|(?:会|还是|仍然|仍会)(?:偏暗|看不清|不够亮)")
    if not criterion and decision:
        criterion = first(parts, r"(?:目标是|这周更想|最想|最想要|希望尽量|最在意|更重要的是).{2,25}|(?:只看|只考虑).{1,16}(?:前能结束|能在.{1,9}前|预算内)|(?:能让|能给)[零一二三四五六七八九十两百\d]+(?:位|人|组).{0,8}(?:参加|发言|上台)|(?:为了|因为).{2,20}(?:没时间|少花|节省|都能参加|练习|记录|复用)")
    if decision and (criterion or cost):
        anchor = cost or criterion
        if cost:
            return reading("demonstrated", anchor, "你说出了选这一项会放下什么，听众可以讨论这笔代价值不值得。", "重讲时，只说哪项条件一变，你会改选另一项。")
        return reading("bounded", anchor, "你给了听众一项能用来比较选择的标准。", "重讲时，只补一句照这条标准选择会暂时放下什么。")
    if criterion and not decision:
        return reading("bounded", criterion, "你指出了一项比较标准，听众可以据此衡量两个方案。", "请按这条标准重讲一次，说出在什么条件下会倾向其中一个方案。")
    if decision and (vague_preference(answer) or (len(parts) == 1 and len(decision) <= 10)):
        return reading("gap", decision, "我听到了你倾向的方案，还听不出你拿什么标准比较两项选择。", action)
    return unclear(answer, action)


def action(answer, parts, prompt):
    request = "请重讲给对方听的那一句，说清你打算做、或希望对方做的一件具体事。"
    boundary = first(parts, r"(?:我|我今晚|今晚|今天|这次).{0,12}(?:不能|没法|无法|赶不上|腾不开|做不了|来不了|没空).{0,12}(?:替|代|整理|交|上线|加班|去|到|帮)|(?:这份|这项).{0,10}(?:本人|亲自).{0,5}(?:交|领)")
    if boundary:
        return reading("bounded", boundary, "你把自己能答应到哪一步说清了，对方可以据此另作安排。", "请把这句重讲得短一点，保留那条承诺边界。")
    actor = r"(?:我(?:们|来|会|可以|能|负责|先)?|咱们|请(?:你|您|大家)?|麻烦(?:你|您)?|能不能|能帮我|欢迎|你来|你负责)"
    move = r"(?:核对|核实|联系|查|问|确认|申请|批准|安排|调拨|调集|派|借|预留|通知|告诉|摆|送|取|整理|代交|交回|倒|浇|移到|去|等到|带|留言|打在|发到|决定|定下|签|提醒|找|开录|分拣|分工|买|付|打印|检测)"
    concrete = next((part for part in parts if re.search(actor + r".{0,20}" + move + r".{1,}", part)
                     and not re.search(r"不知道|没想好|不确定|还不清楚|说不准|别问", part)
                     and topic_overlap(part, prompt)), "")
    if concrete:
        return reading("demonstrated", concrete, "听者能从这里找到一项具体行动，也听得出你在向谁提议或自己打算做什么。", "重讲时，把对方最该听到的这项行动放在句首。")
    vague = first(parts, r"尽快处理|想办法|解决一下|抓紧一点|有人管|看着办|再说吧|帮帮忙|处理一下|安排一下")
    if vague:
        return reading("gap", vague, "听者知道你希望事情有进展，还听不出要马上动手做哪一件事。", request)
    return reading("unclear", max(pieces(answer), key=len), "先从这句听起，看看听者接下来能据此做什么。", request)


# The intermediate process must fit the apparatus or living thing in the question.
# Naming the endpoints, or adding “因为”, is insufficient.
MECHANISMS = (
    (r"根|叶|土", r"(?:根|根部).{0,8}(?:吸不到|吸不够|吸的水少|吸进|吸收|吸水)|"
                   r"(?:细胞|叶片里).{0,12}(?:饱满|鼓|瘪|缺水|水不够|失水|水少|撑不住)|"
                   r"(?:水少|缺水|没了水).{0,12}(?:撑不住|瘪|不饱满)|"
                   r"(?:装水|装了水|盛水).{0,12}(?:鼓|撑|挺)|(?:袋|细胞).{0,8}有水.{0,8}(?:鼓|撑|挺)"),
    (r"志愿者.{0,55}入口|场地图", r"(?:志愿者|带路的人).{0,12}(?:旧图|老图|过时的图)|(?:跟着|照着|按着).{0,5}(?:旧图|老地图)|(?:领|带).{0,10}(?:到|走进).{0,6}(?:旧|原来|以前).{0,5}(?:门|入口)"),
    (r"潮|闸门|田里", r"(?:海水|河水|水).{0,10}(?:往|向|流进|倒灌|灌进).{0,6}(?:田里|田地|农田|低处|低的)|(?:海水|外(?:面|侧)的水|外面的水位).{0,12}(?:高过|比.{0,8}高)"),
    (r"电池|手电筒", r"(?:电池|电池的一端).{0,12}(?:碰不到|离开|不再贴|接触不到|贴不紧)|"
                     r"(?:电流|电).{0,6}(?:过不去|送不到|通不过|断了)"),
    (r"海绵|纸巾", r"(?:水.{0,12}(?:沿着|流进|进入|钻进|走进)|孔.{0,10}(?:进了水|把水吸)|沿着.{0,10}(?:孔|缝).{0,6}(?:走|流|爬))"),
    (r"木桩|软带", r"(?:带|木桩).{0,8}(?:拉住|托住|撑住|拉紧|扶住)"),
    (r"立杆|模型", r"(?:杆|柱).{0,12}(?:顶住|撑住|托住|分担|承受)"),
)


def mechanism(answer, parts, prompt):
    action = "请重讲中间那一步，让听的人知道哪样东西怎样变了，才会有最后的结果。"
    for context, relation in MECHANISMS:
        if re.search(context, prompt):
            middle = first(parts, relation)
            if middle and not re.search(r"不可能|并非|不是因为|胡说|不认为", middle):
                return reading("demonstrated", middle, "你把一个看得见或能想象的中间变化说了出来，听者可以顺着它继续理解结果。", "请只重讲这一小步，把它接到最后看到的结果上。")
    ends = first(parts, r"(?:土干|土变干|缺水).{0,10}(?:叶|蔫|垂)|(?:摔|弹簧松).{0,12}灯.{0,4}灭|因为.{0,12}(?:所以|才).{1,8}")
    if ends:
        return reading("gap", ends, "这句把开头和结果连在了一起，中间的变化还可以讲给听者听。", action)
    return reading("unclear", max(pieces(answer), key=len), "可以从这句往下接，看看其中哪一步把事情带向了结果。", action)


def narrative(answer, parts, prompt):
    action = "请只重讲那个让事情发生变化的瞬间，让听众能想象当时发生了什么。"
    event = r"(?:离港|离开|送到|送信|借来|借给|追到|赶上|赶到|交给|交了|追上|破了|下(?:起了?|了)?雨|搬到|移到|移进|开场|松动|修好|修补|断了|掉了|打电话|约上|按响|照见|点亮|接回|碰到|传来|发现.{0,8}磨损|叫醒|一起更换|换了.{0,5}缆绳|没被冲走|进水|抬到|没被泡)"
    events = [part for part in parts if re.search(event, part) and topic_overlap(part, prompt)]
    if len(events) >= 2:
        return reading("demonstrated", events[1], f"前面有「{events[0]}」，这里又接上一个具体变化。听众可以跟着这两步把事情复述出来。", "请重讲这两步之间怎样接上，只留下对结局有用的那一处变化。")
    if events:
        return reading("bounded", events[0], "这一句让听众有了一个具体画面。还可以留意这个细节在故事后面有什么用。", action)
    summary = first(parts, r"(?:最后|结果|反正|总之).{0,12}(?:成功|解决|完成|顺利|很感人|很好|结束)|故事很.{0,5}(?:有趣|曲折|好听)")
    if summary:
        return reading("gap", summary, "你概括了这件事，听众还需要听到故事里的哪件事让局面变了。", action)
    return reading("unclear", max(pieces(answer), key=len), "可以把这一句单独读给听者，听听眼前的画面怎样连向后面的事。", action)


def listening(answer, parts, prompt):
    action = "请重讲开头，接住对方刚提的一件事，给对方一个容易回应的话头。"
    dismissive = first(parts, r"^(?:你(?:就是|怎么这么)|别(?:多心|矫情|抱怨|想太多)|想开点|这有什么好抱怨)")
    if dismissive:
        return reading("gap", dismissive, "这句先给了对方一个判断或劝告。对方最需要你听见的那件事，还可以先接一句。", action)
    utterances = [m.group().strip() for m in re.finditer(r"[^。！？!?；;\n]+[。！？!?；;]?", answer)]
    echoed = [line for line in utterances if len(line) <= 120 and topic_overlap(line, prompt)]
    invitation = first(echoed, r"(?:吗|呢|对不对|是不是|愿不愿|什么|怎么样|怎么理解|方便聊|想聊|你觉得|对吗)[？?]?$|[？?]$")
    if invitation:
        return reading("demonstrated", invitation, "这里接住了题里的话，也给了对方回应或纠正的机会。", "请把这句说得再短一点，保留对方最容易接的话头。")
    if echoed:
        return reading("bounded", echoed[0], "你引回了这次谈话里的一件具体事，对方能顺着它接话。", "请重讲这句，把话停在对方方便补充或纠正的地方。")
    quote = max(pieces(answer), key=len)
    return reading("unclear", quote, "把这一句放回刚才的谈话里，可以听听对方下一句有什么话好接。", action)


ANALYSE = {
    "causal": causal, "scope": scope, "definition": definition, "evidence": evidence,
    "choice": choice, "listening": listening, "action": action,
    "mechanism": mechanism, "narrative": narrative,
}
FRAMES = {
    "action": "可从“这件事我来……”或“麻烦你……”里选一个开口。",
    "mechanism": "可从“这时，里面的……就……”开口。",
    "narrative": "可从“直到那时……”开口。",
    "listening": "可从“你刚才提到……”开口。",
    "causal": "可从“目前看到的是……”开口。",
    "scope": "可从“就这次观察到的……”开口。",
    "definition": "可从“我会看……能不能……”开口。",
    "evidence": "可从“能核对的一点是……”开口。",
    "choice": "可从“这次我更看重……”开口。",
}


def topic_overlap(answer, prompt):
    # A shared content fragment is a cue to the topic, never evidence of a good answer.
    boilerplate = r"你会怎样|会如何|怎么|怎样|如何|能否|是否|如果|因为|所以|可能|应该|这次|这项|这个|那个|一项|一个|一种|情况|有人|可以|不能|说明|你会|我们|判断|这句|回应|选择|问题|两种|方案|影响|变化|一样|考虑|先说|回答|建议|适合|同时|出现|增加|数据|结论|大家|同样"
    pieces = re.split(boilerplate + r"|[^\w]", prompt)
    return any(run[i:i + 2] in answer for run in pieces for i in range(len(run) - 1))


def analyse(exercise, lesson, answer, *, initial=False):
    if initial and exercise.scene.get("id") == "W05":
        directions = max(pieces(answer), key=len)
        return reading("explore", directions, "这是你在探索阶段说出的一段想法。现在把备选方向放在一起看。",
                       "请依据团队眼下最重要的一条标准，重讲你会先试哪个方向。")

    if exercise.stage == "transfer":
        prompt = exercise.shown_transfer_prompt
        if not topic_overlap(answer, prompt):
            quote = max(pieces(answer), key=len)
            return reading("unclear", quote, "单看这句，我还不能确认它怎样回应这道新题的具体情形。", "")
    elif exercise.word_prompt:
        prompt = exercise.word_prompt
    else:
        prompt = exercise.scene.get("setting", "") + exercise.scene.get("opening", "")
    # A witness's words are admissible as an attributed account, never as the speaker's causal claim.
    parts = pieces(answer) if lesson.objective == "evidence" else asserted_parts(answer)
    parts = [part for part in parts if len(part) <= 120]
    if lesson.objective not in ANALYSE:
        anchored = next((p for p in parts if topic_overlap(p, prompt)), "")
        return reading("unassessed", anchored or max(pieces(answer), key=len),
                       f"可以拿这句对照本轮要求。{lesson.criterion}", "")
    return ANALYSE[lesson.objective](answer, parts, prompt)


def teacher_voice(exercise, quote):
    name = exercise.teacher["name"]
    role = {"lin": "我听你说", "shen": "我们细看这一处", "qiao": "换我在现场，会先听这句", "zhou": "看这句"}
    opening = role.get(exercise.teacher["id"], "我听到")
    # A quote that already ends a sentence needs no second full stop after 」.
    return f"{name}：{opening}「{quote}」" + ("" if quote.endswith(("。", "！", "？", "!", "?")) else "。")


def comparison(old, new, identical):
    if identical:
        return "两版文字相同。" + new.observation
    if new.kind == "unassessed":
        return "原话可以这样对照。" + new.observation
    if new.kind == "unclear":
        return "两版措辞有变化。只看新版，还缺少据以确认这处修补的原话。"
    if new.kind == "gap":
        return ("这个缺口还在。" if old.kind == "gap" else "要检查新版自己的说法。") + new.observation
    if new.kind == old.kind:
        return "两版在这一步上的处理相近。" + new.observation
    if old.kind == "gap" and new.kind == "partial":
        return "这处只改了一半。" + new.observation
    if old.kind == "gap":
        return "这次改动落到了原先的缺口上。" + new.observation
    return new.observation


def coach_logic(exercise, lesson):
    if lesson is None:
        return None
    if exercise.stage == "first" and lesson.objective not in ANALYSE:
        return None
    result = analyse(exercise, lesson, exercise.answer, initial=exercise.stage == "first")
    quote = result.quote
    voice = teacher_voice(exercise, quote)
    if exercise.stage == "first":
        step = result.revision
        if exercise.scene.get("retry_task"):
            step = exercise.scene["retry_task"]
        if exercise.mode == "guided" or (exercise.mode == "adaptive" and result.kind in ("gap", "unclear") and len(exercise.answer) < 18):
            step += FRAMES[lesson.objective]
        return {"quote": quote, "feedback": voice + result.observation, "next": step, "verdict": result.kind}
    if exercise.stage == "retry":
        prior = exercise.history[0]["answer"]
        original = analyse(exercise, lesson, prior, initial=True)
        feedback = f"{exercise.teacher['name']}：第一遍你说「{original.quote}」，这一遍改成了「{quote}」。"
        feedback += comparison(original, result, prior == exercise.answer)
        return {"quote": quote, "feedback": feedback, "next": exercise.transfer_prompt, "verdict": result.kind}

    feedback = voice + result.observation
    if exercise.shown_transfer_prompt == lesson.transfer_prompt and lesson.transfer_example:
        detail = {
            "causal": "对照一下：两段话各自有没有说出另一个可能的原因，又打算怎么分清。",
            "scope": "对照一下：两段话的结论各自说到了哪些人、哪段时间，有没有说过头。",
            "definition": "对照一下：拿同一个例子去套，两段话各自给出的标准用不用得上。",
            "evidence": "对照一下：两段话里，每个说法是谁说的、从哪来的，对方能不能去核实。",
            "choice": "对照一下：两段话各自最看重什么，又说没说清放弃了什么。",
            "action": "对照一下：听完两段话，对方各自知不知道接下来谁做什么、什么时候做。",
            "mechanism": "对照一下：两段话中间的每一步有没有讲到，对方能不能顺着讲到结果。",
            "narrative": "对照一下：两种讲法各留下了哪个转折，听的人能不能顺着它明白结局。",
            "listening": "对照一下：两段话说完，对方各自好不好接下一句。",
        }.get(lesson.objective, lesson.criterion)
        feedback += f"\n\n参考说法（教练示范，不算你的成绩）\n{lesson.transfer_example}\n{detail}"
    else:
        # Older sessions may have a different transfer prompt. Reuse only the
        # learner's own line, including its qualifications, for a spoken opening.
        feedback += f"\n\n参考说法（教练示范，不算你的成绩）\n可以就从你自己的「{quote}」开口，把这个意思说给眼前的人听。"
    return {"quote": quote, "feedback": feedback, "next": "本轮完成。", "verdict": result.kind}
