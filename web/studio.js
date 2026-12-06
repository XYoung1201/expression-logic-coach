import {mountObjectViewer} from './objects.js'
import {mountWordGame} from './word-game.js'

const stages = ['first', 'retry', 'transfer']
const sceneMotions = {
  coffee:'steam', dinner:'lantern', street:'leaves', bookstore:'dust', progress:'sun',
  market:'leaves', defense:'spotlight', fairness:'sun', family:'steam', community:'dust',
  overtime:'lamp', garden:'leaves', interview:'sun', station:'sun', neighbors:'leaves',
  speech:'spotlight', causality:'lamp', reading:'dust', teammate:'dust', resources:'sun',
  harbor:'water', archive:'dust', 'harbor-request':'water', storytelling:'lantern',
}
function wordMotion(visual, fallback) {
  if (/咖啡|茶|杯|奶泡|热汤/.test(visual)) return 'steam'
  if (/灯|光|烛/.test(visual)) return 'lantern'
  if (/船|海|水|浪|码头/.test(visual)) return 'water'
  if (/树|种子|叶|花|根|盆栽/.test(visual)) return 'leaves'
  if (/书|纸|相片|照片|地图|手册|档案|明信片/.test(visual)) return 'dust'
  return fallback
}
const stageTitles = {
  first: '初次表达',
  retry: '重讲一遍',
  transfer: '换个情境',
}
const nextStageLabels = {
  first: '开始重讲',
  retry: '进入迁移',
}
const modeLabels = {
  guided: '分步引导',
  adaptive: '按需提示',
  open: '自由表达',
}
const tasks = [
  { id: 'scene', label: '场景对话', icon: 'message' },
  { id: 'word', label: '词语练习', icon: 'book' },
]
const sourceLabels = {
  local: '本地模拟教练',
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  gemini: 'Gemini',
  deepseek: 'DeepSeek',
  qwen: 'Qwen',
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character])
}

function restoreDraft(draft, scene, teachers, settings) {
  const terms = scene.terms ?? []
  const fallbackTeacher = teachers.find(teacher => teacher.id === settings.teacherId) ?? teachers[0]
  const sameScene = draft?.sceneId === scene.id ? draft : {}
  const term = terms.find(item => item.word === sameScene.word) ?? terms[0]
  const teacher = teachers.find(item => item.id === sameScene.teacherId) ?? fallbackTeacher
  const valid = sameScene.word === (term?.word ?? '') && sameScene.teacherId === teacher?.id
  const turns = valid && Array.isArray(sameScene.turns) ? sameScene.turns.slice(0, stages.length) : []
  const phase = valid && ['compose', 'review', 'done'].includes(sameScene.phase) ? sameScene.phase : 'prepare'
  return {
    sceneId: scene.id,
    task: valid && term && sameScene.task !== 'scene' ? 'word' : 'scene',
    word: term?.word ?? '',
    teacherId: teacher?.id ?? '',
    stage: valid && stages.includes(sameScene.stage) ? sameScene.stage : 'first',
    phase,
    turns,
    answer: valid && typeof sameScene.answer === 'string' ? sameScene.answer : '',
    hints: valid && Array.isArray(sameScene.hints) ? sameScene.hints : [],
    examples: valid && Array.isArray(sameScene.examples) ? sameScene.examples : [],
  }
}

