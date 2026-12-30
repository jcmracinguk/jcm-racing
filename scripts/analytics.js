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
  map.set(id,{id,priority,type,source,date:r.race_date,time:r.off_time_uk,horse:r.horse,course:r.course,status,odds:assumed?null:odds,pnl,estimated,assumed,liability,weekday:weekday(r.race_date),band:band(assumed?null:odds),archived:r.race_date<'2026-11-06'});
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
 return rows.filter(r=>f.types.has(r.type)&&f.states.has(r.status)&&f.weekdays.has(r.weekday)&&(!f.start||r.date>=f.start)&&(!f.end||r.date<=f.end)&&(ignoreBand||!f.bands.size||f.bands.has(r.band))&&(!f.pricedOnly||r.odds!==null)&&(!f.markedOnly||f.marked.has(r.id))&&(!q||[r.horse,r.course,r.date,r.time].join(' ').toLowerCase().includes(q)));
}
const defaults=()=>({types:new Set(TYPES),states:new Set(STATES),weekdays:new Set(WEEKDAYS.map((_,i)=>i)),bands:new Set(),start:'',end:'',query:'',pricedOnly:false,markedOnly:false,marked:new Set()});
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
const api={normalize,summarize,filterRows,defaults,band,bandLabel,monday,loadHistory};
if(typeof module==='object'&&module.exports){module.exports=api;return}
const doc=root.document;
if(!doc)return;
const panel=doc.createElement('section');
panel.id='jcm-analytics';panel.hidden=true;
panel.innerHTML=`
 <div class="ja-heading"><div><h2 tabindex="-1">Analytics</h2><p>Historical Picks, Watchlist &amp; research</p></div><button type="button" id="ja-refresh" class="ja-button">Refresh</button></div>
 <div id="ja-load" role="status" aria-live="polite">Loading historical race records…</div>
 <div id="ja-content" hidden>
 <div class="ja-filters ja-card">
  <div class="ja-filter-head"><h3>Filters</h3><button class="ja-button" id="ja-reset" type="button">Reset all</button></div>
  <div class="ja-filter-label">Race type <span><button type="button" data-set="types" data-action="all">All</button><button type="button" data-set="types" data-action="none">None</button></span></div>
  <div id="ja-types" class="ja-chips"></div>
  <label class="ja-field">Date period<select id="ja-period"><option value="all">All time</option><option value="custom">Custom range</option><option value="today">Today</option><option value="last7">Last 7 days</option><option value="thisweek">This week</option><option value="thismonth">This month</option></select></label>
  <div class="ja-dates"><label class="ja-field">From<input id="ja-start" type="date"></label><label class="ja-field">To<input id="ja-end" type="date"></label></div>
  <div class="ja-filter-label">Days of the week <span><button type="button" data-set="weekdays" data-action="all">All</button><button type="button" data-set="weekdays" data-action="none">None</button></span></div>
  <div id="ja-days" class="ja-chips ja-days"></div>
  <div class="ja-filter-label">Lay result <span><button type="button" data-set="states" data-action="all">All</button><button type="button" data-set="states" data-action="none">None</button></span></div>
  <div id="ja-states" class="ja-chips"></div>
  <label class="ja-field">Find horse, course or date<input id="ja-query" type="search" placeholder="Search records"></label>
  <label class="ja-checkbox"><input id="ja-priced" type="checkbox"> Only races with recorded odds</label>
  <label class="ja-checkbox"><input id="ja-marked" type="checkbox"> Only individually marked races <span id="ja-marked-count">(0)</span></label>
 </div>
 <div class="ja-stats" id="ja-stats" aria-live="polite"></div>
 <div class="ja-card ja-bands">
  <div class="ja-filter-head"><h3>Lay odds breakdown</h3><button type="button" id="ja-clear-bands" class="ja-button">All odds</button></div>
  <p class="ja-note">Tap one or more odds bands to filter the race ledger.</p>
  <div class="ja-table-wrap" role="region" aria-label="Odds breakdown" tabindex="0"><table class="ja-table"><thead><tr><th>Odds band</th><th>Wins</th><th>Losses</th><th>Win %</th><th>Paper P/L</th></tr></thead><tbody id="ja-breakdown"></tbody></table></div>
 </div>
 <div class="ja-card ja-ledger">
  <div class="ja-filter-head"><h3>Race ledger</h3><span id="ja-record-count"></span></div>
  <p class="ja-note">Swipe across the table to see every column. Tap column headers to sort.</p>
  <div class="ja-table-wrap" role="region" aria-label="Historical race spreadsheet" tabindex="0">
  <table class="ja-table ja-race-table"><thead><tr><th scope="col">Mark</th>${[['horse','Horse'],['date','Date'],['time','Off'],['course','Course'],['type','Type'],['odds','Lay odds'],['status','Lay result'],['pnl','Paper P/L']].map(([k,l])=>'<th scope="col"><button type="button" data-sort="'+k+'">'+l+' <span aria-hidden="true">↕</span></button></th>').join('')}</tr></thead><tbody id="ja-rows"></tbody></table></div>
  <div class="ja-pagination"><button type="button" id="ja-prev" class="ja-button">Previous</button><span id="ja-page"></span><button type="button" id="ja-next" class="ja-button">Next</button></div>
  <p class="ja-note">Paper replay, not actual Betfair transactions. £500 Pick liability; £250 Watchlist liability; 6% commission on winning lays. * Existing unpriced/assumed-price estimates are included in paper totals and kept outside recorded odds bands. Research-only rows have no paper P/L. Void and pending races are excluded from win rate.</p>
 </div></div>`;
