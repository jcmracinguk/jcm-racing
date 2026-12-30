const assert=require('node:assert/strict');
const fs=require('node:fs'),A=require('../scripts/todays-odds.js');
const cases=[
 [1.01,'2'],[2,'2'],[2.01,'3'],[3,'3'],[3.01,'4'],[4,'4'],[4.01,'5'],
 [5,'5'],[5.01,'6'],[6,'6'],[6.01,'over6'],[1000,'over6'],[null,'unknown'],
 [1,'unknown'],[Infinity,'unknown'],[1000.01,'unknown'],['3','unknown']
];
for(const [price,expected] of cases)assert.equal(A.bracket(price),expected,String(price));
const rows=[
 {horse:'Pick A',lay_odds:3.1,pick_of_the_day:true},
 {horse:'Watch B',lay_odds:1.8,watchList:true},
 {horse:'Watch C',lay_odds:3.5,watchList:true},
 {horse:'Missing',lay_odds:null},
 {horse:'Assumed',lay_odds:4,simulation_price_basis:'assumed'},
 {horse:'High price',lay_odds:50},
];
const snapshot=JSON.stringify(rows);
const groups=A.group(rows,r=>r.lay_odds);
assert.deepEqual(groups.map(g=>g.key),['2','3','4','5','6','over6','unknown']);
assert.deepEqual(groups.find(g=>g.key==='4').entries.map(e=>[e.index,e.row.horse,e.price]),[[0,'Pick A',3.1],[2,'Watch C',3.5]]);
assert.deepEqual(groups.find(g=>g.key==='unknown').entries.map(e=>[e.index,e.price]),[[3,null],[4,null]]);
assert.deepEqual(groups.flatMap(g=>g.entries.map(e=>e.index)).sort((a,b)=>a-b),rows.map((_,i)=>i));
assert.equal(JSON.stringify(rows),snapshot);
const updated=A.group(rows,r=>r.horse==='Pick A'?5.2:r.lay_odds);
assert.equal(updated.find(g=>g.key==='6').entries[0].index,0);
const picks=JSON.parse(fs.readFileSync('data/competition-research-2026-12-30.json','utf8'));
const watch=JSON.parse(fs.readFileSync('data/watch-list.json','utf8'));
const daily=[...picks.high_competition,...watch.entries.filter(r=>r.race_date===picks.date&&!r.retrospective_pick_at)];
daily.sort((a,b)=>a.off_time_uk.localeCompare(b.off_time_uk));
const actual=A.group(daily,r=>r.lay_odds);
assert.equal(actual.flatMap(g=>g.entries).length,daily.length);
assert.deepEqual(actual.flatMap(g=>g.entries.map(e=>e.index)).sort((a,b)=>a-b),daily.map((_,i)=>i));
console.log('Today’s odds grouping checks passed:',daily.length,'actual daily rows; exact boundaries, original card indices, no mutation.');
// Check the actual inline renderer: every card still points to its original array
// index, the Pick of the Day keeps its badge, and the normal view has no odds UI.
const vm=require('node:vm'),html=fs.readFileSync('index.html','utf8');
const renderer=html.slice(html.indexOf('function entriesHtml('),html.indexOf('function paint(){',html.indexOf('function entriesHtml(')));
const ctx={activeView:'todays-bets',resultView:()=>({css:'pending',label:'Pending'}),confidenceTier:()=>'unrated',raceLocationHtml:()=>'',safe:x=>String(x),watchlistStars:()=>'',isPublishedWatchlist:()=>false,displayedLayOdds:r=>r.lay_odds,window:{jcmTodayOdds:A},groupOpen:new Map()};
vm.runInNewContext(renderer+';this.render=entriesHtml;',ctx);
const normal=ctx.render(rows),grouped=ctx.render(rows,true);
const indices=t=>[...t.matchAll(/data-research-index="(\d+)"/g)].map(m=>+m[1]);
assert.deepEqual(indices(normal),[0,1,2,3,4,5]);
assert.deepEqual(indices(grouped).sort((a,b)=>a-b),indices(normal));
assert.match(grouped,/jcm-pick-of-day-badge/);
assert.match(grouped,/Lay 3\.10/);
assert.match(grouped,/No recorded odds/);
assert(!normal.includes('data-odds-band'));
assert(!normal.includes('jcm-today-row-odds'));
ctx.groupOpen.set('4',false);
assert.match(ctx.render(rows,true),/data-odds-band="4"><summary>/);
console.log('Inline race-card rendering checks passed: original details, indices, badges, collapse state.');
