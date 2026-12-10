// The notebook is learner-authored. Text and local media never go to a coach endpoint.
const storageKey = 'yanjing.notebook.v1';
const dimensions = {
  M: ['主旨与任务', '听众能否说出你希望他理解或决定什么？'],
  O: ['组织与衔接', '哪两句之间的顺序帮助或妨碍听众跟上？'],
  L: ['依据与推理', '哪句话把事实、推断和适用条件接在了一起？'],
  E: ['概念与措辞', '哪个词能帮助听者分清两个相近的意思？'],
  R: ['倾听与回应', '哪里回应了对方实际提出的顾虑？'],
  D: ['可观察呈现', '你在刚播放的原音或画面中，实际听见或看见了什么？'],
  P: ['工作计划完整性', '谁在什么时候检查哪项交付或依赖？'],
  S: ['发散与收敛', '从哪些备选中按什么标准作了取舍？'],
};
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const field = (name, label, max = 1200) =>
  '<label>' + label + '<textarea name="' + name + '" maxlength="' + max + '" rows="3"></textarea></label>';
const options = entries => entries.map(([value, label])=>'<option value="' + esc(value) + '">' + esc(label) + '</option>').join('');

function getNotes() {
  try {
    const raw = JSON.parse(localStorage.getItem(storageKey));
    return Array.isArray(raw) ? raw.filter(note => note && typeof note.id === 'string') : [];
  } catch { return []; }
}

function noteText(note) {
  const lines = ['言境训练手记', '希望对方记住　' + note.intended, '我的原话　' + note.first];
  if (note.confidence) lines.push('表达前的把握　' + note.confidence);
  lines.push('回声来源　' + note.source, '复述　' + note.echo, '我的重讲　' + note.retry);
  if (Object.hasOwn(dimensions, note.dimension)) lines.push('自评维度　' + dimensions[note.dimension][0],
    '本次自评　' + note.rating, '观察依据　' + note.evidence);
  if (note.trap) lines.push('我命名的陷阱　' + note.trap);
  if (note.modality) lines.push('自评材料　' + note.modality);
  lines.push('下次只做　' + note.next);
  return lines.join('\n');
}

function download(name, contents, type) {
  const url = URL.createObjectURL(new Blob([contents], {type}));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(url), 1000);
}

// iCalendar content lines are folded by UTF-8 byte length (RFC 5545).
function calendarLine(value) {
  let lines = [], line = '', bytes = 0;
  const encoder = new TextEncoder();
  for (const character of value) {
    const size = encoder.encode(character).length;
    if (bytes + size > 75) { lines.push(line); line = ' '; bytes = 1; }
    line += character;
    bytes += size;
  }
  return [...lines, line].join('\r\n');
}
const calendarTime = date => date.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');

function makeCalendar(start, minutes) {
  const description = '打开言境的课程与快局。有续练卡就从下一项继续。首次先做 S07：12份材料里8份已核对、3份未收、1份缺数据，明天下午交，补齐时间待确认。向负责人用90秒说清进展、风险与下一步。先自己答，再按原话修一处并重讲，最后到新题检验。时长可以缩短。';
  return ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Dialogue Atlas//Practice//ZH-CN','BEGIN:VEVENT',
    'UID:' + calendarTime(start) + '-expression-practice@dialogue-atlas.local', 'DTSTAMP:' + calendarTime(new Date()),
    'DTSTART:' + calendarTime(start), 'DTEND:' + calendarTime(new Date(start.getTime() + minutes * 60000)),
    'SUMMARY:言境表达练习', 'DESCRIPTION:' + description, 'BEGIN:VALARM','TRIGGER:PT0M','ACTION:DISPLAY',
    'DESCRIPTION:从续练卡或第一份独立表达开始','END:VALARM','END:VEVENT','END:VCALENDAR',
  ].map(calendarLine).join('\r\n') + '\r\n';
}

