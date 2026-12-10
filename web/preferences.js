import {clearKey, maskKey, readKey, saveKey, validKey} from './keys.js';

const MODES = [
  {id: 'guided', name: '分步引导', icon: 'layers', description: '每一步都有问题和句式提示，适合第一次练习。'},
  {id: 'adaptive', name: '按需提示', icon: 'bulb', description: '先独立作答，卡住时再打开提示。'},
  {id: 'open', name: '自由表达', icon: 'compass', description: '从自己的表达开始，提交后再看教练反馈。'},
];

const LOCAL = {id: 'local', name: '本地教练', configured: true, model: '本地规则', env: null};

const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[character]);

function heading(title, description, icon) {
  return `<header class="pref-heading">
    <div><h1>${title}</h1><p>${description}</p></div>
    <button type="button" class="pref-back">${icon('arrow-left', 16)}返回场景探索</button>
  </header>`;
}

function saveChoice(group, key, value, onChange, status, message) {
  if (onChange({[key]: value}) === false) return;
  for (const button of group.querySelectorAll('[data-choice]')) {
    button.setAttribute('aria-pressed', String(button.dataset.choice === value));
  }
  if (status) status.textContent = message;
}

export function renderTeachers({root, teachers, settings, portrait, icon, onChange, onExplore}) {
  const selected = teachers.find(teacher => teacher.id === settings.teacherId) || teachers[0];
  root.innerHTML = `<div class="pref-page pref-teachers">
    ${heading('教练团队', '同一场练习，换一位教练，就能换一个角度看自己的表达。', icon)}
    <div class="pref-teacher-grid" role="group" aria-label="选择练习教练">
      ${teachers.map(teacher => `<article class="pref-teacher">
        <div class="pref-portrait">
          <span class="pref-visually-hidden" role="img" aria-label="${escapeHtml(teacher.name)}的肖像"></span>
          <span class="pref-teacher-role">${escapeHtml(teacher.role)}</span>
        </div>
        <div class="pref-teacher-body">
          <h2>${escapeHtml(teacher.name)}</h2>
          <p class="pref-teacher-description">${escapeHtml(teacher.description)}</p>
          <p class="pref-teacher-style"><span>带练风格</span>${escapeHtml(teacher.style)}</p>
          <button type="button" class="pref-teacher-choice" aria-label="选择${escapeHtml(teacher.name)}"
            aria-pressed="${teacher === selected}" data-choice="${escapeHtml(teacher.id)}">
            <span class="pref-teacher-choose">选择教练${icon('arrow-right', 16)}</span>
            <span class="pref-teacher-current">${icon('check', 16)}当前教练</span>
          </button>
        </div>
      </article>`).join('')}
    </div>
    <p class="pref-note">${icon('info', 17)}教练选择用作新练习的默认设置，也可以在练习里临时更换。</p>
    <p class="pref-visually-hidden" role="status"></p>
  </div>`;
  root.querySelector('.pref-back').addEventListener('click', onExplore);
  const grid = root.querySelector('.pref-teacher-grid');
  const status = root.querySelector('[role="status"]');
  grid.querySelectorAll('.pref-teacher').forEach((card, index) => {
    const teacher = teachers[index];
    Object.assign(card.querySelector('.pref-portrait').style, portrait(teacher));
    card.querySelector('button').addEventListener('click', () => {
      saveChoice(grid, 'teacherId', teacher.id, onChange, status, `已选择${teacher.name}`);
    });
  });
}

