/* Return from the football view to UK and Irish racing. */
(()=>{
 'use strict';
 if(document.body.dataset.sport!=='football')return;
 const labels=['Racing','Football'];
 for(const host of [document.querySelector('.identity'),document.querySelector('.jcm-hub-top')]){
  if(!host)continue;
  const label=document.createElement('label');label.className='jcm-sport-switch';
  label.innerHTML='<input type="checkbox" role="switch" aria-label="'+labels[1]+' view" checked><span class="jcm-sport-label">'+labels[0]+'</span><span class="jcm-sport-track" aria-hidden="true"><span></span></span><span class="jcm-sport-label">'+labels[1]+'</span>';
  const logo=host.querySelector('.jcm-logo-button')||host.querySelector('img');
  if(logo)logo.after(label);else host.prepend(label);
  label.querySelector('input').addEventListener('change',()=>{
   const hash=['#todays-bets','#picks-results','#watchlist-results','#liability-calculator','#results','#picks','#watch-list'].includes(location.hash)?location.hash:'#hub';
   location.assign('index.html'+hash);
  });
 }
})();
