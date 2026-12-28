'use strict';
const $ = id => document.getElementById(id);
const ico={plus:'M12 5v14M5 12h14',
  edit:'M4 16 16 4l4 4L8 20H4zM14 6l4 4',
  trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  board:'M3 4h18v16H3z M9 4v16M15 4v16',
  list:'M8 5h13M8 12h13M8 19h13M3 5h.1M3 12h.1M3 19h.1',
  stack:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
  book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  down:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  up:'M12 16V4M7 9l5-5 5 5M4 16v5h16v-5',
  v:'m6 10 6 6 6-6',
  arrow:'M4 12h16m-6-6 6 6-6 6',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6',
  cut:'M9 6 20 18M9 18 20 6M9 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0m-9-5v5l3 2',
  cross:'M5 5l14 14M5 19 19 5',
  back:'M20 12H4m6-6-6 6 6 6',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3',
  ok:'m5 12 4 4L19 6',
  check:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6',
  wait:'M3 12a9 9 0 0 1 2-6m3-2a9 9 0 0 1 8 0m3 2a9 9 0 0 1 2 6m-1 4a9 9 0 0 1-6 5m-4 0a9 9 0 0 1-6-5',
  ready:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0m-9-3 3 3-3 3m-4-3h7',
  active:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6a6 6 0 0 1 0 12Z',
  eye:'M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  p0:'m5 12 7-6 7 6m-14 6 7-6 7 6',
  p1:'m5 15 7-6 7 6',
  p2:'m5 9 7 6 7-6',
  link:'M10 6l1-1a6 6 0 0 1 8 8l-2 2m-3 3-1 1a6 6 0 0 1-8-8l2-2m2 6 6-6',
  dot:'M4 5h16v14H4zM8 5v6h8V5M8 19v-5h8v5'};
