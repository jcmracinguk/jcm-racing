(() => {
 'use strict';
 window.jcmLayCommissionRate = .06;
 window.jcmReadRacingData = async path => {
  const response = await fetch(path, {cache: 'no-store'});
  if (!response.ok) throw new Error('Racing data is unavailable');
  return response.json();
 };
})();
