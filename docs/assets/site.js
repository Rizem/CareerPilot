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
    source.srcset = `${media(`${s.image}-780.webp`)} 780w, ${media(`${s.image}.webp`)} ${s.image === 'analytics-detail' ? 1162 : s.image === 'analytics' ? 1460 : 1560}w`;
    source.sizes = '(max-width: 760px) 94vw, (min-width: 2200px) 1400px, (min-width: 1800px) 1100px, 70vw';
    gallery.src = media(`${s.image}.png`);
    gallery.alt = s.alt;
    gallery.width = s.image === 'analytics-detail' ? 1162 : s.image === 'analytics' ? 1460 : 1560;
    gallery.height = s.image === 'analytics-detail' ? 394 : s.image === 'analytics' ? 940 : 920;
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
  const missionRun=document.querySelector('[data-mission-run]'),missionStop=document.querySelector('[data-mission-stop]'),missionReset=document.querySelector('[data-mission-reset]'),missionStatus=$('mission-status'),missionConsole=document.querySelector('.mission-console');
  let missionIndex=0,missionTimer=null,missionRunning=false;
  function setMissionStatus(status){
    if(!missionStatus)return;
    missionStatus.lastChild.textContent=data.missionText[status];
    missionStatus.dataset.status=status;
    missionConsole.classList.toggle('simulation-running',status==='running');
    missionRun.disabled=status==='running';missionStop.disabled=status!=='running';
  }
  function selectMission(i,complete=false){
    const step = data.mission[i]; if (!step) return;
    missionIndex=i;
    $('step-count').textContent = `${number(i)} / ${String(data.mission.length).padStart(2, '0')}`;
    $('step-title').textContent = step.title; $('step-input').textContent = step.input;
    $('step-action').textContent = step.action; $('step-result').textContent = step.output;
    document.querySelector('.flow-track span').style.width = `${(i + 1) / data.mission.length * 100}%`;
    pressed(mission, mission[i]);
    mission.forEach((button,j)=>button.classList.toggle('stage-completed',j<i||complete));
    all('[data-log]').forEach((log,j)=>{log.classList.toggle('log-done',j<i||complete);log.classList.toggle('log-current',j===i&&!complete);});
    if(!root.classList.contains('motion-paused')&&!matchMedia('(prefers-reduced-motion: reduce)').matches){$('step-result')?.animate([{opacity:.3,transform:'translateY(3px)'},{opacity:1,transform:'none'}],{duration:300,easing:'ease-out'});}
  }
  function stopMission(status='paused'){
    clearTimeout(missionTimer);missionTimer=null;missionRunning=false;setMissionStatus(status);
  }
  function runMission(){
    stopMission('ready');missionRunning=true;setMissionStatus('running');selectMission(0);
    const advance=()=>{if(!missionRunning)return;if(missionIndex>=data.mission.length-1){selectMission(missionIndex,true);stopMission('done');return;}selectMission(missionIndex+1);missionTimer=setTimeout(advance,2700);};
    missionTimer=setTimeout(advance,2700);
  }
  mission.forEach((button,i)=>button.addEventListener('click',()=>{if(missionRunning)stopMission();selectMission(i);setMissionStatus('ready');}));
  missionRun?.addEventListener('click',runMission);
  missionStop?.addEventListener('click',()=>stopMission());
  missionReset?.addEventListener('click',()=>{stopMission('ready');selectMission(0)});
  all('.cinematic-hero .actions a[href="#mission"],.cinematic-final .actions a[href="#mission"]').forEach(anchor=>anchor.addEventListener('click',()=>{const target=$('mission');if('IntersectionObserver' in window&&target){const observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){observer.disconnect();runMission();}},{threshold:.16});observer.observe(target);}else runMission();}));
  selectMission(0);
  bindStageControls('mission',mission);
  const autonomySlider=$('autonomy-slider'),autonomyButtons=all('[data-autonomy]');
  function updateAutonomy(value){const i=Number(value), mode=data.autonomy?.[i];if(!mode)return;autonomySlider.value=i;autonomySlider.setAttribute('aria-valuetext',mode.name);$('autonomy-mode').textContent=mode.name;$('autonomy-description').textContent=mode.text;$('autonomy-features').replaceChildren(...mode.features.map(f=>{const span=document.createElement('span');span.textContent=f;return span}));pressed(autonomyButtons,autonomyButtons[i]);autonomySlider.style.setProperty('--autonomy-progress',`${i*50}%`);}
  autonomySlider?.addEventListener('input',()=>updateAutonomy(autonomySlider.value));autonomyButtons.forEach((button,i)=>button.addEventListener('click',()=>updateAutonomy(i)));if(autonomySlider)updateAutonomy(autonomySlider.value);
  const knowledge = all('[data-knowledge]');
  knowledge.forEach((button, i) => button.addEventListener('click', () => {
    const n = data.knowledge[i]; if (!n) return;
    $('knowledge-title').textContent = n.title; $('knowledge-copy').textContent = n.detail; pressed(knowledge, button);document.querySelector('.rag-main').dataset.focus=String(i);
  }));
  document.querySelector('.rag-main').dataset.focus='2';
  const periodButtons=all('[data-analytics-period]'),periodPanels=all('[data-period-panel]');
  periodButtons.forEach(button=>button.addEventListener('click',()=>{pressed(periodButtons,button);periodPanels.forEach(panel=>panel.hidden=panel.dataset.periodPanel!==button.dataset.analyticsPeriod)}));
  const workflow = all('[data-workflow]');
  workflow.forEach((button, i) => button.addEventListener('click', () => {
    const w = data.workflow[i]; if (!w) return;
    $('workflow-number').textContent = `${number(i)} / ${String(data.workflow.length).padStart(2, '0')}`;
    $('workflow-title').textContent = w.name; $('workflow-copy').textContent = w.detail;
    $('workflow-control').textContent = w.control; $('workflow-result').textContent = w.result; pressed(workflow, button);document.querySelector('.workflow-rail').style.setProperty('--route-progress',`${i/(workflow.length-1)*100}%`);workflow.forEach((b,j)=>b.classList.toggle('stage-completed',j<i));
  }));
  bindStageControls('workflow',workflow);
  const workflowSection=null,workflowRail=null; // workflow progress follows the selected stage, not scroll position.
  if(workflowSection&&workflowRail){let ticking=false;const updateRoute=()=>{const box=workflowSection.getBoundingClientRect();const progress=Math.max(0,Math.min(1,(innerHeight-box.top)/(box.height+Math.min(160,innerHeight*.2))));workflowRail.style.setProperty('--scroll-progress',`${progress*100}%`);ticking=false;};window.addEventListener('scroll',()=>{if(!ticking){ticking=true;requestAnimationFrame(updateRoute);}},{passive:true});updateRoute();}
  const nodes = all('[data-node]');
  nodes.forEach(button => button.addEventListener('click', () => {
    const node = data.nodes.find(n => n.id === button.dataset.node); if (!node) return;
    $('node-title').textContent = node.title; $('node-desc').textContent = node.detail;
    $('node-tech').textContent = node.tech; pressed(nodes, button);
    const layer=button.closest('.arch-layer');
    document.querySelectorAll('.arch-layer').forEach(el=>el.classList.toggle('layer-selected',el===layer));
    document.querySelector('.architecture-map').classList.toggle('external-selected',node.id.endsWith('-model'));
  }));
  const modes=all('[data-arch-mode]'),archMap=document.querySelector('.architecture-map');
  modes.forEach(button=>button.addEventListener('click',()=>{
    const mode=button.dataset.archMode,request=mode==='request',privacy=mode==='privacy';pressed(modes,button);
    archMap.classList.toggle('trace-active',request);archMap.classList.toggle('privacy-active',privacy);$('arch-trace-caption').hidden=!request;$('arch-privacy-caption').hidden=!privacy;
    $('arch-mode-caption').textContent=button.querySelector('small').textContent;
    nodes.forEach(node=>{node.classList.toggle('route-node',request&&['desktop','api','agent','storage'].includes(node.dataset.node));node.classList.toggle('privacy-node',privacy&&['storage','privacy','cloud-model'].includes(node.dataset.node));});
    if(privacy)nodes.find(n=>n.dataset.node==='privacy')?.click();else if(request)nodes.find(n=>n.dataset.node==='agent')?.click();else nodes.find(n=>n.dataset.node==='desktop')?.click();
  }));

  // Motion is optional, paused offscreen and when the document is hidden.
  const motion = all('[data-motion-toggle]');
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = false;
  try { paused = localStorage.getItem('vocanaut-motion-paused') === 'true'; } catch {}
  function updateMotion() {
    const disable = paused || reduced.matches;
    root.classList.toggle('motion-paused', disable);
    if(disable){document.querySelector('.hero-stage')?.style.setProperty('--hero-x','0px');document.querySelector('.hero-stage')?.style.setProperty('--hero-y','0px');}
    motion.forEach(button => { button.setAttribute('aria-pressed', String(disable)); button.textContent = reduced.matches ? data.motionReduced : paused ? data.motionResume : data.motionPause; button.disabled = reduced.matches; });
  }
  motion.forEach(button => button.addEventListener('click', () => { paused = !paused; try { localStorage.setItem('vocanaut-motion-paused', String(paused)); } catch {} updateMotion(); }));
  reduced.addEventListener('change', updateMotion);
  updateMotion();
  const hero=document.querySelector('.cinematic-hero'),heroStage=document.querySelector('.hero-stage');
  if(hero&&heroStage&&matchMedia('(pointer:fine)').matches){let frame=0;hero.addEventListener('pointermove',event=>{if(paused||reduced.matches)return;cancelAnimationFrame(frame);const bounds=hero.getBoundingClientRect();const x=((event.clientX-bounds.left)/bounds.width-.5)*18,y=((event.clientY-bounds.top)/bounds.height-.5)*12;frame=requestAnimationFrame(()=>{heroStage.style.setProperty('--hero-x',`${x}px`);heroStage.style.setProperty('--hero-y',`${y}px`);});});hero.addEventListener('pointerleave',()=>{heroStage.style.setProperty('--hero-x','0px');heroStage.style.setProperty('--hero-y','0px');});}
  document.addEventListener('visibilitychange', () => {root.classList.toggle('tab-hidden', document.hidden);if(document.hidden&&missionRunning)stopMission();});
  if ('IntersectionObserver' in window) {
    const obs = new IntersectionObserver(entries => entries.forEach(entry => entry.target.classList.toggle('in-view', entry.isIntersecting)), { threshold: 0.12 });
    all('.ambient-section').forEach(el => obs.observe(el));
    const navLinks = all('#nav a');
    const sections = all('main>section');
    const navGroup = section => section.id === 'hero' ? '' : section.id === 'product' || section.classList.contains('vision-section') ? '#product' : ['mission','knowledge','analytics','workflow'].includes(section.id) || section.classList.contains('autonomy-section') ? '#mission' : ['architecture','decisions','privacy'].includes(section.id) ? '#architecture' : '#case';
    const navObserver = new IntersectionObserver(entries => {
      entries.forEach(entry => { if (entry.isIntersecting) navLinks.forEach(a => { if (a.hash === navGroup(entry.target)) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current'); }); });
    }, { rootMargin: '-20% 0px -62% 0px' });
    sections.forEach(el => navObserver.observe(el));
  }
})();