const icon=(name,n=16)=>'<svg aria-hidden="true" viewBox="0 0 24 24" width="'+n+'" height="'+n+'" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="'+ico[name]+'"/></svg>';
document.querySelectorAll('[data-i]').forEach(el=>el.replaceWith(new DOMParser().parseFromString(icon(el.dataset.i).replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" '),'image/svg+xml').documentElement));
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');

const dlg = $('detail'), statuses = ['wait','ready','active','eye','check'];
let db, meta, tasks, epics, T, E, economyFilter, current = 'board', sort = 'index', order = 1;
let onlyEconomy = false, dirty = false, trail = [], focusId = '', busy = false, dragId = '', timer;
const states = () => meta.states;
let onlySimulator=false, simulator=new Set();
const primaryGoal='SIM-06';
function dependenciesOf(keys){
  const ids=new Set(keys.filter(id=>T[id]));
  for(const k of ids) for(const pre of T[k].requires) ids.add(pre);
  return ids;
}
const get = async path => {
  const response = await fetch('/api/' + path);
  if (!response.ok) throw Error('Cannot read the board. Check the local server.');
  return response.json();
};
const link = id => history.replaceState(null, '', location.pathname + (id ? '#' + id : ''));
const viewLink = () => link(current === 'board' ? (onlySimulator?'simulator':'') : current);

function notify(text) {
  const toast = $('toast');
  (dlg.open ? dlg : document.body).append(toast);
  toast.textContent = text;
  toast.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => toast.hidden = true, 4500);
}
function announce(message) {
  const node = $('notice');
  node.hidden = !message;
  node.textContent = message;
  if (message && dlg.open) notify(message);
}
function options(entries, selected) {
  return entries.map(([v,label]) => `<option value="${esc(v)}" ${v===selected?'selected':''}>${esc(label)}</option>`).join('');
}
const pairs = values => values.map(v => [v,v]);
const epicOptions = () => epics.map(e=>[e.id,e.name]);
function fill(id, title, entries) {
  const sel=$(id), value=sel.value;
  sel.innerHTML = options([['',title],...entries],value);
  sel.onchange=()=>draw();
}
function setBoard(snapshot) {
  db = snapshot;
  ({tasks,epics}=db.board);
  T = Object.fromEntries(tasks.map(t=>[t.id,t]));
  E = Object.fromEntries(epics.map(e=>[e.id,e]));
  for(const t of tasks) t.unlocks=[];
  for(const t of tasks) for(const p of t.requires) T[p].unlocks.push(t.id);
  simulator=dependenciesOf([primaryGoal]);
  $('simFilter').hidden=$('goalLinks').hidden=!simulator.size;
  if(!simulator.size)onlySimulator=false;
  economyFilter=dependenciesOf(tasks.filter(t=>['ECO','BAL'].includes(t.epic)||/^SIM-0[1-5]$/.test(t.id)).map(t=>t.id));
  $('economyFilter').hidden=!economyFilter.size;
  if (!economyFilter.size) onlyEconomy=false;
  fill('epic','All epics',epicOptions());
  fill('role','All roles',Object.entries(meta.roles));
  fill('priority','Priority',[['P0','P0 · Critical'],['P1','P1 · Core'],['P2','P2 · Later']]);
  fill('build','All areas',pairs([...new Set(['Economy','Simulator','Performance','Regression','Project',...tasks.map(t=>t.scope)])]));
  $('undo').disabled=db.revision<=1;
  $('storage').innerHTML=icon('check',15)+' Saved · r'+db.revision;
  $('storage').title='Saved on this PC · revision '+db.revision;
  announce('');
  draw(true);
}
function reset() {
  for (const k of ['q','epic','priority','role','build']) $(k).value='';
  onlyEconomy=false;
  onlySimulator=false;
}
function matches(t) {
  const scope=$('build').value, q=$('q').value.toLowerCase().trim();
  if (scope && t.scope!==scope) return false;
  if (onlyEconomy && !economyFilter.has(t.id)) return false;
  if (onlySimulator && !simulator.has(t.id)) return false;
  for (const [id,k] of [['epic','epic'],['priority','priority'],['role','owner']]) {
    if ($(id).value && $(id).value!==t[k]) return false;
  }
  return !q || [t.id,t.title,t.description,t.deliverable,t.note,t.kind,t.gate,t.scope,t.assignee,
    meta.roles[t.owner],E[t.epic].name,...t.criteria,...t.files.map(k=>meta.paths[k])].join(' ').toLowerCase().includes(q);
}
function blocked(t) {return t.requires.filter(k=>T[k].status!=='Done')}
const tag = e => `<span class="tag" style="--epic:${e.color}">${esc(e.name)}</span>`;
const pri = t => `<span class="priority ${t.priority.toLowerCase()}">${icon(t.priority.toLowerCase(),13)}${t.priority}</span>`;
const ticket = id => `<button class="ticket" data-open="${id}" title="${esc(T[id].title)}">${id}</button>`;
const chip = t => `<span class="state">${icon(statuses[states().indexOf(t.status)],14)}${t.status}</span>`;
function progress(t) {
  if (blocked(t).length) return `<span class="meta warn" title="Pending dependencies">${icon('lock',13)}${blocked(t).length}</span>`;
  if (t.kind==='Evidence' && t.status==='Done') return `<span class="meta ok">${icon('check',14)}Evidence</span>`;
  if (t.kind==='Decision' && t.status==='Review') return `<span class="meta">${icon('eye',14)}Decision</span>`;
  if (!t.checks.length) return `<span class="meta">${t.size}</span>`;
  return `<span class="meta">${icon('check',13)}${t.checks.filter(Boolean).length}/${t.checks.length}</span>`;
}
function card(t) {
  return `<button class="card" data-open="${t.id}" draggable="true">
    <span class="cardtop"><span class="id">${t.id}</span>${pri(t)}</span>
    <span class="title">${esc(t.title)}</span>${tag(E[t.epic])}
    <span class="cardfoot"><span class="flex"><span class="ava">${esc(t.owner)}</span>
    <span class="role">${esc(t.assignee||meta.roles[t.owner])}</span></span>${progress(t)}</span></button>`;
}
function board(rows) {
  const focus=['CORE-01','RULE-01','PROOF-01','ECO-02','CORE-02','RULE-02','EXP-01','EXP-02','EXP-03'];
  const rank=t=>focus.includes(t.id)?focus.indexOf(t.id):simulator.has(t.id)?20:100;
  const ready=rows.filter(t=>t.status==='Ready').sort((a,b)=>rank(a)-rank(b))[0];
  return '<div class="board">'+states().map((s,i)=>{
    const group=rows.filter(t=>t.status===s).sort((a,b)=>
      (i===1?rank(a)-rank(b):0)||a.priority.localeCompare(b.priority)||blocked(a).length-blocked(b).length);
    const empty=i===2&&ready?`<b>No active tasks</b><p>Move a ready card here to start.</p>
      <button class="btn" data-open="${ready.id}">View ${ready.id} ${icon('arrow',14)}</button>`:'<p>No cards here</p>';
    return `<section class="lane" aria-label="${s}" data-lane="${i}"><div class="lanehead">${icon(statuses[i],18)}
      <h2>${s}</h2><span class="num">${group.length}</span></div><div class="list">
      ${group.map(card).join('')||'<div class="empty">'+icon(statuses[i],24)+empty+'</div>'}</div></section>`;
  }).join('')+'</div>';
}
function epicsView(rows) {
  return '<div class="epicgrid">'+epics.map(e=>{
    const group=rows.filter(t=>t.epic===e.id), done=group.filter(t=>t.status==='Done').length;
    if (!group.length && !$('clear').hidden && $('epic').value!==e.id) return '';
    return `<article class="epicbox">
      <div class="flex spread">${tag(e)}<button class="btn" data-edit-epic="${e.id}">${icon('edit',14)} Edit</button></div>
      <h2>${esc(e.goal||e.name)}</h2><p class="desc">${esc(e.gate)}</p>
      <div class="linkrow">${group.map(t=>ticket(t.id)).join('')}</div>
      <div class="progress"><div style="width:${group.length?100*done/group.length:0}%"></div></div>
      <div class="flex spread wrap"><span class="small">${done} / ${group.length} done</span>
      <button class="btn" data-epic="${e.id}">View on board ${icon('arrow',14)}</button></div></article>`;
  }).join('')+'</div>';
}
const columns=[['id','Task'],['title','Title'],['epic','Epic'],['status','Status'],['priority','Priority'],['owner','Lead'],['size','Size'],['requires','Depends on']];
function ordered(rows) {
  if(sort==='index') return rows;
  const key=t=>sort==='status'?states().indexOf(t.status):sort==='requires'?t.requires.length:
    sort==='size'?['S','M','L'].indexOf(t.size):sort==='owner'?t.assignee||meta.roles[t.owner]:
    sort==='epic'?E[t.epic].name:t[sort];
  return rows.slice().sort((a,b)=>order*String(key(a)).localeCompare(String(key(b)),undefined,{numeric:true}));
}
function catalog(rows) {
  const headers=columns.map(([key,name])=>`<th scope="col"><button data-sort="${key}">${name}${sort===key?(order===1?' ↑':' ↓'):''}</button></th>`);
  return `<div class="catalog"><table><thead><tr>${headers.join('')}<th>Actions</th></tr></thead>
    <tbody>${ordered(rows).map(t=>`<tr><td>${ticket(t.id)}</td><td class="tasktext">
      <button data-open="${t.id}">${esc(t.title)}</button></td><td>${tag(E[t.epic])}</td>
      <td>${chip(t)}</td><td>${pri(t)}</td><td>${esc(t.assignee||meta.roles[t.owner])}</td>
      <td>${t.size}</td><td class="links">${t.requires.map(ticket).join('')||'—'}</td>
      <td><button class="btn" data-edit="${t.id}">${icon('edit',14)}Edit</button></td></tr>`).join('')}</tbody></table></div>`;
}
function fit() {
  const v=$('view');
  v.style.setProperty('--top',Math.round(v.getBoundingClientRect().top+scrollY)+'px');
}
function draw(preserve=false) {
  const view=$('view'), old=[...view.querySelectorAll('.list,.catalog,.board')].map(el=>[el.scrollLeft,el.scrollTop]);
  const rows=tasks.filter(matches);
  for(const el of document.querySelectorAll('[data-view]')) {
    el.classList.toggle('active',el.dataset.view===current);
    el.setAttribute('aria-pressed',el.dataset.view===current);
  }
  for(const sel of document.querySelectorAll('.toolbar select')) sel.classList.toggle('filtered',!!sel.value);
  $('economyFilter').setAttribute('aria-pressed',onlyEconomy);
  $('economyFilter').classList.toggle('selected',onlyEconomy);
  $('simFilter').setAttribute('aria-pressed',onlySimulator);
  $('simFilter').classList.toggle('selected',onlySimulator);
  $('clear').hidden=!(onlyEconomy||onlySimulator||['epic','priority','role','build','q'].some(k=>$(k).value));
  $('totals').textContent=(rows.length===tasks.length?'':rows.length+' of ')+tasks.length+' cards · '+epics.length+' epics';
  $('headline').textContent={board:simulator.size?'Headless campaign simulator':'Campaign board',epics:'Epics',catalog:'Task catalog'}[current];
  $('intro').textContent=current==='board'?`${tasks.filter(t=>t.status==='Ready').length} ready to start   ·   ${tasks.filter(t=>t.status==='In progress').length} in progress   ·   ${tasks.filter(t=>t.status==='Done').length} complete`:
    current==='catalog'?'Find, edit and link work across the project.':'Manage work by outcome and review its progress.';
  if(current==='board'&&simulator.size){
    const members=tasks.filter(t=>simulator.has(t.id));
    const count=s=>members.filter(t=>t.status===s).length;
    $('intro').textContent=count('Done')+' of '+members.length+' goal tasks complete   ·   '+count('Ready')+' ready   ·   '+count('In progress')+' in progress';
  }
  let content=current==='epics'?epicsView(rows):current==='catalog'?(rows.length?catalog(rows):''):board(rows);
  if(!epics.length) content='<div class="empty"><b>Create your first epic</b><button class="btn" data-action="newEpic">New epic</button></div>';
  view.innerHTML=content||'<div class="empty"><b>No matching work</b><button class="btn" data-action="reset">Clear filters</button></div>';
  fit();
  if(preserve) [...view.querySelectorAll('.list,.catalog,.board')].forEach((el,i)=>{if(old[i])el.scrollTo(...old[i])});
}


function discard() {
  return !busy && (!dirty || confirm('Discard your unsaved changes?'));
}
function closePanel() {
  dirty=false;
  if(dlg.open) dlg.close();
  focusId='';trail=[];
  viewLink();
}
function panel(top,body,actions='') {
  if ($('toast').parentElement===dlg) document.body.append($('toast'));
  dirty=false;
  dlg.innerHTML=`<div class="dtop">${top}<span class="grow"></span>
    <button class="icon" data-action="close" aria-label="Close">${icon('cross',20)}</button></div>
    <div class="dbody">${body}</div>${actions?'<div class="dactions">'+actions+'</div>':''}`;
  dlg.scrollTop=0;
  if (!dlg.open) dlg.showModal();
  dlg.querySelector('[data-action=close]').focus({preventScroll:true});
}
const button=(action,label,style='')=>`<button class="btn ${style}" data-action="${action}">${label}</button>`;
const input=(key,label,value='',attrs='')=>`<label class="field">${label}<input id="${key}" value="${esc(value)}" ${attrs}></label>`;
const area=(key,label,value='',rows=3)=>`<label class="field">${label}<textarea id="${key}" rows="${rows}">${esc(value)}</textarea></label>`;
const select=(key,label,entries,value)=>`<label class="field">${label}<select id="${key}">${options(entries,value)}</select></label>`;
const openButton=k=>`<button class="deplink" data-open="${k}"><span class="id">${k}</span>
  <strong>${esc(T[k].title)}</strong>${chip(T[k])}</button>`;
const linked=(title,ids)=>ids.length?'<h3>'+title+'</h3>'+ids.map(openButton).join(''):'';
const tasksText=(t,ids)=>ids.map(id=>`<label class="check"><input type="checkbox" value="${id}" ${t.includes(id)?'checked':''}>
  <span><b>${id}</b> · ${esc(T[id].title)}</span></label>`).join('');
const reference=(key,text,hash='')=>`<a target="_blank" rel="noopener" href="${key==="Lab"?"/economy":"/reference/"+encodeURIComponent(key)}${hash}">${esc(text)}</a>`;
function details(id,remember=true) {
  if (!Object.hasOwn(T,id)) return;
  if (remember && focusId && focusId!==id) trail.push(focusId);
  focusId=id;link(id);
  const t=T[id], wait=blocked(t);
  const info=`<div class="flex wrap">${pri(t)}<span class="small">${esc(t.kind)} · ${esc(t.scope)} · ${t.size}</span></div>
    <h2 id="dialogtitle">${esc(t.title)}</h2>
    <p>${esc(t.description)}</p>
    <div class="formgrid panel">${select('status','Status',pairs(states()),t.status)}
      ${input('assignee','Assigned to',t.assignee,'maxlength="100" placeholder="'+esc(meta.roles[t.owner])+'"')}</div>
    ${wait.length?'<div class="panel alert">Finish these prerequisites first<div class="linkrow">'+wait.map(ticket).join('')+'</div></div>':''}
    ${t.deliverable?'<h3>Deliverable</h3><p>'+esc(t.deliverable)+'</p>':''}
    ${t.criteria.length?'<h3>Acceptance checks</h3>':''}
    ${t.criteria.map((c,i)=>`<label class="check"><input type="checkbox" data-check ${t.checks[i]?'checked':''}><span>${esc(c)}</span></label>`).join('')}
    ${t.gate?`<div class="panel alert"><b>Release gate</b><p>${esc(t.gate)}</p>
       <label class="check"><input type="checkbox" id="passed" ${t.passed?'checked':''}><span>Verified on the target build</span></label></div>`:''}
    ${area('note','Evidence and notes',t.note)}
    <small class="muted">Completing a task requires a note, all checks and any release gate.</small>
    ${linked('Depends on',t.requires)}${linked('Unlocks',t.unlocks)}${linked('Related work',t.related)}
    ${t.pages.length||t.files.length?'<h3>References</h3>':''}
    <div class="linkrow">${t.pages.map(p=>reference('Review','Review p. '+p,'#p'+p)).join('')}
      ${t.files.map(k=>reference(k,meta.paths[k].split('/').pop())).join('')}</div>`;
  const next=t.status==='Done'?'Review':states()[states().indexOf(t.status)+1];
  panel((trail.length?button('back',icon('back',16)):'')+`<span class="id">${id}</span>${tag(E[t.epic])}`+
        button('copy',icon('link',15)+' Link')+button('edit',icon('edit',15)+' Edit'),info,
        button('delete',icon('trash',15)+' Delete','danger')+'<span class="grow"></span>'+
        button('saveProgress','Save changes')+
        (wait.length?'':button('advance',t.status==='Done'?'Reopen':'Move to '+next,'primary')));
  $('status').disabled=!!wait.length;
  $('status').onchange=()=>{const next=dlg.querySelector('[data-action=advance]');if(next) next.hidden=$('status').value!==t.status};
}
function choiceList(key,label,contents,n) {
  return `<details id="${key}"><summary>${label} <span class="num">${n}</span></summary>
    <div class="choices">${contents||'No choices available'}</div></details>`;
}
function editTask(id='') {
  if (!epics.length) return editEpic();
  const t=T[id]||{title:'',epic:$('epic').value||epics[0].id,owner:'DEV',priority:'P1',size:'S',scope:'Project',
    status:'Backlog',kind:'Engineering',criteria:[],requires:[],related:[],files:[],pages:[]};
  focusId=id;
  if(id) link(id);
  const ids=tasks.map(t=>t.id).filter(k=>k!==id);
  const links=['requires','related'].map((k,i)=>choiceList(k,i?'Related tasks':'Depends on',tasksText(t[k],ids),t[k].length)).join('');
  const refs=Object.entries(meta.paths).map(([k,path])=>`<label class="check"><input value="${esc(k)}" type="checkbox" ${t.files.includes(k)?'checked':''}><span>${esc(path)}</span></label>`).join('');
  const pages=Object.entries(meta.pages).map(([k,label])=>`<label class="check"><input value="${k}" type="checkbox" ${t.pages.includes(+k)?'checked':''}><span>${k} · ${esc(label)}</span></label>`).join('');
  panel(`<b id="dialogtitle">${id?'Edit '+id:'New task'}</b>`,
    input('title','Task title',t.title,'maxlength="200" required')+
    `<div class="formgrid">${select('taskEpic','Epic',epicOptions(),t.epic)}
      ${select('owner','Lead role',Object.entries(meta.roles),t.owner)}
      ${select('taskPriority','Priority',pairs(['P0','P1','P2']),t.priority)}
      ${select('size','Size',pairs(['S','M','L']),t.size)}
      ${input('scope','Work area',t.scope,'list="areas"')}
      ${input('kind','Type',t.kind,'list="kinds"')}
      ${input('assigned','Assigned to',t.assignee,'maxlength="100"')}
      ${!id?select('initialStatus','Starting status',pairs(states().slice(0,4)),t.status):''}</div>
      <datalist id="areas">${options(pairs(['Project','Economy','Simulator','Performance','Regression']))}</datalist>
      <datalist id="kinds">${options(pairs(['Engineering','Design','Documentation','Decision','Verification','Bug']))}</datalist>`+
    area('description','Description',t.description,4)+area('deliverable','Deliverable',t.deliverable,2)+
    area('criteria','Acceptance checks · one per line',t.criteria.join('\n'),4)+
    area('gate','Release gate · optional',t.gate,2)+links+
    choiceList('files','Project references',refs,t.files.length)+(pages?choiceList('pages','Review pages',pages,t.pages.length):''),
    (id?button('delete',icon('trash')+' Delete','danger'):'')+'<span class="grow"></span>'+
    button('cancel','Cancel')+button('saveTask',id?'Save task':'Create task','primary'));
  $('title').focus();
}
function editEpic(id='') {
  focusId='';
  const e=E[id]||{color:'#226960'};
  panel(`<b id="dialogtitle">${id?'Edit epic · '+id:'New epic'}</b>`,
    (!id?input('code','Short code · 1–10 letters or digits','','maxlength="10" placeholder="ART"'):'')+
    input('name','Epic name',e.name,'maxlength="90"')+input('color','Label color',e.color,'type="color"')+
    area('goal','Goal',e.goal)+area('epicGate','Completion criteria',e.gate)+
    (id?linked('Tasks in this epic',tasks.filter(t=>t.epic===id).map(t=>t.id)):''),
    (id?button('deleteEpic',icon('trash')+' Delete epic','danger'):'')+
    '<span class="grow"></span>'+button('close','Cancel')+button('saveEpic',id?'Save epic':'Create epic','primary'));
  dlg.querySelector('[data-action=saveEpic]').dataset.id=id;
  if(id) dlg.querySelector('[data-action=deleteEpic]').dataset.id=id;
  $(id?'name':'code').focus();
}
function guide() {
  focusId='';
  panel(`<b id="dialogtitle">Project guide</b>`,
    `<h2>One board for the project</h2>
    <p>Use New task or New epic to add work. Select a card to save progress or edit its content and dependencies. Manage epic names, colors and deletion in Epics. Move all cards out before deleting an epic.</p>
    <div class="panel">Drag tasks between columns or change Status in a card. Finishing prerequisites makes dependent work ready. Reopening a task returns affected work to Backlog.</div>
    <h3>Local storage</h3><p>SQLite stores changes on this PC. Data includes undo, a full JSON backup and CSV export for filtered rows. Import accepts Dreadnoughts backups. Notes and assignments are part of the full backup.</p>
    <h3>Automation</h3><p><code>python scripts/kanban.py list --status Ready</code></p>
    <p>Use the same board from the command line or the local API. Check the repository README for examples.</p>
    ${meta.gates.map(([k,v])=>'<h3>'+esc(k)+'</h3><p>'+esc(v)+'</p>').join('')}`);
}


const value=k=>$(k).value.trim();
const selected=k=>[...$(k).querySelectorAll('input:checked')].map(el=>el.value);
let syncing=false;
async function write(method,path,data={},message='Saved') {
  if(busy) return;
  busy=true;
  try {
    const response=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json','If-Match':String(db.revision)},body:JSON.stringify(data)});
    const result=await response.json();
    if(!response.ok) {
      if(response.status===409) announce('Another editor saved changes. Copy any draft, then close this panel and refresh.');
      throw Error(result.error);
    }
    dirty=false;
    if(dlg.open) closePanel();
    const fresh=await get('board');
    if (method==='DELETE' && path.startsWith('epics/')) reset();
    if (method==='POST' && ['tasks','epics'].includes(path)) {
      reset();
      current=path==='epics'?'epics':'board';
      viewLink();
    }
    setBoard(fresh);
    notify((result.id?result.id+' · ':'')+message+(result.affected?.length?' · '+result.affected.length+' linked changes':''));
    if (method==='DELETE' && path.startsWith('tasks/') && !tasks.some(matches) && !$('epic').value) {
      reset();
      draw();
    }
    if (path==='tasks') {
      const card=$('view').querySelector('.card[data-open="'+result.id+'"]');
      if(card) {card.scrollIntoView({block:'nearest'});card.focus({preventScroll:true})}
    }
  } catch(e) {
    notify(e.message);
  } finally {busy=false}
}
function move(id,fields) {
  const t=T[id];
  if(t.status==='Done' && ((fields.status && fields.status!=='Done') ||
      ['requires','criteria','gate','checks','passed'].some(k=>k in fields && JSON.stringify(fields[k])!==JSON.stringify(t[k]))) &&
      !confirm('Reopen '+id+'? This may send dependent work back to Backlog for review.')) return;
  return write('PATCH','tasks/'+id,fields);
}
function saveProgress(advance) {
  const t=T[focusId], i=states().indexOf(t.status);
  const status=advance?(i===4?'Review':states()[i+1]):value('status');
  return move(t.id,{status,assignee:value('assignee'),note:value('note'),
    checks:[...dlg.querySelectorAll('[data-check]')].map(e=>e.checked),passed:!!$('passed')?.checked});
}
function saveTask() {
  const data={epic:value('taskEpic'),title:value('title'),priority:value('taskPriority'),owner:value('owner'),
    assignee:value('assigned'),size:value('size'),kind:value('kind'),scope:value('scope'),description:value('description'),
    deliverable:value('deliverable'),gate:value('gate'),criteria:value('criteria').split('\n').map(s=>s.trim()).filter(Boolean),
    requires:selected('requires'),related:selected('related'),files:selected('files'),pages:$('pages')?selected('pages').map(Number):[]};
  if(!data.title) return notify('Enter a task title.');
  if(focusId) return move(focusId,data);
  return write('POST','tasks',{...data,status:value('initialStatus')},'Created');
}
function saveEpic(id) {
  const data={name:value('name'),goal:value('goal'),gate:value('epicGate'),color:value('color')};
  if(!id) data.id=value('code').toUpperCase();
  return write(id?'PATCH':'POST',id?'epics/'+id:'epics',data,id?'Epic updated':'Epic created');
}
function deleteTask() {
  const t=T[focusId];
  const warning=t.unlocks.length?' Remove the prerequisite from '+t.unlocks.join(', ')+'?':'';
  if(confirm('Delete '+t.id+' “'+t.title+'” and its links?'+warning+' You can undo the last change in Data.'))
    return write('DELETE','tasks/'+t.id,{},'Deleted');
}
function download(name,data,type) {
  const a=document.createElement('a'), url=URL.createObjectURL(new Blob([data],{type}));
  a.download=name; a.href=url; document.body.append(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),5000);
}
function exportCSV() {
  const labels=['ID','Epic','Title','Status','Priority','Lead role','Size','Type','Area','Depends on','Unlocks','Related','Description','Deliverable','Acceptance criteria','Source','Project references','Assigned to','Evidence','Gate','Gate passed'];
  const rows=ordered(tasks.filter(matches)).map(t=>[
    t.id,E[t.epic].name,t.title,t.status,t.priority,meta.roles[t.owner],t.size,t.kind,t.scope,
    t.requires.join(', '),t.unlocks.join(', '),t.related.join(', '),t.description,t.deliverable,
    t.criteria.map((c,i)=>(t.checks[i]?'[x] ':'[ ] ')+c).join('\n'),t.pages.length?'Review p. '+t.pages.join(', '):'Project',
    t.files.map(k=>meta.paths[k]).join('\n'),t.assignee,t.note,t.gate,t.gate?(t.passed?'Yes':'No'):''
  ]);
  const quote=v=>'"'+(/^\s*[+\-=@]/.test(v)?"'":'')+v.replaceAll('"','""')+'"';
  download('Dreadnoughts-tasks.csv','\uFEFF'+[labels,...rows].map(r=>r.map(quote).join(',')).join('\r\n'),'text/csv;charset=utf-8');
}
$('upload').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file) return;
  try {
    if(file.size>5000000) throw Error('Backup exceeds 5 MB.');
    const snapshot=JSON.parse(await file.text());
    if(snapshot?.schema!=='dreadnoughts-board') throw new Error('Use a Dreadnoughts board backup.');
    const question='Replace the whole board with this backup?';
    if(confirm(question)) await write('POST','restore',snapshot,'Restored');
  } catch(e) {notify(e.message)}
};
function menu(show) {$('actions').hidden=!show;$('export').setAttribute('aria-expanded',show)}
$('export').onclick=()=>menu($('actions').hidden);
$('guide').onclick=guide;
$('simFilter').onclick=()=>{onlySimulator=!onlySimulator;onlyEconomy=false;viewLink();draw()};
$('economyFilter').onclick=()=>{onlyEconomy=!onlyEconomy;onlySimulator=false;viewLink();draw()};
$('clear').onclick=()=>{reset();viewLink();draw()};
$('q').oninput=()=>draw();
dlg.oninput=()=>{dirty=true};
dlg.onchange=e=>{
  dirty=true;
  const details=e.target.closest('details');
  if(details) details.querySelector('.num').textContent=selected(details.id).length;
};
dlg.oncancel=e=>{e.preventDefault();if(discard())closePanel()};
window.addEventListener('beforeunload',e=>{if(dirty||busy){e.preventDefault();e.returnValue=''}});
document.addEventListener('click',async e=>{
  const b=e.target.closest('button,a');
  if(b!==$('export'))menu(false);
  if(!b||busy)return;
  const d=b.dataset;
  if (d.view) {current=d.view;viewLink();draw()}
  if (d.open && discard()) details(d.open);
  if (d.edit) editTask(d.edit);
  if (d.editEpic) editEpic(d.editEpic);
  if (d.epic) {reset();current='board';$('epic').value=d.epic;viewLink();draw()}
  if (d.sort) {order=d.sort===sort?-order:1;sort=d.sort;draw()}
  if (d.file==='csv') exportCSV();
  if (d.file==='import') $('upload').click();
  if (d.file==='backup') {
    try {
      const backup=await get('board');
      download('Dreadnoughts-board-r'+backup.revision+'.json',JSON.stringify(backup),'application/json');
    } catch(e) {notify(e.message)}
  }
  switch(d.action) {
    case 'reset': reset();draw();break;
    case 'add': editTask();break;
    case 'newEpic': editEpic();break;
    case 'saveEpic': saveEpic(d.id);break;
    case 'edit': if(discard())editTask(focusId);break;
    case 'cancel': if(discard()){if(focusId)details(focusId,false);else closePanel()}break;
    case 'close': if(discard())closePanel();break;
    case 'back': if(discard())details(trail.pop(),false);break;
    case 'saveTask': saveTask();break;
    case 'saveProgress': saveProgress(false);break;
    case 'advance': saveProgress(true);break;
    case 'delete': deleteTask();break;
    case 'deleteEpic':
      if(tasks.some(t=>t.epic===d.id))return notify('Move or delete the tasks in this epic first.');
      if(confirm('Delete the empty epic “'+E[d.id].name+'”?'))write('DELETE','epics/'+d.id,{},'Epic deleted');
      break;
    case 'undo':
      if(confirm('Undo the last saved change to this board, including any linked changes?'))write('POST','undo',{},'Change undone');
      break;
    case 'copy':
      try{await navigator.clipboard.writeText(location.href);notify('Link copied')}catch{prompt('Card link',location.href)}
      break;
  }
});
window.addEventListener('keydown',e=>{
  if(e.key==='Escape')menu(false);
  if(e.key==='/'&&!dlg.open&&!['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)){e.preventDefault();$('q').focus()}
});
window.addEventListener('resize',fit);
function clearDrag(){
  document.querySelectorAll('.drag,.over').forEach(x=>x.classList.remove('drag','over'));dragId='';
}
$('view').addEventListener('dragstart',e=>{
  const card=e.target.closest('.card');if(!card)return;
  dragId=card.dataset.open;e.dataTransfer.setData('text/plain',dragId);
  card.classList.add('drag');
});
$('view').addEventListener('dragend',clearDrag);
$('view').addEventListener('dragover',e=>{
  const lane=e.target.closest('.lane');if(!dragId||!lane)return;
  e.preventDefault();document.querySelectorAll('.over').forEach(el=>el.classList.remove('over'));lane.classList.add('over');
});
$('view').addEventListener('drop',e=>{
  const lane=e.target.closest('.lane'), id=dragId;
  if(!lane||!id)return;
  e.preventDefault();clearDrag();
  const status=states()[+lane.dataset.lane];
  if(status!==T[id].status)move(id,{status});
});
async function refresh() {
  if(!db||busy||syncing||document.hidden||dragId) return;
  syncing=true;
  try {
    const h=await get('revision');
    if(busy) return;
    if(h.revision!==db.revision) {
      if(dlg.open) announce('Newer changes are available. Close the editor to refresh.');
      else {
        const next=await get('board');
        if(!dlg.open&&!busy&&next.revision>=db.revision) setBoard(next);
      }
    } else {
      $('storage').innerHTML=icon('check',15)+' Saved · r'+db.revision;
      if ($('notice').textContent.startsWith('Connection lost')) announce('');
    }
  } catch(e) {$('storage').textContent='Disconnected';announce('Connection lost. Run Board.cmd to reconnect.')}
  finally {syncing=false}
}
function openHash() {
  const id=location.hash.slice(1);
  if(Object.hasOwn(T,id)) details(id);
  else {
    onlySimulator=id==='simulator'&&simulator.size>0;
    if(onlySimulator)onlyEconomy=false;
    current=['catalog','epics'].includes(id)?id:'board';
    if(dlg.open) closePanel();
    draw();
  }
}
function filePage() {
  $('welcome').hidden=false;
  $('welcome').innerHTML='<h1>Admiral Dreadnoughts</h1><p>Start Board.cmd from the repository to load the local database.</p><a class="btn primary" href="http://127.0.0.1:8774/">Open running board</a>';
}
async function init() {
  if(location.protocol==='file:') return filePage();
  try {
    const [info,snapshot]=await Promise.all([get('meta'),get('board')]);
    meta=info;
    // A running board server can still have the original label cached.
    if(meta.roles.QA==='Playtest') meta.roles.QA='Verification';
    $('app').hidden=false;
    setBoard(snapshot);
    openHash();
    window.addEventListener('hashchange',openHash);
    window.addEventListener('focus',refresh);
    dlg.addEventListener('close',refresh);
    setInterval(refresh,6000);
  } catch(e) {
    $('welcome').hidden=false;
    $('welcome').textContent='Could not open the board. '+e.message;
    console.error(e);
  }
}
init();
