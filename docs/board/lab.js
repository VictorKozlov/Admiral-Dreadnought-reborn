'use strict';
const $=id=>document.getElementById(id), form=$('options'), month=$('month');
const archive=window.campaignExamples;
let data, arm='baseline', timer, request=0, plot;
const money=(n,signed=false)=>{
  const a=Math.abs(n), [unit,d]=a>=1e12?['T',1e12]:a>=1e9?['B',1e9]:a>=1e6?['M',1e6]:a>=1000?['K',1000]:['',1];
  const display=Number((a/d).toPrecision(13));
  return (n<-.005?'−':signed&&n>.005?'+':'')+'$'+display.toLocaleString('en-US',{maximumFractionDigits:2})+unit;
};
const pct=n=>Number((n*100).toFixed(2))+'%';
const scenarios={
  peace:'Peace throughout.',
  war:'War in months 13–30 adds $6M a month in repairs and raises the naval share by half.',
  blockade:'War in months 13–30. Blockade in 13–24 cuts state revenue by 45%. Shipping takes two hits in 13 and 19.',
  refit:'Extra refit and yard costs of $12M a month in months 13–24.'
};
const policies={
  reserve:'The trial trims research to protect three months of other costs.',
  cautious:'The trial trims research to protect five months of other costs.',
  ceiling:'The trial limits research to 40% in every month.',
  single:'The trial removes the direct loss bill. Reduced trade income still applies.',
  neutral:'The trial sets the wealth field to zero. Other starting inputs stay fixed.'
};
const costs={research:'Research',shipping:'Transport',loss_bill:'Shipping losses',training:'Crew training',fleet:'Fleet & repairs',orders:'Construction',yard:'Yard expansion'};
function schedule(){
  clearTimeout(timer);
  const sequence=++request;
  $('techOut').value=form.elements.tech.value+'%';
  $('trOut').value=form.elements.transport.value+'%';
  $('csv').disabled=true;
  if(!form.checkValidity()){
    $('error').textContent='Enter a value in the allowed range. Results still show the last valid run.';
    $('error').hidden=false;
    return;
  }
  timer=setTimeout(async()=>{
    try {
      const params=new URLSearchParams(new FormData(form));
      let result;
      if(archive){
        const scenario=params.get('scenario'),rule=params.get('rule');
        const sample=archive[scenario];
        result={scenario,rule,months:60,inputs:{cash:200000000},
          baseline:sample[rule==='neutral'?'bonus':'reference'],trial:sample[rule]};
      }else{
        const response=await fetch('/api/simulate?'+params);
        result=await response.json();
        if(!response.ok)throw new Error(result.error);
      }
      if(sequence!==request)return;
      data=result;
      $('error').hidden=true;
      $('csv').disabled=false;
      month.max=data.months;
      $('assumptions').textContent=scenarios[data.scenario]+' '+policies[data.rule]+
        (archive?' Fixed five-year example. $12B annual income, $200M cash, 50% research, 60% transport.'+
        (data.rule==='neutral'?' Illustrative reference bonus of 5%.':''):'');
      summarize();
      selectMonth();
    }catch(e){
      if(sequence!==request)return;
      $('error').textContent='Could not refresh the model. '+e.message;
      $('error').hidden=false;
    }
  },100);
}
function summarize(){
  const a=data.baseline.summary, b=data.trial.summary;
  $('horizon').textContent=(data.months/12)+'-year result';
  $('results').innerHTML=[['Closing cash','final',money],['Lowest close','low',money],
    ['Deficit months','deficit',String],['Months below $0','negative',String],
    ['Research spend','research',money],['Avg. research setting','average_tech',pct]]
    .map(([label,k,fmt])=>'<tr><td>'+label+'</td>'+[a,b].map(r=>'<td class="'+(r[k]<0||k==='negative'&&r[k]>0?'neg':'')+'">'+fmt(r[k])+'</td>').join('')+'</tr>').join('');
  const delta=b.final-a.final, change=b.research-a.research;
  const missed=key=>data[key].rows.filter(r=>r.research<=.01);
  const gaps=missed('trial');
  $('results').insertAdjacentHTML('beforeend','<tr><td>Months with $0 research</td><td>'+missed('baseline').length+'</td><td>'+gaps.length+'</td></tr>');
  const focus=gaps[0]||data.trial.rows.reduce((a,b)=>a.cash<b.cash?a:b);
  const reason=gaps.length?'Research receives no funding in '+gaps.length+' of '+data.months+
       ' months. The first is month '+focus.month+'.':'Research receives funding every month. Cash reaches its lowest close in month '+focus.month+'.';
  $('progress').textContent=reason+' That month closes with '+money(focus.cash)+' after '+money(focus.orders)+
    ' in ship orders. Check technology unlocks and completed ships in a clean campaign to measure actual progress.';
  $('inspect').textContent='Inspect month '+focus.month+' ↑';
  $('inspect').disabled=false;
  $('inspect').onclick=()=>{
    arm='trial';month.value=focus.month;selectMonth();
    document.querySelector('.ledger').scrollIntoView({block:'start'});
  };
  const difference=n=>Math.abs(n)<.01?'unchanged':money(Math.abs(n))+(n<0?' less':' more');
  $('verdict').textContent=(Math.abs(delta)<.01&&Math.abs(change)<.01?'The policies give the same closing cash and research spend.':
    'The trial ends with '+difference(delta)+' cash and '+difference(change)+' research spending.')+
    (b.first_negative?' Trial cash first falls below zero in month '+b.first_negative+'.':
      a.first_negative?' The reference first drops below zero in month '+a.first_negative+'.':'');
}
function drawChart(){
  if(!data)return;
  const svg=$('chart'), w=svg.clientWidth,h=svg.clientHeight, left=w<480?61:76, right=w-15, top=24, bottom=h-26;
  const series=['baseline','trial'].map(key=>[data.inputs.cash,...data[key].rows.map(r=>r.cash)]);
  const lo=Math.min(0,...series.flat()),hi=Math.max(0,...series.flat());
  const span=Math.max(hi-lo,1), min=lo-.055*span,max=hi+.08*span;
  const x=m=>left+m/data.months*(right-left), y=v=>bottom-(v-min)/(max-min)*(bottom-top);
  plot={left,right};
  const tick=span/4, pow=10**Math.floor(Math.log10(tick)), step=[1,1.5,2,2.5,3,4,5,6,8,10].find(k=>k*pow>=tick)*pow;
  const out=[];
  const add=(tag,attrs,content='')=>out.push('<'+tag+' '+Object.entries(attrs).map(([k,v])=>k+'="'+v+'"').join(' ')+'>'+content+'</'+tag+'>');
  if(data.scenario!=='peace'){
    const end=Math.min(data.scenario==='refit'?24:30,data.months);
    const label=data.scenario==='blockade'?'Blockade':data.scenario==='war'?'War':'Refits';
    const band=(until,fill)=>add('rect',{x:x(12),y:top,width:x(until)-x(12),height:bottom-top,fill});
    band(end,'#faefd9');
    if(data.scenario==='blockade')band(24,'#f6dbca');
    add('text',{x:Math.max(left,Math.min(right-56,x(12))),y:14},label);
  }
  for(let v=Math.ceil(min/step)*step;v<=max;v+=step){
    const zero=Math.abs(v)<step/100;
    add('line',{x1:left,x2:right,y1:y(v),y2:y(v),stroke:zero?'#8da4aa':'#e1e8e9'});
    add('text',{x:left-6,y:y(v)+4,'text-anchor':'end',class:'tick'},money(zero?0:v));
  }
  let stride=data.months/(data.months===24?4:5);
  if(w<410&&data.months>=120)stride=data.months/4;
  for(let i=0;i<=data.months;i+=stride)add('text',{x:x(i),'text-anchor':'middle',class:'tick',y:h-5},i||'Start');
  const m=+month.value;
  add('line',{x1:x(m),x2:x(m),y1:top,y2:bottom,stroke:'#a6773d','stroke-width':1.5});
  for(const i of [1,0]){
    const points=series[i].map((v,k)=>x(k)+','+y(v)).join(' ');
    const color=i?'#097d72':'#163951';
    add('polyline',{fill:'none',stroke:color,'stroke-width':i?3:2.3,'stroke-dasharray':i?'none':'6 4','stroke-linejoin':'round',points});
    add('circle',{cx:x(m),cy:y(series[i][m]),r:i===+(arm==='trial')?5:3.5,stroke:'white','stroke-width':1.5,fill:color});
  }
  svg.setAttribute('aria-label','Month '+m+'. Reference '+money(series[0][m])+'. Trial '+money(series[1][m])+'.');
  svg.innerHTML=out.join('');
}
function selectMonth(){
  if(!data)return;
  const m=+month.value, r=data[arm].rows[m-1];
  $('monthLabel').textContent='Month '+m;
  $('phase').textContent='Month '+m+'   /   '+(r.blockade?'War & blockade':r.war?'War':r.yard?'Refit & expansion':'Peace');
  $('prev').disabled=m===1;
  $('next').disabled=m===data.months;
  for(const k of ['baseline','trial'])$(k).setAttribute('aria-pressed',String(arm===k));
  const nodes=[
    ['Annual income',r.annual,'National base + other income'],
    ['State budget',r.state,pct(r.capacity)+' capacity'+(r.blockade?' · 45% blockade cut':' · trade & wealth')],
    ['Naval budget / mo',r.budget,pct(r.share)+' after projection and army'],
    ['Expenses / mo',r.expenses,pct(r.expenses/r.budget)+' of naval budget'],
    ['Net change / mo',r.net,'Added to treasury cash']
  ];
  $('flow').innerHTML=nodes.map(([label,v,detail],i)=>'<div class="node"><span>'+label+'</span><b>'+money(v,i===4)+'</b><small>'+detail+'</small></div>').join('');
  $('costs').innerHTML=Object.entries(costs).map(([k,label])=>'<div class="cost"><span>'+label+'</span><i><em style="width:'+100*r[k]/r.expenses+'%"></em></i><b>'+money(r[k])+'</b></div>').join('');
  $('bridge').innerHTML=[['Opening cash',r.opening],['Naval allocation',r.budget],['Less expenses',-r.expenses],['Closing cash',r.cash]].map(([label,v],i)=>'<div><span>'+label+'</span><b class="'+(v<0?'neg':'')+'">'+money(v,i===1)+'</b></div>').join('');
  $('diagnosis').textContent='At '+pct(r.growth)+' monthly growth, projected state revenue is '+money(r.projected)+'. The army takes '+money(r.army)+' per year. Research uses '+pct(r.research/r.budget)+' of the monthly naval budget, leaving '+money(r.budget-r.research)+' for everything else.';
  drawChart();
}
function expand(open){
  $('advanced').hidden=!open;
  $('more').setAttribute('aria-expanded',String(open));
  $('more').textContent=open?'Fewer inputs':'More inputs';
}
function compareBonus(){
  form.reset();
  form.elements.wealth.value='0.05';
  form.elements.rule.value='neutral';
  form.elements.scenario.value='peace';
  month.value=1;
  expand(!archive);
  form.scrollIntoView({block:'center'});
}
form.oninput=schedule;
form.onsubmit=e=>e.preventDefault();
form.onreset=()=>{arm='baseline';month.value=24;expand(false);queueMicrotask(schedule)};
$('more').onclick=()=>expand($('advanced').hidden);
$('compare').onclick=compareBonus;
$('baseline').onclick=$('trial').onclick=e=>{arm=e.currentTarget.id;selectMonth()};
$('prev').onclick=()=>{month.stepDown();selectMonth()};
$('next').onclick=()=>{month.stepUp();selectMonth()};
month.oninput=selectMonth;
$('chart').onclick=e=>{
  if(!plot)return;
  month.value=Math.round(data.months*(e.clientX-$('chart').getBoundingClientRect().left-plot.left)/(plot.right-plot.left));
  selectMonth();
};
$('csv').onclick=()=>{
  const columns=Object.keys(data.baseline.rows[0]), lines=[['scenario','rule','arm',...columns].join(',')];
  for(const key of ['baseline','trial'])for(const row of data[key].rows)lines.push([data.scenario,data.rule,key,...columns.map(k=>row[k])].join(','));
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv'}));
  link.download='dreadnoughts-'+data.scenario+'-'+data.rule+'.csv';
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
};
new ResizeObserver(drawChart).observe($('chart'));
schedule();
