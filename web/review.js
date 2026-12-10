// Visual layer for the server's quote-grounded review: verdict, expression
// constraints, two-version comparison and the whole-round trajectory.
// Nothing here scores ability. Every mark points back to the learner's own words.
import {icon} from './icons.js'

// Mirrors expression_rules.RULES (checked by tests/test_expression_rules.py).
export const CONSTRAINTS = [
  ['absolute', '别把话说满', '少用“一定”“所有人”，只说你真看到的人和次数。'],
  ['vague', '说出具体标准', '说“更好”“尽快”时，跟上数字、时间或比较对象。'],
  ['dangling', '先说是哪件事', '第一次提到时说出名字，别一开口就是“这个”。'],
  ['hedge', '分清确定和不确定', '先说确定的，再单独说还不确定的。'],
  ['long', '一句别太长', '一句话说一件事，太长就断开。'],
  ['filler', '少用口头禅', '少用“然后”“就是说”，换成“所以”“但是”这类词。'],
  ['length', '长短合适', '对方需要的都说到，用不上的先不说。'],
]
const LABELS = Object.fromEntries(CONSTRAINTS.map(([id, label]) => [id, label]))
const STAGE_NAMES = {first: '第一遍', retry: '改写后', transfer: '换个场合'}

const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]))

export function isReview(value) {
  return Boolean(value && typeof value === 'object' && Array.isArray(value.checks))
}

function markQuote(quote, marker) {
  const text = esc(quote)
  if (!marker || /\d+ ?(处|字)/.test(marker) || !quote.includes(marker)) return text
  return text.replace(esc(marker), `<mark>${esc(marker)}</mark>`)
}

export function verdictPill(review, {compact = false} = {}) {
  const verdict = review?.verdict
  if (!verdict) return compact ? '<span class="rv-pill rv-none">未判定</span>' : ''
  const note = review.capped ? `这句没过「${review.capped}」，所以先算部分说清` : '按这一轮的目标，看这一遍说清了没有'
  return `<span class="rv-pill rv-${esc(verdict.kind)}" title="${esc(note)}">${esc(verdict.label)}${review.capped && !compact ? `<small>· ${esc(review.capped)}</small>` : ''}</span>`
}

function flagCard(item, focus) {
  return `<div class="rv-flag${focus ? ' rv-flag-focus' : ''}">
    <p class="rv-flag-title">${focus ? '<span class="rv-flag-kicker">这一处值得改</span>' : ''}<strong>${esc(item.label)}</strong>${item.marker ? `<small>${esc(item.marker)}</small>` : ''}</p>
    <blockquote>${markQuote(item.quote, item.marker)}</blockquote>
    <p class="rv-flag-why">${esc(item.why)}</p>
    <p class="rv-flag-fix">${icon('arrow-right', 14)} ${esc(item.fix)}</p>
  </div>`
}

function compareMarkup(compare) {
  if (!compare) return ''
  const column = (title, ids, tone) => `<div class="rv-compare-col rv-${tone}">
    <h4>${title}<span>${ids.length}</span></h4>
    ${ids.length ? `<ul>${ids.map(id => `<li>${esc(LABELS[id] || id)}</li>`).join('')}</ul>` : '<p>无</p>'}
  </div>`
  return `<section class="rv-compare" aria-label="两遍对比">
    ${column('改好了', compare.resolved, 'resolved')}
    ${column('还在', compare.remaining, 'remaining')}
    ${column('新冒出来', compare.added, 'added')}
  </section>`
}

// The review panel placed under the coach's feedback for one turn.
export function reviewMarkup(review, {stage} = {}) {
  if (!isReview(review)) return ''
  const flags = review.checks.filter(item => item.status === 'flag')
  const focus = flags.find(item => item.id === review.focus)
  const others = flags.filter(item => item !== focus)
  const passed = review.checks.filter(item => item.status === 'pass')
  const stats = review.stats ? `${review.stats.chars} 字 · ${review.stats.sentences} 句` : ''
  return `<section class="rv" aria-label="用词检查">
    <header class="rv-head">
      <div>
        <h3>用词检查</h3>
        <p>${stage ? `${esc(STAGE_NAMES[stage] || '')} · ` : ''}${esc(stats)}</p>
      </div>
      <div class="rv-meter" role="img" aria-label="检查 ${review.checks.length} 条，通过 ${passed.length} 条">
        ${review.checks.map(item => `<span class="rv-dot rv-dot-${item.status}" title="${esc(item.label)}"></span>`).join('')}
        <strong>${passed.length}/${review.checks.length}</strong>
      </div>
    </header>
    ${compareMarkup(review.compare)}
    ${focus ? flagCard(focus, true) : '<p class="rv-clear">' + icon('check', 15) + ' 用词上没发现要改的地方。</p>'}
    ${others.length ? `<details class="rv-more"><summary>另外还有 ${others.length} 处（这次可以先不管）</summary>${others.map(item => flagCard(item, false)).join('')}</details>` : ''}
    ${passed.length ? `<ul class="rv-passed" aria-label="已通过的检查">${passed.map(item => `<li>${icon('check', 13)} ${esc(item.label)}</li>`).join('')}</ul>` : ''}
  </section>`
}

// Shown before writing. Criteria are public; nothing here hints at content.
export function rulesMarkup() {
  return `<details class="rv-rules">
    <summary>${icon('info', 15)} 说之前可以看看：提交后会按这几条检查用词</summary>
    <ul>${CONSTRAINTS.map(([, label, hint]) => `<li><strong>${esc(label)}</strong>${esc(hint)}</li>`).join('')}</ul>
  </details>`
}

// Round summary: one row per submitted version, plus an earned stamp.
export function trajectoryMarkup(turns, {hintStages = []} = {}) {
  const rows = turns.filter(turn => isReview(turn.review))
  if (!rows.length) return ''
  const transfer = rows.find(turn => turn.stage === 'transfer')
  const transferClean = transfer && transfer.review.checks.every(item => item.status === 'pass')
  const unaided = transfer && !hintStages.includes('transfer')
  const stamp = transferClean
    ? `<div class="rv-stamp${unaided ? '' : ' rv-stamp-aided'}" role="note">
        <span>${unaided ? '换场合也过关' : '用词全过'}</span>
        <small>${unaided ? '新场合 · 没看提示 · 用词全部通过' : '新场合用词全部通过 · 看过提示'}</small>
      </div>` : ''
  return `<section class="rv-trajectory" aria-label="三遍的变化">
    <header><h3>三遍的变化</h3>${stamp}</header>
    <ol>${rows.map(turn => {
      const flags = turn.review.checks.filter(item => item.status === 'flag').length
      return `<li>
        <span class="rv-step">${esc(STAGE_NAMES[turn.stage])}</span>
        ${verdictPill(turn.review, {compact: true})}
        <span class="rv-meter">${turn.review.checks.map(item => `<span class="rv-dot rv-dot-${item.status}" title="${esc(item.label)}"></span>`).join('')}</span>
        <span class="rv-count">${flags ? `${flags} 处可改` : '用词全过'}</span>
      </li>`
    }).join('')}</ol>
    <p class="rv-note">这里检查的是你写下的话，不是给你打分。</p>
  </section>`
}