export function openStudio({
  root, scene, teachers, settings, onExit, onFinish, artwork, portrait, icon,
  termArtwork, saveDraft, initialDraft,
}) {
  const terms = scene.terms ?? []
  const state = restoreDraft(initialDraft, scene, teachers, settings)
  const markup = escapeHtml
  let request = null
  let saving = false
  let disposed = false
  let disposeObject = null
  let error = ''
  let validationError = false

  const term = () => terms.find(item => item.word === state.word)
  const practiceTerm = () => state.task === 'word' ? term() : null
  const teacher = () => teachers.find(item => item.id === state.teacherId)
  const remember = () => saveDraft?.({
    ...state,
    turns: [...state.turns],
    hints: [...state.hints],
    examples: [...state.examples],
  })

  function promptFor(stage) {
    const selected = practiceTerm()
    if (stage === 'first') return selected?.challenge || scene.opening
    if (stage === 'transfer') return selected?.transfer || state.turns[1]?.next || scene.transfer
    const fallback = selected?.probe || (state.task === 'scene' && scene.probe)
      || '请沿用原来的情境，挑一处你想说得更清楚的地方，再讲一遍。'
    return state.turns[0]?.next || fallback
  }

  function hintForStage() {
    if (state.stage === 'first') {
      const selected = practiceTerm()
      if (selected?.challenge) return selected.focus || `用「${selected.word}」的意思想一想，对方此刻最需要听懂什么。`
      return scene.focus || scene.goal
    }
    if (state.stage === 'retry') return '通读你上一版的原话，选一句最值得修改的话。'
    return '想一想这位新听众首先需要知道什么。'
  }

  function toolbar(prepare = false) {
    return `
      <div class="coach-toolbar">
        <button class="coach-text-button" type="button" data-action="${prepare ? 'exit' : 'pause'}">
          ${icon(prepare ? 'arrow-left' : 'bookmark', 17)}
          ${prepare ? '返回场景图鉴' : '暂停并返回'}
        </button>
        ${prepare ? '' : `<span class="coach-mode">${markup(modeLabels[settings.mode] || modeLabels.adaptive)}</span>`}
      </div>`
  }

  function teacherOptions() {
    return teachers.map((item, index) => `
      <div class="coach-option">
        <input class="coach-radio" type="radio" name="coach-teacher" id="coach-teacher-${index}" value="${markup(item.id)}"
          aria-label="${markup(item.name)}" aria-describedby="coach-teacher-description-${index}" ${item.id === state.teacherId ? 'checked' : ''}>
        <label for="coach-teacher-${index}" class="coach-teacher-option">
          <span class="coach-mini-portrait" data-teacher-art="${index}" aria-hidden="true"></span>
          <span class="coach-option-copy">
            <strong>${markup(item.name)}</strong>
            <span>${markup(item.role)}</span>
            <span id="coach-teacher-description-${index}">${markup(item.style || item.description)}</span>
          </span>
          <span class="coach-selection" aria-hidden="true">${icon('check', 14)}</span>
        </label>
      </div>`).join('')
  }

  function termOptions() {
    return terms.map((item, index) => `
      <div class="coach-option">
        <input class="coach-radio" type="radio" name="coach-word" id="coach-word-${index}" value="${markup(item.word)}"
          aria-label="${markup(item.word)}" aria-describedby="coach-word-description-${index}" ${state.task === 'word' && item.word === state.word ? 'checked' : ''}>
        <label for="coach-word-${index}" class="coach-word-option">
          <strong>${markup(item.word)}</strong>
          <span id="coach-word-description-${index}" class="coach-visually-hidden">${markup(item.meaning)}</span>
          <span class="coach-selection" aria-hidden="true">${icon('check', 14)}</span>
        </label>
      </div>`).join('')
  }

  function taskOptions() {
    return tasks.map(({ id, label, icon: symbol }) => `
      <div class="coach-option">
        <input class="coach-radio" type="radio" name="coach-task" id="coach-task-${id}" value="${id}" ${state.task === id ? 'checked' : ''}>
        <label for="coach-task-${id}" class="coach-word-option">
          ${icon(symbol, 17)}
          <strong>${label}</strong>
          <span class="coach-selection" aria-hidden="true">${icon('check', 14)}</span>
        </label>
      </div>`).join('')
  }

  function termPreview() {
    const selected = practiceTerm()
    if (!selected) return ''
    return `
      <div class="coach-term-preview">
        <div class="coach-term-art" data-word-art="${terms.indexOf(selected)}" role="img" aria-label="${markup(selected.visual || selected.word)}"></div>
        <div class="coach-term-preview-copy">
          <p class="coach-kicker">${icon('book', 15)} 词卡</p>
          <h3>${markup(selected.word)}</h3>
          <p>${markup(selected.meaning)}</p>
        </div>
      </div>`
  }

  function preparation() {
    const selected = practiceTerm()
    return `
      ${toolbar(true)}
      <header class="coach-brief">
        <div class="coach-brief-copy">
          <p class="coach-kicker">${markup(scene.category)}</p>
          <h1 tabindex="-1">${markup(scene.title)}</h1>
          <p class="coach-brief-description">${markup(scene.description)}</p>
          <dl class="coach-brief-data">
            <div><dt>${icon('users', 18)} 模拟听众</dt><dd>${markup(scene.listener)}</dd></div>
            <div><dt>${icon('compass', 18)} 表达目标</dt><dd>${markup(scene.goal)}</dd></div>
          </dl>
        </div>
        <div class="coach-brief-art" data-scene-art aria-hidden="true"></div>
      </header>
      <div class="coach-prep-layout">
        <section class="coach-panel coach-prep-options" aria-label="练习设置">
          <fieldset class="coach-fieldset">
            <legend>选择教练</legend>
            <div class="coach-teacher-options">${teacherOptions()}</div>
          </fieldset>
          ${terms.length ? `<fieldset class="coach-fieldset">
            <legend>练习内容</legend>
            <div class="coach-track-options">${taskOptions()}</div>
          </fieldset>
          <fieldset class="coach-fieldset">
            <legend>选择练习词</legend>
            <div class="coach-word-options">${termOptions()}</div>
          </fieldset>
          ${termPreview()}<div data-meaning-game></div>` : ''}
        </section>
        <aside class="coach-panel coach-prep-context" aria-labelledby="coach-setting-heading">
          <div class="coach-inline-icon" aria-hidden="true">${icon(selected ? 'book' : 'compass', 22)}</div>
          <h2 id="coach-setting-heading">${selected ? '词卡微情境' : '场景设定'}</h2>
          <p>${markup(selected ? promptFor('first') : scene.setting || scene.description)}</p>
          <ol class="coach-prep-steps">
            ${stages.map(stage => `<li>${markup(stageTitles[stage])}</li>`).join('')}
          </ol>
          <button type="button" class="coach-primary coach-start" data-action="start">
            开始练习 ${icon('arrow-right', 18)}
          </button>
          <div data-coach-object></div>
        </aside>
      </div>`
  }

  function runSidebar() {
    const selectedTeacher = teacher()
    const index = stages.indexOf(state.stage)
    return `
      <aside class="coach-run-sidebar" aria-label="本次练习">
        <section class="coach-panel coach-run-scene">
          <div class="coach-run-art" data-scene-art aria-hidden="true"></div>
          <div class="coach-run-scene-copy">
            <p class="coach-kicker">${markup(scene.category)}</p>
            <h2>${markup(scene.title)}</h2>
            ${state.task === 'word' ? `<p class="coach-run-word"><span>练习词</span> <strong>${markup(state.word)}</strong></p>` : ''}
            ${selectedTeacher ? `<div class="coach-teacher-line">
              <span class="coach-mini-portrait" data-teacher-art="${teachers.indexOf(selectedTeacher)}" aria-hidden="true"></span>
              <div><strong>${markup(selectedTeacher.name)}</strong><span>${markup(selectedTeacher.role)}</span></div>
            </div>` : ''}
          </div>
        </section>
        <div class="coach-panel coach-progress">
          <h2>练习进度</h2>
          <ol>
            ${stages.map((stage, i) => {
              const complete = state.turns.some(turn => turn.stage === stage)
              const current = state.phase !== 'done' && i === index
              return `<li ${current ? 'aria-current="step"' : ''} class="${complete ? 'is-complete' : ''}">
                <span class="coach-progress-dot" aria-hidden="true">${complete ? icon('check', 13) : i + 1}</span>
                <span>${markup(stageTitles[stage])}${complete ? '<span class="coach-visually-hidden">，已提交</span>' : ''}</span>
              </li>`
            }).join('')}
          </ol>
        </div>
      </aside>`
  }

  function taskCard() {
    const currentTerm = practiceTerm()
    const isSceneOpening = state.stage === 'first' && state.task === 'scene'
    const isRetry = state.stage === 'retry'
    const contextLabel = {
      first: currentTerm?.challenge
        ? `${icon('book', 17)} 词卡微情境 <strong>${markup(currentTerm.word)}</strong>`
        : `${icon('message', 17)} 模拟听众 <strong>${markup(scene.listener)}</strong>`,
      retry: `${icon('refresh', 17)} 修改自己的表达`,
      transfer: `${icon('compass', 17)} 迁移情境`,
    }
    const hint = settings.mode === 'open' ? '' : hintForStage()
    const showHint = state.hints.includes(state.stage)
    const showExample = state.examples.includes(state.stage)
    return `
      <article class="coach-panel coach-task">
        <div class="coach-listener">${contextLabel[state.stage]}</div>
        ${isSceneOpening && scene.setting ? `<p class="coach-task-context" id="coach-task-context">${markup(scene.setting)}</p>` : ''}
        <p class="coach-task-prompt" id="coach-task-prompt">${markup(promptFor(state.stage))}</p>
        ${isRetry ? `
          <details class="coach-disclosure">
            <summary>查看原题</summary>
            ${state.task === 'scene' && scene.setting ? `<p>${markup(scene.setting)}</p>` : ''}
            <p>${markup(promptFor('first'))}</p>
          </details>
          <details class="coach-disclosure">
            <summary>查看上一版原话</summary>
            <p>${markup(state.turns[0]?.answer)}</p>
          </details>` : ''}
        ${showHint && hint ? `<p class="coach-hint" id="coach-revealed" tabindex="-1">${icon('bulb', 17)} <span>${markup(hint)}</span></p>` : ''}
        ${showExample ? `<p class="coach-hint" id="coach-example" tabindex="-1"><span><strong>词语用例</strong><br>${markup(currentTerm?.example)}</span></p>` : ''}
        ${hint || currentTerm?.example ? `<div class="coach-task-tools">
          ${hint && !showHint ? `<button type="button" class="coach-text-button" data-action="hint" ${request ? 'disabled' : ''}>${icon('bulb', 16)} 给我一个提示</button>` : ''}
          ${currentTerm?.example && !showExample ? `<button type="button" class="coach-text-button" data-action="example" ${request ? 'disabled' : ''}>${icon('book', 16)} 查看词语用例</button>` : ''}
        </div>` : ''}
      </article>`
  }

  function compose() {
    return `
      ${taskCard()}
      <form class="coach-panel coach-answer" novalidate ${request ? 'aria-busy="true"' : ''}>
        <div class="coach-answer-header">
          <label for="coach-answer-text">你的表达</label>
          <span class="coach-answer-count" aria-hidden="true">${state.answer.length} / 4000</span>
        </div>
        <textarea id="coach-answer-text" name="answer" required maxlength="4000" rows="7" ${request ? 'readonly' : ''}
          ${validationError ? 'aria-invalid="true"' : ''}
          aria-describedby="${answerDescription()}"
          placeholder="用自己的话说。可以先写最想让听者明白的一句。">${markup(state.answer)}</textarea>
        ${error ? `<p class="coach-error" id="coach-answer-error" role="alert" tabindex="-1">${markup(error)}</p>` : ''}
        <div class="coach-answer-footer">
          <span class="coach-answer-note">${request ? '已保留你的表达。' : '暂停后可继续这次练习。'}</span>
          <button class="coach-primary" type="submit" ${request ? 'disabled' : ''}>
            ${request ? '正在获取反馈' : error && !validationError ? '重试提交' : '提交表达'} ${icon('send', 17)}
          </button>
        </div>
      </form>
      ${request ? '<p class="coach-visually-hidden" role="status" tabindex="-1">正在获取教练反馈</p>' : ''}`
  }

  function feedbackCard(turn) {
    if (!turn) return ''
    const source = sourceLabels[turn.source] || turn.source
    const selectedTeacher = teacher()
    return `
      <article class="coach-panel coach-feedback" aria-labelledby="coach-feedback-heading">
        <div class="coach-feedback-header">
          <div class="coach-inline-icon" aria-hidden="true">${icon('spark', 20)}</div>
          <div>
            <h2 id="coach-feedback-heading">${selectedTeacher ? `${markup(selectedTeacher.name)}的反馈` : '教练反馈'}</h2>
            <p class="coach-feedback-source">来源 · ${markup(source)}</p>
          </div>
        </div>
        ${turn.fallback ? `<p class="coach-fallback">${markup(turn.fallback)}</p>` : ''}
        ${turn.quote ? `<figure class="coach-quote"><figcaption>你的原话</figcaption><blockquote>${markup(turn.quote)}</blockquote></figure>` : ''}
        <p class="coach-feedback-body">${markup(turn.feedback)}</p>
      </article>`
  }

  function review() {
    const nextStage = stages[stages.indexOf(state.stage) + 1]
    return `
      ${feedbackCard(state.turns.at(-1))}
      <section class="coach-panel coach-next" aria-labelledby="coach-next-heading">
        <div>
          <h2 id="coach-next-heading">下一步</h2>
          <p>${markup(promptFor(nextStage))}</p>
        </div>
        <button class="coach-primary" type="button" data-action="next">${markup(nextStageLabels[state.stage])}
          ${icon('arrow-right', 17)}
        </button>
      </section>`
  }

  function completion() {
    const complete = state.turns.length === stages.length
    const currentTerm = practiceTerm()
    return `
      ${feedbackCard(state.turns.at(-1))}
      <section class="coach-panel coach-summary" aria-labelledby="coach-summary-heading">
        <h2 id="coach-summary-heading">本次表达</h2>
        ${state.turns.length ? state.turns.map(turn => `<details class="coach-disclosure">
          <summary>${markup(stageTitles[turn.stage])}${state.hints.includes(turn.stage) ? ' · 使用提示' : ''}${state.examples.includes(turn.stage) ? ' · 查看用例' : ''}</summary>
          <p>${markup(turn.answer)}</p>
        </details>`).join('') : '<p>这次练习还没有提交表达。</p>'}
        ${state.turns.length && currentTerm?.example ? `<details class="coach-disclosure">
          <summary>查看词语用例</summary>
          <p>${markup(currentTerm.example)}</p>
        </details>` : ''}
        ${error ? `<p class="coach-error" role="alert" tabindex="-1">${markup(error)}</p>` : ''}
        <div class="coach-summary-actions">
          <button class="coach-secondary" type="button" data-action="leave" ${saving ? 'disabled' : ''}>不保存并返回</button>
          ${state.turns.length ? `<button class="coach-primary" type="button" data-action="save" ${saving ? 'disabled' : ''}>
            ${saving ? '正在保存' : complete ? '保存并返回' : '保存已提交表达'} ${icon('bookmark', 17)}
          </button>` : ''}
        </div>
      </section>`
  }

  function running() {
    const phaseLabels = {
      compose: stageTitles[state.stage],
      review: `${stageTitles[state.stage]} · 反馈`,
      done: state.turns.length === stages.length ? '练习完成' : '结束这次练习',
    }
    return `
      ${state.phase === 'done' ? '' : toolbar()}
      <header class="coach-run-heading">
        <p class="coach-kicker">${state.phase === 'done' ? '练习记录' : '表达练习'}</p>
        <h1 tabindex="-1">${markup(phaseLabels[state.phase])}</h1>
      </header>
      <div class="coach-run-layout">
        <div class="coach-run-main">
          ${state.phase === 'compose' ? compose() : state.phase === 'review' ? review() : completion()}
          ${state.phase === 'done' ? '' : `<div class="coach-stop">
            <button class="coach-text-button" data-action="stop" type="button">${icon('x', 15)} 结束练习</button>
          </div>`}
        </div>
        ${runSidebar()}
      </div>`
  }

  function applyArt(container) {
    for (const element of container.querySelectorAll('[data-scene-art]')) {
      Object.assign(element.style, artwork?.(scene))
      element.dataset.motion = sceneMotions[scene.id] || 'sun'
    }
    for (const element of container.querySelectorAll('[data-teacher-art]')) {
      Object.assign(element.style, portrait?.(teachers[Number(element.dataset.teacherArt)]))
    }
    for (const element of container.querySelectorAll('[data-word-art]')) {
      const index = Number(element.dataset.wordArt)
      Object.assign(element.style, termArtwork?.(scene, index))
      element.dataset.motion = wordMotion(terms[index]?.visual || '', sceneMotions[scene.id] || 'sun')
    }
  }

  function focus(selector) {
    const target = root.querySelector(selector)
    target?.focus({ preventScroll: true })
    target?.scrollIntoView({ block: 'nearest' })
  }

  function answerDescription() {
    const setting = state.stage === 'first' && state.task === 'scene' && scene.setting
    return `${setting ? 'coach-task-context ' : ''}coach-task-prompt${validationError ? ' coach-answer-error' : ''}`
  }

  function render(focusSelector = 'h1') {
    if (disposed) return
    disposeObject?.()
    disposeObject = null
    root.innerHTML = `<div class="coach-studio">${state.phase === 'prepare' ? preparation() : running()}</div>`
    applyArt(root)
    const viewer = root.querySelector('[data-coach-object]')
    if (viewer) disposeObject = mountObjectViewer(viewer, scene)
    mountWordGame(root.querySelector('[data-meaning-game]'), terms)
    if (focusSelector) focus(focusSelector)
  }

  function enterStage(stage) {
    state.stage = stage
    state.phase = 'compose'
    state.answer = ''
    if (settings.mode === 'guided' && hintForStage() && !state.hints.includes(stage)) state.hints.push(stage)
    error = ''
    validationError = false
    remember()
    render()
  }

  function leave({ clear = false } = {}) {
    request?.abort()
    request = null
    if (clear) saveDraft?.(null)
    else remember()
    onExit?.()
  }

  function stop() {
    request?.abort()
    request = null
    state.phase = 'done'
    error = ''
    validationError = false
    remember()
    render()
  }

  async function finish() {
    if (saving) return
    saving = true
    error = ''
    render(null)
    try {
      await onFinish?.({
        sceneId: scene.id,
        title: scene.title,
        teacherId: state.teacherId,
        task: state.task,
        word: state.task === 'word' ? state.word : '',
        turns: state.turns,
        hints: state.hints,
        examples: state.examples,
        complete: state.turns.length === stages.length,
        mode: settings.mode,
      })
      saveDraft?.(null)
      if (!disposed) {
        saving = false
        render(null)
      }
    } catch {
      if (disposed) return
      saving = false
      error = '这次记录没有保存。你可以重试，或返回场景图鉴。'
      render('.coach-error')
    }
  }

  async function submit(event) {
    if (event.target.matches('.coach-answer') === false) return
    event.preventDefault()
    if (request || disposed || state.phase !== 'compose') return
    const answer = state.answer.trim()
    error = ''
    validationError = !/[\p{L}\p{N}]/u.test(answer)
    if (validationError) {
      error = '请用文字提交这轮表达。'
      render('.coach-error')
      return
    }
    const controller = new AbortController()
    request = controller
    const { stage, task, word, teacherId } = state
    const history = state.turns.map(turn => ({
      stage: turn.stage,
      answer: turn.answer,
      feedback: turn.feedback.slice(0, 1500),
      ...(turn.next ? {next: turn.next.slice(0, 1200)} : {}),
    }))
    remember()
    render('[role="status"]')
    const timeoutId = window.setTimeout(() => controller.abort(), 45000)
    try {
      const response = await fetch('/api/coach', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          sceneId: scene.id, teacherId, task, word, stage, answer, history,
          provider: settings.provider, mode: settings.mode,
        }),
      })
      if (!response.ok) throw new Error('Coach response failed')
      const data = await response.json()
      if (typeof data.feedback !== 'string' || !data.feedback.trim() || typeof data.source !== 'string' || !data.source.trim()) {
        throw new Error('Coach response incomplete')
      }
      if (disposed || request !== controller) return
      state.turns.push({
        stage, answer, feedback: data.feedback, source: data.source,
        quote: typeof data.quote === 'string' && answer.includes(data.quote) ? data.quote : '',
        fallback: typeof data.fallback === 'string' ? data.fallback : '',
        next: typeof data.next === 'string' ? data.next.trim() : '',
      })
      state.answer = ''
      state.phase = stage === 'transfer' ? 'done' : 'review'
      request = null
      remember()
      render()
    } catch {
      if (disposed || request !== controller) return
      request = null
      error = '暂时没有收到教练的反馈。原话已保留，可以重试。'
      render('.coach-error')
    } finally {
      window.clearTimeout(timeoutId)
    }
  }

  function onClick(event) {
    const button = event.target.closest('[data-action]')
    if (!button || !root.contains(button)) return
    switch (button.dataset.action) {
      case 'exit':
      case 'pause':
        leave()
        break
      case 'start':
        enterStage('first')
        break
      case 'hint':
        state.hints.push(state.stage)
        remember()
        render('#coach-revealed')
        break
      case 'example':
        state.examples.push(state.stage)
        remember()
        render('#coach-example')
        break
      case 'next':
        enterStage(stages[stages.indexOf(state.stage) + 1])
        break
      case 'stop':
        stop()
        break
      case 'leave':
        leave({ clear: true })
        break
      case 'save':
        finish()
        break
    }
  }

  function onChange(event) {
    const input = event.target
    if (input.name === 'coach-teacher') state.teacherId = input.value
    else if (input.name === 'coach-task') {
      state.task = input.value
      render(`#${input.id}`)
    } else if (input.name === 'coach-word') {
      state.word = input.value
      state.task = 'word'
      render(`#${input.id}`)
    } else return
    remember()
  }

  function onInput(event) {
    if (event.target.name !== 'answer') return
    state.answer = event.target.value
    root.querySelector('.coach-answer-count').textContent = `${state.answer.length} / 4000`
    if (validationError && /[\p{L}\p{N}]/u.test(state.answer)) {
      validationError = false
      error = ''
      event.target.removeAttribute('aria-invalid')
      event.target.setAttribute('aria-describedby', answerDescription())
      root.querySelector('#coach-answer-error')?.remove()
    }
    remember()
  }

  root.addEventListener('click', onClick)
  root.addEventListener('input', onInput)
  root.addEventListener('change', onChange)
  root.addEventListener('submit', submit)
  render()
  return () => {
    disposed = true
    disposeObject?.()
    request?.abort()
    request = null
    root.removeEventListener('click', onClick)
    root.removeEventListener('input', onInput)
    root.removeEventListener('change', onChange)
    root.removeEventListener('submit', submit)
  }
}
