import {reviewMarkup, rulesMarkup, trajectoryMarkup, verdictPill} from './review.js'
import {withKey} from './keys.js'
import {
  DRAFT_KEY, JOURNAL_KEY, buildSteps, chooseReview, courseProgress, echoOf, exposureLabel,
  getStored, hintFor, modes, newRun, present, sampleLabel, savedSummary, submission,
} from './course-session.js'

const memoryDrafts = new Map()
const tabs = {learn:'课程训练', games:'认知快局', library:'方法手册', journal:'课程记录'}
const providerNames = {local:'本地模拟教练', openai:'OpenAI', anthropic:'Anthropic', gemini:'Gemini', deepseek:'DeepSeek', qwen:'通义千问', self:'离线自检'}
const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[ch]))
const option = (value, label, current) => '<option value="' + esc(value) + '"' + (String(value) === String(current) ? ' selected' : '') + '>' + esc(label) + '</option>'
const button = (action, label, primary = false) => '<button type="button" data-course-action="' + esc(action) + '" class="course-button' + (primary ? ' primary' : '') + '">' + esc(label) + '</button>'
const banner = (message, error = false) => message ? '<p class="course-status" role="' + (error ? 'alert' : 'status') + '">' + esc(message) + '</p>' : ''
const smallTag = label => '<span class="course-tag">' + esc(label) + '</span>'
const cardName = card => card.id + ' · ' + card.title

function assets() {
  if (document.querySelector('link[data-course-style]')) return
  const css = document.createElement('link')
  css.rel = 'stylesheet'
  css.href = '/course.css'
  css.dataset.courseStyle = ''
  document.head.append(css)
}

function storedDrafts() {
  const stored = getStored(sessionStorage, DRAFT_KEY, {})
  return (stored && typeof stored === 'object' && !Array.isArray(stored)) ? stored : {}
}

function journal() {
  const list = getStored(localStorage, JOURNAL_KEY, [])
  return Array.isArray(list) ? list.filter(entry => entry?.uid && Array.isArray(entry.entries)) : []
}

function forgetDraft(uid) {
  memoryDrafts.delete(uid)
  try {
    const drafts = storedDrafts()
    delete drafts[uid]
    if (Object.keys(drafts).length) sessionStorage.setItem(DRAFT_KEY, JSON.stringify(drafts))
    else sessionStorage.removeItem(DRAFT_KEY)
  } catch { /* A memory-only session still runs with browser storage disabled. */ }
}

