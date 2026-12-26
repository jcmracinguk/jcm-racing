const {test,expect}=require('@playwright/test');
const url='http://127.0.0.1:8765/';
test.use({viewport:{width:390,height:844}});

test('home cards track heat, records and the three greatest completed runs',async({page})=>{
 await page.setViewportSize({width:320,height:780});
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.clock.install({time:new Date('2026-11-30T20:00:00Z')});
 const date='2026-11-28',previous='2026-11-27';
 const row=(status,minute,day=date,verified=true)=>{
  const time='12:'+String(minute).padStart(2,'0');
  return {horse:'Fixture '+minute,course:'Fixture',race_date:day,off_time_uk:time,
   scheduled_off_dt:day+'T'+time+':00Z',result_status:status,researchOnly:true,
   result_source_url:verified?'https://www.betfair.com/horse-racing/results/fixture':null};
 };
 const wins=(count,day=date,start=1)=>Array.from({length:count},(_,i)=>row('WIN',i+start,day));
 const pick=entry=>({...entry,researchOnly:false});
 let ukPicks=wins(2);
 const ukWatch=[row('PENDING',32),row('LOSS',31,date,false),row('NR',30),
  ...wins(2), ...wins(3,previous).reverse()];
 const completed=[];
 let minute=1;
 for(const count of [1,2,3,4,5,6]){
  completed.push(...wins(count,date,minute),row('LOSS',minute+count));
  minute+=count+1;
 }
 const international={schema_version:1,days:[{date,picks:[row('LOSS',19),...wins(8)].map((entry,index)=>({...entry,race_id:'rac_'+index,horse_id:'hrs_'+index,lay_odds:3,price_approved_at:date+'T08:00:00Z',researchOnly:false})),
  watchlist:[...completed,...wins(13,date,minute)].reverse(),research:[]}]};
 await page.route('**/data/rated-performance-sources.json',route=>route.fulfill({
  json:{schema_version:1,sources:['data/competition-research-'+date+'.json']}
 }));
 await page.route('**/data/competition-research-'+date+'.json',route=>route.fulfill({
  json:{date,schema_version:1,mode:'research_only_not_official_picks',high_competition:ukPicks.map(pick),competition_watchlist:[]}
 }));
 await page.route('**/data/watch-list.json',route=>route.fulfill({
  json:{schema_version:1,liability_gbp:500,commission_rate:.05,entries:ukWatch}
 }));
 await page.route('**/data/international-racing.json',route=>route.fulfill({json:international}));
 const homePick=page.locator('#jcm-pick-streak-home');
 const homeWatch=page.locator('#jcm-watch-streak-home');
 const pickCard=page.getByRole('button',{name:'Picks',exact:true});
 async function check(count,fires){
  await expect(homePick.locator('strong')).toHaveText(count+' In A Row');
  await expect(homePick.locator('.jcm-streak-fires span')).toHaveCount(fires);
  await expect(pickCard).toHaveAttribute('data-heat',String(fires));
 }
 await page.goto(url+'#hub');
 await check(2,0);
 const brandBackground=await pickCard.evaluate(card=>getComputedStyle(card).background);
 await expect(homePick).toHaveCSS('background-image','none');
 for(const [count,fires] of [[3,1],[4,1],[5,2],[8,3],[10,4],[12,5],[14,5]]){
  ukPicks=wins(count);
  await page.clock.fastForward(31000);
  await check(count,fires);
 }
 expect(await pickCard.evaluate(card=>getComputedStyle(card).background)).not.toBe(brandBackground);
 await page.emulateMedia({reducedMotion:'no-preference'});
 const glow=await pickCard.evaluate(card=>{
  const layer=getComputedStyle(card,'::before');
  return {animation:layer.animationName,width:parseFloat(layer.width),cardWidth:card.clientWidth};
 });
 expect(glow.animation).toBe('jcm-tile-embers');
 expect(glow.width*.9).toBeGreaterThan(glow.cardWidth);
 await page.emulateMedia({reducedMotion:'reduce'});
 ukPicks=[...ukPicks,row('LOSS',20)];
 await page.clock.fastForward(31000);
 await check(0,0);
 await expect(pickCard).toHaveCSS('background',brandBackground);
 ukPicks=[...wins(5),row('LOSS',6),...wins(5,date,7)];
 await page.clock.fastForward(31000);
 await check(5,2);
 await expect(homePick.locator('.jcm-streak-record')).toContainText('5 All Time Record');
 await expect(homePick.locator('.jcm-streak-new')).toBeHidden();
 ukPicks=[...ukPicks,row('WIN',12)];
 await page.clock.fastForward(31000);
 await check(6,2);
 await expect(homePick.locator('.jcm-streak-record')).toContainText('6 All Time Record');
 await expect(homePick.locator('.jcm-streak-new')).toBeVisible();
 await expect(homeWatch.locator('strong')).toHaveText('5 In A Row');
 await expect(homeWatch.locator('.jcm-streak-fires span').first()).toHaveCSS('animation-name','none');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await page.getByRole('button',{name:'Watchlist',exact:true}).click();
 await expect(page.locator('.jcm-streak:visible')).toHaveCount(0);
 await page.goto(url+'?region=international#hub');
 await expect(homePick.locator('strong')).toHaveText('0 In A Row');
 await expect(homePick.locator('.jcm-streak-record')).toContainText('8 All Time Record');
 await expect(homeWatch.locator('strong')).toHaveText('13 In A Row');
 await expect(homeWatch.locator('.jcm-streak-fires span')).toHaveCount(5);
 await expect(homeWatch.locator('.jcm-streak-new')).toBeVisible();
 await page.getByRole('button',{name:'Watchlist',exact:true}).click();
 const profit=page.locator('#jcm-watch-profit-summary');
 await profit.locator('summary').click();
 await profit.locator('[data-profit-week="2026-11-23"]').click();
 await expect(profit.locator('.jcm-streak-end')).toHaveText(['6','5','4']);
 await expect(profit.locator('.jcm-streak-end').first()).toHaveAttribute('aria-label','6-race streak ended here');
 await expect(profit.locator('.jcm-streak-end').first().locator('xpath=../..')).toContainText('Horse lost · Lay win');
 await expect(profit.locator('.jcm-streak-end span').last()).toHaveCSS('font-size','14px');
 const flame=profit.locator('.jcm-streak-end').first();
 const animation=()=>flame.evaluate(el=>getComputedStyle(el,'::before').animationName);
 await expect.poll(animation).toBe('none');
 await page.emulateMedia({reducedMotion:'no-preference'});
 await expect.poll(animation).toBe('jcm-badge-flame');
 await expect(profit.locator('summary')).toContainText('£0');
 await expect(page.locator('.jcm-streak:visible')).toHaveCount(0);
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.getByRole('button',{name:'Picks',exact:true}).click();
 const pickProfit=page.locator('#jcm-profit-summary');
 await pickProfit.locator('summary').click();
 await pickProfit.locator('[data-profit-week="2026-11-23"]').click();
 await expect(pickProfit.locator('.jcm-streak-end')).toHaveText(['8']);
 await expect(pickProfit.locator('.jcm-streak-end').locator('..')).toContainText('Fixture 8');
 await expect(page.locator('.jcm-streak:visible')).toHaveCount(0);
});

