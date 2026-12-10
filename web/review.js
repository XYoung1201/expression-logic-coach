// Visual layer for the server's quote-grounded review: verdict, expression
// constraints, two-version comparison and the whole-round trajectory.
// Nothing here scores ability. Every mark points back to the learner's own words.
import {icon} from './icons.js'

// Mirrors expression_rules.RULES (checked by tests/test_expression_rules.py).
export const CONSTRAINTS = [
  ['absolute', '范围不夸大', '结论只说到实际看到或问到的人、时间和次数。'],
  ['vague', '判断有标准', '说“更好”“尽快”时，同一句里给出能核对的标准。'],
  ['dangling', '指代说清楚', '第一次提到某件事时说出它的名称，不用“这个”开口。'],
  ['hedge', '确定与待定分开', '先说已确认的，再单独交代还不确定的。'],
  ['long', '一句一意', '口头一句只交代一层关系，太长就断开。'],
  ['filler', '少用口头填充', '少用“然后”“就是说”，换成说明关系的词。'],
  ['length', '篇幅合任务', '只留听者决定下一步所需的信息。'],
]
const LABELS = Object.fromEntries(CONSTRAINTS.map(([id, label]) => [id, label]))
const STAGE_NAMES = {first: '首答', retry: '重讲', transfer: '迁移'}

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
  const note = review.capped ? `引文未通过「${review.capped}」，判定下调` : '按本轮目标对这版原话的判定'
  return `<span class="rv-pill rv-${esc(verdict.kind)}" title="${esc(note)}">${esc(verdict.label)}${review.capped && !compact ? `<small>· ${esc(review.capped)}未过</small>` : ''}</span>`
}

function flagCard(item, focus) {
  return `<div class="rv-flag${focus ? ' rv-flag-focus' : ''}">
    <p class="rv-flag-title">${focus ? '<span class="rv-flag-kicker">措辞重点</span>' : ''}<strong>${esc(item.label)}</strong>${item.marker ? `<small>${esc(item.marker)}</small>` : ''}</p>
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
  return `<section class="rv-compare" aria-label="两版约束对照">
    ${column('已修复', compare.resolved, 'resolved')}
    ${column('仍在', compare.remaining, 'remaining')}
    ${column('新出现', compare.added, 'added')}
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
  return `<section class="rv" aria-label="表达约束核对">
    <header class="rv-head">
      <div>
        <h3>表达约束核对</h3>
        <p>${stage ? `${esc(STAGE_NAMES[stage] || '')}原话 · ` : ''}${esc(stats)}</p>
      </div>
      <div class="rv-meter" role="img" aria-label="适用约束 ${review.checks.length} 条，通过 ${passed.length} 条">
        ${review.checks.map(item => `<span class="rv-dot rv-dot-${item.status}" title="${esc(item.label)}"></span>`).join('')}
        <strong>${passed.length}/${review.checks.length}</strong>
      </div>
    </header>
    ${compareMarkup(review.compare)}
    ${focus ? flagCard(focus, true) : '<p class="rv-clear">' + icon('check', 15) + ' 这一版没有触发适用的表达约束。</p>'}
    ${others.length ? `<details class="rv-more"><summary>其余观察 ${others.length} 处（本轮不必改）</summary>${others.map(item => flagCard(item, false)).join('')}</details>` : ''}
    ${passed.length ? `<ul class="rv-passed" aria-label="已通过的约束">${passed.map(item => `<li>${icon('check', 13)} ${esc(item.label)}</li>`).join('')}</ul>` : ''}
  </section>`
}

// Shown before writing. Criteria are public; nothing here hints at content.
export function rulesMarkup() {
  return `<details class="rv-rules">
    <summary>${icon('info', 15)} 表达约束（提交后逐条核对原话）</summary>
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
        <span>${unaided ? '迁移通关' : '约束全过'}</span>
        <small>${unaided ? '新情境 · 无提示 · 约束全部通过' : '新情境约束全部通过 · 用过提示'}</small>
      </div>` : ''
  return `<section class="rv-trajectory" aria-label="本轮轨迹">
    <header><h3>本轮轨迹</h3>${stamp}</header>
    <ol>${rows.map(turn => {
      const flags = turn.review.checks.filter(item => item.status === 'flag').length
      return `<li>
        <span class="rv-step">${esc(STAGE_NAMES[turn.stage])}</span>
        ${verdictPill(turn.review, {compact: true})}
        <span class="rv-meter">${turn.review.checks.map(item => `<span class="rv-dot rv-dot-${item.status}" title="${esc(item.label)}"></span>`).join('')}</span>
        <span class="rv-count">${flags ? `${flags} 处待改` : '约束全过'}</span>
      </li>`
    }).join('')}</ol>
    <p class="rv-note">逐条核对的是这几版原话，不是能力分数。判定来自本轮目标，约束来自文字本身。</p>
  </section>`
}
