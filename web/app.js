import {icon} from './icons.js';
import {openStudio} from './studio.js';
import {renderTeachers, renderSettings} from './preferences.js';

const root = document.querySelector('#main-content');
const searchBox = document.querySelector('#search-input');
const nav = document.querySelector('#sidebar-nav');
const menuTrigger = document.querySelector('.menu-trigger');
const sceneName = id => '/media/scenes/' + id + '.webp';
const asArt = url => ({backgroundImage: 'url("' + url + '")', backgroundSize: 'cover', backgroundPosition: 'center'});
const artwork = scene => asArt(sceneName(scene.art));
const portrait = teacher => asArt('/media/teachers/' + teacher.portrait + '.webp');
const termArtwork = (scene, index) => asArt('/media/words/' + scene.art + '-' + index + '.webp');
const html = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[char]));
const groupIcons = {social:'message', work:'briefcase', public:'mic', concept:'bulb', island:'island'};
const providerNames = {local:'本地模拟教练',openai:'OpenAI',anthropic:'Anthropic',gemini:'Gemini',deepseek:'DeepSeek',qwen:'通义千问'};
const routes = [
  {id:'explore', label:'场景探索', icon:'compass'},
  {id:'teachers', label:'教练团队', icon:'users'},
  {id:'favorites', label:'我的收藏', icon:'bookmark'},
  {id:'history', label:'练习记录', icon:'history'},
  {id:'settings', label:'模型设置', icon:'sliders'},
];
const prefix = 'yanjing.v1.';
function read(key, fallback, storage = localStorage) {
  try { return JSON.parse(storage.getItem(prefix + key)) ?? fallback; }
  catch { return fallback; }
}
function write(key, value, storage = localStorage) {
  try { storage.setItem(prefix + key, JSON.stringify(value)); return true; }
  catch { toast('浏览器存储暂不可用，本页仍可继续练习。'); return false; }
}
const initialSettings = read('settings', {});
const settings = {teacherId: initialSettings.teacherId || 'lin', provider: initialSettings.provider || 'local',
  mode: ['guided','adaptive','open'].includes(initialSettings.mode) ? initialSettings.mode : 'adaptive'};