doc.querySelector('main').append(panel);
const $=id=>panel.querySelector('#ja-'+id);
let all=[],f=defaults(),loadedAt=0,loading=null,page=0,sortKey='date',descending=true;
const size=30;
const groups={types:TYPES.map(v=>[v,v]),weekdays:WEEKDAYS.map((v,i)=>[i,v]),states:STATES.map(v=>[v,statusLabel[v]])};
function syncChips(){
 for(const [k,opts] of Object.entries(groups)){
  const wrap=$(k==='weekdays'?'days':k);
  if(!wrap.childElementCount)wrap.innerHTML=opts.map(([v,l])=>'<button type="button" class="ja-chip" data-filter="'+k+'" data-value="'+safe(v)+'">'+safe(l)+'</button>').join('');
  for(const btn of wrap.children){const v=k==='weekdays'?Number(btn.dataset.value):btn.dataset.value;btn.setAttribute('aria-pressed',String(f[k].has(v)))}
 }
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
 const months=[...new Set(all.map(r=>r.date.slice(0,7)))].sort().reverse();
 const weeks=[...new Set(all.map(r=>monday(r.date)))].sort().reverse();
 for(const [label,dates,prefix,format] of [['Months',months,'month:',d=>dateObj(d+'-01').toLocaleDateString('en-GB',{month:'long',year:'numeric',timeZone:'UTC'})],['Weeks (Monday start)',weeks,'week:',d=>'Week of '+dateObj(d).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})]]){
  const group=doc.createElement('optgroup');group.label=label;for(const d of dates)group.append(new Option(format(d),prefix+d));select.append(group)
 }
 select.value=[...select.options].some(o=>o.value===previous)?previous:'custom';
}
function amountClass(v){return v===null?'':v>0?'ja-positive':v<0?'ja-negative':''}
function rateText(s){return s.rate===null?'—':s.rate.toFixed(1)+'%'}
function render(reset=true){
 if(reset)page=0;
 syncChips();
 const rows=filterRows(all,f),base=filterRows(all,f,{ignoreBand:true}),s=summarize(rows);
 $('stats').innerHTML=[
 ['Records',s.count,s.pending+' pending · '+s.voids+' void'],
 ['Win rate',rateText(s),s.wins+' wins / '+s.losses+' losses'],
 ['Paper P/L',formatMoney(s.pnl)+(s.estimates?'*':''),s.financial+' financial rows · '+s.estimates+' estimated',amountClass(s.pnl)],
 ['Recorded odds',s.priced,s.count-s.priced+' unavailable']
 ].map(([l,v,n,c])=>'<div class="ja-card ja-stat"><span>'+l+'</span><strong class="'+(c||'')+'">'+v+'</strong><small>'+n+'</small></div>').join('');
 const available=[...new Set([...Array.from({length:9},(_,i)=>String(i+2)),...all.map(r=>r.band),...f.bands])].sort((a,b)=>a==='unknown'?1:b==='unknown'?-1:Number(a)-Number(b));
 $('breakdown').innerHTML=available.map(b=>{
  const v=summarize(base.filter(r=>r.band===b));const selected=f.bands.has(b);
  return '<tr class="'+(selected?'ja-selected':'')+'"><th scope="row"><button type="button" data-band="'+b+'" aria-pressed="'+selected+'">'+safe(bandLabel(b))+' <span class="ja-band-count">('+v.count+')</span></button></th><td>'+v.wins+'</td><td>'+v.losses+'</td><td>'+rateText(v)+'</td><td class="'+amountClass(v.pnl)+'">'+formatMoney(v.pnl)+(v.estimates?'*':'')+'</td></tr>'
 }).join('');
 $('clear-bands').disabled=!f.bands.size;
 const ordered=[...rows].sort((a,b)=>{
  const av=a[sortKey],bv=b[sortKey];
  if(av===null)return bv===null?0:1;if(bv===null)return -1;
  const diff=typeof av==='number'?av-bv:String(av).localeCompare(String(bv));
  return (descending?-diff:diff)||b.date.localeCompare(a.date)||b.time.localeCompare(a.time)
 });
 page=Math.min(page,Math.max(0,Math.ceil(ordered.length/size)-1));
 $('rows').innerHTML=ordered.slice(page*size,(page+1)*size).map(r=>'<tr><td><input type="checkbox" data-mark="'+safe(r.id)+'" aria-label="Mark '+safe(r.horse)+' on '+safe(r.date)+'"'+(f.marked.has(r.id)?' checked':'')+'></td><th scope="row">'+safe(r.horse)+'</th><td>'+safe(r.date)+' <small>'+WEEKDAYS[r.weekday]+'</small></td><td>'+safe(r.time)+'</td><td>'+safe(r.course)+'</td><td><span class="ja-type ja-'+r.type.toLowerCase()+'">'+r.type+'</span></td><td>'+(r.odds===null?'—':r.odds.toFixed(2))+'</td><td class="'+(r.status==='WIN'?'ja-positive':r.status==='LOSS'?'ja-negative':'')+'">'+statusLabel[r.status]+'</td><td class="'+amountClass(r.pnl)+'">'+formatMoney(r.pnl)+(r.estimated?'*':'')+'</td></tr>').join('')||'<tr><td colspan="9" class="ja-empty">No races match the selected filters.</td></tr>';
 $('record-count').textContent=rows.length+' of '+all.length;$('marked-count').textContent='('+f.marked.size+')';
 $('page').textContent=rows.length?(page*size+1)+'–'+Math.min((page+1)*size,rows.length)+' of '+rows.length:'0 records';
 $('prev').disabled=page===0;$('next').disabled=(page+1)*size>=rows.length;
 for(const b of panel.querySelectorAll('[data-sort]')){const active=b.dataset.sort===sortKey;b.parentElement.setAttribute('aria-sort',active?(descending?'descending':'ascending'):'none');b.querySelector('span').textContent=active?(descending?'↓':'↑'):'↕'}
}
async function refresh(force=false){
 if(loading)return loading;
 if(!force&&loadedAt&&Date.now()-loadedAt<60000)return;
 $('refresh').disabled=true;$('load').textContent='Loading historical race records…';
 loading=(async()=>{
  try{
   const data=await loadHistory(p=>root.jcmReadRacingData(p),()=>root.jcmWatchList.read());
   const rows=normalize({...data,accepted:r=>root.jcmAcceptedResult(r),settledWatch:r=>root.jcmWatchList.isReplaySettled(r),rate:root.jcmLayCommissionRate??.06});
   // Never replace a complete cached view with partial refresh results.
   if(data.errors.length&&loadedAt){$('load').textContent='Refresh incomplete. Showing last loaded records; please retry.';return}
   all=rows;loadedAt=data.errors.length?0:Date.now();
   $('load').textContent=data.errors.length?'Partial history: '+data.errors.length+' source(s) could not be read. Refresh to try again.':all.length?all.length+' records · '+all.at(-1).date+' to '+all[0].date:'No published records found.';
   $('content').hidden=false;datesOptions();render(false)
  }catch(e){$('load').textContent='Could not load history. Please try Refresh.'}
 })().finally(()=>{loading=null;$('refresh').disabled=false});
 return loading;
}
panel.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b||b.disabled)return;
 if(b.dataset.filter){const k=b.dataset.filter,v=k==='weekdays'?Number(b.dataset.value):b.dataset.value;f[k].has(v)?f[k].delete(v):f[k].add(v);render();return}
 if(b.dataset.set){const k=b.dataset.set;f[k]=new Set(b.dataset.action==='all'?groups[k].map(([v])=>v):[]);render();return}
 if(b.dataset.band){const v=b.dataset.band;f.bands.has(v)?f.bands.delete(v):f.bands.add(v);render();panel.querySelector('[data-band="'+v+'"]').focus({preventScroll:true});return}
 if(b.dataset.sort){const k=b.dataset.sort;descending=k===sortKey?!descending:k==='date'||k==='pnl'||k==='odds';sortKey=k;render();return}
 if(b.id==='ja-reset'){f=defaults();$('period').value='all';$('start').value=$('end').value=$('query').value='';$('priced').checked=$('marked').checked=false;render()}
 if(b.id==='ja-clear-bands'){f.bands.clear();render()}
 if(b.id==='ja-refresh')refresh(true);
 if(b.id==='ja-prev'){page--;render(false)}
 if(b.id==='ja-next'){page++;render(false)}
});
$('period').addEventListener('change',()=>{setPeriod($('period').value);render()});
for(const k of ['start','end'])$(k).addEventListener('change',()=>{f[k]=$(k).value;$('period').value='custom';render()});
$('query').addEventListener('input',()=>{f.query=$('query').value;render()});
$('priced').addEventListener('change',()=>{f.pricedOnly=$('priced').checked;render()});
$('marked').addEventListener('change',()=>{f.markedOnly=$('marked').checked;render()});
$('rows').addEventListener('change',e=>{const id=e.target.dataset.mark;if(!id)return;e.target.checked?f.marked.add(id):f.marked.delete(id);render(false)});
function view(){const active=doc.body.dataset.racingView==='analytics';panel.hidden=!active;if(active){refresh();panel.querySelector('h2').focus({preventScroll:true})}}
root.addEventListener('jcm-racing-view',view);
root.addEventListener('pageshow',()=>{if(!panel.hidden)refresh()});
doc.addEventListener('visibilitychange',()=>{if(!doc.hidden&&!panel.hidden)refresh()});
view();
})(typeof window==='undefined'?globalThis:window);