test('expanded racing weeks show newest dates and races first',async({page})=>{
 await page.clock.install({time:new Date('2026-11-30T21:00:00Z')});
 for(const [view,id] of [['picks-results','jcm-profit-summary'],['watchlist-results','jcm-watch-profit-summary']]){
  await page.goto(url+'#'+view);
  const profit=page.locator('#'+id);
  await profit.locator('summary').click();
  const week=profit.locator('[data-profit-week="2026-11-23"]');
  await week.click();
  const detail=profit.locator('#'+await week.getAttribute('aria-controls'));
  const labels=await detail.locator('.jcm-profit-entry small').allTextContents();
  const races=labels.map(label=>{
   const [dated,time]=label.split(' · ');
   const [day,month,year]=dated.split('/');
   return {date:year+month+day,time};
  });
  expect(new Set(races.map(race=>race.date)).size).toBeGreaterThan(1);
  expect(races).toEqual([...races].sort((a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)));
 }
});

async function expectRaceInformation(page,expected,label='Race information'){
 const details=page.locator('#jcm-detail-content');
 const button=details.getByRole('button',{name:label,exact:true});
 await expect(button).toHaveCount(1);
 await expect(details.locator('a:not(.jcm-exchange-link)')).toHaveCount(0);
 await expect(details.getByRole('heading',{name:/^(Racecard|Race results)$/i})).toHaveCount(0);
 await page.evaluate(()=>{window.open=url=>{window.raceInformationDestination=url;};});
 await button.click();
 const destination=await page.evaluate(()=>window.raceInformationDestination);
 if(expected instanceof RegExp)expect(destination).toMatch(expected);
 else expect(destination).toBe(expected);
}
test('UK and International switch on mobile without changing UK results',async({page})=>{
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.clock.install({time:new Date('2026-11-28T12:00:00Z')});
 await page.goto(url+'#picks-results');
 await expect(page.locator('#date option')).not.toHaveCount(0);
 await expect(page.locator('#date option[value="2026-11-27"]')).toHaveText('Fri 27th Nov-26');
 await expect(page.locator('.metrics:visible .metric strong').first()).not.toHaveText('—');
 await expect(page.locator('#jcm-watch-metrics')).toBeHidden();
 const racingMetrics = await page.locator('.metrics:visible .metric strong').allTextContents();
 const racingDate = await page.locator('#date').inputValue();
 const slider=page.locator('header .jcm-sport-switch');
 await expect(slider.locator('.jcm-sport-label')).toHaveText(['UK','International']);
 await slider.click();
 await expect(page).toHaveURL(/index\.html\?region=international#picks-results$/);
 await expect(page.getByRole('heading',{name:'Picks Results',exact:true})).toBeVisible();
 await expect(page.locator('#date')).toHaveValue('2026-11-28');
 await expect(page.locator('#date option:checked')).toHaveText('Sat 28th Nov-26');
 await expect(page.locator('#jcm-official-panel')).toContainText('No settled results for this date.');
 await expect(page.locator('.metrics:visible .metric strong')).toHaveText(['—','0','0','0']);
 await expect(slider.getByRole('switch',{name:'International view'})).toBeChecked();
 await expect(page.locator('body')).toHaveCSS('background-color','rgb(13, 48, 50)');
 await page.setViewportSize({width:320,height:780});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await slider.click();
 await expect(page).toHaveURL(/index\.html#picks-results$/);
 await expect(page.locator('#date')).toHaveValue(racingDate);
 await expect(page.locator('.metrics:visible .metric strong')).toHaveText(racingMetrics);
 expect(errors).toEqual([]);
});
test('direct football page still displays its own results',async({page})=>{
 await page.goto(url+'football.html#picks');
 await expect(page.locator('.metrics .metric strong')).toHaveText(['80%','4','1','0']);
 await expect(page.locator('#date')).toHaveValue('2026-11-21');
 await expect(page.locator('#jcm-official-panel')).toContainText('Southampton v Derby');
 await expect(page.locator('#jcm-official-panel')).toContainText('Burnley v Blackburn');
 await expect(page.locator('#date option[value="2026-11-22"]')).toHaveCount(0);
 await page.locator('#date').selectOption('2026-11-07');
 await expect(page.locator('.football-row')).toHaveCount(5);
 await expect(page.locator('.football-row').filter({hasText:'Southampton'})).toContainText('1–0');
 await expect(page.locator('.football-row').filter({hasText:'Southampton'})).toContainText('Failure');
 await page.locator('.football-row').filter({hasText:'Cardiff City'}).click();
 await expect(page.locator('#jcm-detail-content')).toContainText('Counterargument');
 await expect(page.locator('#jcm-detail-content')).toContainText('5–4');
 await expect(page.locator('#jcm-detail-content')).toContainText('Part of one £100 five-fold accumulator');
 await page.getByRole('button',{name:'Close details'}).click();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});
test('UK and International have full-width tiles and show profit only inside each results page',async({page})=>{
 await page.clock.install({time:new Date('2026-11-28T11:00:00Z')});
 await page.goto(url+'#hub');
 const picksProfit=page.locator('#jcm-profit-summary');
 const watchProfit=page.locator('#jcm-watch-profit-summary');
 const tiles=page.locator('#jcm-hub [data-page]');
 await expect(tiles).toHaveCount(4);
 expect(await tiles.evaluateAll(nodes=>nodes.map(node=>node.dataset.page))).toEqual(['todays-bets','liability-calculator','picks-results','watchlist-results']);
 await expect(page.getByRole('heading',{name:'Results',exact:true})).toBeVisible();
 await expect(picksProfit).toBeHidden();
 await expect(watchProfit).toBeHidden();
 await expect(page.locator('#jcm-hub')).not.toContainText(/paper/i);
 await page.setViewportSize({width:320,height:780});
 await expect(page.getByText('Subscribe to unlock')).toBeVisible();
 await expect(page.getByText('Historical results tracking with profit / loss indicators')).toBeVisible();
 expect((await page.getByRole('img',{name:'JCM',exact:true}).boundingBox()).width).toBeGreaterThanOrEqual(76);
 const [todayBox,calculatorBox,pickBox,watchBox]=await Promise.all([tiles.nth(0).boundingBox(),tiles.nth(1).boundingBox(),tiles.nth(2).boundingBox(),tiles.nth(3).boundingBox()]);
 expect(calculatorBox.width).toBe(todayBox.width);
 expect(Math.min(todayBox.height,pickBox.height,watchBox.height)).toBeGreaterThanOrEqual(74);
 expect(pickBox.width).toBe(todayBox.width);
 expect(watchBox.width).toBe(pickBox.width);
 expect(watchBox.x).toBe(pickBox.x);
 expect(watchBox.y).toBeGreaterThan(pickBox.y+pickBox.height);
 await page.getByRole('button',{name:'Picks',exact:true}).click();
 await expect(picksProfit.locator('summary')).toBeVisible();
 await expect(watchProfit).toBeHidden();
 expect(await picksProfit.evaluate(node=>node.parentElement.tagName==='MAIN'&&
  Boolean(document.getElementById('jcm-official-panel').compareDocumentPosition(node)&Node.DOCUMENT_POSITION_FOLLOWING))).toBeTruthy();
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('#jcm-hub .jcm-sport-switch').click();
 await expect(page).toHaveURL(/index\.html\?region=international#hub$/);
 await expect(page.getByRole('heading',{name:'International',exact:true})).toBeVisible();
 await expect(picksProfit).toBeHidden();
 await expect(watchProfit).toBeHidden();
 await page.getByRole('button',{name:'Watchlist',exact:true}).click();
 await expect(watchProfit.locator('summary')).toContainText('£0');
 await expect(watchProfit.locator('summary')).toBeVisible();
 await expect(picksProfit).toBeHidden();
 await watchProfit.locator('summary').click();
 await expect(watchProfit.locator('details')).toHaveAttribute('open','');
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('[data-page="todays-bets"]').click();
 await page.locator('#date').selectOption('2026-11-28');
 const sentosa=page.getByRole('button',{name:/Sentosa/});
 await expect(sentosa).toContainText('Form review');
 await expect(sentosa.getByRole('img',{name:'France',exact:true})).toHaveAttribute('src','images/flags/fr.png');
 await expect(page.getByRole('button',{name:/Cosmic Speed/}).getByRole('img',{name:'South Africa',exact:true})).toBeVisible();
 await page.getByRole('button',{name:/Sentosa/}).click();
 await expect(page.locator('#jcm-detail-content')).toContainText('Awaiting a verified Exchange Lay quote');
 await expectRaceInformation(page,'https://www.attheraces.com/racecard/Lyon-Parilly/28-November-2026/1252');
 await page.getByRole('button',{name:'Close details'}).click();
 await page.getByRole('button',{name:/Cosmic Speed/}).click();
 await expectRaceInformation(page,'https://www.sportinglife.com/racing/racecards/2026-11-28/turffontein/racecard/951120/konica-minolta-sa-pinnacle-stakes');
 await page.getByRole('button',{name:'Close details'}).click();
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('#jcm-hub .jcm-sport-switch').click();
 await expect(page.getByRole('heading',{name:'UK',exact:true})).toBeVisible();
});
test('lay details show two figures at the approved price for settled horses',async({page})=>{
 await page.clock.install({time:new Date('2026-11-28T08:00:00Z')});
 await page.goto(url+'#picks-results');
 await page.locator('#date').selectOption('2026-11-27');
 await expect(page.getByRole('button',{name:/Kap Ouest/}).getByRole('img',{name:'United Kingdom',exact:true})).toBeVisible();
 await page.getByRole('button',{name:/Kap Ouest/}).click();
 const detail=page.locator('#jcm-detail-content');
 const paper=detail.locator('.jcm-result-tile').filter({has:page.getByRole('heading',{name:'Lay',exact:true})});
 await expect(paper.locator('.jcm-result-stat strong')).toHaveText(['3.55','£184.31']);
 await expect(paper).not.toContainText('£10 lay stake');
 await expectRaceInformation(page,/^https:\/\/www\.sportinglife\.com\/racing\/results\/2026-11-27\/newbury\/950488\//);
 await expect(detail.getByRole('link',{name:/watch race|race video/i})).toHaveCount(0);
 await page.getByRole('button',{name:'Close details'}).click();
 await expect(page.getByRole('button',{name:/Klub de Reve/i})).toHaveCount(0);
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('[data-page="watchlist-results"]').click();
 await expect(page.getByRole('button',{name:/Kap Ouest/})).toHaveCount(0);
 await page.getByRole('button',{name:/Klub de Reve/i}).click();
 await expect(paper.locator('.jcm-result-stat strong')).toHaveText(['2.88','£125.00']);
 await expect(paper).not.toContainText('Paper P/L');
});

test('lay details use the newest verified pre-off snapshot for a pending horse',async({page})=>{
 await page.clock.install({time:new Date('2026-11-27T11:30:00Z')});
 await page.goto(url+'#picks');
 await page.evaluate(()=>{
  const quote={market_id:'1.123',selection_id:321,verification_status:'VERIFIED_API_LAY',price_side:'LAY'};
  window.jcmShowResearchCard({horse:'Fixture',course:'Newbury',race_date:'2026-11-27',
   off_time_uk:'12:00',scheduled_off_dt:'2026-11-27T12:00:00Z',result_status:'PENDING',
   identified_challengers:[],lay_odds:3,lay_price_provenance:{...quote,retrieved_at_utc:'2026-11-27T10:00:00Z'},
   price_observation_history:[
    {...quote,price:2.9,retrieved_at_utc:'2026-11-27T11:00:00Z'},
    {...quote,price:2.6,selection_id:555,retrieved_at_utc:'2026-11-27T11:10:00Z'},
    {...quote,price:2.5,price_side:'BACK',retrieved_at_utc:'2026-11-27T11:15:00Z'}
   ]});
 });
 const paper=page.locator('.jcm-result-tile').filter({has:page.getByRole('heading',{name:'Lay',exact:true})});
 await expect(paper.locator('.jcm-result-stat strong')).toHaveText(['2.90','£247.37']);
});

test('football accumulator stays separate',async({page})=>{
 await page.goto(url+'football.html#hub');
 await expect(page.getByRole('heading',{name:'Your football hub'})).toBeVisible();
 await expect(page.locator('#jcm-profit-summary summary')).toContainText(/[-−]£100/);
 await expect(page.locator('#jcm-profit-summary .jcm-profit-week-head').first()).not.toBeVisible();
 await page.locator('[data-page="dummy-account"]').click();
 await expect(page.locator('#jcm-detail-content')).toContainText('Football Bet Builder');
 await expect(page.locator('#jcm-detail-content tbody tr')).toHaveCount(4);
 await expect(page.locator('#jcm-detail-content')).toContainText('No confirmed accumulator');
 await expect(page.locator('#jcm-detail-content')).toContainText('Original proposed stake £100.00');
 await expect(page.locator('#jcm-detail-content')).toContainText('22 Nov 2026');
 await page.getByRole('button',{name:'Close details'}).click();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await page.locator('#jcm-hub .jcm-sport-switch').click();
 await expect(page.getByRole('heading',{name:'UK',exact:true})).toBeVisible();
});

test('verified international form results appear without booking Watchlist profit',async({page})=>{
 await page.clock.install({time:new Date('2026-11-28T12:00:00Z')});
 const raceDate='2026-11-28',off='2026-11-28T10:45:00Z';
 const row={horse:'Form runner',course:'Turffontein',country:'South Africa',scheduled_off_dt:off,
  researchOnly:true,result_status:'WIN',position:'13',placing:'13th',reason:'Form review',
  result_source:'SPORTING_LIFE',verification_status:'WEBSITE_CONFIRMED',result_stage:'WEIGHEDIN',
  result_source_url:'https://www.sportinglife.com/racing/results/2026-11-28/turffontein/951120/konica-minolta-sa-pinnacle-stakes',
  result_date:raceDate,result_off_time_uk:'10:45',result_course:'Turffontein',result_horse:'Form runner',
  result_off_dt:off,result_retrieved_at:'2026-11-28T10:58:00Z',result_website_race_id:'951120',
  official_accuracy_eligible:false,winner:'King Harald'};
 await page.route('**/data/international-racing.json',route=>route.fulfill({
  json:{schema_version:1,days:[{date:raceDate,picks:[],watchlist:[row]}]},
 }));
 await page.goto(url+'?region=international#watchlist-results');
 const entry=page.getByRole('button',{name:/Form runner/});
 await expect(entry).toContainText('Horse lost');
 await expect(page.locator('#jcm-watch-profit-summary summary')).toContainText('£0');
 await entry.click();
 await expect(page.locator('#jcm-detail-content')).toContainText('13th');
});

test('settled International Picks feed their own P/L and never load UK records',async({page})=>{
 const domesticRequests=[];
 page.on('request',request=>{
  if(/\/data\/(watch-list|rated-performance-sources|bet-builder|competition-research)/.test(request.url()))domesticRequests.push(request.url());
 });
 await page.route('**/data/international-racing.json',route=>route.fulfill({json:{schema_version:1,days:[{
  date:'2026-11-26',watchlist:[],research:[],
  picks:[{horse:'International fixture horse',course:'Lyon-Parilly',race_id:'rac_1',horse_id:'hrs_1',
   scheduled_off_dt:'2026-11-26T12:52:00Z',lay_odds:3,price_approved_at:'2026-11-26T08:00:00Z',
   result_status:'WIN',position:'2',result_source:'THE_RACING_API',verification_status:'PROVIDER_ACCEPTED',
   result_source_url:'https://api.theracingapi.com/v1/results/rac_1',result_race_id:'rac_1',result_horse_id:'hrs_1',
   result_date:'2026-11-26',result_off_time_uk:'12:52',result_course:'Lyon-Parilly',result_horse:'International fixture horse',
   result_off_dt:'2026-11-26T12:52:00Z',result_retrieved_at:'2026-11-26T13:04:00Z',official_accuracy_eligible:false}]
 }]}}));
 await page.goto(url+'international.html#picks');
 await page.locator('#date').selectOption('2026-11-26');
 await expect(page.locator('#jcm-official-panel')).toContainText('International fixture horse');
 const profit=page.locator('#jcm-profit-summary');
 await profit.locator('summary').click();
 await profit.locator('.jcm-profit-week-head').click();
 await expect(profit.locator('.jcm-profit-entry')).toContainText('International fixture horse');
 await expect(profit.locator('.jcm-profit-entry')).toContainText('+£235.00');
 expect(domesticRequests).toEqual([]);
});

test('withdrawn football proposal stays out of stakes and results',async({page})=>{
 await page.goto(url+'football.html#picks');
 await expect(page.locator('#jcm-daily-rate')).toContainText('No confirmed selections');
 await expect(page.locator('#jcm-official-panel')).toContainText('Middlesbrough v Bristol City not selected');
 await expect(page.locator('#jcm-official-panel .football-row')).toHaveCount(0);
 await page.getByRole('button',{name:'Return to JCM Football Hub'}).click();
 await page.locator('#jcm-profit-summary summary').click();
 await expect(page.getByRole('button',{name:'View accumulator games and results for 21 Nov 2026'})).toHaveCount(0);
 await expect(page.locator('#jcm-profit-summary')).toContainText(/[-−]£100/);
 await page.locator('[data-page="dummy-account"]').click();
 await expect(page.locator('#jcm-detail-content')).toContainText('No confirmed accumulator');
 await expect(page.locator('#jcm-detail-content')).not.toContainText('Potential profit');
 await expect(page.locator('#jcm-detail-content')).not.toContainText('Return if all win');
 await page.locator('#jcm-detail-content summary').click();
 await expect(page.locator('#jcm-detail-content')).toContainText('7.22');
 await expect(page.locator('#jcm-detail-content tbody tr')).toHaveCount(4);
 await expect(page.locator('#jcm-detail-content tbody tr').filter({hasText:'Not selected'})).toHaveCount(4);
});

test('football profit date opens all accumulator games and supports keyboard close',async({page})=>{
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(url+'football.html#hub');
 await page.locator('#jcm-profit-summary summary').click();
 await page.locator('[aria-controls="football-profit-week-2026-11-02"]').click();
 await expect(page.locator('#football-profit-week-2026-11-02')).toContainText('BTTS No');
 const entry=page.getByRole('button',{name:'View accumulator games and results for 7 Nov 2026'});
 await expect(entry).toBeVisible();
 await entry.click();
 const details=page.locator('#jcm-detail-content');
 await expect(details).toContainText('7 Nov 2026 · 5-fold BTTS YES acca');
 await expect(page.locator('.football-acca-leg')).toHaveCount(5);
 for(const [team,score,outcome] of [['Portsmouth','1–2','Won'],['Wrexham','1–1','Won'],['Blackburn','2–1','Won'],['Preston','1–0','Lost'],['Cardiff','5–4','Won']]){
  const row=details.locator('tbody tr').filter({hasText:team});
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(score);
  await expect(row).toContainText(outcome);
 }
 await expect(details).toContainText('−£100.00');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await page.getByRole('button',{name:'Close details'}).click();
 await expect(entry).toBeFocused();
 await page.keyboard.press('Enter');
 await expect(page.locator('#jcm-detail-overlay')).toHaveClass(/open/);
 await page.keyboard.press('Escape');
 await expect(entry).toBeFocused();
 expect(errors).toEqual([]);
});
test('football profit date uses that accumulator even when another dashboard date is selected',async({page})=>{
 const fs=require('node:fs');
 const first=JSON.parse(fs.readFileSync('data/football-results-2026-11-07.json','utf8'));
 const config=JSON.parse(fs.readFileSync('data/football-bet-builder-2026-11-07.json','utf8'));
 const later=structuredClone(first);later.date='2026-11-08';
 later.selections=later.selections.map(r=>({...r,fixture_id:r.fixture_id+100000,match_date:'2026-11-08',kickoff:r.kickoff.replace('2026-11-07','2026-11-08'),result_verified_at:'2026-11-09T11:00:00Z',result_status:'WIN',score:{home:2,away:2}}));
 const secondConfig={...structuredClone(config),date:'2026-11-08',stake_gbp:200,fixture_ids:config.fixture_ids.map(id=>id+100000)};
 const responses={
  'football-results-days.json':{sport:'football',sources:['data/football-results-2026-11-07.json','data/football-results-2026-11-08.json']},
  'football-results-2026-11-07.json':first,'football-results-2026-11-08.json':later,
  'football-bet-builder-days.json':{sport:'football',days:['2026-11-07','2026-11-08']},
  'football-bet-builder-2026-11-07.json':config,'football-bet-builder-2026-11-08.json':secondConfig
 };
 await page.route('**/data/football-*.json',async route=>{
  const name=new URL(route.request().url()).pathname.split('/').pop();
  await route.fulfill({json:responses[name]});
 });
 await page.goto(url+'football.html#hub');
 await expect(page.locator('#date option')).toHaveCount(3);
 await page.locator('#date').selectOption('2026-11-08',{force:true});
 await page.locator('#jcm-profit-summary summary').click();
 await page.locator('[aria-controls="football-profit-week-2026-11-02"]').click();
 await page.getByRole('button',{name:'View accumulator games and results for 7 Nov 2026'}).click();
 const details=page.locator('#jcm-detail-content');
 await expect(details).toContainText('7 Nov 2026 · 5-fold');
 await expect(details.locator('.jcm-profit-daily-stat').filter({hasText:'Stake'})).toContainText('£100.00');
 await expect(details.locator('tbody tr').filter({hasText:'Preston North End'})).toContainText('1–0');
 await page.getByRole('button',{name:'Close details'}).click();
 await page.getByRole('button',{name:'View accumulator games and results for 8 Nov 2026'}).click();
 await expect(details).toContainText('8 Nov 2026 · 5-fold');
 await expect(details.locator('.jcm-profit-daily-stat').filter({hasText:'Stake'})).toContainText('£200.00');
 await expect(details.locator('tbody tr').filter({hasText:'Preston North End'})).toContainText('2–2');
});


test('bets stay in time order and public results receive only races with a settled outcome',async({page})=>{
 await page.clock.install({time:new Date('2026-11-28T14:10:00Z')});
 let watchResult='PENDING';
 const day='2026-11-28';
 const activePick={
  horse:'Fixture Pick',course:'Lyon-Parilly',scheduled_off_dt:day+'T14:15:00Z',
  result_status:'PENDING',lay_odds:3,
 };
 const watchRunner={
  horse:'Fixture Watch',course:'Lyon-Parilly',scheduled_off_dt:day+'T14:00:00Z',lay_odds:4,
 };
 const earlyVoid={
  horse:'Fixture Void',course:'Lyon-Parilly',scheduled_off_dt:day+'T14:25:00Z',lay_odds:3,result_status:'NR',
 };
 await page.route('**/data/international-racing.json',route=>route.fulfill({json:{
  schema_version:1,days:[{
   date:day,picks:[activePick],watchlist:[earlyVoid,{...watchRunner,result_status:watchResult}],research:[],
  }],
 }}));
 await page.goto(url+'index.html?region=international#todays-bets');
 const rows=page.locator('#jcm-official-panel .jcm-research-row');
 await expect(rows.locator('.jcm-horse')).toHaveText(['Fixture WatchWatchlist','Fixture PickPick','Fixture VoidWatchlist']);
 await expect(rows.locator('.jcm-status')).toHaveText(['Pending','Pending','Pending']);
 const colour=async index=>rows.nth(index).locator('.jcm-entry-group').evaluate(node=>getComputedStyle(node).color);
 expect(await colour(0)).not.toBe(await colour(1));
 await expect(rows.nth(0)).toHaveCSS('border-left-color','rgb(237, 189, 87)');
 await expect(rows.nth(1)).toHaveCSS('border-left-color','rgb(98, 231, 219)');
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('[data-page="watchlist-results"]').click();
 await page.locator('#jcm-watch-profit-summary summary').click();
 await expect(page.locator('#jcm-watch-profit-summary')).not.toContainText('Fixture Watch');
 await expect(page.locator('#jcm-official-panel')).toContainText('No settled results for this date.');
 watchResult='WIN';
 await page.clock.fastForward(31000);
 await expect(rows).toHaveCount(1);
 await expect(rows.first()).toContainText('Fixture Watch');
 await expect(rows.first()).toContainText('Horse lost');
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('[data-page="todays-bets"]').click();
 await expect(rows).toHaveCount(3);
 await expect(rows.first()).toContainText('Horse lost');
});

test('UK Watchlist entries can be browsed by date in bets and stay out of results until settled',async({page})=>{
 await page.clock.install({time:new Date('2026-11-28T12:00:00Z')});
 await page.goto(url+'#todays-bets');
 const panel=page.locator('#jcm-official-panel');
 await expect(page.locator('#date')).toHaveValue('2026-11-28');
 await expect(panel).toContainText('Mydaddypaddy');
 await expect(panel.getByRole('button',{name:/Saratoga/}).getByRole('img',{name:'Ireland',exact:true})).toBeVisible();
 await expect(panel).toContainText('Idaho Sun');
 await panel.getByRole('button',{name:/Palamon/}).click();
 await expectRaceInformation(page,'https://www.betfair.com/exchange/plus/horse-racing/market/1.266111589');
 await page.getByRole('button',{name:'Close details'}).click();
 await panel.getByRole('button',{name:/Saratoga/}).click();
 await expectRaceInformation(page,'https://www.betfair.com/exchange/plus/horse-racing/market/1.266110933');
 await page.getByRole('button',{name:'Close details'}).click();
 await expect(panel.getByRole('button',{name:/Mydaddypaddy/})).toHaveCSS('border-left-color','rgb(98, 231, 219)');
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('[data-page="watchlist-results"]').click();
 await expect(panel).toContainText('No settled results for this date.');
 await page.locator('#date').selectOption('2026-11-27');
 await expect(panel).toContainText('Klub de Reve');
 await expect(panel).not.toContainText('Kap Ouest');
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.locator('[data-page="picks-results"]').click();
 await expect(page.locator('#date')).toHaveValue('2026-11-27');
 await expect(panel).toContainText('Kap Ouest');
 await expect(panel).not.toContainText('Klub de Reve');
 await expect(panel.getByRole('button',{name:/Kap Ouest/})).toHaveCSS('border-left-color','rgb(255, 215, 0)');
});

test('archived Watchlist runner without a Sporting Life result opens the date results',async({page})=>{
 await page.goto(url+'#watchlist-results');
 await page.locator('#date').selectOption('2026-10-21');
 await page.getByRole('button',{name:/Diamond White/}).click();
 await expectRaceInformation(page,'https://www.sportinglife.com/racing/results/2026-10-21','Sporting Life date results');
});

test('International Watchlist opens a verified Sporting Life result with a course alias',async({page})=>{
 await page.goto(url+'?region=international#watchlist-results');
 await page.locator('#date').selectOption('2026-11-30');
 await page.getByRole('button',{name:/Franciscano/}).click();
 await expectRaceInformation(page,'https://www.sportinglife.com/racing/results/2026-11-30/marseille/951769/prix-de-carpiagne-claiming-stakes');
});

test('Race information changes from Betfair to the verified result after settlement',async({page})=>{
 const date='2026-12-01', start=date+'T14:45:00Z', resultTime=date+'T15:05:00Z';
 const market='https://www.betfair.com/exchange/plus/horse-racing/market/1.266217644';
 const result='https://www.sportinglife.com/racing/results/2026-12-01/southwell/951116/festive-fixtures-at-southwell-racecourse-handicap-hurdle';
 await page.clock.install({time:new Date(start)});
 await page.goto(url+'#todays-bets');
 const runner=page.locator('#jcm-official-panel').getByRole('button',{name:/Delta Blues Belle/});
 await runner.click();
 const detail=page.getByRole('dialog',{name:'Horse details'});
 await expect(detail.getByText('Lay stake for £500 liability')).toBeVisible();
 await expect(detail.getByText('£204.08',{exact:true})).toBeVisible();
 const exchange=detail.getByRole('link',{name:'Open Betfair Exchange'});
 await expect(exchange).toHaveAttribute('href',market);
 await expect(detail).toContainText('Find Delta Blues Belle and choose the pink Lay price.');
 await expectRaceInformation(page,market);
 await page.clock.setSystemTime(new Date(date+'T14:51:00Z'));
 await expectRaceInformation(page,market);
 await page.clock.setSystemTime(new Date(resultTime));
 await page.clock.fastForward(31000);
 await expect(runner).toContainText('Horse won');
 await expectRaceInformation(page,result);
 await page.getByRole('button',{name:'Close details'}).click();
 await runner.click();
 await expect(exchange).toHaveCount(0);
});

test('liability calculator updates both ways in one mobile row',async({page})=>{
 await page.setViewportSize({width:320,height:780});
 await page.goto(url+'#hub');
 await page.getByRole('button',{name:'Liability Calculator',exact:true}).click();
 await expect(page).toHaveURL(/#liability-calculator$/);
 await expect(page.getByRole('heading',{name:'Liability Calculator'})).toBeFocused();
 await expect(page.locator('#date')).toBeHidden();
 const price=page.getByRole('textbox',{name:'Lay Price'});
 const liability=page.getByRole('textbox',{name:'Liability'});
 const payout=page.getByRole('textbox',{name:'Payout'});
 const stake=page.getByLabel('Lay Stake');
 const boxes=await Promise.all([price.boundingBox(),liability.boundingBox(),payout.boundingBox()]);
 expect(boxes.map(box=>box.y)).toEqual([boxes[0].y,boxes[0].y,boxes[0].y]);
 expect((await stake.boundingBox()).y).toBeGreaterThan(boxes[0].y+boxes[0].height);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await liability.fill('500');
 await expect(payout).toHaveValue('');
 await price.fill('3.2');
 await expect(payout).toHaveValue('213.63');
 await expect(stake).toHaveText('£227.27');
 await payout.fill('500');
 await expect(liability).toHaveValue('1170.21');
 await expect(stake).toHaveText('£531.91');
 await price.fill('2.5');
 await expect(liability).toHaveValue('797.87');
 await expect(payout).toHaveValue('500');
 await expect(stake).toHaveText('£531.91');
 await price.fill('1');
 await expect(price).toHaveAttribute('aria-invalid','true');
 await expect(liability).toHaveValue('');
 await expect(stake).toHaveText('—');
 await price.fill('3.2');
 await expect(liability).toHaveValue('1170.21');
 await expect(stake).toHaveText('£531.91');
 await liability.fill('0');
 await expect(payout).toHaveValue('0.00');
 await expect(stake).toHaveText('£0.00');
 await liability.clear();
 await expect(payout).toHaveValue('');
 await expect(stake).toHaveText('—');
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await expect(price).toBeHidden();
 await page.goBack();
 await expect(price).toBeVisible();
 await page.locator('header .jcm-sport-switch').click();
 await expect(page).toHaveURL(/region=international#liability-calculator$/);
 await expect(price).toBeVisible();
});

test('liability calculator loads today’s runners and applies their group presets',async({page})=>{
 await page.setViewportSize({width:320,height:780});
 await page.clock.install({time:new Date('2026-12-09T09:00:00Z')});
 await page.goto(url+'#todays-bets');
 const date=page.locator('#date');
 await date.locator('option[value="2026-12-08"]').waitFor({state:'attached'});
 await date.selectOption('2026-12-08');
 await expect(page.getByRole('button',{name:/Clarice Starling.*Pick/})).toBeVisible();
 await page.getByRole('button',{name:'Return to JCM Hub'}).click();
 await page.getByRole('button',{name:'Liability Calculator',exact:true}).click();
 const roster=page.getByRole('region',{name:'Today’s runners'});
 const price=page.getByRole('textbox',{name:'Lay Price'});
 const liability=page.getByRole('textbox',{name:'Liability'});
 const payout=page.getByRole('textbox',{name:'Payout'});
 const stake=page.getByLabel('Lay Stake');
 await expect(roster.getByRole('button')).toHaveCount(4);
 await expect(roster).not.toContainText('Clarice Starling');
 await expect(roster.getByRole('heading',{name:'Picks £500 liability'})).toBeVisible();
 await expect(roster.getByRole('heading',{name:'Watchlist £250 liability'})).toBeVisible();
 await roster.getByRole('button',{name:/Party In The Park.*4\.00/}).click();
 await expect(price).toHaveValue('4.00');
 await expect(liability).toHaveValue('500');
 await expect(stake).toHaveText('£166.66');
 await expect(payout).toHaveValue('156.66');
 await payout.fill('100');
 await roster.getByRole('button',{name:/Calshot Spit.*4\.50/}).click();
 await expect(price).toHaveValue('4.50');
 await expect(liability).toHaveValue('250');
 await expect(stake).toHaveText('£71.42');
 await expect(payout).toHaveValue('67.13');
 await price.fill('6');
 await expect(stake).toHaveText('£50.00');
 await expect(roster.getByRole('button',{name:/Calshot Spit.*4\.50/})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});

test('liability calculator shows unpriced runners without reusing a previous runner’s odds',async({page})=>{
 const date='2026-12-09';
 const entries=[
  {horse:'Price available',lay_odds:3,off_time_uk:'12:00',result_status:'PENDING'},
  {horse:'Price missing',off_time_uk:'12:30',result_status:'PENDING'},
  {horse:'Withdrawn runner',lay_odds:5,off_time_uk:'13:00',result_status:'NR'},
 ].map(row=>({...row,course:'Lingfield (AW)',race_date:date,scheduled_off_dt:date+'T'+row.off_time_uk+':00Z'}));
 await page.route('**/data/watch-list.json',route=>route.fulfill({json:{schema_version:1,entries}}));
 await page.clock.install({time:new Date(date+'T09:00:00Z')});
 await page.goto(url+'#liability-calculator');
 const roster=page.getByRole('region',{name:'Today’s runners'});
 await roster.getByRole('button',{name:/Price available/}).click();
 await expect(page.getByLabel('Lay Stake')).toHaveText('£125.00');
 await roster.getByRole('button',{name:/Price missing.*Price unavailable/}).click();
 await expect(page.getByRole('textbox',{name:'Lay Price'})).toHaveValue('');
 await expect(page.getByRole('textbox',{name:'Liability'})).toHaveValue('250');
 await expect(page.getByLabel('Lay Stake')).toHaveText('—');
 await expect(roster.getByRole('button',{name:/Withdrawn runner.*Non-runner/})).toBeDisabled();
});

test('Watchlist stars match the heading and detailed cases are readable on mobile',async({page})=>{
 await page.setViewportSize({width:320,height:780});
 await page.clock.install({time:new Date('2026-11-29T09:00:00Z')});
 await page.goto(url+'#todays-bets');
 const panel=page.locator('#jcm-official-panel');
 const title=panel.getByRole('heading',{name:'Today’s Bets',exact:true});
 const row=panel.getByRole('button',{name:/Love Me Tender.*Watchlist/});
 const group=row.locator('.jcm-entry-group');
 const stars=row.getByRole('img',{name:'Almost at Picks level (3 of 3 stars)'});
 await expect(stars).toHaveText('★★★');
 await expect(stars).toHaveCSS('color',await title.evaluate(el=>getComputedStyle(el).color));
 await expect(group).toHaveCSS('color','rgb(98, 231, 219)');
 const [starBox,statusBox]=await Promise.all([stars.boundingBox(),row.getByText('Pending').boundingBox()]);
 expect(starBox.x+starBox.width).toBeLessThan(statusBox.x);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await expect(panel.getByRole('button',{name:/Act Of Innocence.*Watchlist/}).locator('.jcm-watchlist-stars')).toHaveText('★★');
 await expect(panel.getByRole('button',{name:/Like Minded.*Watchlist/}).locator('.jcm-watchlist-stars')).toHaveText('★');
 await row.click();
 const detail=page.getByRole('dialog',{name:'Horse details'});
 const reason=detail.locator('.jcm-result-tile').filter({has:page.getByRole('heading',{name:'Reason for watching',exact:true})});
 const counter=detail.locator('.jcm-result-tile').filter({has:page.getByRole('heading',{name:'Why it missed the Picks list',exact:true})});
 await expect(reason.getByRole('listitem')).toHaveCount(2);
 await expect(reason).toContainText('Ballyfad');
 await expect(counter.getByRole('listitem')).toHaveCount(2);
 await expect(counter).toContainText('Grade 3 at Cork');
 await page.getByRole('button',{name:'Close details'}).click();
 await page.locator('#date').selectOption('2026-11-28');
 await expect(panel.getByRole('button',{name:/Palamon.*Pick/}).locator('.jcm-watchlist-stars')).toHaveCount(0);
 await expect(panel.getByRole('button',{name:/Saratoga.*Watchlist/}).locator('.jcm-watchlist-stars')).toHaveCount(0);
 await page.goto(url+'?region=international#todays-bets');
 await expect(panel.getByRole('button',{name:/Double Grand Slam.*Watchlist/}).locator('.jcm-watchlist-stars')).toHaveText('★★');
});

test('Pick of the Day keeps its badge on mobile with reduced motion',async({page})=>{
 const date='2026-11-28';
 await page.setViewportSize({width:320,height:780});
 await page.clock.install({time:new Date(date+'T09:00:00Z')});
 const pick={horse:'Featured runner',course:'Fixture',scheduled_off_dt:date+'T12:00:00Z',lay_odds:3,pick_of_the_day:true};
 await page.route('**/data/international-racing.json',route=>route.fulfill({json:{
  schema_version:1,days:[{date,picks:[pick,{...pick,horse:'Regular runner',pick_of_the_day:false}],watchlist:[]}],
 }}));
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.goto(url+'?region=international#todays-bets');
 const card=page.getByRole('button',{name:/Featured runner/});
 await expect(card.getByText('Pick of the Day',{exact:true})).toBeVisible();
 await expect(page.getByText('Pick of the Day',{exact:true})).toHaveCount(1);
 await expect(card).toHaveCSS('animation-name','none');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await page.emulateMedia({reducedMotion:'no-preference'});
 await expect(card).toHaveCSS('animation-name','jcm-pick-pulse');
 await expect(card).toHaveCSS('animation-iteration-count','3');
});
