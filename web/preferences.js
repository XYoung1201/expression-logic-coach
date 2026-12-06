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
  const badge = local ? '无需密钥' : provider.configured ? '已配置' : '待配置';
  return `<article class="pref-provider">
    <div class="pref-provider-info">
      <span class="pref-provider-icon">${icon(local ? 'leaf' : 'cpu', 19)}</span>
      <div class="pref-provider-name"><h3>${name}</h3>
        ${provider.model ? `<p>${escapeHtml(provider.model)}</p>` : ''}
      </div>
      <span class="pref-provider-badge${provider.configured ? ' ready' : ''}">${badge}</span>
    </div>
    <div class="pref-provider-actions">
      ${env ? `<button type="button" class="pref-copy" data-copy="${env}" aria-label="复制 ${env}">
        <code>${env}</code><span class="pref-copy-icon">${icon('copy', 15)}</span>
        <span class="pref-copy-success">${icon('check', 15)}</span></button>` : '<span class="pref-provider-detail">内置教练反馈</span>'}
      <button type="button" class="pref-provider-select" aria-label="选择${name}" data-choice="${escapeHtml(provider.id)}"
        aria-pressed="${provider.id === activeId}" ${provider.configured ? '' : 'disabled'}>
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
          <p>本地教练开箱即用。在线服务需要服务端配置。</p></div>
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
      <div><h2>配置在线服务</h2><p>在运行言境的服务端设置卡片上的环境变量，用安全方式保存 API 密钥。更新服务配置后，在本页刷新配置状态。状态只反映服务端是否已设置密钥，实际连通性以练习请求为准。</p></div>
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

  providerGroup.addEventListener('click', async event => {
    const button = event.target.closest('button');
    if (!button) return;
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
      message.textContent = active?.configured ? '' : '当前保存的模型暂不可用。你可以选择其他已配置的模型。';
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
