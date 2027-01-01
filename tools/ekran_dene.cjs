// Ekran betiklerini (docs/*.js) tarayıcısız dener: sahte DOM, tek ortak alan. require('./ekran_dene.js')() → {run, els, g}. Kullanan: tools/test_1218.py
const vm=require('vm'),fs=require('fs');
module.exports=function(root=require("path").join(__dirname,".."),ls={}){
 const els={};
 function mk(id){const L={};const base={id,innerHTML:'',textContent:'',hidden:false,value:'',dataset:{},children:[],childNodes:[],style:{setProperty(){},removeProperty(){}},className:'',
   classList:{s:new Set(),add(...a){a.forEach(x=>this.s.add(x))},remove(...a){a.forEach(x=>this.s.delete(x))},toggle(x,f){f===undefined?(this.s.has(x)?this.s.delete(x):this.s.add(x)):f?this.s.add(x):this.s.delete(x)},contains(x){return this.s.has(x)}},
   addEventListener(){},removeEventListener(){},querySelector(){return mk('q')},querySelectorAll(){return []},closest(){return null},matches(){return false},append(){},appendChild(){},prepend(){},remove(){},insertAdjacentHTML(){},insertBefore(){},
   setAttribute(){},getAttribute(){return null},removeAttribute(){},hasAttribute(){return false},scrollIntoView(){},focus(){},click(){},getBoundingClientRect(){return{top:0,left:0,width:380,height:100,bottom:0,right:0}},clientWidth:380,offsetWidth:380,offsetHeight:100,scrollTop:0,
   getContext(){return null},contains(){return false},firstChild:null,parentNode:null,parentElement:null,nextElementSibling:null,previousElementSibling:null,content:{childNodes:{length:-1}},cloneNode(){return mk('c')},replaceChildren(){},animate(){return{}},select(){},isConnected:true};return base}
 const lis={};
 const document={getElementById:i=>els[i]||(els[i]=mk(i)),querySelector:()=>mk('q'),querySelectorAll:()=>[],createElement:t=>mk(t),createTextNode:t=>({textContent:t}),createElementNS:()=>mk('ns'),createDocumentFragment:()=>mk('f'),
   createTreeWalker:()=>({nextNode:()=>null}),addEventListener:(t,f,o)=>{const a=lis[t]=lis[t]||[];a.push(f);if(o===true||o?.capture)(a.cap=a.cap||new Set()).add(f)},removeEventListener(){},documentElement:mk('html'),body:mk('body'),head:mk('head'),hidden:false,visibilityState:'visible',activeElement:null,fonts:{ready:Promise.resolve()},cookie:'',title:''};
 const store={...ls};const localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v)},removeItem:k=>{delete store[k]},key:()=>null,length:0};
 const never=()=>new Promise(()=>{});
 class Obs{observe(){}disconnect(){}unobserve(){}takeRecords(){return[]}}
 const g={document,localStorage,sessionStorage:localStorage,console,navigator:{userAgent:'x',language:'tr',onLine:true,vibrate(){},serviceWorker:{register:never,addEventListener(){},ready:never(),getRegistrations:never},clipboard:{}},
  location:{href:'http://x/',search:'',hash:'',pathname:'/',origin:'http://x',hostname:'x',protocol:'http:',reload(){},replace(){}},history:{pushState(){},replaceState(){},state:null,back(){}},
  matchMedia:()=>({matches:false,addEventListener(){},addListener(){}}),fetch:never,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},requestIdleCallback:()=>0,
  addEventListener(){},removeEventListener(){},scrollTo(){},scrollY:0,innerWidth:390,innerHeight:844,devicePixelRatio:2,MutationObserver:Obs,IntersectionObserver:Obs,ResizeObserver:Obs,WebSocket:class{close(){}send(){}addEventListener(){}},
  crypto:globalThis.crypto,TextEncoder,TextDecoder,URL,URLSearchParams,Blob,atob,btoa,AbortController,AbortSignal,performance,NodeFilter:{SHOW_TEXT:4,SHOW_ELEMENT:1},Node:{TEXT_NODE:3,ELEMENT_NODE:1},HTMLElement:class{},Element:class{},Event:class{constructor(t){this.type=t}},CustomEvent:class{},Image:class{},getComputedStyle:()=>({getPropertyValue:()=>''}),CSS:{escape:x=>x,supports:()=>true},alert(){},confirm:()=>true,visualViewport:null,Notification:undefined,caches:{keys:never,open:never},BroadcastChannel:class{postMessage(){}close(){}addEventListener(){}},structuredClone,queueMicrotask,indexedDB:undefined,screen:{width:390,height:844},Intl};
 g.window=g;g.self=g;g.globalThis=g;const c=vm.createContext(g);
 for(const f of ['hisse','meme','kurallar','deneme','ofis','hareket','ayar','masa','app'])vm.runInContext(fs.readFileSync(`${root}/docs/${f}.js`,'utf8').replace(/const ayarReady = /,'let ayarReady = Promise.resolve(); const ayarReady0 = '),c,{filename:f+'.js'});
 return {run:s=>vm.runInContext(s,c),els,lis,store,g};
};