function sourceArticle(resource, resources) {
  if (!resource) return ''
  const byName = new Map(resources.map(item => [item.path.split('/').pop(), item.id]))
  function inline(line) {
    return esc(line).replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, title, target) => {
        const id = byName.get(target.split('#')[0].split('/').pop())
        return id ? '<button class="course-crossref" data-resource="' + esc(id) + '" type="button">' + title + '</button>' : title
      })
  }
  const lines = resource.markdown.split('\n')
  let html = '', table = false, list = false
  for (const raw of lines) {
    const line = raw.trim()
    if (!line.startsWith('|') && table) { html += '</tbody></table></div>'; table = false }
    if (!/^[-*] /.test(line) && list) { html += '</ul>'; list = false }
    if (!line || line.startsWith('<!--') || line.startsWith('# ') || /^[-]{3,}$/.test(line)) continue
    if (line.startsWith('|')) {
      const cells = line.replace(/^\||\|$/g, '').split('|')
      if (cells.every(cell => /^[\s:-]+$/.test(cell))) continue
      const tag = table ? 'td' : 'th'
      if (!table) { html += '<div class="course-table"><table><tbody>'; table = true }
      html += '<tr>' + cells.map(cell => '<' + tag + '>' + inline(cell.trim()) + '</' + tag + '>').join('') + '</tr>'
    } else if (/^##+ /.test(line)) {
      html += '<h4>' + inline(line.replace(/^#+\s*/, '')) + '</h4>'
    } else if (/^[-*] /.test(line)) {
      if (!list) { html += '<ul>'; list = true }
      html += '<li>' + inline(line.slice(2)) + '</li>'
    } else {
      html += '<p>' + inline(line.replace(/^>\s*/, '')) + '</p>'
    }
  }
  if (list) html += '</ul>'
  if (table) html += '</tbody></table></div>'
  return html
}

export function openCourse({root, teachers, settings, icon}) {
  assets()
  let library, run = null, activeTab = 'learn', status = '', error = false
  let selectedMode = 'standard', minutes = 120, selectedGroup, selectedCard, resourceId = 'user-guide', checkWork = false
  let teacherId = settings.teacherId || teachers[0].id
  let closed = false, busy = false, request, manual = false
  const cards = new Map(), games = new Map()
  const current = () => run?.steps[run.index]
  const first = () => run?.entries.find(entry => entry.id === 'first')
  const byId = id => run.entries.find(entry => entry.id === id)
  const setStatus = (message = '', isError = false) => { status = message; error = isError }
  const cardFor = step => cards.get(step?.cardId || run?.config.cardId)
  const game = () => games.get(run.config.gameId)
  const section = (title, copy = '') => '<div class="course-section-heading"><h2>' + esc(title) + '</h2>' + (copy ? '<p>' + esc(copy) + '</p>' : '') + '</div>'
  const clearStatus = () => setStatus('')
  const resumed = item => item?.version === 1 && item.config && Array.isArray(item.steps) && Array.isArray(item.entries) && Number.isInteger(item.index) && item.index >= 0 && item.index <= item.steps.length
  function drafts() {
    const entries = new Map(Object.entries(storedDrafts()))
    for (const [uid, item] of memoryDrafts) entries.set(uid, item)
    return [...entries.values()].filter(resumed)
  }

  function libraryHome() {
    const resource = library.resources.find(item => item.id === resourceId) || library.resources[0]
    const categories = [...new Set(library.resources.map(item => item.category))]
    return section('方法手册', '按当前遇到的问题查一份原技能讲义，也可以记录自愿听众的反馈。') +
      '<div class="course-library-tools"><label>选择讲义<select data-course-select="resource">' +
      categories.map(category => '<optgroup label="' + esc(category) + '">' + library.resources.filter(item => item.category === category)
        .map(item => option(item.id, item.title, resource.id)).join('') + '</optgroup>').join('') +
      '</select></label><a class="course-inline-link" href="#notebook">听众反馈与训练手记&nbsp; ↗</a></div>' +
      '<article class="course-article"><h3>' + esc(resource.title) + '</h3>' + sourceArticle(resource, library.resources) + '</article>'
  }

  function gameHome() {
    const images = ['garden','archive','defense','bookstore','progress','coffee','market','neighbors','causality','teammate','storytelling','speech']
    return section('选一局练练', '选一个游戏，按步骤应答；自检只留在这局的记录里。') +
      '<div class="course-game-grid">' + library.games.map((g,i) => {
        const scene = catalogArt.get(images[i])
        return '<button class="course-game-card" data-game="' + esc(g.id) + '" type="button">' +
          (scene !== undefined ? '<img loading="lazy" alt="" src="/media/scenes/' + esc(scene) + '.webp">' : '') +
          '<div><small>' + esc(g.id) + ' · ' + (g.minutes ? esc(g.minutes) + ' 分钟' : '随首稿练习') + '</small><strong>' + esc(g.title) +
          '</strong><span>' + esc(g.focus) + '</span></div></button>'
      }).join('') + '</div>'
  }

  function ownRecords() {
    const records = journal()
    const savedDrafts = drafts()
    return section('课程记录') + draftPanel(savedDrafts) +
      (records.length ? '<div class="course-log">' + records.map(item => {
        const label = item.full ? '完整主课' : item.review ? '双题对照' : item.game ? '快局' : item.loop ? '表达闭环' : '阶段记录'
        return '<details><summary><span>' + esc(item.title) + '</span>' + smallTag(label) + '</summary>' + logEntries(item.entries) + '</details>'
      }).join('') + '</div>' : '<p class="course-muted">完成后选择保存，便可在这里对照自己的表达。</p>') +
      '<a class="course-inline-link" href="#notebook">听众反馈与训练手记&nbsp; ↗</a>'
  }

  function draftPanel(items = drafts()) {
    return items.map(item => '<div class="course-resume"><div><strong>接着练 · ' + esc(item.title) +
      '</strong><small>下一步是' + esc(item.steps[item.index]?.title || '本轮复盘') + '</small></div><button type="button" class="course-button" data-resume="' + esc(item.uid) + '">继续练习</button></div>').join('')
  }

  function weeklyPlan() {
    const list = selectedMode === 'evening' ? library.eveningWeeks : library.weeks
    const schedule = selectedMode === 'evening' ? library.eveningSchedule : library.schedule
    return '<details class="course-disclosure"><summary>十二个能力单元与前十四次题表</summary><div class="course-table"><table><thead><tr><th>单元</th><th>主练</th><th>观察依据</th></tr></thead><tbody>' +
      list.map(week => '<tr><td>' + esc(week.week) + '</td><td>' + esc(week.focus) + '</td><td>' + esc(week.evidence) + '</td></tr>').join('') +
      '</tbody></table></div><ol class="course-itinerary">' + (schedule || []).map(day => '<li>' + esc(day.topic) + (day.work ? ' · ' + esc(day.work) : '') +
        (day.cardIds?.length ? ' <button type="button" class="course-crossref" data-pick="' + esc(day.cardIds[0]) + '">选这题</button>' : '') + '</li>').join('') + '</ol></details>'
  }

  function plansHome() {
    const progress = courseProgress(journal(), library.review.every)
    const groupCards = library.cards.filter(card => card.group === selectedGroup)
    const card = cards.get(selectedCard)
    const plan = library.plans[selectedMode][String(minutes)]
    return draftPanel() + '<div class="course-hero"><div><small>首次训练 · S07</small><h2>把进展讲给负责人听</h2><p>明天下午要交 12 份材料。对方现在需要从你这里知道什么？</p>' +
      button('baseline', '做 90 秒基线', true) + '</div></div>' +
      '<div class="course-setup"><section>' + section('安排这次训练') + '<div class="course-fields">' +
      '<label>课程<select data-course-select="mode">' + Object.entries(modes).map(([id,name]) => option(id, name, selectedMode)).join('') + '</select></label>' +
      '<label>时间预算<select data-course-select="minutes">' + [15,30,60,120].map(n => option(n, n + ' 分钟', minutes)).join('') + '</select></label>' +
      '<label>题组<select data-course-select="group">' + library.groups.map(group => option(group.id, group.title, selectedGroup)).join('') + '</select></label>' +
      '<label>训练题<select data-course-select="card">' + groupCards.map(c => option(c.id, cardName(c), selectedCard)).join('') + '</select></label>' +
      '<label>教练<select data-course-select="teacher">' + teachers.map(t => option(t.id, t.name, teacherId)).join('') + '</select></label>' +
      (selectedMode === 'evening' && minutes === 30 ? '<label>检验方式<select data-course-select="checkWork">' + option('transfer','换情境迁移',checkWork ? 'work' : 'transfer') + option('work','工作执行检查',checkWork ? 'work' : 'transfer') + '</select></label>' : '') +
      '</div><p class="course-preview">' + esc(card.role) + ' → ' + esc(card.id === 'X10' ? '学徒·小满' : card.audience) + '</p><div class="course-actions">' + button('start', '按此安排开始', true) +
      '</div><details class="course-disclosure"><summary>查看这次的时间安排</summary><ol class="course-plan">' +
      plan.map(u => '<li><strong>' + esc(u.title) + '</strong><span>' + esc(u.minutes) + ' 分钟</span></li>').join('') +
      '</ol><p class="course-muted">由你自己计时，停下休息后可以接着练。</p></details></section>' +
      '<aside class="course-review-card"><span class="course-emblem">' + icon('history', 24) + '</span><h3>两道题，隔一阵再试</h3><p>' +
      (progress.due ? '按已保存的完整主课，本次到了双题复测。' : '第七次完整主课安排复测。先做旧题与同组另一题，两份都交后再看反馈。') +
      '</p><small>已保存 ' + progress.full + ' 次完整主课</small>' + button('review', '开始双题复测') + '</aside></div>' + weeklyPlan()
  }

  function navHome() {
    root.innerHTML = '<div class="course-shell"><header class="page-heading"><div><h1>课程与快局</h1><p>沿着一门课练习表达，也可以只玩一局。</p></div></header>' +
      '<nav class="course-tabs" aria-label="课程分区">' + Object.entries(tabs).map(([id,label]) =>
        '<button type="button" data-tab="' + id + '" aria-pressed="' + (id === activeTab) + '">' + esc(label) + '</button>').join('') + '</nav>' +
      banner(status, error) + (activeTab === 'learn' ? plansHome() : activeTab === 'games' ? gameHome() : activeTab === 'library' ? libraryHome() : ownRecords()) + '</div>'
  }

  function factsBox(card, options = {}) {
    const value = string => esc(present(string, run.story))
    return '<div class="course-facts"><small>' + value(card.role) + ' → ' + value(card.id === 'X10' ? '学徒·小满' : card.audience) + '</small>' +
      '<p>' + value(card.facts) + '</p>' +
      (options.task ? '<p>' + value(card.task) + '</p>' : '') +
      (run.story && card.stakes && options.stakes ? '<p class="course-stakes">委托的后果 · ' + value(card.stakes) + '</p>' : '') + '</div>'
  }

  function promptFor(step) {
    const card = cardFor(step)
    if (step.type === 'coach') {
      if (step.stage === 'first') return present(card.id === 'X10' ? '把这个故事讲给小满听，一分钟。' : card.task, run.story)
      if (step.stage === 'retry') return first().reply.next
      return byId('retry').reply.next
    }
    if (step.type === 'blind') return present(card.id === 'X10' ? '把这个故事讲给小满听，一分钟。' : card.task, run.story)
    if (step.type === 'probe') return run.event === 'variant' && run.story ? card.variant : card.probes[0] || first().reply.next
    return present(step.instruction, run.story || run.config.kind === 'game')
  }

  function hintOptions(step) {
    const level = run.help[step.id] || 0
    const affordance = level < 3 ? button('hint', level ? '再给一级提示' : '给我一点提示') : ''
    return '<div class="course-help">' + (level ? '<p><strong>H' + level + '</strong> ' + esc(hintFor(level, cardFor(step)?.focus, step.stage)) + '</p>' : '') + affordance + '</div>'
  }

  function inputMarkup(step) {
    const blind = step.type === 'blind', study = step.type === 'coach', quick = step.type === 'game'
    const showFacts = step.withCard || blind || (study && step.stage === 'first')
    const prompt = promptFor(step)
    const evidence = blind || step.stage === 'transfer'
    const scale = step.scale
    const text = scale ? '<select id="course-answer" name="answer" required><option value="">选择当前把握</option>' +
      Array.from({length:scale.max - scale.min + 1},(_,i) => option(scale.min + i, scale.min + i, run.draft)).join('') + '</select>' :
      '<textarea id="course-answer" name="answer" maxlength="4000" rows="5" required placeholder="用自己的话说……">' + esc(run.draft) + '</textarea>'
    const sampleTag = evidence ? '<label class="course-familiar">你此前接触过这道题吗？<select data-course-select="familiar">' +
      option('', '不确定',run.familiar[step.id]) + option('yes','练过',run.familiar[step.id]) + option('no','第一次见',run.familiar[step.id]) + '</select></label>' : ''
    const focus = byId('clarify')
    return (showFacts ? factsBox(cardFor(step), {stakes:step.stage === 'first'}) : '') +
      (step.id === 'retry' && focus ? '<details class="course-disclosure"><summary>我刚才对追问的回应</summary><p>' + esc(focus.answer) + '</p></details>' : '') +
      (quick ? gameContext(step) : '') +
      '<p class="course-prompt">' + esc(prompt) + '</p>' + (study || blind ? rulesMarkup() : '') + (sampleTag || '') +
      '<form data-course-form="answer"><label class="course-field-label" for="course-answer">' + (scale ? '我的把握' : '我的作答') + '</label>' + text +
      '<div class="course-actions"><button type="submit" class="course-button primary"' + (busy ? ' disabled' : '') + '>' + (busy ? '正在读你的表达…' : '提交本步作答') + '</button>' +
      ((study || blind) && !busy ? hintOptions(step) : '') + (manual && !busy ? button('offline', '改用本题自检') : '') + '</div></form>'
  }

  function gameContext(step) {
    if (run.config.gameId !== 'G02' || step.id !== 'trace') return ''
    const response = byId('retell')?.answer || ''
    const clauses = response.match(/[^，,。！？；;\n]+[，,。！？；;]?/g) || []
    if (clauses.length <= 1) return '<div class="course-facts">你刚才的版本只有一处陈述，可以直接与原通知逐项核对。<p>' + esc(response) + '</p></div>'
    const index = clauses.findIndex(part => /除|如果|只有|例外|才|否则/.test(part))
    const echo = clauses.filter((_,i) => i !== (index < 0 ? clauses.length - 1 : index)).join('').replace(/[，,；;]$/, '。')
    return '<div class="course-facts"><small>第二传者 · 模拟省略</small><p>' + esc(echo) + '</p></div>'
  }

  function gameCheck(step) {
    const entry = byId(step.id)
    return '<blockquote>' + esc(entry.answer) + '</blockquote>' +
      (step.check ? '<p class="course-feedback-text"><strong>自己对照</strong><br>' + esc(step.check) + '</p>' : '') +
      '<div class="course-actions">' + button('next', '进入下一步', true) + button('redo-game', '再试这一步') + '</div>'
  }

  function feedbackMarkup(stage) {
    const entry = byId(stage)
    const reply = entry.reply
    const eventChoice = run.story && stage === 'first' && cardFor(current()).id.startsWith('X')
    const rounds = ['first', 'retry', 'transfer'].map(id => byId(id)).filter(item => item?.reply?.review)
      .map(item => ({stage:item.id, review:item.reply.review}))
    const aided = ['first', 'retry', 'transfer'].filter(id => byId(id)?.support?.hint)
    return '<div class="course-verdict">' + smallTag(providerNames[reply.source] || '教练') + verdictPill(reply.review) + '</div><blockquote>' + esc(reply.quote) + '</blockquote>' +
      '<p class="course-feedback-text">' + esc(reply.feedback) + '</p>' + reviewMarkup(reply.review, {stage}) +
      (stage === 'transfer' ? trajectoryMarkup(rounds, {hintStages:aided}) : '') +
      (reply.fallback ? '<p class="course-muted">' + esc(reply.fallback) + '</p>' : '') +
      (eventChoice ? run.event ? '<div class="course-facts"><small>' + (run.event === 'echo' ? '模拟听众回声' : '本次情境变化') + '</small><p>' +
        esc(run.event === 'echo' ? echoOf(entry.answer) : cardFor(current()).variant) + '</p></div>' :
        '<div class="course-interlude">' + button('echo','听听模拟回声') + button('variant','加入一项情境变化') + '</div>' : '') +
      '<div class="course-actions">' + button('next', '继续下一步', true) + '</div>'
  }

  function logEntries(entries) {
    return entries.map(entry => '<article class="course-entry"><h4>' + esc(entry.title) + (entry.level !== undefined ? ' <small>' + esc(sampleLabel(entry)) + '</small>' : '') +
      '</h4><p>' + esc(entry.answer) + '</p>' +
      (entry.evidence ? '<small>' + esc(exposureLabel(entry)) + '</small>' : '') +
      (entry.reply ? '<p class="course-feedback-text">' + esc(entry.reply.feedback) + '</p>' : '') + '</article>').join('')
  }

  function finishMarkup() {
    const summary = savedSummary(run)
    let detail
    if (!summary.done) detail = '保留到已提交的这一步。'
    else if (summary.full) detail = '本次按约定完成主课环节。'
    else if (summary.review) detail = '两份都已交卷，可以分别对照证据与提示情况。'
    else if (summary.game) detail = game().scoring
    else detail = summary.loop ? '本次已留下首答和反馈后的重讲。' : '已记录本次实际提交的环节。'
    const confidences = summary.game ? run.entries.filter(entry => run.steps.find(step => step.id === entry.id)?.scale).map(entry => entry.answer) : []
    const followOn = summary.loop && !byId('transfer') && byId('retry') && summary.done
    const optional = summary.game && summary.done ? '<label class="course-field-label" for="course-game-note">这局的自检记录（可选）</label><input id="course-game-note" data-game-note maxlength="240" value="' + esc(run.gameSelf || '') + '" placeholder="例如：我第一次漏掉了通知里的例外">' : ''
    return '<div class="course-session-top"><small>本轮回看</small><h1>' + (summary.done ? '本轮完成' : '本轮已结束') + '</h1><p>' + esc(run.title) + '</p></div><section class="course-panel"><h2>' + (summary.game ? '游戏复盘' : '表达复盘') +
      '</h2><p>' + esc(detail) + '</p>' + (confidences.length >= 2 ? '<p>前后自评把握：' + esc(confidences[0]) + ' → ' + esc(confidences.at(-1)) + '</p>' : '') +
      (summary.game ? '<p class="course-muted">游戏自检单独记录。</p>' : '') + optional +
      '<details class="course-disclosure"><summary>查看本轮原话（' + run.entries.length + '）</summary>' + logEntries(run.entries) + '</details>' +
      '<div class="course-actions">' + button('save', '保存这次复盘', true) + button('leave','结束并返回') + (followOn ? button('extra-transfer','另加一题迁移') : '') + '</div></section>'
  }

  function reviewFeedback() {
    const entries = ['review-old','review-new'].map(byId)
    return entries.map(entry => '<div class="course-review-sample"><h3>' + esc(cardName(cards.get(entry.cardId))) + '</h3>' + smallTag(sampleLabel(entry)) +
      '<p class="course-muted">' + esc(exposureLabel(entry)) + '</p><blockquote>' + esc(entry.reply?.quote || entry.answer) + '</blockquote><p class="course-feedback-text">' + esc(entry.reply?.feedback || '') + '</p></div>').join('') +
      '<p class="course-muted">两份均为文字作答。时长由你掌握，声音与现场表现未观察。</p>' + button('next','继续复盘',true)
  }

  function renderRun() {
    const step = current()
    if (!step || run.ended) { root.innerHTML = '<div class="course-shell">' + banner(status,error) + finishMarkup() + '</div>'; return }
    const title = run.config.kind === 'game' ? run.title : run.config.kind === 'review' ? '双题复测' : present(run.title, run.story)
    const id = run.config.gameId || run.config.cardId
    const stageIcon = run.config.kind === 'game' ? 'sparkles' : run.story ? 'island' : 'book'
    let contents
    if (run.showingGameCheck) contents = gameCheck(step)
    else if (step.type === 'feedback') contents = feedbackMarkup(step.stage)
    else if (step.type === 'review-compare') contents = reviewFeedback()
    else if (['read-game','notice'].includes(step.type)) {
      contents = (step.withCard ? factsBox(cardFor(step), {task:true}) : '') +
        (step.id === 'retell-check' ? '<blockquote>' + esc(byId('retell').answer) + '</blockquote>' : '') +
        '<p class="course-prompt">' + esc(step.instruction) + '</p>' + (step.material ? '<div class="course-facts">' + esc(step.material) + '</div>' : '') +
        button('next', step.material || step.id === 'read' ? '收起材料，开始复述' : '准备好了，继续', true)
    } else contents = inputMarkup(step)
    if (run.config.cardId?.startsWith('X') && !run.story && step.type !== 'game') contents = present(contents, false)
    root.innerHTML = '<div class="course-shell"><div class="course-session-head"><div class="course-session-top"><small>' + icon(stageIcon,16) + ' ' + esc(id || '两份文字样本') +
      (run.config.kind === 'course' ? ' · ' + esc(modes[run.config.mode]) + ' · ' + run.config.minutes + ' 分钟预算' : '') + '</small><h1>' + esc(title) + '</h1></div>' +
      '<div class="course-actions">' + (run.config.cardId?.startsWith('X') ? button('story',run.story ? '切换纯训练' : '开启委托剧情') : '') + button('pause','暂停续练') + button('stop','结束本轮') + '</div></div>' +
      '<div class="course-track"><span>第 ' + (run.index + 1) + ' 步，共 ' + run.steps.length + ' 步</span><progress value="' + (run.index + 1) + '" max="' + run.steps.length + '"></progress></div>' +
      '<section class="course-panel"><h2 tabindex="-1">' + esc(run.showingGameCheck ? '回看刚才的回答' : step.title) + '</h2>' + banner(status,error) + contents + '</section></div>'
  }

  function draw(focus = false) {
    if (closed || !library) return
    if (run) renderRun()
    else navHome()
    if (focus) root.querySelector('.course-panel h2, .course-session-top h1, .course-section-heading h2')?.focus({preventScroll:true})
  }

  async function load() {
    root.innerHTML = '<p class="load-state" role="status">正在打开课程题库…</p>'
    try {
      const response = await fetch('/api/course', {signal:controller.signal})
      if (!response.ok) throw new Error()
      const data = await response.json()
      if (closed) return
      library = data
      for (const card of data.cards) cards.set(card.id, card)
      for (const game of data.games) games.set(game.id, game)
      const count = courseProgress(journal()).full
      const recommended = data.schedule?.[count % data.schedule.length]?.cardIds?.[0]
      selectedCard = cards.has(recommended) ? recommended : data.first.cardId
      selectedGroup = cards.get(selectedCard).group
      draw()
    } catch {
      if (!closed) root.innerHTML = '<div class="course-shell"><h1>课程与快局</h1>' + banner('这次未能读到课程。可以重新加载。', true) + button('reload','重新加载') + '</div>'
    }
  }

  function begin(config) {
    clearStatus()
    manual = false
    run = newRun(library, {...config, teacherId}, journal())
    draw(true)
  }

  function advance() {
    run.index++
    run.showingGameCheck = false
    run.draft = ''
    clearStatus()
    manual = false
    draw(true)
  }

  function selfCheck(payload, card) {
    const anchor = payload.answer.match(/[^。！？\n]{1,85}/)?.[0]?.trim() || payload.answer.slice(0,85)
    if (payload.stage === 'retry') {
      const prior = payload.history[0].answer.slice(0,45)
      const peer = library.cards.find(item => item.group === card.group && item.id !== card.id && !run.exposures.includes(item.id))
      return {source:'self', quote:anchor, feedback:'首答里你说「' + prior + '」，这一版说「' + anchor + '」。按本题重点自行核对修正到了哪一步：' + card.focus,
        next:peer ? peer.facts + ' ' + peer.task : card.transfer}
    }
    if (payload.stage === 'transfer') return {source:'self', quote:anchor, feedback:'你在新题里的原话是「' + anchor + '」。对照刚刚实际拿到的题面，检查这句话是否保留了决定听众如何回应的条件。', next:'本轮完成。'}
    return {source:'self', quote:anchor, feedback:'请对照你写的「' + anchor + '」与这次说话要达到的目的。留心这一处：' + card.focus, next:'沿着刚才核对的重点，对同一听众重讲一次。'}
  }

  async function getReply(payload, card, offline) {
    if (offline) return selfCheck(payload, card)
    const response = await fetch('/api/coach', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(withKey(payload)), signal:request.signal})
    if (!response.ok) throw new Error()
    const reply = await response.json()
    if (!reply || typeof reply.next !== 'string' || typeof reply.feedback !== 'string' || !payload.answer.includes(reply.quote) || !reply.quote) throw new Error()
    return reply
  }

  async function submitStep(offline = false) {
    const step = current()
    if (!step || busy) return
    const answer = String(root.querySelector('[name="answer"]')?.value || run.draft || '').trim()
    if (!answer || answer.length > 4000 || !/[\p{L}\p{N}]/u.test(answer)) {
      setStatus('请写下这一步自己的回答。', true); draw(); root.querySelector('[name="answer"]')?.focus(); return
    }
    run.draft = answer
    const id = step.cardId || run.config.cardId
    const prompt = promptFor(step)
    const prior = journal()
    const evidence = step.type === 'blind' || step.stage === 'transfer'
    const level = run.help[step.id] || 0
    const entry = {id:step.id, title:step.title, cardId:id, answer, prompt}
    if (step.type === 'coach' || step.type === 'blind' || step.id === 'baseline') {
      Object.assign(entry,{level, support:{hint:Boolean(level),example:false}, evidence, familiar:run.familiar[step.id] || '',
        practiced:prior.some(item => item.entries.some(turn => step.stage === 'transfer' ? turn.id === 'transfer' && turn.prompt === prompt : turn.cardId === id)),
        prepared:step.id === 'first' && run.entries.some(item => ['outline','reason','retell'].includes(item.id)),
        repeated:step.id === 'first' && run.entries.some(item => item.cardId === id)})
    }
    const needsRemote = step.type === 'coach' || step.id === 'review-new'
    if (needsRemote) {
      const owner = run
      busy = true; request = new AbortController(); draw()
      try {
        if (step.type === 'coach') entry.reply = await getReply(submission(run, step.stage, answer, entry.support, settings), cards.get(id), offline)
        else {
          const old = byId('review-old')
          const replies = await Promise.all([old,entry].map(item =>
            getReply(submission(run,'first',item.answer,item.support,settings,item.cardId), cards.get(item.cardId),offline)))
          if (!closed && run === owner) [old.reply,entry.reply] = replies
        }
      } catch {
        if (!closed && run === owner) { manual = true; setStatus('这次没有收到教练反馈，原话已保留。可以重试或改用本题自检。',true) }
        return
      } finally { busy = false; request = null; if (!closed && run === owner) draw() }
      if (closed || run !== owner) return
    }
    if (id && step.type !== 'game' && !run.exposures.includes(id) && (step.withCard || step.type === 'blind' || step.stage === 'first')) run.exposures.push(id)
    run.entries.push(entry)
    if (step.type === 'game' && step.check) {
      run.showingGameCheck = true; clearStatus(); draw(true)
    } else advance()
  }

  function save() {
    try {
      const stored = journal()
      localStorage.setItem(JOURNAL_KEY, JSON.stringify([savedSummary(run), ...stored.filter(item => item.uid !== run.uid)]))
    } catch { setStatus('存储空间暂不可用，本页仍保留本轮原话。',true); draw(); return }
    forgetDraft(run.uid)
    run = null; activeTab = 'journal'; setStatus('本次复盘已保存在此浏览器。'); draw()
  }

  function launchReview() {
    const prior = journal()
    const pair = chooseReview(library.cards, prior, selectedCard)
    if (!pair.newId) { setStatus('这一组目前缺少第二道独立题。',true); draw(); return }
    begin({kind:'review', ...pair, due:courseProgress(prior,library.review.every).due})
  }

  function onClick(event) {
    const trigger = event.target.closest('button')
    if (!trigger || !root.contains(trigger)) return
    const {tab, game:gameId, resume, resource, pick, courseAction:action} = trigger.dataset
    if (busy && !['pause','stop'].includes(action)) return
    if (tab) { activeTab = tab; clearStatus(); draw(); return }
    if (gameId) { begin({kind:'game',gameId}); return }
    if (resume) { run = drafts().find(item => item.uid === resume); clearStatus(); draw(true); return }
    if (resource) { resourceId = resource; draw(); return }
    if (pick) { selectedCard = pick; selectedGroup = cards.get(pick).group; clearStatus(); draw(); root.querySelector('[data-course-select="card"]')?.focus(); return }
    switch (action) {
      case 'reload': load(); return
      case 'baseline': begin({kind:'baseline',cardId:library.first.cardId}); return
      case 'start': begin({kind:'course', mode:selectedMode, minutes, checkWork, cardId:selectedCard}); return
      case 'review': launchReview(); return
      case 'next': advance(); return
      case 'hint': run.help[current().id] = Math.min(3, (run.help[current().id] || 0) + 1); break
      case 'story': run.story = !run.story; break
      case 'echo': run.event = 'echo'; break
      case 'variant': run.event = 'variant'; break
      case 'redo-game': run.draft = run.entries.pop().answer; run.showingGameCheck = false; break
      case 'offline': submitStep(true); return
      case 'save': save(); return
      case 'extra-transfer': {
        run.steps.push(...[{id:'transfer',stage:'transfer',type:'coach',title:'另加迁移'}, {id:'transfer-feedback',stage:'transfer',type:'feedback',title:'迁移复盘'}])
        break
      }
      case 'pause': {
        request?.abort()
        memoryDrafts.set(run.uid, run)
        try { const list = storedDrafts(); list[run.uid] = run; sessionStorage.setItem(DRAFT_KEY,JSON.stringify(list)); setStatus('已暂停，刷新本标签页后也能续练。') }
        catch { setStatus('已在当前页面保留草稿，请保持标签页开启。') }
        run = null; activeTab = 'learn'; draw(); return
      }
      case 'stop': request?.abort(); run.ended = true; break
      case 'leave': forgetDraft(run.uid); run = null; activeTab = 'learn'; break
      default: return
    }
    clearStatus(); draw(true)
  }

  function onChange(event) {
    const name = event.target.dataset.courseSelect, val = event.target.value
    if (!name) return
    switch (name) {
      case 'group': selectedGroup = val; selectedCard = library.cards.find(item => item.group === val).id; break
      case 'card': selectedCard = val; break
      case 'minutes': minutes = Number(val); break
      case 'mode': selectedMode = val; break
      case 'teacher': teacherId = val; break
      case 'checkWork': checkWork = val === 'work'; break
      case 'resource': resourceId = val; break
      case 'familiar': run.familiar[current().id] = val; return
      default: return
    }
    draw()
    root.querySelector('[data-course-select="' + name + '"]')?.focus({preventScroll:true})
  }

  function onInput(event) {
    if (!run) return
    if (event.target.name === 'answer') run.draft = event.target.value
    if (event.target.hasAttribute('data-game-note')) run.gameSelf = event.target.value
  }
  function onSubmit(event) {
    if (!event.target.matches('[data-course-form="answer"]')) return
    event.preventDefault(); submitStep()
  }

  const catalogArt = new Map((arguments[0].catalog?.scenes || []).map(scene => [scene.id,scene.art]))
  const controller = new AbortController()
  root.addEventListener('click',onClick)
  root.addEventListener('change',onChange)
  root.addEventListener('input',onInput)
  root.addEventListener('submit',onSubmit)
  load()
  return () => {
    if (run && !run.ended) memoryDrafts.set(run.uid,run)
    closed = true; controller.abort(); request?.abort()
    root.removeEventListener('click',onClick); root.removeEventListener('change',onChange)
    root.removeEventListener('input',onInput); root.removeEventListener('submit',onSubmit)
  }
}