export function openNotebook({root, icon}) {
  root.innerHTML = '<div class="notebook"><header class="page-heading"><div><h1>训练手记</h1><p>把想表达的意思和听众实际听到的内容放在一起，再自己说一次。</p></div></header>' +
    '<div class="nb-columns"><section class="nb-sheet"><div class="nb-title">' + icon('message', 22) + '<h2>听众回声</h2></div>' +
    '<form id="echo-form"><section data-step="0"><h3>先留下你的原话</h3>' +
    field('intended','你希望听众带走哪一个意思？',300) + field('first','按你自己的方式讲一遍') +
    '<label>听众能准确复述的把握<select name="confidence">' + options([['','暂不预测'],['三成','三成'],['五成','五成'],['七成','七成'],['九成','九成']]) +
    '</select></label><button type="button" class="nb-primary" data-next="0">收集听众回声</button></section>' +
    '<section data-step="1" hidden><h3>听众听到了什么？</h3><p>请一位自愿的听众用自己的话复述，再指出一处还想问的地方。独练时也可以换位复述。</p>' +
    '<label>这条复述来自<select name="source">' + options([['','请选择来源'],['自愿听者','自愿听者'],['自己换位复述','自己换位复述'],['模拟听众','模拟听众']]) + '</select></label>' +
    field('echo','记下实际收到或自己写下的复述') +
    '<div class="nb-actions"><button type="button" class="nb-secondary" data-back="0">上一步</button><button type="button" class="nb-primary" data-next="1">对照后重讲</button></div></section>' +
    '<section data-step="2" hidden><h3>对照后，再讲一次</h3><div class="nb-comparison"></div>' +
    field('retry','根据这次复述，你现在会怎么说？') + field('next','下次只想保留或改动什么？',300) +
    '<details class="nb-extra"><summary>再记一条观察或命名一个陷阱</summary><p>选一个与这次任务有关的维度。没有证据的维度记为未观察。</p>' +
    '<label>观察的维度<select name="dimension">' + options([['','未观察'], ...Object.entries(dimensions).map(([id,value])=>[id,value[0]])]) + '</select></label>' +
    '<div class="nb-observation" hidden><p data-criterion></p><label>我的观察<select name="rating" aria-label="我的观察">' + options([['','请按这次证据选择'],['0 · 尚未表现','0 · 尚未表现'],['1 · 部分表现','1 · 部分表现'],['2 · 本次清楚','2 · 本次清楚']]) +
    '</select></label>' + field('evidence','支持判断的一句原话或一个实际表现',400) + '</div>' +
    '<label>给自己反复遇到的陷阱起个名字<input name="trap" maxlength="32" placeholder="例如：把准时预计说成保证"></label>' +
    '</details><div class="nb-actions"><button type="button" class="nb-secondary" data-back="1">上一步</button><button type="submit" class="nb-primary">保存这份手记</button>' +
    '<button type="button" data-export class="nb-secondary">下载续练卡</button><button type="button" data-new class="nb-secondary" hidden>新记一份</button></div></section></form><p class="nb-status" role="status" aria-live="polite"></p></section>' +
    '<aside class="nb-side"><section class="nb-sheet"><div class="nb-title">' + icon('mic', 20) + '<h2>回听自己的表达</h2></div>' +
    '<p>选一段自己录制或获同意使用的音视频在本机回放，再记录实际听到或看到的细节。</p><label>本地音视频<input type="file" name="media" accept="audio/*,video/*"></label><div data-media></div></section>' +
    '<details class="nb-sheet"><summary>安排下次练习</summary><p>按设备当地时间生成带提醒的日历文件，导入你的日历后生效。</p>' +
    '<form id="nb-calendar"><label>练习时间<input type="datetime-local" name="date" required></label><label>时长<select name="minutes">' +
    options([['15','15 分钟'],['30','30 分钟'],['60','60 分钟'],['120','120 分钟']]) +
    '</select></label><button class="nb-secondary" type="submit">下载日历文件</button></form></details></aside></div>' +
    '<section class="nb-saved"><div data-traps></div><h2>已保存的手记</h2><div data-saved></div></section></div>';
  const form = root.querySelector('#echo-form');
  const fields = form.elements;
  const status = root.querySelector('.nb-status');
  let mediaUrl, modality = '', savedId = null;
  const focusStatus = text => { status.textContent = text; };
  const input = name => fields.namedItem(name);
  const value = name => input(name).value.trim();
  function requireValue(name, message) {
    if (value(name)) return true;
    const element = input(name);
    element.closest('details')?.setAttribute('open', '');
    focusStatus(message);
    element.focus();
    return false;
  }
  function showStep(index) {
    for (const part of form.querySelectorAll('[data-step]')) part.hidden = Number(part.dataset.step) !== index;
    form.querySelector('[data-step="' + index + '"] h3').tabIndex = -1;
    form.querySelector('[data-step="' + index + '"] h3').focus();
    status.textContent = '';
  }
  function evidenceFields() {
    const key = value('dimension');
    form.querySelector('.nb-observation').hidden = !key;
    form.querySelector('[data-criterion]').textContent = key ? dimensions[key][1] : '';
    input('dimension').querySelector('option[value="D"]').disabled = !modality;
  }
  function savedNotes() {
    const saved = root.querySelector('[data-saved]');
    const notes = getNotes();
    const traps = new Map();
    for (const note of notes) {
      if (note.trap && !traps.has(note.trap)) traps.set(note.trap, note);
      if (traps.size === 5) break;
    }
    root.querySelector('[data-traps]').innerHTML = traps.size ? '<h2>最近想留意的陷阱</h2><ul class="nb-traps">' +
      Array.from(traps, ([name,note])=>'<li><b>' + esc(name) + '</b> · ' + esc(note.next) + '</li>').join('') + '</ul>' : '';
    saved.innerHTML = notes.length ? notes.map(note => '<details class="nb-saved-note"><summary>' + esc(note.intended) +
      '</summary><p class="nb-attribution">' + esc(note.source) + (note.trap ? ' · ' + esc(note.trap) : '') +
      '</p><pre>' + esc(noteText(note)) + '</pre><button type="button" class="nb-secondary" data-download="' + esc(note.id) +
      '">下载这张卡</button></details>').join('') : '<p>完成一次听众回声后，可以把手记保存到当前浏览器。</p>';
  }
  function collect() {
    if (!requireValue('retry', '先写下你对照后的表达。') || !requireValue('next', '请留下一个下次能接着做的动作。')) return null;
    if (value('dimension') && (!requireValue('rating', '请选择这次可观察的表现。') || !requireValue('evidence', '请用一句原话或实际表现支持判断。'))) return null;
    const result = Object.fromEntries(['intended','first','confidence','source','echo','retry','next','dimension','rating','evidence','trap'].map(key=>[key,value(key)]));
    return {...result, modality, id:savedId || (globalThis.crypto?.randomUUID?.() ?? String(Date.now()) + Math.random().toString(36).slice(2))};
  }
  form.addEventListener('click', event=>{
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.next === '0' && requireValue('intended','请先写下你想表达的一个意思。') && requireValue('first','请留下你自己的第一版。')) showStep(1);
    if (button.dataset.next === '1' && requireValue('source','请标出这条反馈的实际来源。') && requireValue('echo','请留下听众实际说的话或自己的换位复述。')) {
      form.querySelector('.nb-comparison').innerHTML = '<div><b>我想表达</b><p>' + esc(value('intended')) + '</p></div><div><b>' + esc(value('source')) + '听到的意思</b><p>' + esc(value('echo')) + '</p></div>';
      showStep(2);
    }
    if ('back' in button.dataset) showStep(Number(button.dataset.back));
    if ('new' in button.dataset) {
      savedId = null;
      form.reset();
      button.hidden = true;
      const mediaInput = root.querySelector('[name="media"]');
      mediaInput.value = '';
      mediaInput.dispatchEvent(new Event('change'));
      showStep(0);
    }
    if ('export' in button.dataset) {
      const note = collect();
      if (note) download('言境-续练卡.txt', noteText(note), 'text/plain;charset=utf-8');
    }
  });
  input('dimension').addEventListener('change', evidenceFields);
  form.addEventListener('submit', event=>{
    event.preventDefault();
    if (form.querySelector('[data-step="2"]').hidden) return;
    const note = collect();
    if (!note) return;
    const notes = getNotes().filter(item=>item.id !== note.id);
    try { localStorage.setItem(storageKey, JSON.stringify([note, ...notes])); }
    catch { focusStatus('浏览器无法保存，可以下载续练卡保留这次练习。'); return; }
    savedId = note.id;
    form.querySelector('[data-new]').hidden = false;
    savedNotes();
    focusStatus('已保存在当前浏览器。再次保存会更新这一份手记。');
  });
  root.querySelector('[data-saved]').addEventListener('click', event=>{
    const id = event.target.closest('[data-download]')?.dataset.download;
    const note = id && getNotes().find(item=>item.id === id);
    if (note) download('言境-续练卡.txt', noteText(note), 'text/plain;charset=utf-8');
  });
  root.querySelector('[name="media"]').addEventListener('change', event=>{
    if (mediaUrl) URL.revokeObjectURL(mediaUrl);
    modality = '';
    if (value('dimension') === 'D') input('dimension').value = '';
    evidenceFields();
    const target = root.querySelector('[data-media]');
    target.replaceChildren();
    const file = event.target.files[0];
    if (!file) return;
    const video = file.type.startsWith('video/');
    if (!video && !file.type.startsWith('audio/')) { target.textContent = '请选浏览器可以播放的音频或视频。'; return; }
    const player = document.createElement(video ? 'video' : 'audio');
    mediaUrl = URL.createObjectURL(file);
    player.controls = true;
    player.preload = 'metadata';
    player.src = mediaUrl;
    player.addEventListener('playing', ()=>{ modality = video ? '本人回看视频' : '本人回听音频'; evidenceFields(); }, {once:true});
    player.addEventListener('error', ()=>{ target.textContent = '此文件无法在当前浏览器播放。'; });
    target.append(player);
  });
  root.querySelector('#nb-calendar').addEventListener('submit', event=>{
    event.preventDefault();
    const date = new Date(event.target.elements.date.value);
    if (Number.isNaN(date.getTime())) return;
    download('言境-下次练习.ics', makeCalendar(date, Number(event.target.elements.minutes.value)), 'text/calendar;charset=utf-8');
  });
  evidenceFields();
  savedNotes();
  return () => { if (mediaUrl) URL.revokeObjectURL(mediaUrl); };
}