function providerMarkup(provider, activeId, icon) {
  const local = provider.id === LOCAL.id;
  const name = escapeHtml(provider.name);
  const env = escapeHtml(provider.env);
  const id = escapeHtml(provider.id);
  const ownKey = local ? '' : readKey(provider.id);
  const usable = provider.configured || Boolean(ownKey);
  const badge = local ? '无需密钥' : ownKey ? '用你的密钥' : provider.configured ? '服务端测试密钥' : '待配置';
  const keyForm = local ? '' : `<form class="pref-key" data-provider="${id}" autocomplete="off">
      <label class="pref-key-label" for="pref-key-${id}">我的 ${name} 密钥<span>只存本浏览器</span></label>
      <div class="pref-key-row">
        <input id="pref-key-${id}" name="key" type="password" inputmode="text" spellcheck="false" autocomplete="off"
          placeholder="${ownKey ? '已保存 ' + escapeHtml(maskKey(ownKey)) : provider.configured ? '可选：填入后优先使用你的密钥' : '填入密钥后即可选择'}">
        <button type="submit" class="pref-key-save">保存</button>
        ${ownKey ? '<button type="button" class="pref-key-clear" data-key-clear>清除</button>' : ''}
      </div>
    </form>`;
  return `<article class="pref-provider">
    <div class="pref-provider-info">
      <span class="pref-provider-icon">${icon(local ? 'leaf' : 'cpu', 19)}</span>
      <div class="pref-provider-name"><h3>${name}</h3>
        ${provider.model ? `<p>${escapeHtml(provider.model)}</p>` : ''}
      </div>
      <span class="pref-provider-badge${usable ? ' ready' : ''}">${badge}</span>
    </div>
    ${keyForm}
    <div class="pref-provider-actions">
      ${env ? `<button type="button" class="pref-copy" data-copy="${env}" aria-label="复制服务端变量名 ${env}">
        <code>${env}</code><span class="pref-copy-icon">${icon('copy', 15)}</span>
        <span class="pref-copy-success">${icon('check', 15)}</span></button>` : '<span class="pref-provider-detail">内置规则反馈，不联网</span>'}
      <button type="button" class="pref-provider-select" aria-label="选择${name}" data-choice="${id}"
        aria-pressed="${provider.id === activeId}" ${usable ? '' : 'disabled'}>
        <span class="pref-provider-active">${icon('check', 14)}当前选择</span>
        <span class="pref-provider-inactive">选择</span>
      </button>
    </div>
  </article>`;
}

