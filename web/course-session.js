// Course plans and stored evidence use the same step descriptions as the learning UI.
export const DRAFT_KEY = 'yanjing.course.draft.v1'
export const JOURNAL_KEY = 'yanjing.course.journal.v1'
export const modes = {standard: '表达专项', evening: '晚间综合'}
const titles = {first: '首答', retry: '重讲', transfer: '迁移作答'}
const islandNames = [
  ['港务长·韩', '港务负责人'], ['学徒·小满', '小学徒'], ['档案员·乔', '档案员'],
  ['外乡人·阿索', '外地来访者'], ['渔夫·铁', '渔船船员'], ['织工·蓝', '织工'],
  ['学者·温', '研究者'], ['议员·石', '居民代表'], ['记录员·砚', '会议记录员'],
  ['灯塔岛', '灯塔所在地'], ['议事湾', '社区'], ['学舍岛', '学校'], ['齿轮岛', '工坊'],
  ['说书港', '故事会现场'], ['词坊岛', '语言工作室'], ['回声群岛', '海岛社区'],
]

export function present(value, story = true) {
  let text = String(value || '')
  if (!story) for (const [name, ordinary] of islandNames) text = text.replaceAll(name, ordinary)
  return text
}

export function getStored(storage, key, fallback) {
  try { return JSON.parse(storage.getItem(key)) ?? fallback }
  catch { return fallback }
}

export function courseProgress(records, every = 7) {
  const full = records.filter(item => item?.full).length
  return {full, due: (full + 1) % every === 0, untilReview: every - full % every - 1}
}

export function chooseReview(cards, records, preferredId) {
  const seen = new Set(records.flatMap(run => run?.exposures || []))
  const observed = records.flatMap(run => run?.entries || [])
    .filter(turn => ['first', 'baseline', 'review-old', 'review-new'].includes(turn.id))
  const first = cards.find(card => card.id === preferredId && observed.some(turn => turn.cardId === card.id))
    || cards.find(card => card.id === observed.at(-1)?.cardId)
    || cards.find(card => card.id === 'S07') || cards[0]
  const peers = cards.filter(card => card.id !== first.id && card.objective === first.objective)
    .sort((a,b) => Number(b.group === first.group) - Number(a.group === first.group))
  const second = peers.find(card => !seen.has(card.id) && ['S11', 'S48'].includes(card.id))
    || peers.find(card => !seen.has(card.id)) || peers[0]
  return {oldId:first.id, newId:second?.id, oldSeen:seen.has(first.id), newSeen:seen.has(second?.id)}
}

const writeStep = (id, title, instruction, extra = {}) => ({id, title, instruction, type:'write', ...extra})
const notice = (id, title, instruction, extra = {}) => ({id, title, instruction, type:'notice', ...extra})
const coach = stage => ({id:stage, title:titles[stage], type:'coach', stage})
const feedback = stage => ({id:stage + '-feedback', title:stage === 'transfer' ? '迁移复盘' : stage === 'retry' ? '对照两版原话' : '教练反馈', type:'feedback', stage})
const reflect = () => writeStep('reflect', '带走一个动作', '下一次遇到相似的听众，你想保留或检查自己的哪一个动作？')

function coachingSequence(stage) {
  const sequence = [coach(stage), feedback(stage)]
  if (stage === 'first') sequence.push(writeStep('clarify', '回应一个追问', '', {type:'probe'}))
  return sequence
}

function workSteps(workCard) {
  return [
    writeStep('work-plan', '把想法变成工作计划', workCard.task, {cardId:workCard.id, withCard:true}),
    writeStep('work-check', '让同事可以核查', '回看刚写的计划。选一个可能遗漏的依赖，写下谁在什么时候确认什么。'),
    writeStep('work-change', '处理一项新变化', workCard.variant || '临近交付时，你发现有一项前提还没确认。现在要怎样调整？'),
  ]
}

