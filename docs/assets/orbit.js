(() => {
  'use strict';
  const root=document.documentElement, d=document.getElementById('site-data');
  if(!d)return;
  const data=JSON.parse(d.textContent), f=data.fixture, en=data.lang==='en';
  if(!f)return;
  const $=id=>document.getElementById(id), all=(q,scope=document)=>[...scope.querySelectorAll(q)];
  const el=(tag,text,cls)=>{const v=document.createElement(tag);if(text!==undefined)v.textContent=text;if(cls)v.className=cls;return v};
  const tr=(ru,eng)=>en?eng:ru;
  const setPressed=(nodes,i)=>nodes.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)));
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  const mayMove=()=>!reduce.matches&&!root.classList.contains('motion-paused')&&!document.hidden;
  const safeList=(items,mark='•')=>{const list=el('ul');for(const item of items){const row=el('li');row.append(el('span',mark),el('div',item));list.append(row)}return list};
  const gal=$('orbit-gallery-content');
  function showGallery(id){if(!gal)return;const screen=data.screens.find(s=>s.id===id);if(!screen?.demo)return;$('orbit-gallery-label').textContent=screen.title;
    const title=el('div',undefined,'orbit-gallery-title');title.append(el('span','VOCANAUT / '+id.toUpperCase()),el('h3',id==='knowledge'?tr('Подтверждённые знания','Verified knowledge'):f.role));
    const grid=el('div',undefined,'orbit-gallery-grid');
    const add=(label,items,refs=false)=>{const col=el('div');col.append(el('small',label));for(const [i,value] of items.entries()){const p=el('p');p.append(refs?el('b',String.fromCharCode(65+i)):el('i'),document.createTextNode(value));col.append(p)}grid.append(col)};
    if(id==='knowledge'){add(f.labels.facts,f.facts.map(x=>x.title),true);add(f.labels.question,[f.gap]);}else if(id==='opportunities'){add(tr('Выбранная вакансия','Selected opportunity'),[f.role,...f.requirements]);add(tr('Следующий шаг','Next step'),[tr('Сопоставить с профилем','Compare with profile'),tr('Оценить допустимый контекст','Assess permitted context')]);}else{add(f.labels.req,f.requirements);add(f.labels.facts,f.facts.map(x=>x.title),true);}
    const link=el('a',id==='knowledge'?tr('Исследовать RAG','Explore RAG'):tr('Посмотреть работу AI-агента','Experience the AI agent'),'orbit-gallery-cta');link.href=id==='knowledge'?'#knowledge':'#mission';gal.replaceChildren(title,grid,link);
  }
  all('[data-screen]').forEach(btn=>btn.addEventListener('click',()=>showGallery(btn.dataset.screen)));
  // One deterministic fixture links the product preview, mission and evidence exploration.
  const artifact=$('mission-artifact');
  function renderArtifact(i){if(!artifact)return;const l=f.labels;const header=el('small',i===0?l.req:i===1?l.facts:i===2?tr('Материал для согласования','Material for review'):l.review);const title=el('h4',i<2?f.role:i===2?l.draft:l.output);artifact.replaceChildren(header,title);
    if(i===0)artifact.append(safeList(f.requirements));
    if(i===1){artifact.append(safeList(f.facts.map(x=>`[${x.id}] ${x.title}`),'✓'),el('p',`${l.gap}: ${f.gap}`,'artifact-caption'));}
    if(i>=2){const p=el('p',f.draft+' ');for(const fact of f.facts){const a=el('a',`[${fact.id}]`);a.href='#knowledge';a.dataset.evidenceRef=fact.id;p.append(a,' ')}artifact.append(p,el('p',i===2?`${l.question}: ${f.gap}`:l.manual,'artifact-caption'));}
    if(mayMove())artifact.animate([{opacity:.72,transform:'translateY(3px)'},{opacity:1,transform:'none'}],{duration:240,easing:'ease-out'});
  }
  let lastStage=-1;
  const stageWatcher=new MutationObserver(()=>{const i=all('[data-step]').findIndex(b=>b.getAttribute('aria-pressed')==='true');if(i>=0&&i!==lastStage){lastStage=i;renderArtifact(i)}});
  all('[data-step]').forEach(b=>stageWatcher.observe(b,{attributes:true,attributeFilter:['aria-pressed']}));renderArtifact(0);lastStage=0;
  const queryButtons=all('[data-rag-query]'), facts=all('[data-rag-fact]'), rag=$('orbit-rag');
  let selectedQuery=0;
  function renderRag(i,focusFact=null){selectedQuery=i;setPressed(queryButtons,i);const relevant=f.facts.filter(x=>x.match.includes(i));facts.forEach((b,j)=>{const selected=relevant.includes(f.facts[j]);b.classList.toggle('is-unrelated',!selected);b.setAttribute('aria-pressed',String(focusFact===null?selected:focusFact===j))});
    $('rag-answer-text').textContent=focusFact===null?relevant.map(x=>x.title).join(' · '):`${f.facts[focusFact].title} — ${f.facts[focusFact].source}`;
    $('rag-references').replaceChildren(...(focusFact===null?relevant:[f.facts[focusFact]]).map(x=>el('span',`[${x.id}]`)));
    if(mayMove()){rag.classList.remove('flash');requestAnimationFrame(()=>rag.classList.add('flash'))}
  }
  queryButtons.forEach((b,i)=>b.addEventListener('click',()=>renderRag(i)));facts.forEach((b,i)=>b.addEventListener('click',()=>renderRag(selectedQuery,i)));if(rag)renderRag(0);
  artifact?.addEventListener('click',e=>{const a=e.target.closest('[data-evidence-ref]');if(!a)return;const i=f.facts.findIndex(x=>x.id===a.dataset.evidenceRef);if(i>=0){const query=f.facts[i].match[0];renderRag(query,i)}});
  // The mode selector shows explicit division of responsibility, never enables external actions.
  const autonomy=$('autonomy-slider'), autonomyControl=document.querySelector('.autonomy-control');
  if(autonomy&&autonomyControl){const flow=el('div',undefined,'orbit-mode-flow');autonomyControl.append(flow);function mode(){const level=Number(autonomy.value);const items=[[tr('Анализ','Analysis'),level===0?'user':'agent'],[tr('Подготовка','Preparation'),level===2?'agent':'user'],[tr('Отправка','Submission'),'user']];flow.replaceChildren(...items.map(([title,owner])=>{const v=el('div');v.dataset.owner=owner;v.append(el('strong',title),el('small',owner==='agent'?'AI':tr('Человек','Human')));return v}));}autonomy.addEventListener('input',mode);all('[data-autonomy]').forEach(b=>b.addEventListener('click',mode));mode()}
  // BI: keyboard-enabled chart points and funnel stages, with live context from the selected dataset.
  const dash=document.querySelector('.analytics-dashboard');
  if(dash){let insight=el('p',tr('Выберите точку графика или этап воронки.','Select a chart point or funnel stage.'),'orbit-bi-insight');insight.setAttribute('aria-live','polite');dash.append(insight);
    const activate=(node,handler)=>{node.setAttribute('tabindex','0');node.setAttribute('role','button');node.addEventListener('click',handler);node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();handler()}})};
    all('.analytics-chart circle',dash).forEach(c=>{const label=c.querySelector('title')?.textContent||'';c.setAttribute('aria-label',label);activate(c,()=>{all('.analytics-chart circle',dash).forEach(v=>v.removeAttribute('stroke'));c.setAttribute('stroke','#fff');c.setAttribute('stroke-width','2');insight.textContent=tr('Точка динамики: ','Trend point: ')+label})});
    all('.funnel-row',dash).forEach(row=>{const label=row.querySelector('span').textContent,value=row.querySelector('strong').textContent;row.setAttribute('aria-label',`${label}: ${value}`);activate(row,()=>{insight.textContent=`${label}: ${value}. `+tr('Показатель выбранного периода; сравните с соседними этапами воронки.','Selected period; compare with adjacent funnel stages.')});});
    all('[data-analytics-period]').forEach(b=>b.addEventListener('click',()=>{const panel=dash.querySelector(`[data-period-panel="${b.dataset.analyticsPeriod}"]`),m=panel.querySelector('.metric-grid article');insight.textContent=tr('Период: ','Period: ')+b.textContent+' · '+m.querySelector('span').textContent+': '+m.querySelector('strong').textContent}));
  }
  const rail=document.querySelector('.workflow-rail');if(rail){const feedback=el('div',tr('Результаты возвращаются к стратегии','Outcomes return to strategy'),'orbit-feedback');rail.after(feedback)}
  // Precise component edges. Each path starts and ends at the actual DOM-node port.
  const map=document.querySelector('.architecture-map'), svg=map?.querySelector('.arch-edges'), layout=document.querySelector('.architecture-layout'), inspector=document.querySelector('.node-detail');
  if(map&&svg&&layout&&inspector){
    const edgeList=[['desktop','api'],['web','api'],['mcp','api'],['api','agent'],['api','analytics'],['api','storage'],['api','privacy'],['agent','storage'],['api','local-model'],['api','cloud-model']];
    const requestEdges=new Set(['desktop:api','api:agent','agent:storage']);const privacyEdges=new Set(['api:privacy','api:storage','api:cloud-model']);
    const ns='http://www.w3.org/2000/svg', n=id=>map.querySelector(`[data-node="${id}"]`), mobile=matchMedia('(max-width:760px)');
    const currentMode=()=>document.querySelector('[data-arch-mode][aria-pressed=true]')?.dataset.archMode||'overview';
    let raf=0, routePaths=[], active=false;
    function placeInspector(){if(mobile.matches){const btn=map.querySelector('[data-node][aria-pressed=true]')||n('desktop');btn.after(inspector)}else layout.append(inspector);}
    function draw(){cancelAnimationFrame(raf);routePaths=[];svg.replaceChildren();if(mobile.matches)return;const m=map.getBoundingClientRect(), mode=currentMode();svg.setAttribute('viewBox',`0 0 ${m.width} ${m.height}`);const defs=document.createElementNS(ns,'defs'), marker=document.createElementNS(ns,'marker');marker.setAttribute('id','orbit-arrow');marker.setAttribute('viewBox','0 0 10 10');marker.setAttribute('refX','9');marker.setAttribute('refY','5');marker.setAttribute('markerWidth','5');marker.setAttribute('markerHeight','5');marker.setAttribute('orient','auto');const arrow=document.createElementNS(ns,'path');arrow.setAttribute('d','M0 0 L10 5 L0 10z');arrow.setAttribute('style','fill:#87a9c8;stroke:none;opacity:1');marker.append(arrow);defs.append(marker);svg.append(defs);
      for(const [a,b] of edgeList){const l=n(a)?.getBoundingClientRect(),r=n(b)?.getBoundingClientRect();if(!l||!r)continue;const sameColumn=Math.abs(l.left-r.left)<40, model=b.endsWith('model');let pathData;if(model){const cloud=b==='cloud-model',x=l.right-m.left,y=l.top-m.top+l.height*(cloud?.76:.63),X=r.left-m.left+r.width*.5,Y=r.top-m.top,lane=x+(cloud?24:12),mid=Y-(cloud?12:22);pathData=`M${x} ${y} H${lane} V${mid} H${X} V${Y}`}else if(a==='api'&&b==='analytics'){const x=l.left-m.left,y=l.top-m.top+l.height*.8,X=r.left-m.left,Y=r.top-m.top+r.height*.5,lane=x-12;pathData=`M${x} ${y} H${lane} V${Y} H${X}`}else if(sameColumn){const x=l.left-m.left+Math.min(l.width,r.width)*.5,y=l.bottom-m.top,Y=r.top-m.top,mid=(y+Y)/2;pathData=`M${x} ${y} V${mid} H${r.left-m.left+r.width*.5} V${Y}`}else{const x=l.right-m.left,y=l.top-m.top+l.height/2,X=r.left-m.left,Y=r.top-m.top+r.height/2,k=(x+X)/2;pathData=`M${x} ${y} C${k} ${y} ${k} ${Y} ${X} ${Y}`}
        const p=document.createElementNS(ns,'path');p.setAttribute('d',pathData);p.setAttribute('marker-end','url(#orbit-arrow)');const key=`${a}:${b}`;if(b==='cloud-model')p.classList.add('cloud-edge');if(mode==='request'&&requestEdges.has(key))p.classList.add('route');if(mode==='privacy'&&privacyEdges.has(key))p.classList.add('privacy-edge');svg.append(p);if(p.classList.contains('route')){const c=document.createElementNS(ns,'circle');c.setAttribute('r','3.5');svg.append(c);routePaths.push([p,c])}}
      if(routePaths.length&&active&&mayMove())animate(performance.now());
    }
    function animate(t){if(!active||!mayMove()||!routePaths.length)return;routePaths.forEach(([path,c],i)=>{const len=path.getTotalLength(),v=path.getPointAtLength(len*((t/1600+i*.28)%1));c.setAttribute('cx',v.x);c.setAttribute('cy',v.y)});raf=requestAnimationFrame(animate)}
    all('[data-node]',map).forEach(btn=>btn.addEventListener('click',()=>{placeInspector();draw()}));all('[data-arch-mode]').forEach(btn=>btn.addEventListener('click',()=>{placeInspector();draw()}));mobile.addEventListener('change',()=>{placeInspector();draw()});new ResizeObserver(draw).observe(map);new IntersectionObserver(entries=>{active=entries[0].isIntersecting;if(active)draw();else cancelAnimationFrame(raf)},{threshold:.05}).observe(map);document.addEventListener('visibilitychange',()=>{if(!document.hidden)draw();else cancelAnimationFrame(raf)});reduce.addEventListener('change',draw);all('[data-motion-toggle]').forEach(btn=>btn.addEventListener('click',draw));placeInspector();draw();
  }
  const privacy=$('privacy-toggle');privacy?.addEventListener('click',()=>{const next=privacy.getAttribute('aria-pressed')!=='true';privacy.setAttribute('aria-pressed',String(next));$('privacy-demo-result').textContent=next?tr('Только разрешённый контекст с явным согласием передаётся настроенному провайдеру. Остальные сведения остаются локальными.','Only permitted context with explicit consent goes to the configured provider. Other data remains local.'):tr('Локальный контекст остаётся на устройстве.','Local context stays on the device.');document.querySelector('.privacy-perimeter')?.classList.toggle('cloud-allowed',next)});
})();