const savedStars = read('favorites', []);
const favorites = new Set(Array.isArray(savedStars) ? savedStars : []);
const savedRecords = read('records', []);
const records = Array.isArray(savedRecords) ? savedRecords : [];
const storedDrafts = read('drafts', {}, sessionStorage);
const drafts = storedDrafts && typeof storedDrafts === 'object' && !Array.isArray(storedDrafts) ? storedDrafts : {};
const filters = {group:'all', category:'all', difficulty:'all', query:'', limit:9};
let catalog, view = 'explore', slide = 0, cleanup, toastTimer, renderVersion = 0;
let sceneIndex, teacherIndex;
const featured = [
  {id:'harbor', kind:'群岛委托', copy:'渡船刚刚靠岸，去码头和陌生人打个招呼。'},
  {id:'dinner', kind:'人情往来', copy:'举起手中的茶杯，把祝意说得自然，也给彼此留一点余地。'},
  {id:'progress', kind:'职场练习', copy:'开会前的几分钟，把项目的进展和需要的支持说清楚。'},
];
function toast(message) {
  const el = document.querySelector('#status-toast');
  el.textContent = message;
  el.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('visible'), 2150);
}
function closeMenu(returnFocus = false) {
  const wasOpen = document.body.classList.contains('menu-open');
  document.body.classList.remove('menu-open');
  document.querySelector('.page-column').inert=false;
  menuTrigger.setAttribute('aria-expanded','false');
  if (returnFocus && wasOpen) menuTrigger.focus();
}
function navigate(id) {
  if (location.hash === '#' + id) renderRoute();
  else location.hash = id;
}
function renderNav() {
  function links(section) {
    return section.map(route => {
      const active = route.id === view || (route.id === 'explore' && view === 'practice');
      return '<a class="nav-item'+(active?' active':'')+'" href="#'+route.id+'"'+(active?' aria-current="page"':'')+'>'+icon(route.icon,19)+'<span>'+route.label+'</span>'+
        (route.id === 'favorites' && favorites.size ? '<small aria-hidden="true">'+favorites.size+'</small>':'')+'</a>';
    }).join('');
  }
  nav.innerHTML = '<div class="nav-group"><p>学习空间</p>'+links(routes.slice(0,2))+'</div><div class="nav-group"><p>个人空间</p>'+links(routes.slice(2))+'</div>';
  const mentor = teacherIndex.get(settings.teacherId) || catalog.teachers[0];
  const box = document.querySelector('#active-mentor');
  box.innerHTML = '<span class="nav-avatar"></span><span><small>当前教练</small><strong>'+html(mentor.name)+'</strong></span>'+icon('chevron-right',15);
  box.setAttribute('aria-label','更换当前教练：'+mentor.name);
  Object.assign(box.querySelector('.nav-avatar').style, portrait(mentor));
}
function savedSettings(patch) {
  Object.assign(settings,patch);
  write('settings',settings);
  renderNav();
}
function galleryHeading(title, description, action = '') {
  return '<div class="page-heading"><div><h1>'+title+'</h1><p>'+description+'</p></div>'+action+'</div>';
}
function featureMarkup() {
  const item = featured[slide], scene = sceneIndex.get(item.id);
  const url = slide === 0 ? '/media/harbor.webp' : sceneName(scene.art);
  return '<div class="feature-art" style="background-image:url(&quot;'+url+'&quot;)"></div><div class="feature-shade"></div>'+
    '<div class="feature-motion" aria-hidden="true"><i></i><i></i><i></i></div>'+
    '<div class="feature-copy"><div class="feature-kicker">'+icon('stars',17)+'精选场景<span></span>'+html(item.kind)+'</div>'+
    '<h2 class="feature-title">'+html(scene.title)+'</h2><p>'+html(item.copy)+'</p>'+
    '<a class="feature-launch" href="#practice/'+scene.id+'">进入场景 '+icon('arrow-right',18)+'</a></div>'+
    '<div class="feature-controls"><div class="feature-dots">'+featured.map((_,i)=>'<button type="button" data-slide="'+i+'" class="'+(i===slide?'current':'')+'" aria-label="显示精选场景'+(i+1)+'" aria-pressed="'+(i===slide)+'"></button>').join('')+'</div>'+
    '<button type="button" class="feature-arrow" aria-label="上一个精选场景" data-slide="'+((slide+featured.length-1)%featured.length)+'">'+icon('chevron-left',16)+'</button>'+
    '<button type="button" class="feature-arrow" aria-label="下一个精选场景" data-slide="'+((slide+1)%featured.length)+'">'+icon('chevron-right',16)+'</button></div>';
}
function updateFeature(focusLabel) {
  const hero = document.querySelector('.feature');
  if (!hero) return;
  hero.innerHTML = featureMarkup();
  hero.dataset.feature = featured[slide].id;
  if (focusLabel) [...hero.querySelectorAll('button')].find(btn=>btn.getAttribute('aria-label') === focusLabel)?.focus({preventScroll:true});
}
function filterLists() {
  const from = view === 'favorites' ? catalog.scenes.filter(s=>favorites.has(s.id)) : catalog.scenes;
  const q = filters.query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return from.filter(s => {
    if (filters.group !== 'all' && s.group !== filters.group) return false;
    if (filters.category !== 'all' && s.category !== filters.category) return false;
    if (filters.difficulty !== 'all' && s.difficulty !== filters.difficulty) return false;
    const text = [s.title,s.category,s.description,s.listener,catalog.groups.find(g=>g.id === s.group)?.label,
      ...s.terms.flatMap(t=>[t.word,t.meaning])].join(' ').toLowerCase();
    return q.every(term=>text.includes(term));
  });
}
function card(scene) {
  const isSaved = favorites.has(scene.id), level = {'入门':'easy','进阶':'medium','挑战':'hard'}[scene.difficulty];
  return '<article class="scene-card"><a class="scene-link" href="#practice/'+scene.id+'">'+
    '<div class="card-image"><img loading="lazy" decoding="async" src="'+sceneName(scene.art)+'" alt="">'+
    '<span class="card-difficulty '+level+'"><i></i>'+html(scene.difficulty)+'</span></div>'+
    '<div class="card-copy"><div class="card-meta"><span>'+icon(groupIcons[scene.group],14)+html(scene.category)+'</span><span>'+icon('clock',13)+scene.minutes+' 分钟</span></div>'+
    '<h3>'+html(scene.title)+'</h3><p>'+html(scene.description)+'</p><div class="card-terms">'+
    scene.terms.slice(0,3).map(t=>'<span>'+html(t.word)+'</span>').join('')+'</div></div></a>'+
    '<button type="button" class="card-bookmark'+(isSaved?' marked':'')+'" data-bookmark="'+scene.id+'" aria-pressed="'+isSaved+'" aria-label="'+(isSaved?'取消收藏':'收藏')+'：'+html(scene.title)+'" title="'+(isSaved?'取消收藏':'收藏场景')+'">'+icon('bookmark',17)+'</button></article>';
}
function emptyState(symbol, title, message, action) {
  return '<div class="empty-state"><span class="empty-icon">'+icon(symbol,28)+'</span><h2>'+title+'</h2><p>'+message+'</p>'+action+'</div>';
}
function resetFilters() {
  Object.assign(filters,{group:'all',category:'all',difficulty:'all',query:'',limit:9});
  searchBox.value='';
}
function filterMarkup() {
  const groups=[{id:'all',label:'全部场景'},...catalog.groups];
  const categories = catalog.scenes.filter(s=>filters.group==='all'||s.group===filters.group).map(s=>s.category);
  const options = (items,selected,all) => '<option value="all">'+all+'</option>'+[...new Set(items)].map(v=>'<option value="'+html(v)+'"'+(v===selected?' selected':'')+'>'+html(v)+'</option>').join('');
  const advanced = (filters.category!=='all') + (filters.difficulty!=='all');
  return '<div class="catalog-head"><div class="section-title"><h2>'+(view==='favorites'?'收藏的场景':'场景图鉴')+'</h2><span id="results-count"></span></div>'+
    '<div class="filter-wrap"><button class="filter-toggle" aria-expanded="false" aria-controls="filter-popover" type="button" data-action="filter">'+icon('sliders',16)+'筛选'+(advanced?' · '+advanced:'')+'</button>'+
    '<div class="filter-popover" id="filter-popover" hidden><label>场合范围<select id="filter-category">'+options(categories,filters.category,'全部场合')+'</select></label>'+
    '<label>练习难度<select id="filter-difficulty">'+options(['入门','进阶','挑战'],filters.difficulty,'全部难度')+'</select></label>'+
    '<button class="quiet-link" type="button" data-action="clear-advanced">清除筛选</button></div></div></div>'+
    '<div class="group-tabs" aria-label="场景类别">'+ groups.map(g=>'<button type="button" data-group="'+g.id+'" aria-pressed="'+(filters.group===g.id)+'" class="group-pill'+(filters.group===g.id?' chosen':'')+'">'+icon(groupIcons[g.id]||'grid',15)+g.label+'</button>').join('')+'</div>';
}
function refreshCards() {
  if (!root.querySelector('#cards-area')) return;
  const scenes=filterLists(), resultBox=root.querySelector('#cards-area');
  root.querySelector('#results-count').textContent=scenes.length+' 个场景';
  root.querySelector('[data-action=random]')?.toggleAttribute('disabled',!scenes.length);
  if (!scenes.length) {
    const noSaved=view==='favorites'&&!favorites.size;
    resultBox.innerHTML=emptyState(noSaved?'bookmark':'search',noSaved?'还没有收藏场景':'没有找到匹配的场景',noSaved?'点击场景插画上的书签，就能在这里找到它。':'试试另一个词语，或清除当前筛选。',
      noSaved?'<a href="#explore" class="solid-btn">探索场景 '+icon('arrow-right',16)+'</a>':'<button type="button" class="solid-btn" data-action="reset">清除搜索和筛选</button>');
    return;
  }
  resultBox.innerHTML='<div class="card-grid">'+scenes.slice(0,filters.limit).map(card).join('')+'</div>'+
    (scenes.length>filters.limit?'<div class="load-more"><button type="button" class="outline-btn" data-action="more">更多场景 '+icon('chevron-down',15)+'</button></div>':'');
}
function renderFilters() { root.querySelector('#gallery-controls').innerHTML=filterMarkup(); refreshCards(); }
function gallery() {
  const favorite=view==='favorites';
  root.innerHTML=galleryHeading(favorite?'我的收藏':'场景探索',favorite?'回到喜欢的场景，换一个词语再练一次。':'选择一个情境，在对话中练习表达与思考。',
    '<button class="outline-btn random-btn" data-action="random" type="button">'+icon('dice',17)+'随机练习</button>')+
    (favorite?'':'<section class="feature" aria-label="精选场景"></section>')+
    '<section class="scene-gallery"><div id="gallery-controls"></div><div id="cards-area"></div></section>';
  updateFeature(); renderFilters();
}
function renderHistory() {
  const incomplete = Object.values(drafts).filter(d=>d && sceneIndex.has(d.sceneId) && d.phase !== 'prepare');
  function historyItem(item, draft) {
    const scene=sceneIndex.get(item.sceneId);
    if (!scene) return '';
    const teacher=teacherIndex.get(item.teacherId);
    const date=item.savedAt ? new Date(item.savedAt).toLocaleDateString('zh-CN',{month:'short',day:'numeric'}) : '';
    const summary = '<div class="record-summary"><img src="'+sceneName(scene.art)+'" alt=""><div><strong>'+html(scene.title)+'</strong>'+
      '<p>'+html([item.word,teacher?.name,draft?'已暂停':item.complete===false?'提前结束':'完成三轮',draft?'':date].filter(Boolean).join(' · '))+'</p></div></div>';
    if (draft) return '<a class="record" href="#practice/'+scene.id+'">'+summary+'<span class="record-action">继续练习 '+icon('arrow-right',16)+'</span></a>';
    const stageNames={first:'初次表达',retry:'自己重讲',transfer:'换境迁移'};
    return '<details class="record-details"><summary>'+summary+'<span class="record-action">查看复盘 '+icon('chevron-down',16)+'</span></summary><div class="record-turns">'+
      (item.turns||[]).map(t=>'<section><h3>'+html(stageNames[t.stage]||'本轮表达')+'</h3><blockquote>'+html(t.answer)+'</blockquote>'+
        '<small class="record-source">'+html([providerNames[t.source]||t.source,item.hints?.includes(t.stage)?'使用提示':'',item.examples?.includes(t.stage)?'查看用例':''].filter(Boolean).join(' · '))+'</small>'+
        (t.fallback?'<p>'+html(t.fallback)+'</p>':'')+'<p>'+html(t.feedback)+'</p></section>').join('')+
      '<a class="quiet-link" href="#practice/'+scene.id+'">再练一次 '+icon('arrow-right',16)+'</a></div></details>';
  }
  root.innerHTML=galleryHeading('练习记录','接续本标签页暂停的练习，回看你已保存的表达与反馈。')+
    (incomplete.length?'<section class="record-section"><h2>待续练习</h2>'+incomplete.map(d=>historyItem(d,true)).join('')+'</section>':'')+
    (records.length?'<section class="record-section"><h2>已保存的复盘</h2>'+records.map(r=>historyItem(r,false)).join('')+'</section>':
      !incomplete.length?emptyState('history','还没有练习记录','走完初次表达、重讲和迁移后，可以把本轮复盘保存在此浏览器。','<a href="#explore" class="solid-btn">选择场景 '+icon('arrow-right',16)+'</a>'):'');
}
function saveDraft(id, draft) {
  if (draft) drafts[id]=draft;
  else delete drafts[id];
  write('drafts',drafts,sessionStorage);
}
async function renderRoute() {
  if (!catalog) return;
  const version=++renderVersion;
  if (typeof cleanup==='function') cleanup();
  cleanup=null;
  const [target,sceneId]=location.hash.slice(1).split('/');
  const practice=target==='practice' && sceneIndex.has(sceneId);
  const previousView=view;
  view=practice?'practice':routes.some(r=>r.id===target)?target:'explore';
  if (view !== previousView && (view==='favorites' || previousView==='favorites')) resetFilters();
  closeMenu();
  const title=practice?sceneIndex.get(sceneId).title:routes.find(r=>r.id===view).label;
  document.title=title+' · 言境'; document.querySelector('#breadcrumb-current').textContent=title;
  renderNav();
  root.className='main-content view-'+view;
  root.removeAttribute('data-group');
  window.scrollTo({top:0,behavior:'instant'});
  if (view==='explore'||view==='favorites') { gallery(); return; }
  if (view==='history') { renderHistory(); return; }
  // Each view has its own mount, so a slow response cannot overwrite a newer route.
  const mount=document.createElement('div');
  root.replaceChildren(mount);
  const common={root:mount, teachers:catalog.teachers, settings, portrait, icon, onChange:savedSettings, onExplore:()=>navigate('explore')};
  let dispose;
  if (view==='teachers') dispose=renderTeachers(common);
  if (view==='settings') dispose=await renderSettings(common);
  if (practice) {
    root.dataset.group=sceneIndex.get(sceneId).group;
    dispose=openStudio({...common, scene:sceneIndex.get(sceneId), artwork, termArtwork, initialDraft:drafts[sceneId],
      saveDraft:d=>saveDraft(sceneId,d), onExit:()=>navigate('explore'),
      onFinish:result=>{
        const completed={...result,savedAt:new Date().toISOString()};
        const next=[completed,...records];
        if (!write('records',next)) throw new Error('存储空间不足，未能保存复盘。');
        records.splice(0,records.length,...next); saveDraft(sceneId,null);
        navigate('history'); toast('本轮复盘已保存');
      }});
  }
  if (version === renderVersion) cleanup=dispose;
  else if (typeof dispose==='function') dispose();
}
function closePopover() {
  const popover=root.querySelector('#filter-popover');
  if (popover && !popover.hidden) {
    popover.hidden=true;
    root.querySelector('.filter-toggle').setAttribute('aria-expanded','false');
    return true;
  }
  return false;
}
root.addEventListener('click', event=>{
  const btn=event.target.closest('button');
  if (!btn) return;
  if (btn.dataset.slide !== undefined) { slide=Number(btn.dataset.slide); updateFeature(btn.getAttribute('aria-label')); return; }
  if (btn.dataset.bookmark) {
    const id=btn.dataset.bookmark, marked=!favorites.has(id);
    if (marked) favorites.add(id); else favorites.delete(id);
    write('favorites',[...favorites]);
    if (view==='favorites') refreshCards();
    else { btn.classList.toggle('marked',marked); btn.setAttribute('aria-pressed',String(marked)); btn.setAttribute('aria-label',(marked?'取消收藏':'收藏')+'：'+sceneIndex.get(id).title); btn.title=marked?'取消收藏':'收藏场景'; }
    renderNav(); toast(marked?'已加入我的收藏':'已取消收藏'); return;
  }
  if (btn.dataset.group) {
    filters.group=btn.dataset.group; filters.category='all'; filters.limit=9; renderFilters();
    root.querySelector('[data-group="'+filters.group+'"]')?.focus({preventScroll:true}); return;
  }
  switch (btn.dataset.action) {
    case 'filter': {
      const el=root.querySelector('#filter-popover'); el.hidden=!el.hidden; btn.setAttribute('aria-expanded',String(!el.hidden)); break;
    }
    case 'clear-advanced': filters.category='all'; filters.difficulty='all'; filters.limit=9; renderFilters(); root.querySelector('.filter-toggle').focus(); break;
    case 'more': {
      const n=filters.limit; filters.limit+=9; refreshCards(); const next=root.querySelectorAll('.scene-link')[n]; next?.focus({preventScroll:true}); break;
    }
    case 'reset': resetFilters(); renderFilters(); searchBox.focus(); break;
    case 'random': {
      const scenes=filterLists(); if (scenes.length) navigate('practice/'+scenes[Math.floor(Math.random()*scenes.length)].id); break;
    }
  }
});
root.addEventListener('change',event=>{
  if (!['filter-category','filter-difficulty'].includes(event.target.id)) return;
  filters[event.target.id==='filter-category'?'category':'difficulty']=event.target.value;
  filters.limit=9; renderFilters();
  root.querySelector('.filter-toggle').focus();
});
document.addEventListener('click',e=>{if(!e.target.closest('.filter-wrap'))closePopover();});
searchBox.addEventListener('input',()=>{
  filters.query=searchBox.value; filters.limit=9;
  if (!['explore','favorites'].includes(view)) navigate('explore');
  else refreshCards();
});
menuTrigger.addEventListener('click',()=>{
  const open=document.body.classList.toggle('menu-open');
  document.querySelector('.page-column').inert=open;
  menuTrigger.setAttribute('aria-expanded',String(open));
  if (open) nav.querySelector('[aria-current]')?.focus();
});
window.matchMedia('(max-width:760px)').addEventListener('change',e=>{if(!e.matches)closeMenu();});
document.querySelector('.sidebar-shade').addEventListener('click',()=>closeMenu(true));
document.querySelector('.sidebar').addEventListener('click',e=>{if(e.target.closest('a'))closeMenu();});
document.querySelector('.skip-link').addEventListener('click',e=>{e.preventDefault();root.focus();});
document.addEventListener('keydown',e=>{
  if (e.key==='Escape') {
    if (closePopover()) root.querySelector('.filter-toggle')?.focus();
    else closeMenu(true);
  }
  if (e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.target.closest('input,textarea,select,[contenteditable]')) {
    e.preventDefault(); searchBox.focus(); searchBox.select();
  }
});
window.addEventListener('hashchange',renderRoute);
document.querySelectorAll('[data-icon]').forEach(el=>{el.innerHTML=icon(el.dataset.icon,el.classList.contains('workspace-icon')?15:18);});
async function start() {
  try {
    const response=await fetch('/catalog.json');
    if (!response.ok) throw new Error('catalog');
    catalog=await response.json();
    sceneIndex=new Map(catalog.scenes.map(s=>[s.id,s])); teacherIndex=new Map(catalog.teachers.map(t=>[t.id,t]));
    await renderRoute();
  } catch {
    root.innerHTML=emptyState('refresh','暂时无法打开图鉴','请检查应用服务后重新加载。','<button type="button" class="solid-btn" id="retry-start">重新加载</button>');
    root.querySelector('#retry-start').onclick=()=>location.reload();
  }
}
start();
