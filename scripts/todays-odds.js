/* Presentation only. Never changes the published runners, their classifications or stakes. */
(function(root){
'use strict';
const BRACKETS=[
 {key:'2',label:'Up to 2.00'},
 {key:'3',label:'2.01–3.00'},
 {key:'4',label:'3.01–4.00'},
 {key:'5',label:'4.01–5.00'},
 {key:'6',label:'5.01–6.00'},
 {key:'over6',label:'Over 6.00'},
 {key:'unknown',label:'No recorded odds'},
];
const valid=price=>typeof price==='number'&&Number.isFinite(price)&&price>=1.01&&price<=1000;
function bracket(price){
 return !valid(price)?'unknown':price>6?'over6':String(Math.max(2,Math.ceil(price)));
}
function group(rows,priceFor){
 const buckets=BRACKETS.map(b=>({...b,entries:[]}));
 const byKey=new Map(buckets.map(b=>[b.key,b.entries]));
 rows.forEach((row,index)=>{
  const observed=row.simulation_price_basis?null:priceFor(row);
  const price=valid(observed)?observed:null;
  byKey.get(bracket(price)).push({row,index,price});
 });
 return buckets;
}
const api={bracket,group};
if(typeof module==='object'&&module.exports)module.exports=api;
else root.jcmTodayOdds=api;
})(typeof window==='object'?window:globalThis);