function scheduledWork(data, card, records) {
  if (card.id.startsWith('W')) return card
  const schedule = data.eveningSchedule || []
  const match = schedule.find(row => Object.values(row).some(text => String(text).includes(card.id)))
  const listed = Object.values(match || {}).join(' ').match(/W\d{2}/)?.[0]
  return data.cards.find(item => item.id === (listed || 'W01')) || card
}

export function buildSteps(data, config, records) {
  const card = data.cards.find(item => item.id === config.cardId)
  if (config.kind === 'game') {
    const game = data.games.find(item => item.id === config.gameId)
    return game.steps.map(step => ({...step, type:step.material ? 'read-game' : 'game'}))
  }
  if (config.kind === 'review') {
    return [
      writeStep('review-old', config.oldSeen ? '旧题独立作答' : '第一份独立样本', '', {type:'blind', cardId:config.oldId}),
      writeStep('review-new', '同组第二题', '', {type:'blind', cardId:config.newId}),
      notice('review-compare', '两份样本的证据', '', {type:'review-compare'}),
      reflect(),
    ]
  }
  if (config.kind === 'baseline') {
    return [...coachingSequence('first'), ...coachingSequence('retry'), ...coachingSequence('transfer'), reflect()]
  }
  const steps = []
  const schedule = data.plans[config.mode][String(config.minutes)]
  const work = scheduledWork(data, card, records)
  for (const unit of schedule) {
    switch (unit.id) {
      case 'recall': {
        const old = records.flatMap(run => run?.entries || []).find(turn => turn.id === 'first')
        const recallCard = data.cards.find(item => item.id === old?.cardId) || data.cards.find(item => item.id === data.first.cardId) || card
        steps.push(writeStep('baseline', old ? '不看旧稿，再讲一次' : '留一份起点样本', recallCard.task, {withCard:true, cardId:recallCard.id}))
        break
      }
      case 'retell':
      case 'input':
        steps.push(notice('read', '先读一遍材料', card.facts),
          writeStep('retell', '合上简报，复述给听众', '材料已收起。用自己的话说出对方需要记住的内容。'),
          notice('retell-check', '回到原文核对', card.facts))
        break
      case 'reason':
        steps.push(writeStep('reason', '梳理一个关键关系', '从材料中选一件确定的事，用自己的话说明它与你准备表达的重点有什么关系。', {withCard:true}))
        break
      case 'outline':
        steps.push(writeStep('outline', '只留提词', '自己写三到五个能帮你组织表达的关键词。', {withCard:true}))
        break
      case 'scene':
      case 'prepare':
        steps.push(notice('prepare', '准备开口', '看清听众和这次要完成的事情。准备好后，再按自己的方式说。', {withCard:true}))
        break
      case 'first':
      case 'retry':
      case 'transfer':
        steps.push(...coachingSequence(unit.id))
        if (unit.id === 'retry' && card.id === 'X10') steps.push(writeStep('interview-listener', '换一位听众', '现在面前是一位面试官。讲同一件事，让对方听懂你当时做了什么。'))
        if (unit.id === 'retry' && config.minutes === 120) {
          steps.push(writeStep('compress', '压缩给赶时间的听众', '先把刚才的说法缩成约一分钟，保留会改变结论的条件。'),
            writeStep('one-line', '只留一句话', '对方只能听最后一句。你希望带走什么？'))
        }
        break
      case 'break':
        steps.push(notice('break', '休息一下', '活动身体或离开屏幕。回到这里后再继续。'))
        break
      case 'work':
        steps.push(...workSteps(work))
        break
      case 'work-or-transfer':
        if (config.checkWork) steps.push(...workSteps(work))
        else steps.push(...coachingSequence('transfer'))
        break
      case 'reflect':
        steps.push(reflect())
        break
      default: break // The feedback budget is spent after the actual first submission.
    }
  }
  return steps
}

