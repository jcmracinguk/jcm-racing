/* Historical reporting only. Never mutates published Picks, Watchlist or bank data. */
(function(root){
'use strict';
const DAY=/^\d{4}-\d{2}-\d{2}$/;
const PATH=/^data\/(?:competition-research|manual-research)-\d{4}-\d{2}-\d{2}\.json$/;
const TYPES=['Pick','Watchlist','Research'];
const STATES=['WIN','LOSS','NR','PENDING'];
const WEEKDAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const money=new Intl.NumberFormat('en-GB',{style:'currency',currency:'GBP',signDisplay:'exceptZero'});
const formatMoney=c=>c===null?'—':money.format(c/100);
const safe=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const dateObj=d=>new Date(d+'T12:00:00Z');
const dayText=d=>dateObj(d).toISOString().slice(0,10);
const addDays=(d,n)=>{const t=dateObj(d);t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10)};
const weekday=d=>(dateObj(d).getUTCDay()+6)%7;
const monday=d=>addDays(d,-weekday(d));
const validPrice=v=>typeof v==='number'&&Number.isFinite(v)&&v>=1.01&&v<=1000?v:null;
const band=v=>validPrice(v)===null?'unknown':String(Math.max(2,Math.ceil(v)));
const bandLabel=b=>b==='unknown'?'No recorded odds':b==='2'?'Up to 2.00':(Number(b)-1+.01).toFixed(2)+'–'+Number(b).toFixed(2);
const key=r=>[r.race_date,r.off_time_uk,String(r.course).trim().toLowerCase(),String(r.horse).trim().toLowerCase()].join('|');
const eligible=r=>DAY.test(r.race_date||'')&&/^\d{2}:\d{2}$/.test(r.off_time_uk||'')&&r.course&&r.horse&&(!r.country||['united kingdom','great britain','ireland','gb','ire','uk'].includes(String(r.country).toLowerCase()));
const statusLabel={WIN:'Lay win',LOSS:'Lay loss',NR:'Void / NR',PENDING:'Pending'};
const typesFor=(r,group)=>{
 if(group==='competition_watchlist'||group==='retrospective_picks')return 'Watchlist';
 if(group==='superseded_picks'||group==='archived_abandoned_entries'||r.researchOnly)return 'Research';
 if(r.tier==='watchlist'||r.original_status==='Watchlist')return 'Watchlist';
 if(r.tier==='potential'||r.original_status==='Potential')return 'Research';
 return 'Pick';
};
function normalize({feeds,ledger,accepted,settledWatch,rate=.06,now=Date.now()}){
 const map=new Map();
 function insert(r,type,source,priority){
  if(!eligible(r))return;
  const id=key(r),old=map.get(id);
  if(old&&old.priority>=priority)return;
  const off=Date.parse(r.scheduled_off_dt||r.result_off_dt);
  const acceptedStatus=source==='ledger'?settledWatch(r):Number.isFinite(off)&&off<=now&&accepted(r);
  const status=r.withdrawal_status==='SCREENSHOT_NR'?'NR':acceptedStatus&&STATES.includes(r.result_status)?r.result_status:'PENDING';
  const odds=validPrice(r.lay_odds);
  const assumed=!!r.simulation_price_basis;
  const liability=type==='Pick'?50000:type==='Watchlist'?Math.round((ledger.liability_gbp??250)*100):null;
  let pnl=null,estimated=false;
  if(liability!==null){
   if(status==='NR')pnl=0;
   if(status==='LOSS')pnl=-liability;
   if(status==='WIN')pnl=odds!==null?Math.round(liability*(1-rate)/(odds-1)):Math.round((type==='Pick'?100:(ledger.unpriced_win_profit_gbp??75))*100*(1-rate)/(1-(type==='Pick'?.05:ledger.commission_rate??.05)));
   estimated=pnl!==null&&status!=='NR'&&(odds===null||assumed);
  }
  map.set(id,{id,priority,type,source,raw:r,date:r.race_date,time:r.off_time_uk,horse:r.horse,course:r.course,status,odds:assumed?null:odds,pnl,estimated,assumed,liability,weekday:weekday(r.race_date),band:band(assumed?null:odds),archived:r.race_date<'2026-11-06'});
 }
 // Archive and current paths are deduplicated before loading. Watchlist ledger is the canonical source for passed candidates.
 for(const f of feeds){
  for(const group of ['superseded_picks','archived_abandoned_entries','retrospective_picks','competition_watchlist','high_competition','selections']){
   for(const r of f[group]??[]){
    const type=typesFor(r,group);
    insert(r,type,'research',type==='Pick'?30:type==='Watchlist'?10:5);
   }
  }
 }
 for(const r of ledger.entries??[])insert(r,'Watchlist','ledger',20);
 return [...map.values()].sort((a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.horse.localeCompare(b.horse));
}
function summarize(rows){
 const wins=rows.filter(r=>r.status==='WIN').length,losses=rows.filter(r=>r.status==='LOSS').length;
 const priced=rows.filter(r=>r.odds!==null).length,financial=rows.filter(r=>r.pnl!==null);
 return {count:rows.length,wins,losses,voids:rows.filter(r=>r.status==='NR').length,pending:rows.filter(r=>r.status==='PENDING').length,priced,financial:financial.length,estimates:financial.filter(r=>r.estimated).length,pnl:financial.length?financial.reduce((s,r)=>s+r.pnl,0):null,rate:wins+losses?wins/(wins+losses)*100:null};
}
function filterRows(rows,f,{ignoreBand=false}={}){
 const q=f.query.trim().toLowerCase();
 return rows.filter(r=>f.types.has(r.type)&&f.states.has(r.status)&&f.weekdays.has(r.weekday)&&(!f.start||r.date>=f.start)&&(!f.end||r.date<=f.end)&&(ignoreBand||f.bands===null||f.bands.has(r.band))&&(!f.pricedOnly||r.odds!==null)&&(!f.markedOnly||f.marked.has(r.id))&&(!q||[r.horse,r.course,r.date,r.time].join(' ').toLowerCase().includes(q)));
}
const defaults=()=>({types:new Set(TYPES),states:new Set(STATES),weekdays:new Set(WEEKDAYS.map((_,i)=>i)),bands:null,start:'',end:'',query:'',pricedOnly:false,markedOnly:false,marked:new Set()});
async function loadHistory(read,watchRead){
 const errors=[];
 const get=async(path,fn=read)=>{try{return await fn(path)}catch(e){errors.push(path);return null}};
 const [active,archive,ledger]=await Promise.all([get('data/rated-performance-sources.json'),get('data/archive/pre-2026-11-06-run-indexes.json'),get('data/watch-list.json',watchRead)]);
 const old=archive?.previous_manifests?.['data/rated-performance-sources.json'];
 if(active&&(!Array.isArray(active.sources)||active.schema_version!==1))errors.push('Current manifest invalid');
 if(archive&&!Array.isArray(old?.sources))errors.push('Archived manifest invalid');
 if(ledger&&!Array.isArray(ledger.entries))errors.push('Watchlist invalid');
 const paths=[...new Set([...(Array.isArray(active?.sources)?active.sources:[]),...(Array.isArray(active?.manual_sources)?active.manual_sources:[]),...(Array.isArray(old?.sources)?old.sources:[]),...(Array.isArray(old?.manual_sources)?old.manual_sources:[])])];
 const feeds=[];
 for(let i=0;i<paths.length;i+=8){
  await Promise.all(paths.slice(i,i+8).map(async p=>{
   if(!PATH.test(p)){errors.push(String(p));return}
   const d=await get(p);
   if(!d)return;
   const valid=p.endsWith(d.date+'.json')&&(Array.isArray(d.selections)||Array.isArray(d.high_competition)&&Array.isArray(d.competition_watchlist));
   if(valid)feeds.push(d);else errors.push(p);
  }));
 }
 return {feeds,ledger:ledger&&Array.isArray(ledger.entries)?ledger:{entries:[],liability_gbp:250,commission_rate:.05,unpriced_win_profit_gbp:75},errors};
}
function availableBands(rows){
 const observed=rows.map(r=>r.band).filter(b=>b!=='unknown').map(Number);
 const end=Math.min(50,Math.max(10,...observed));
 return [...new Set([...Array.from({length:end-1},(_,i)=>String(i+2)),...observed.map(String)])].sort((a,b)=>Number(a)-Number(b)).concat('unknown');
}
const api={normalize,summarize,filterRows,defaults,band,bandLabel,monday,loadHistory,availableBands};
if(typeof module==='object'&&module.exports){module.exports=api;return}
const doc=root.document;
if(!doc)return;
const heading=doc.querySelector('header .head'),brand=heading.querySelector('.brand');
const gear=doc.createElement('button');
gear.type='button';gear.id='jcm-all-settings';gear.className='jcm-home-link';
gear.setAttribute('aria-label','Filter all results');gear.setAttribute('aria-haspopup','dialog');
gear.innerHTML='<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 2.7h3.4l.7 2.3 1.5.9 2.4-.5 1.7 2.9-1.6 1.8v1.8l1.6 1.8-1.7 2.9-2.4-.5-1.5.9-.7 2.3h-3.4l-.7-2.3-1.5-.9-2.4.5-1.7-2.9 1.6-1.8v-1.8L4 8.3l1.7-2.9 2.4.5 1.5-.9z"/><circle cx="12" cy="11" r="3"/></svg>';
brand.insertBefore(gear,brand.querySelector('.jcm-home-link'));
const metrics=doc.createElement('div');
metrics.className='metrics';metrics.id='jcm-all-metrics';metrics.setAttribute('aria-live','polite');
metrics.innerHTML=['SUCCESS RATE','SUCCESSES','FAILURES','NON-RUNNERS'].map(l=>'<div class="metric"><strong>—</strong><small>'+l+'</small></div>').join('');
heading.append(metrics);
const panel=doc.createElement('section');
panel.id='jcm-analytics';panel.className='jcm-panel';panel.hidden=true;
panel.innerHTML=`
 <div class="jcm-panel-heading"><h2 tabindex="-1">All Results</h2><span id="ja-record-count"></span></div>
 <p id="ja-load" role="status" aria-live="polite">Loading historical race records…</p>
 <div id="ja-content" hidden>
  <div id="ja-pnl" class="ja-profit-row"></div>
  <div id="ja-rows" class="ja-results-list"></div>
  <button type="button" id="ja-more" class="ja-button ja-more" hidden>Show more races</button>
  <p class="ja-note">Paper P/L, not actual Betfair transactions. £500 Pick / £250 Watchlist liability; 6% commission. * Estimated where odds are unavailable. Pending and non-runners are not included in the success-rate denominator.</p>
 </div>`;
doc.querySelector('main').append(panel);
const dialog=doc.createElement('dialog');dialog.id='ja-dialog';dialog.setAttribute('aria-labelledby','ja-settings-title');
const groupBox=(title,k,id)=>'<fieldset class="ja-filter-group"><legend>'+title+'</legend><div class="ja-group-actions"><button type="button" data-set="'+k+'" data-action="all">Select all</button><button type="button" data-set="'+k+'" data-action="none">Select none</button></div><div id="ja-'+id+'" class="ja-check-grid"></div></fieldset>';
dialog.innerHTML=`
 <div class="ja-dialog-top"><h2 id="ja-settings-title">Filter Results</h2><button type="button" id="ja-reset" class="ja-button">Reset all</button><button type="button" id="ja-close" class="ja-close" aria-label="Close filters">×</button></div>
 <div class="ja-dialog-body">
 ${groupBox('Race type','types','types')}
 ${groupBox('Lay odds','bands','bands')}
 <fieldset class="ja-filter-group"><legend>Date range</legend>
  <label class="ja-field">Date period<select id="ja-period"><option value="all">All time</option><option value="custom">Custom range</option><option value="today">Today</option><option value="last7">Last 7 days</option><option value="thisweek">This week</option><option value="thismonth">This month</option></select></label>
  <div class="ja-dates"><label class="ja-field">From<input id="ja-start" type="date"></label><label class="ja-field">To<input id="ja-end" type="date"></label></div>
 </fieldset>
 ${groupBox('Day of the week','weekdays','days')}
 ${groupBox('Result','states','states')}
 <fieldset class="ja-filter-group"><legend>Specific horses or courses</legend>
  <label class="ja-field">Search<input id="ja-query" type="search" placeholder="Horse, course or race date"></label>
  <details class="ja-individual"><summary>Select individual race records</summary>
   <label class="ja-field">Find race to include or exclude<input id="ja-race-search" type="search" placeholder="Horse, course or date"></label>
   <div class="ja-group-actions"><button type="button" data-races="all">Select all races</button><button type="button" data-races="none">Select none</button></div>
   <div id="ja-individual-races" class="ja-individual-list"></div>
  </details>
 </fieldset>
 <button type="button" id="ja-refresh" class="ja-button ja-refresh">Refresh race records</button>
 </div>
 <div class="ja-dialog-footer"><span id="ja-filter-count" aria-live="polite">Loading records…</span><button type="button" id="ja-done" class="ja-button ja-done">Done</button></div>`;
doc.body.append(dialog);
const $=id=>doc.getElementById('ja-'+id);
let all=[],f=defaults(),loadedAt=0,loading=null,limit=60,shown=[],selectedRaces=null;
let groups={types:TYPES.map(v=>[v,v==='Pick'?'Picks':v==='Research'?'Other research':v]),weekdays:WEEKDAYS.map((v,i)=>[i,['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][i]]),states:[['WIN','Success'],['LOSS','Failure'],['NR','Non-runner'],['PENDING','Pending']],bands:[]};
const groupId=k=>k==='weekdays'?'days':k;
const status={WIN:['Horse lost','win'],LOSS:['Horse won','loss'],NR:['NR','nr'],PENDING:['Pending','pending']};
function setupGroups(){
 groups.bands=availableBands(all).map(b=>[b,bandLabel(b)]);
 for(const [k,opts] of Object.entries(groups)){
  const wrap=$(groupId(k));
  wrap.innerHTML=opts.map(([v,l])=>'<label class="ja-check"><input type="checkbox" data-filter="'+k+'" data-value="'+safe(v)+'"><span>'+safe(l)+'</span></label>').join('');
 }
 syncChecks();
}
function syncChecks(){
 for(const [k,opts] of Object.entries(groups)){
  const wrap=$(groupId(k));
  for(const checkbox of wrap.querySelectorAll('input')){
   const value=k==='weekdays'?Number(checkbox.dataset.value):checkbox.dataset.value;
   checkbox.checked=f[k]===null||f[k].has(value);
   checkbox.closest('label').classList.toggle('ja-checked',checkbox.checked);
  }
 }
}
function individualRows(){
 if(!dialog.querySelector('.ja-individual').open)return;
 const q=$('race-search').value.toLowerCase().trim();
 const matches=all.filter(r=>!q||[r.horse,r.course,r.date,r.time].join(' ').toLowerCase().includes(q));
 $('individual-races').innerHTML=matches.map(r=>'<label class="ja-check ja-race-choice"><input type="checkbox" data-race="'+safe(r.id)+'"'+(selectedRaces===null||selectedRaces.has(r.id)?' checked':'')+'><span><strong>'+safe(r.horse)+'</strong><small>'+safe(r.date+' · '+r.time+' · '+r.course)+'</small></span></label>').join('')||'<p class="ja-note">No matching race records.</p>';
 for(const input of $('individual-races').querySelectorAll('input'))input.closest('label').classList.toggle('ja-checked',input.checked);
}
function currentDate(){return new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/London'}).format(new Date())}
function setPeriod(v){
 const today=currentDate();
 let start='',end='';
 if(v==='today')start=end=today;
 if(v==='last7'){start=addDays(today,-6);end=today}
 if(v==='thisweek'){start=monday(today);end=addDays(start,6)}
 if(v==='thismonth'){start=today.slice(0,7)+'-01';end=addDays(new Date(Date.UTC(+start.slice(0,4),+start.slice(5,7),1)).toISOString().slice(0,10),-1)}
 if(v.startsWith('week:')){start=v.slice(5);end=addDays(start,6)}
 if(v.startsWith('month:')){start=v.slice(6)+'-01';end=addDays(new Date(Date.UTC(+start.slice(0,4),+start.slice(5,7),1)).toISOString().slice(0,10),-1)}
 if(v==='custom')return;
 f.start=start;f.end=end;$('start').value=start;$('end').value=end;
}
function datesOptions(){
 const select=$('period'),previous=select.value;
 select.querySelectorAll('optgroup').forEach(n=>n.remove());
 const months=[...new Set(all.map(r=>r.date.slice(0,7)))].sort().reverse(),weeks=[...new Set(all.map(r=>monday(r.date)))].sort().reverse();
 for(const [label,dates,prefix,format] of [['Months',months,'month:',d=>dateObj(d+'-01').toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'})],['Weeks (Monday start)',weeks,'week:',d=>'Week of '+dateObj(d).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})]]){
  const group=doc.createElement('optgroup');group.label=label;for(const d of dates)group.append(new Option(format(d),prefix+d));select.append(group)
 }
 select.value=[...select.options].some(o=>o.value===previous)?previous:'custom';
}
const amountClass=v=>v===null?'':v>0?'ja-positive':v<0?'ja-negative':'';
const rateText=s=>s.rate===null?'—':s.rate.toFixed(1)+'%';
function matching(){
 return filterRows(all,f).filter(r=>selectedRaces===null||selectedRaces.has(r.id));
}
function render(reset=true){
 if(reset)limit=60;
 syncChecks();
 const rows=matching(),s=summarize(rows);
 const values=[rateText(s),s.wins,s.losses,s.voids];
 metrics.querySelectorAll('.metric strong').forEach((node,i)=>{node.textContent=values[i]});
 $('record-count').textContent=rows.length+' of '+all.length+' races';
 $('filter-count').textContent=rows.length+' of '+all.length+' races';
 gear.classList.toggle('ja-filter-active',rows.length!==all.length);
 $('pnl').innerHTML='<span>Paper P/L</span><strong class="'+amountClass(s.pnl)+'">'+formatMoney(s.pnl)+(s.estimates?'*':'')+'</strong>';
 shown=rows.slice(0,limit);
 let date='',markup='';
 for(const [i,r] of shown.entries()){
  if(date!==r.date){date=r.date;markup+='<h3 class="ja-date-heading">'+safe(dateObj(date).toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}))+'</h3>'}
  const [label,css]=status[r.status];
  const location=root.jcmRaceLocationHtml?root.jcmRaceLocationHtml(r.raw):'<span><span class="jcm-time">'+safe(r.time)+'</span><span class="jcm-ground">'+safe(r.course)+'</span></span>';
  const details=[r.type==='Research'?'Research':r.type,r.odds===null?'No recorded odds':'Lay '+r.odds.toFixed(2),r.pnl===null?null:formatMoney(r.pnl)+(r.estimated?'*':'')].filter(Boolean);
  markup+='<button type="button" class="jcm-row jcm-research-row ja-result-row ja-'+r.type.toLowerCase()+'-row" data-all-index="'+i+'">'+location+'<span class="jcm-horse">'+safe(r.horse)+'<small class="jcm-entry-group">'+safe(details.join(' · '))+'</small></span><span class="jcm-status '+css+'">'+safe(label)+'</span></button>';
 }
 $('rows').innerHTML=markup||'<p role="status" class="ja-empty">No races match these filters. Use the settings cog to change them.</p>';
 $('more').hidden=shown.length>=rows.length;$('more').textContent='Show more races ('+(rows.length-shown.length)+' remaining)';
}
async function refresh(force=false){
 if(loading)return loading;
 if(!force&&loadedAt&&Date.now()-loadedAt<60000)return;
 $('refresh').disabled=true;$('load').textContent='Loading historical race records…';$('load').hidden=false;
 loading=(async()=>{
  try{
   const data=await loadHistory(p=>root.jcmReadRacingData(p),()=>root.jcmWatchList.read());
   const rows=normalize({...data,accepted:r=>root.jcmAcceptedResult(r),settledWatch:r=>root.jcmWatchList.isReplaySettled(r),rate:root.jcmLayCommissionRate??.06});
   if(data.errors.length&&loadedAt){$('load').textContent='Refresh incomplete. Showing last loaded records; please retry.';return}
   all=rows;loadedAt=data.errors.length?0:Date.now();
   $('load').textContent=data.errors.length?'Partial history: '+data.errors.length+' sources unavailable. Refresh to try again.':'';
   $('load').hidden=!data.errors.length;
   $('content').hidden=false;setupGroups();datesOptions();individualRows();render(false)
  }catch(e){$('load').textContent='Could not load history. Try Refresh in settings.'; $('load').hidden=false}
 })().finally(()=>{loading=null;$('refresh').disabled=false});
 return loading;
}
function changeFilter(k,v,checked){
 if(f[k]===null)f[k]=new Set(groups[k].map(([v])=>v));
 if(checked)f[k].add(v);else f[k].delete(v);
 if(k==='bands'&&groups.bands.every(([v])=>f.bands.has(v)))f.bands=null;
 render();
}
dialog.addEventListener('change',e=>{
 const input=e.target;
 if(input.dataset.filter){const k=input.dataset.filter;changeFilter(k,k==='weekdays'?Number(input.dataset.value):input.dataset.value,input.checked);return}
 if(input.dataset.race){if(selectedRaces===null)selectedRaces=new Set(all.map(r=>r.id));input.checked?selectedRaces.add(input.dataset.race):selectedRaces.delete(input.dataset.race);input.closest('label').classList.toggle('ja-checked',input.checked);if(selectedRaces.size===all.length)selectedRaces=null;render()}
});
dialog.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b||b.disabled)return;
 if(b.dataset.set){const k=b.dataset.set;f[k]=b.dataset.action==='none'?new Set():k==='bands'?null:new Set(groups[k].map(([v])=>v));render();return}
 if(b.dataset.races){selectedRaces=b.dataset.races==='all'?null:new Set();individualRows();render();return}
 if(b.id==='ja-reset'){f=defaults();selectedRaces=null;$('period').value='all';$('start').value=$('end').value=$('query').value=$('race-search').value='';individualRows();render()}
 if(b.id==='ja-close'||b.id==='ja-done')dialog.close();
 if(b.id==='ja-refresh')refresh(true);
});
gear.addEventListener('click',()=>{if(!dialog.open){dialog.showModal();if(!all.length)refresh()}});
dialog.addEventListener('click',e=>{if(e.target===dialog){const rect=dialog.getBoundingClientRect();if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)dialog.close()}});
$('period').addEventListener('change',()=>{setPeriod($('period').value);render()});
for(const k of ['start','end'])$(k).addEventListener('change',()=>{f[k]=$(k).value;$('period').value='custom';render()});
$('query').addEventListener('input',()=>{f.query=$('query').value;render()});
$('race-search').addEventListener('input',individualRows);
dialog.querySelector('.ja-individual').addEventListener('toggle',individualRows);
$('more').addEventListener('click',()=>{limit+=60;render(false)});
$('rows').addEventListener('click',async e=>{
 const b=e.target.closest('[data-all-index]');if(!b)return;
 const r=shown[Number(b.dataset.allIndex)];if(!r)return;
 const raw={...r.raw,watchList:r.type==='Watchlist',lay_odds:r.odds};
 let metadata={...raw,date:r.date};
 if(r.type==='Pick'){
  try{const d=await root.jcmReadRacingData('data/result-card-details-'+r.date+'.json');const matches=(d.details??[]).filter(m=>m.date===r.date&&m.horse===r.horse&&m.course===r.course&&m.off_time_uk===r.time);if(matches.length===1)metadata=matches[0]}catch(_){}
 }
 if(doc.body.dataset.racingView==='all-results')root.jcmShowResearchCard?.(raw,metadata,r);
});
function view(){const active=doc.body.dataset.racingView==='all-results';panel.hidden=!active;if(active){refresh();panel.querySelector('h2').focus({preventScroll:true})}else if(dialog.open)dialog.close()}
setupGroups();
root.addEventListener('jcm-racing-view',view);
root.addEventListener('pageshow',()=>{if(!panel.hidden)refresh()});
doc.addEventListener('visibilitychange',()=>{if(!doc.hidden&&!panel.hidden)refresh()});
view();
})(typeof window==='undefined'?globalThis:window);
