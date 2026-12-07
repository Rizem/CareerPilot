(() => {
  'use strict';
  const root = document.documentElement;
  const dataEl = document.getElementById('site-data');
  if (!dataEl) return;
  const data = JSON.parse(dataEl.textContent);
  root.classList.add('js');
  const $ = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const pressed = (buttons, selected) => buttons.forEach(b => b.setAttribute('aria-pressed', String(b === selected)));
  const number = n => String(n + 1).padStart(2, '0');
  const media = name => `${data.base}assets/${name}`;
  const menu = document.querySelector('.mobile-nav');
  const nav = $('nav');
  function closeMenu() { nav.classList.remove('open'); menu.setAttribute('aria-expanded', 'false'); }
  menu.addEventListener('click', () => { const open = nav.classList.toggle('open'); menu.setAttribute('aria-expanded', String(open)); });
  nav.addEventListener('click', e => { if (e.target.closest('a')) closeMenu(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && nav.classList.contains('open')) { closeMenu(); menu.focus(); } });

  // Authentic, local gallery. No network request beyond loading static media.
  const screenButtons = all('[data-screen]');
  const gallery = $('gallery-img');
  const source = $('gallery-source');
  const dialog = $('lightbox');
  let currentScreen = 0;
  function showScreen(index, updateDialog = false) {
    currentScreen = (index + data.screens.length) % data.screens.length;
    const s = data.screens[currentScreen];
    if (!s) return;
    $('gallery-picture').hidden = !!s.demo;
    $('gallery-demo').hidden = !s.demo;
    $('zoom').hidden = !!s.demo;
    $('gallery-label').textContent = s.caption;
    pressed(screenButtons, screenButtons[currentScreen]);
    if(s.demo) return;
    source.srcset = `${media(`${s.image}-780.webp`)} 780w, ${media(`${s.image}.webp`)} ${s.image === 'analytics' ? 1460 : 1560}w`;
    source.sizes = '(max-width: 760px) 94vw, 1000px';
    gallery.src = media(`${s.image}.png`);
    gallery.alt = s.alt;
    gallery.width = s.image === 'analytics' ? 1460 : 1560;
    gallery.height = s.image === 'analytics' ? 940 : 920;
    $('gallery-label').textContent = s.caption;
    pressed(screenButtons, screenButtons[currentScreen]);
    if (updateDialog) { $('large-img').src = media(`${s.image}.png`); $('large-img').alt = s.alt; $('large-img').width = gallery.width; $('large-img').height = gallery.height; $('large-caption').textContent = s.caption; }
  }
  screenButtons.forEach((button, i) => button.addEventListener('click', () => showScreen(i)));
  $('zoom').addEventListener('click', () => { showScreen(currentScreen, true); dialog.showModal(); $('close-zoom').focus(); });
  $('close-zoom').addEventListener('click', () => dialog.close());
  $('lightbox-prev').hidden=true;
  $('lightbox-next').hidden=true;
  dialog.addEventListener('close', () => $('zoom').focus());

  // Deterministic examples only. No model requests or personal inputs.
  const mission = all('[data-step]');
  function bindStageControls(kind,buttons){
    const prev=document.querySelector(`[data-${kind}-prev]`),next=document.querySelector(`[data-${kind}-next]`);
    const active=()=>buttons.findIndex(b=>b.getAttribute('aria-pressed')==='true');
    const select=delta=>buttons[(active()+delta+buttons.length)%buttons.length]?.click();
    prev?.addEventListener('click',()=>select(-1));next?.addEventListener('click',()=>select(1));
    buttons.forEach((button,i)=>button.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();const target=buttons[(i+(e.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length];target.click();target.focus();}}));
  }
  mission.forEach((button, i) => button.addEventListener('click', () => {
    const step = data.mission[i]; if (!step) return;
    $('step-count').textContent = `${number(i)} / ${String(data.mission.length).padStart(2, '0')}`;
    $('step-title').textContent = step.title; $('step-input').textContent = step.input;
    $('step-action').textContent = step.action; $('step-result').textContent = step.output;
    document.querySelector('.flow-track span').style.width = `${(i + 1) / data.mission.length * 100}%`;
    pressed(mission, button);
  }));
  bindStageControls('mission',mission);
  const knowledge = all('[data-knowledge]');
  knowledge.forEach((button, i) => button.addEventListener('click', () => {
    const n = data.knowledge[i]; if (!n) return;
    $('knowledge-title').textContent = n.title; $('knowledge-copy').textContent = n.detail; pressed(knowledge, button);
  }));
  const workflow = all('[data-workflow]');
  workflow.forEach((button, i) => button.addEventListener('click', () => {
    const w = data.workflow[i]; if (!w) return;
    $('workflow-number').textContent = `${number(i)} / ${String(data.workflow.length).padStart(2, '0')}`;
    $('workflow-title').textContent = w.name; $('workflow-copy').textContent = w.detail;
    $('workflow-control').textContent = w.control; $('workflow-result').textContent = w.result; pressed(workflow, button);
  }));
  bindStageControls('workflow',workflow);
  const nodes = all('[data-node]');
  nodes.forEach(button => button.addEventListener('click', () => {
    const node = data.nodes.find(n => n.id === button.dataset.node); if (!node) return;
    $('node-title').textContent = node.title; $('node-desc').textContent = node.detail;
    $('node-tech').textContent = node.tech; pressed(nodes, button);
    const layer=button.closest('.arch-layer');
    document.querySelectorAll('.arch-layer').forEach(el=>el.classList.toggle('layer-selected',el===layer));
    document.querySelector('.architecture-map').classList.toggle('external-selected',node.id==='providers');
  }));
  const trace=document.querySelector('[data-arch-trace]');
  trace?.addEventListener('click',()=>{
    const enabled=trace.getAttribute('aria-pressed')!=='true';
    trace.setAttribute('aria-pressed',String(enabled));
    document.querySelector('.architecture-map').classList.toggle('trace-active',enabled);
    $('arch-trace-caption').hidden=!enabled;
    nodes.forEach(node=>node.classList.toggle('route-node',enabled&&['desktop','api','agent','storage'].includes(node.dataset.node)));
  });

  // Motion is optional, paused offscreen and when the document is hidden.
  const motion = all('[data-motion-toggle]');
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = false;
  try { paused = localStorage.getItem('vocanaut-motion-paused') === 'true'; } catch {}
  function updateMotion() {
    const disable = paused || reduced.matches;
    root.classList.toggle('motion-paused', disable);
    motion.forEach(button => { button.setAttribute('aria-pressed', String(disable)); button.textContent = reduced.matches ? data.motionReduced : paused ? data.motionResume : data.motionPause; button.disabled = reduced.matches; });
  }
  motion.forEach(button => button.addEventListener('click', () => { paused = !paused; try { localStorage.setItem('vocanaut-motion-paused', String(paused)); } catch {} updateMotion(); }));
  reduced.addEventListener('change', updateMotion);
  updateMotion();
  document.addEventListener('visibilitychange', () => root.classList.toggle('tab-hidden', document.hidden));
  if ('IntersectionObserver' in window) {
    const obs = new IntersectionObserver(entries => entries.forEach(entry => entry.target.classList.toggle('in-view', entry.isIntersecting)), { threshold: 0.12 });
    all('.ambient-section').forEach(el => obs.observe(el));
    const navLinks = all('#nav a');
    const sections = navLinks.map(a => document.querySelector(a.hash)).filter(Boolean);
    const navObserver = new IntersectionObserver(entries => {
      entries.forEach(entry => { if (entry.isIntersecting) navLinks.forEach(a => { if (a.hash === `#${entry.target.id}`) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current'); }); });
    }, { rootMargin: '-20% 0px -62% 0px' });
    sections.forEach(el => navObserver.observe(el));
  }
})();