export function newRun(data, config, records) {
  const selected = config.kind === 'game' ? data.games.find(item => item.id === config.gameId) : data.cards.find(item => item.id === config.cardId)
  const title = config.kind === 'game' ? selected.title : config.kind === 'review' ? '双题复测' : selected.title
  return {version:1, uid:globalThis.crypto?.randomUUID?.() || String(Date.now()) + Math.random().toString(36).slice(2),
    config, title, steps:buildSteps(data, config, records), index:0, entries:[], exposures:[],
    help:{}, familiar:{}, story:Boolean(config.cardId?.startsWith('X')), draft:'', showingGameCheck:false}
}

export function submission(run, stage, answer, support, settings, cardId = run.config.cardId) {
  const history = stage === 'first' ? [] : run.entries.filter(entry => ['first', 'retry'].includes(entry.id))
    .map(entry => ({stage:entry.id, answer:entry.answer, feedback:entry.reply.feedback, next:entry.reply.next, support:entry.support}))
  return {sceneId:cardId, teacherId:run.config.teacherId || settings.teacherId, task:'scene', word:'场景表达',
    stage, provider:settings.provider || 'local', mode:settings.mode || 'adaptive', answer, support, history}
}

export function exposureLabel(entry) {
  if (entry.familiar === 'yes') return '本人确认已练过'
  if (entry.practiced) return '本机有作答记录'
  if (entry.familiar === 'no') return '本人确认初次接触'
  return '本机未见记录，既往接触未知'
}

export function hintFor(level, criterion, stage) {
  if (level === 1) return stage === 'transfer' ? '此刻的听众听完，最需要明白哪一件事？' : (criterion || '这位听众最需要明白哪一件事？')
  if (level === 2) return '三个词位由你填：听众关心什么／你能确定什么／你希望对方怎样回应。'
  return stage === 'transfer' ? '可以从「放到这次的情况，我最想让你知道……」开口，再用自己的话接下去。'
    : '可以从「我听到……」或「眼下我能确定的是……」开口，后面的内容由你决定。'
}

export function sampleLabel(entry) {
  const help = entry.level ? 'H' + entry.level + ' 提示后' : 'H0 无额外提示'
  if (entry.id === 'retry') return '反馈后重讲 · ' + help
  if (entry.id === 'first' && entry.prepared) return '梳理材料后首讲 · ' + help
  if (entry.id === 'first' && entry.repeated) return '同一材料再讲 · ' + help
  return help
}

export function savedSummary(run) {
  const core = new Set(run.entries.map(entry => entry.id))
  const done = run.index >= run.steps.length
  const loop = done && core.has('first') && core.has('retry')
  const review = done && run.config.kind === 'review' && core.has('review-old') && core.has('review-new')
  const full = done && ((run.config.kind === 'course' && run.config.minutes === 120 && loop && core.has('transfer')
    && (run.config.mode !== 'evening' || core.has('work-plan') && core.has('work-check') && core.has('work-change')))
    || review && run.config.due && run.config.oldSeen && !run.config.newSeen
      && run.entries.filter(entry => entry.id.startsWith('review-')).every(entry => !entry.level && (entry.id !== 'review-new' || entry.familiar !== 'yes')))
  return {uid:run.uid, title:run.title, config:run.config, entries:run.entries, exposures:run.exposures, gameSelf:run.gameSelf,
    game:run.config.kind === 'game', full, loop, review, done, savedAt:new Date().toISOString()}
}

export function echoOf(answer) {
  const original = String(answer || '').trim()
  const line = original.match(/^[^。！？\n]{1,45}/)?.[0] || original.slice(0,45)
  const pronoun = line.match(/^(这个|那个|这件事|那件事|他们|它们)/)?.[1]
  if (pronoun) return '我听到你说「' + pronoun + '」，还拿不准你指的是谁或哪件事。'
  return '我先接住你这句「' + line + '」。这就是你最想让我带走的意思吗？'
}
