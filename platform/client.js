const el=id=>document.getElementById(id);
const tag=(name,text)=>Object.assign(document.createElement(name),{textContent:text});
const labels={planned:'После утверждения',pending:'Ожидает зависимостей',ready:'В очереди',active:'В работе',review:'На утверждении',question:'Нужен ваш ответ',blocked:'Исполнение заблокировано',done:'Готово',defect:'Обнаружен дефект',rework:'Возврат'};
const roles={editor_preview:'Исполнитель · Unity Play Mode',editor_owner:'Владелец · Unity Simulator',visual_check:'QA · Blender и Unity',runtime_check:'QA · запуск на симуляторе',sound:'Синтез звуковых реакций',analyst:'Аналитик · Codex',planner:'Технический план · Codex',developer:'Разработка · Codex и Unity',levels:'Уровни · Codex и Unity',integrator:'Интеграция · Codex',artist:'Графика · Codex и Blender',composer:'Музыка · аудиоисполнитель',qa:'QA · Codex и Unity',iphone:'Владелец · iPhone 13 Pro',android_device:'ADB и владелец устройства',unity_ios:'Unity · экспорт Xcode',unity_android:'Unity · сборка APK',delivery:'Комплектация · оркестратор'};
let data,run=location.hash.slice(1).split('/')[0],key=location.hash.split('/')[1]||'brief',signature='',versionKey='',pending=false;
const views={board:'Общий граф',queue:'Согласования',stage:'Карточка этапа',projects:'Управление играми'};
let view='board', versions=new Map();
function readRoute(){
 const [id,part]=location.hash.slice(1).split('/');
 run=id||Object.keys(data?.runs||{})[0];
 view=part==='@queue'?'queue':part==='@projects'?'projects':part?'stage':'board';
 if(view==='stage')key=part;
}
readRoute();
function navigate(id,section,stage=key){
 const suffix=section==='stage'?'/'+stage:section==='board'?'':'/@'+section;
 const hash='#'+id+suffix;
 if(location.hash!==hash)history.pushState(null,'',hash);
 const changed=id!==run;
 run=id;view=section;key=stage;
 if(changed)resetBoard();
 draw();window.scrollTo(0,0);
}
function selectTask(id){navigate(run,'stage',id);}
function gameOf(id){return data.runs[id]?.game_alias||id;}
function gameLabel(id){
 const r=data.runs[id];
 return r?r.title+' '+versions.get(id):id;
}
function workspace(){
 const ids=[...new Set([...Object.keys(data.runs),...data.events.map(event=>event.run)])], games=new Map();
 for(const id of ids)if(!games.has(gameOf(id)))games.set(gameOf(id),id);
 const option=(value,title)=>Object.assign(tag('option',title),{value});
 el('games').replaceChildren(...Array.from(games,([alias,id])=>option(alias,(data.runs[id]?.title||id)+(Array.from(games.values()).some(other=>other!==id&&data.runs[other]?.title===data.runs[id]?.title)?' (/'+alias+')':''))));
 el('games').value=gameOf(run);
 const siblings=ids.filter(id=>gameOf(id)===gameOf(run));
 el('runs').replaceChildren(...(siblings.length?siblings:[run]).map(id=>option(id,gameLabel(id)+(data.runs[id]?.archived?' · архив':''))));
 el('runs').value=run;
 for(const [section,title] of Object.entries(views)){
  el(section).hidden=view!==section;
  el(section+'Nav').setAttribute('aria-current',view===section?'page':'false');
 }
 el('pageTitle').textContent=views[view];
 document.title=gameLabel(run)+' · '+views[view]+' · Auto BP';
}
for(const section of Object.keys(views))el(section+'Nav').onclick=()=>navigate(run,section);
el('games').onchange=e=>navigate(Object.keys(data.runs).find(id=>gameOf(id)===e.target.value)||e.target.value,'board','brief');
function button(label,fn){const b=tag('button',label);b.type='button';b.onclick=fn;return b;}
function link(f){const a=tag('a',f.name+' · v'+f.rev);a.href='/files/'+f.id;a.target='_blank';a.rel='noopener';a.title='SHA-256 '+f.sha;return a;}
const isAudio=f=>/\.(wav|ogg|mp3)$/i.test(f.name);
const isImage=f=>/\.(png|jpe?g|gif|webp)$/i.test(f.name);
function imageResource(file){
 const a=link(file);a.className='resource-image';
 const img=document.createElement('img');img.loading='lazy';img.src=a.href;img.alt=file.name;
 a.replaceChildren(img,tag('span',file.name));return a;
}
function audioResource(file){
 const box=tag('div','');box.className='track';
 const player=document.createElement('audio');player.controls=true;player.preload='metadata';
 player.src='/files/'+file.id;player.loop=file.stage==='music';player.setAttribute('aria-label',file.name);
 player.onplay=()=>{for(const other of document.querySelectorAll('audio'))if(other!==player)other.pause();};
 const download=link(file);download.download=file.name;download.removeAttribute('target');download.textContent='Скачать';
 box.append(tag('span',file.name),player,download);return box;
}
function requestsFiles(task){
 return task.status==='blocked'&&/(?:приложи(?:те)?|передай(?:те)?|передайте|загрузи(?:те)?)\s+(?:исходник|кадр|видео|архив|файл|материал|снимок)/iu.test(task.note||'');
}
function stageGuidance(task, archived){
 if(archived)return 'Эта версия в архиве. Перейди в действующий запуск, чтобы передать решение.';
 switch(task.status){
  case 'blocked': {
   const reason=task.note||'Исполнитель завершился без диагностического сообщения.';
   if(/MCP/i.test(reason)&&/политик|разрешени|approval|permission/i.test(reason))
    return 'Доступ к инструменту редактора отклонён настройками запуска исполнителя. От тебя сейчас действий не требуется. После исправления доступа этап можно повторить.';
   if(/только (?:для )?чтени[ея]|read.only/i.test(reason)&&/папк|каталог|запис|сохран|профиль/i.test(reason))
    return 'Исполнитель может читать исходники, но не может записать результат в папку попытки. Исправление требуется в профиле запуска на стенде. После этого этап можно повторить.';
   if(requestsFiles(task))return 'В отчёте указаны недостающие файлы. Если они у тебя есть, приложи их и повтори этап.';
   if(/не найден Blender/i.test(reason))return reason+' Проверь установку Blender на компьютере стенда. Когда он будет доступен исполнителю, повтори этап.';
   if(/не запустился Blender MCP/i.test(reason))return reason+' Открой blender.log в файлах этапа и передай ошибку в чат архитектуры. После восстановления подключения повтори этап.';
   if(task.id==='androidtest')return reason+' Чтобы отложить проверку на телефоне, нажми «Принять по проверке Unity».';
   if(/подключи|установи|настрой/i.test(reason))return reason+' После выполнения указанного действия повтори этап.';
   return 'Исполнитель сообщил: '+(reason.match(/^.*?[.!?](?=\s|$)/u)?.[0]||reason)+' Для диагностики открой отчёт и журнал этой попытки. Повтор доступен после устранения причины.';

  }
  case 'question':return task.note||'Ответь на вопрос исполнителя в поле комментария и нажми «Передать ответ».';
  case 'defect':return 'Напиши, что изменить в этом этапе. Исполнитель получит примечание при повторном запуске. Зависимые этапы дождутся новой версии.';
  case 'review':
   if(task.id==='iostest')return 'Для проверки на iPhone укажи устройство, результат и приложи подписанную сборку. ID сборки необязателен. Если проверку на iPhone откладываешь, выбери «Принять по проверке Unity».';
   if(task.id==='androidtest')return 'Для проверки на телефоне укажи устройство, ID сборки и результат, приложи подтверждение. Чтобы отложить её, нажми «Принять по проверке Unity».';
   if(task.gate==='device')return task.criteria+' Заполни устройство, ID сборки и результат, приложи подтверждение. Затем прими версию или верни её с замечанием.';
   return (task.executor==='editor_owner'?task.criteria:'Посмотри результат в разделе «Контекст» и файлы этапа.')+' Если всё подходит, нажми «Принять этап». Для доработки добавь примечание к этому этапу.';
  case 'ready':case 'active':return 'Сейчас работает исполнитель. Результат появится в этой карточке.';
  case 'done':return 'Чтобы доработать этот результат, добавь примечание и нажми «Применить к этапу». Будет создана новая версия этапа. Зависимые этапы пройдут заново.';
  default:return 'Сейчас действий от тебя не требуется.';
 }
}
function qaFindings(tasks, attempts){
 const findings=[];
 for(const check of tasks){
  if(check.status!=='defect'||!['qa','visual_check','runtime_check'].includes(check.executor))continue;
  const attempt=attempts.find(a=>a.stage===check.id&&a.rev===check.rev);
  if(!attempt)continue;
  const inputs=JSON.parse(attempt.inputs);
  for(const id of check.deps){
   const source=tasks.find(t=>t.id===id);
   if(source?.rev===inputs[id]&&source?.status==='done')findings.push({source,check});
  }
 }
 return findings;
}
function draw(){
 const r=data.runs[run],events=data.events.filter(e=>e.run===run);
 workspace();
 const banner=el('archiveBoard');
 banner.hidden=!r?.archived;
 if(r?.archived){
  banner.textContent='Архивный маршрут · '+gameLabel(run)+'. ';
  const current=Object.keys(data.runs).find(id=>gameOf(id)===gameOf(run)&&!data.runs[id].archived);
  if(current){
   const a=tag('a','Открыть действующий граф · '+gameLabel(current));a.href='#'+current;banner.append(a);
  }
 }
 el('releaseName').textContent=r?'Агенты 0.'+r.workflow:'';
 el('workflowLabel').hidden=!data.workflows?.includes(3);
 const tasks=r?.tasks??data.nodes.map(([id,title,executor,col,row,deps])=>({id,title,executor,col,row,deps,status:events.filter(e=>e.stage===id).at(-1)?.status||'pending'}));
 let j=tasks.find(x=>x.id===key)||tasks[0];key=j.id;
 const g=el('graph');g.dataset.workflow=String(r?.workflow??'');for(const child of [...g.children])if(!child.dataset.resourceKey)child.remove();
 const retained=new Map([...g.children].map(c=>[c.dataset.resourceKey,c]));
 g.style.gridTemplateColumns='repeat('+(1+Math.max(...tasks.map(t=>t.col)))+', max-content)';
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
 svg.setAttribute('width','100%');svg.setAttribute('height','100%');svg.setAttribute('aria-hidden','true');g.append(svg);
 const findings=qaFindings(tasks,r?.attempts||[]);
 const hasFinding=id=>findings.some(f=>f.source.id===id);
 const qaCycle=new Map();
 for(const handoff of r?.qa_returns||[]){
  const check=tasks.find(t=>t.id===handoff.check),source=tasks.find(t=>t.id===handoff.target);
  if(!source||check?.rev!==handoff.rev+1||!['pending','ready','active'].includes(check.status))continue;
  qaCycle.set(source.id,source.status==='done'?'Исправлено · повторный QA':'Доработка по замечанию QA');
  qaCycle.set(check.id,source.status==='done'?'Повторная проверка':'Ожидает исправления');
 }
 const statusText=t=>t.status==='done'&&t.note?.startsWith('Владелец принял этап')?'Принято владельцем':qaCycle.get(t.id)||(hasFinding(t.id)?'Есть замечание QA · v'+t.rev:labels[t.status]||t.status);
 const cards=new Map();
 for(const t of tasks){
  const b=button('',()=>{selectTask(t.id);});
  b.className='node';b.dataset.status=hasFinding(t.id)?'qa-finding':t.status;b.style.gridColumn=t.col+1;b.style.gridRow=t.row+1;
  b.setAttribute('aria-pressed',String(t.id===key));b.append(tag('small',statusText(t)),tag('strong',t.title));const tracks=(r?.files||[]).filter(f=>((f.stage===t.id&&f.rev===t.rev)||(t.id==='brief'&&f.stage==='source'))&&(isAudio(f)||isImage(f)));
  if(!tracks.length){g.append(b);cards.set(t.id,b);continue;}
  const id=[run,t.id,...tracks.map(f=>f.id)].join('/');
  let card=retained.get(id);
  if(!card){
   card=tag('div','');card.dataset.resourceKey=id;card.className='graph-resource';
   card.append(tag('small','Ресурсы'),...tracks.map(f=>isImage(f)?imageResource(f):audioResource(f)));g.append(card);
  }else{retained.delete(id);card.querySelector('.node').remove();}
  card.style.gridColumn=t.col+1;card.style.gridRow=t.row+1;card.prepend(b);cards.set(t.id,card);
 }
 for(const obsolete of retained.values())obsolete.remove();
 const boxes=new Map([...cards].map(([id,b])=>[id,{x:b.offsetLeft,y:b.offsetTop+b.offsetHeight/2,w:b.offsetWidth}]));
 for(const t of tasks){const end=boxes.get(t.id);
  for(const d of t.deps){const start=boxes.get(d);if(!start)continue;
   const sx=start.x+start.w,sy=start.y,x=end.x,y=end.y,p=document.createElementNS(ns,'path');
   p.setAttribute('d',`M${sx} ${sy} C${sx+20} ${sy} ${x-20} ${y} ${x} ${y} m-6 -3 6 3 -6 3`);
   const flagged=findings.some(f=>f.source.id===d&&f.check.id===t.id);
   p.setAttribute('stroke',flagged?'#ac3b30':'#819689');if(flagged)p.setAttribute('stroke-width','3');p.setAttribute('fill','none');svg.append(p);
  }
 }
 const attention=r?.archived?[]:tasks.filter(t=>['review','question','defect'].includes(t.status));
 const blocked=r?.archived?[]:tasks.filter(t=>t.status==='blocked');
 if(attention.length && window.Notification?.permission==='granted'){
  for(const t of attention){const id=[run,t.id,t.rev,t.status].join('/');if(localStorage.getItem(id))continue;
   try{const n=new Notification(labels[t.status]+' · '+t.title,{body:t.note,tag:id});n.onclick=()=>{window.focus();selectTask(t.id);};localStorage.setItem(id,'1');}catch{}}
 }
 el('waiting').textContent=r?.archived?'Архив игры · доступен для просмотра':!r?'Журнал этапов':attention.length?attention.map(t=>t.title+' · '+t.note).join('\n'):'Этапов, ожидающих твоего решения, сейчас нет.';
 el('actionsList').replaceChildren(...attention.map(t=>button(t.title,()=>{selectTask(t.id);})));
 el('blockedGroup').hidden=!blocked.length;
 el('blockedList').replaceChildren(...blocked.map(t=>button(t.title,()=>selectTask(t.id))));
 el('title').textContent=j.title+(r&&j.rev?' · v'+j.rev:'');el('role').textContent=(roles[j.executor]||j.executor)+' · '+statusText(j)+(j.elapsed!=null?' · '+Math.round(j.elapsed)+' с':'')+(attention.includes(j)?' · Следующий шаг: '+(j.status==='blocked'?'устранить блокировку':'ваше решение'):'');
 const inputs=(j.deps||[]).map(id=>{const t=tasks.find(x=>x.id===id);return t?.title+' v'+t?.rev;});
 el('criteria').textContent=[j.criteria,j.note,inputs.length?'Входы: '+inputs.join(', '):'',j.waiting?.length?'Ожидает: '+j.waiting.map(id=>tasks.find(t=>t.id===id)?.title).join(', '):''].filter(Boolean).join('\n');
 const note=(j.note||'').trim();
 const firstSentence=note.match(/^.*?[.!?](?=\s|$)/u)?.[0]||note;
 el('outcome').textContent=firstSentence||labels[j.status]||'Результат ещё не поступил.';
 el('ownerAction').textContent=stageGuidance(j,r?.archived);
 for(const {source,check} of findings){
  if(j.id!==source.id&&j.id!==check.id)continue;
  const fromCheck=j.id===check.id;
  const other=fromCheck?source:check;
  const a=tag('a',other.title+' · v'+other.rev);
  a.href='#'+run+'/'+other.id;
  const line=tag('p',fromCheck?'Замечание относится к версии этапа: ':'Замечание к этой версии: ');
  line.append(a);
  el('ownerAction').append(line);
  if(fromCheck&&!r.archived)el('ownerAction').firstChild.textContent='Чтобы изменить игру, открой проверенный этап ниже. Примечание в этой карточке получит тестировщик.';
 }
 const hist=el('history');hist.replaceChildren();
 for(const a of (r?.attempts||[]).filter(a=>a.stage===key).reverse())hist.append(tag('li',`Попытка v${a.rev} · ${a.ended?Math.round(a.ended-a.started)+' с':'выполняется'}`));
 for(const e of events.filter(e=>e.stage===key).reverse())hist.append(tag('li',new Date(e.at).toLocaleString('ru')+' · '+(labels[e.status]||e.status)+' · '+e.note+(e.artifact?' · '+e.artifact:'')));
 const launcher=el('unityLaunch');launcher.replaceChildren();
 if(r&&j.executor==='qa'){
  const attempt=r.attempts.find(a=>a.stage===key&&a.rev===j.rev);
  const pinned=attempt?JSON.parse(attempt.inputs):{};
  const project=r.files.find(f=>f.name==='UnityProject.zip'&&j.deps.includes(f.stage)&&f.rev===(attempt?pinned[f.stage]:tasks.find(t=>t.id===f.stage)?.rev));
  if(project){
   const a=tag('a','Открыть в Unity');a.className='unity-launch';
   a.href='auto-bp-unity://project/'+run+'/'+project.id;
   const source=tasks.find(t=>t.id===project.stage);
   launcher.append(a,tag('span',gameLabel(run)+' · '+source.title+' v'+project.rev));
  }
 }
 const files=el('files');files.replaceChildren();
 for(const f of (r?.files||[]).filter(f=>f.stage===key || (key==='brief'&&f.stage==='source') || j.deps.includes(f.stage)&&tasks.find(t=>t.id===f.stage)?.rev===f.rev || key==='accept').reverse()){const p=tag('p','');p.append(link(f));files.append(p);}
 if(!files.childElementCount)files.textContent='Файлов пока нет.';
 if(!hist.childElementCount)hist.append(tag('li','Записей пока нет.'));
 const v=[run,key,j.rev,j.status,...findings.filter(f=>f.source.id===key).map(f=>f.check.id+':'+f.check.rev)].join('/');if(versionKey===v)return;versionKey=v;
 const audioPreview=el('audioPreview');audioPreview.replaceChildren();
 for(const file of (r?.files||[]).filter(f=>f.stage===key&&f.rev===j.rev&&isAudio(f)))audioPreview.append(audioResource(file));
 const archiveHelp=el('archiveHelp');archiveHelp.replaceChildren();
 el('decisionStatus').textContent='';
 if(r?.archived){
  archiveHelp.append(tag('p','Архив только для чтения. Решения принимаются в действующем запуске.'));
  for(const [id,live] of Object.entries(data.runs).filter(([,candidate])=>!candidate.archived&&candidate.game_alias===r.game_alias)){
   const stage=live.tasks.find(t=>t.id===key)||live.tasks.find(t=>t.status==='review')||live.tasks[0];
   const a=tag('a','Открыть '+gameLabel(id)+' — '+stage.title);
   a.className='archive-link';a.href='#'+id+'/'+stage.id;archiveHelp.append(a);
  }
 }
 const form=el('decision');form.reset();
 form.elements.comment.closest('label').hidden=j.status==='blocked'||['planned','pending','active','ready'].includes(j.status);
 form.elements.uploads.closest('label').hidden=['planned','pending','active','ready'].includes(j.status)||j.status==='blocked'&&!requestsFiles(j);
 const qaGate=['qa','runtime_check','visual_check'].includes(j.executor);
 form.hidden=!r||r.archived;
 el('deviceFields').hidden=!(j.gate==='device'&&j.status==='review');
 form.elements.build_id.placeholder=j.executor==='iphone'?'Необязательно':'';
 const acts={review:[['approve','Принять этап'],['revise','Применить к этапу']],question:[['answer','Передать ответ']],blocked:[['retry','Повторить этап']],defect:[['revise','Применить к этапу']],done:[['revise','Применить к этапу']]};
 el('buttons').replaceChildren(...(acts[j.status]||[]).map(([a,label])=>button(label,()=>act(a,j))));
 const unityAcceptance=(j.id==='iostest'&&j.status==='review')||(j.id==='androidtest'&&['blocked','review'].includes(j.status));
 if(unityAcceptance)el('buttons').append(button('Принять по проверке Unity',()=>act('accept_unity',j)));
 if(j.status!=='review'&&!unityAcceptance){
  const check=findings.find(f=>f.source.id===j.id)?.check;
  const accept=button('Принять этап',()=>act('owner_accept',check||j));
  accept.disabled=!j.rev||(!check&&(!qaGate||j.status==='done'));
  accept.title=check?'Принять результат вручную с замечанием QA':j.status==='done'?'Этап уже завершён':qaGate?'Принять эту версию вручную. Результат QA сохранится в истории.':'Доступно при появлении результата для приёмки';
  el('buttons').prepend(accept);
 }
 const preview=el('reviewText');preview.replaceChildren();const doc=r?.files.find(f=>f.stage===key&&f.rev===j.rev&&['brief.md','plan.md','device-test.md','qa.md'].includes(f.name));if(doc)fetch('/files/'+doc.id).then(x=>x.text()).then(s=>{if(versionKey===v){preview.className='doc';for(const line of s.split(/\r?\n/)){if(!line.trim())continue;const h=line.match(/^#{1,6}\s+(.+)/);preview.append(tag(h?'h3':'p',h?h[1]:line.replace(/^[-*] /,'• ').replace(/\*\*/g,'')));}}}).catch(()=>{});
}
async function uploads(input){return Promise.all([...input.files].map(async f=>{if(f.size>65*1024*1024)throw Error('Файл превышает 65 МБ');return {name:f.name,data:await new Promise((ok,no)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=no;reader.readAsDataURL(f);})};}));}
async function submit(body,field){if(pending)return;pending=true;el('error').textContent='';
 const status=body.action==='create'?el('error'):el('decisionStatus');status.textContent='Отправка…';
 try{body.uploads=await uploads(field);body.request_id=crypto.randomUUID();const res=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const result=await res.json();if(!res.ok)throw Error(result.error||res.status);run=result.run;view='stage';history.replaceState(null,'','#'+run+'/'+key);signature='';await load();status.textContent=body.action==='create'?'':body.action==='revise'?'Примечание сохранено. Создана новая версия этапа.':'Решение сохранено.';}
 catch(e){status.textContent='Не удалось сохранить: '+e.message;}finally{pending=false;}}
function act(action,j){const f=el('decision').elements;submit({run,stage:j.id,rev:j.rev,action,comment:f.comment.value,build_id:f.build_id.value,device:f.device.value},f.uploads);}
el('create').onsubmit=async e=>{e.preventDefault();const f=e.target.elements;key='brief';await submit({action:'create',workflow:Number(f.workflow.value),title:f.title.value,idea:f.idea.value,references:f.references.value},f.uploads);if(!el('error').textContent){e.target.reset();e.target.parentElement.open=false;}};
el('decision').onsubmit=e=>e.preventDefault();
el('runs').onchange=e=>navigate(e.target.value,'board','brief');
async function load(){const res=await fetch('/api/state',{cache:'no-store'});if(!res.ok)throw Error();const raw=await res.text();if(raw===signature)return;signature=raw;data=JSON.parse(raw);
 const ids=[...new Set([...Object.keys(data.runs),...data.events.map(x=>x.run).reverse()])];if(!ids.includes(run))run=ids[0]||'';
 const counts=new Map();
 // State lists runs newest first. Count within each registered game, including its archive.
 for(const id of Object.keys(data.runs).reverse()){
  const alias=gameOf(id), number=(counts.get(alias)||0)+1;
  counts.set(alias,number);versions.set(id,'0.'+number);
 }
 draw();el('connection').textContent='Локальный стенд · обновление каждые 2 секунды';}
async function poll(){try{await load();}catch{el('connection').textContent='Связь со стендом потеряна';signature='';}finally{setTimeout(poll,2000);}}poll();

let layoutTimer; window.addEventListener('resize',()=>{clearTimeout(layoutTimer);layoutTimer=setTimeout(()=>{if(data)draw();},120);});

el('notify').onclick=async()=>{el('notify').textContent=window.Notification&&await Notification.requestPermission()==='granted'?'Уведомления включены':'Уведомления недоступны';};
window.addEventListener('hashchange',()=>{
 const previous=run;readRoute();
 if(data){if(!data.runs[run]&&!data.events.some(event=>event.run===run))run=Object.keys(data.runs)[0];if(previous!==run)resetBoard();draw();window.scrollTo(0,0);}
});
const canvasViewport=el('graph').parentElement;
let scale=1;
function zoom(value,x=canvasViewport.clientWidth/2,y=canvasViewport.clientHeight/2){
 const next=Math.max(.15,Math.min(2.5,value)),ratio=next/scale;
 const left=(canvasViewport.scrollLeft+x)*ratio-x,top=(canvasViewport.scrollTop+y)*ratio-y;
 scale=next;el('graph').style.zoom=next;el('scale').textContent=Math.round(next*100)+'%';
 canvasViewport.scrollTo(left,top);
}
function resetBoard(){zoom(1);canvasViewport.scrollTo(0,0);}
canvasViewport.addEventListener('wheel',event=>{
 event.preventDefault();
 const bounds=canvasViewport.getBoundingClientRect();
 const delta=event.deltaY*(event.deltaMode===1?16:event.deltaMode===2?canvasViewport.clientHeight:1);
 zoom(scale*Math.exp(-Math.max(-300,Math.min(300,delta))*.0018),event.clientX-bounds.left,event.clientY-bounds.top);
},{passive:false});
el('smaller').onclick=()=>zoom(scale/1.2);
el('larger').onclick=()=>zoom(scale*1.2);
el('scale').onclick=()=>zoom(1);
let pan=null;
canvasViewport.addEventListener('pointerdown',event=>{
 if(event.pointerType!=='mouse'||event.button!==0||event.target.closest('.node,.graph-resource,audio,a,button'))return;
 if(event.target===canvasViewport)return; // Let the browser handle its scrollbars.
 pan={id:event.pointerId,x:event.clientX,y:event.clientY,left:canvasViewport.scrollLeft,top:canvasViewport.scrollTop};
 canvasViewport.setPointerCapture(event.pointerId);
 canvasViewport.classList.add('panning');
 event.preventDefault();
});
canvasViewport.addEventListener('pointermove',event=>{
 if(!pan||event.pointerId!==pan.id)return;
 canvasViewport.scrollLeft=pan.left+pan.x-event.clientX;
 canvasViewport.scrollTop=pan.top+pan.y-event.clientY;
});
function finishPan(){
 if(!pan)return;
 const id=pan.id;pan=null;
 canvasViewport.classList.remove('panning');
 if(canvasViewport.hasPointerCapture(id))canvasViewport.releasePointerCapture(id);
}
for(const type of ['pointerup','pointercancel','lostpointercapture'])canvasViewport.addEventListener(type,finishPan);
window.addEventListener('blur',finishPan);

for(const input of document.querySelectorAll('input[type=file]')){
 const zone=input.closest('label');zone.classList.add('drop-zone');
 const names=tag('small','');zone.append(names);
 function list(){names.textContent=Array.from(input.files,f=>f.name).join(' · ');}
 input.addEventListener('change',list);
 input.form.addEventListener('reset',()=>{names.textContent='';});
 zone.addEventListener('dragover',event=>{
  if(!event.dataTransfer.types.includes('Files'))return;
  event.preventDefault();event.dataTransfer.dropEffect='copy';zone.classList.add('dragging');
 });
 zone.addEventListener('dragleave',event=>{if(!zone.contains(event.relatedTarget))zone.classList.remove('dragging');});
 zone.addEventListener('drop',event=>{
  event.preventDefault();zone.classList.remove('dragging');
  const transfer=new DataTransfer();
  for(const f of [...input.files,...event.dataTransfer.files])transfer.items.add(f);
  input.files=transfer.files;list();
 });
}

el('gameCommand').onsubmit=event=>{
 event.preventDefault();
 const command=event.target.elements.command.value.trim();
 const output=event.target.querySelector('output');output.textContent='';
 const runs=Object.entries(data?.runs||{});
 if(/^\/new_game(?:\s|$)/i.test(command)){
  const form=el('create');form.reset();form.parentElement.open=true;
  form.elements.title.value=command.slice('/new_game'.length).trim();
  form.elements.workflow.value='3';
  (form.elements.title.value?form.elements.idea:form.elements.title).focus();
  return;
 }
 if(command==='/games'){
  output.textContent=[...new Set(runs.map(([,r])=>r.game_alias).filter(Boolean))].map(a=>'/'+a).join(' · ');
  return;
 }
 const match=runs.find(([,r])=>'/'+r.game_alias===command.toLowerCase());
 if(!match){output.textContent='Игра не найдена. Список игр — /games.';return;}
 navigate(match[0],'board','brief');
 output.textContent=match[1].title+' · запуск '+run.slice(0,8);
};