export async function renderSettings({root, settings, icon, onChange, onExplore}) {
  let selectedProvider = settings.provider || LOCAL.id;
  let pending;
  root.innerHTML = `<div class="pref-page pref-settings">
    ${heading('模型设置', '选择练习使用的反馈模型，也可以调整教练提供提示的方式。', icon)}
    <div class="pref-settings-layout">
      <section class="pref-panel pref-model-panel" aria-labelledby="pref-provider-title">
        <header class="pref-panel-heading"><div><h2 id="pref-provider-title">反馈模型</h2>
          <p>在线模型陪你走完「先说一遍、改一改再说、换个场合说」三步，并像真实听者那样回应你的原话。本地教练不联网，开箱即用。</p></div>
          <button type="button" class="pref-refresh">${icon('refresh', 17)}刷新配置</button>
        </header>
        <div class="pref-provider-message" role="status"></div>
        <div class="pref-provider-grid" role="group" aria-label="选择反馈模型"></div>
      </section>
      <section class="pref-panel pref-mode-panel" aria-labelledby="pref-mode-title">
        <header class="pref-panel-heading"><div><h2 id="pref-mode-title">练习提示</h2>
          <p>设置新练习中能看到多少提示。</p></div></header>
        <div class="pref-mode-grid" role="group" aria-label="选择练习提示模式">
          ${MODES.map(mode => `<button type="button" class="pref-mode" data-choice="${mode.id}"
            aria-pressed="${mode.id === (settings.mode || 'adaptive')}" aria-label="${mode.name}" aria-describedby="pref-mode-${mode.id}">
            <span class="pref-mode-icon">${icon(mode.icon, 19)}</span>
            <span class="pref-mode-detail"><strong>${mode.name}</strong><span id="pref-mode-${mode.id}">${mode.description}</span></span>
            <span class="pref-mode-check" aria-hidden="true">${icon('check', 14)}</span>
          </button>`).join('')}
        </div>
      </section>
    </div>
    <aside class="pref-config-help">
      <span class="pref-help-icon">${icon('info', 20)}</span>
      <div><h2>你的密钥怎样被使用</h2>
        <p>你填写的密钥只保存在当前浏览器（localStorage），不会上传保存到服务器。每次提交练习时，它随这一次请求经 HTTPS 发给本站服务端，服务端只在内存中用它调用你选的模型，不写入磁盘、不记日志、不回传给页面，请求结束即丢弃。点「清除」或清除浏览器数据即可删除。</p>
        <p>没有填写密钥时：若服务端配置了测试密钥（标为「服务端测试密钥」），就用它；否则使用本地教练。模型请求失败或输出不合规，也会改用本地教练并在反馈里注明。练习原话会发给所选的模型服务商，介意的话请选本地教练。</p></div>
    </aside>
    <p class="pref-setting-feedback" role="status"></p>
  </div>`;
  root.querySelector('.pref-back').addEventListener('click', onExplore);
  const modeGroup = root.querySelector('.pref-mode-grid');
  const providerGroup = root.querySelector('.pref-provider-grid');
  const feedback = root.querySelector('.pref-setting-feedback');
  const message = root.querySelector('.pref-provider-message');
  const refresh = root.querySelector('.pref-refresh');

  for (const button of modeGroup.querySelectorAll('button')) {
    button.addEventListener('click', () => {
      saveChoice(modeGroup, 'mode', button.dataset.choice, onChange, feedback, `练习提示已设为${button.getAttribute('aria-label')}`);
    });
  }

  let lastProviders = [LOCAL];
  providerGroup.addEventListener('submit', event => {
    const form = event.target.closest('.pref-key');
    if (!form) return;
    event.preventDefault();
    const input = form.elements.key;
    const provider = form.dataset.provider;
    const label = form.closest('article').querySelector('h3').textContent;
    if (!validKey(input.value)) {
      feedback.textContent = '密钥格式不对：应为 8 到 256 个字符，不含空格。';
      input.focus();
      return;
    }
    if (!saveKey(provider, input.value)) {
      feedback.textContent = '浏览器存储不可用，密钥未保存。';
      return;
    }
    input.value = '';
    showProviders(lastProviders);
    feedback.textContent = `已在本浏览器保存 ${label} 密钥。练习时只随请求发送，服务端不保存。`;
  });

  providerGroup.addEventListener('click', async event => {
    const button = event.target.closest('button');
    if (!button || button.type === 'submit') return;
    if (button.hasAttribute('data-key-clear')) {
      const provider = button.closest('.pref-key').dataset.provider;
      clearKey(provider);
      const entry = lastProviders.find(item => item.id === provider);
      if (selectedProvider === provider && !entry?.configured) {
        onChange({provider: LOCAL.id});
        selectedProvider = LOCAL.id;
      }
      showProviders(lastProviders);
      feedback.textContent = '已从本浏览器删除这把密钥。';
      return;
    }
    if (button.dataset.copy) {
      try {
        await navigator.clipboard.writeText(button.dataset.copy);
        providerGroup.querySelector('[data-copied]')?.removeAttribute('data-copied');
        button.setAttribute('data-copied', '');
        feedback.textContent = `已复制 ${button.dataset.copy}`;
      } catch {
        const code = button.querySelector('code');
        const selection = document.getSelection();
        const range = document.createRange();
        range.selectNodeContents(code);
        selection.removeAllRanges();
        selection.addRange(range);
        feedback.textContent = '已选中变量名，请使用系统复制命令。';
      }
    } else {
      saveChoice(providerGroup, 'provider', button.dataset.choice, patch => {
        if (onChange(patch) === false) return false;
        selectedProvider = patch.provider;
      }, feedback, `反馈模型已设为${button.closest('article').querySelector('h3').textContent}`);
    }
  });

  function showProviders(providers) {
    lastProviders = providers;
    providerGroup.innerHTML = providers.map(provider => providerMarkup(provider, selectedProvider, icon)).join('');
  }

  async function loadProviders() {
    pending?.abort();
    const request = new AbortController();
    pending = request;
    refresh.setAttribute('aria-disabled', 'true');
    providerGroup.setAttribute('aria-busy', 'true');
    message.textContent = '正在读取模型配置…';
    try {
      const response = await fetch('/api/providers', {cache: 'no-store', signal: request.signal});
      if (!response.ok) throw new Error('无法读取配置');
      const {providers} = await response.json();
      if (!Array.isArray(providers)) throw new Error('模型配置格式无效');
      if (request.signal.aborted) return;
      const visibleProviders = [LOCAL, ...providers.filter(provider => provider?.id && provider.id !== LOCAL.id)];
      showProviders(visibleProviders);
      const active = visibleProviders.find(provider => provider.id === selectedProvider);
      const usable = active && (active.configured || active.id === LOCAL.id || readKey(active.id));
      message.textContent = usable ? '' : '当前保存的模型暂不可用。你可以填入自己的密钥，或选择其他可用的模型。';
    } catch {
      if (request.signal.aborted) return;
      showProviders([LOCAL]);
      message.innerHTML = '<span>暂时无法读取模型配置。</span><button type="button">重试</button>';
      message.querySelector('button').addEventListener('click', () => {
        refresh.focus();
        void loadProviders();
      });
    } finally {
      if (!request.signal.aborted) {
        providerGroup.removeAttribute('aria-busy');
        refresh.removeAttribute('aria-disabled');
      }
    }
  }

  refresh.addEventListener('click', () => {
    if (!refresh.hasAttribute('aria-disabled')) void loadProviders();
  });
  showProviders([LOCAL]);
  void loadProviders();
  return () => pending?.abort();
}
