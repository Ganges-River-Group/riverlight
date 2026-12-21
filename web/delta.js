// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Kokka & Company
// Delta Interface: the person using the app describes a change, looks at it, then keeps it or not.
// The panel lives in a shadow root with inline !important styles, so no design can restyle or remove it.
(()=>{
const host=document.createElement('delta-panel');
host.setAttribute('style',Object.entries({all:'initial',position:'fixed',right:'16px',bottom:'16px','z-index':'2147483647',
  display:'block',visibility:'visible',opacity:'1','pointer-events':'auto',transform:'none',filter:'none'}).map(([k,v])=>`${k}:${v}!important`).join(';'));
const root=host.attachShadow({mode:'open'});
root.innerHTML=`<style>
*{box-sizing:border-box}
#box{font:400 15px/1.5 Hind,system-ui,sans-serif;color:#1C1A17}
button{font:500 15px Hind,system-ui,sans-serif;padding:7px 14px;border:0;border-radius:2px;background:#A64B00;color:#fff;cursor:pointer}
button:hover{filter:brightness(1.12)}button:disabled{opacity:.5;cursor:default}
button.g{background:transparent;color:#A64B00;border:1px solid #E9DFCE}
:focus-visible{outline:2px solid #FF9933;outline-offset:2px}
#open{display:block;margin-left:auto;padding:10px 18px;background:#13233F;border:1px solid #FF9933}
#box{width:min(400px,calc(100vw - 32px));max-height:calc(100vh - 90px);overflow:auto;background:#fff;border:1px solid #E9DFCE;border-top:3px solid #FF9933;
  padding:16px 18px;margin-bottom:10px;box-shadow:0 8px 30px rgba(19,35,63,.28)}
[hidden]{display:none!important}
h2{font:400 22px/1.2 "Yatra One",Georgia,serif;color:#13233F;margin:0 0 8px}
.tabs{display:flex;gap:6px;margin-bottom:12px}.tabs button{background:#F7F1E6;color:#13233F}.tabs button[aria-pressed=true]{background:#13233F;color:#fff}
textarea,input,select{width:100%;font:inherit;padding:8px;border:1px solid #6B6257;border-radius:2px;background:#fff;color:#1C1A17}
textarea{min-height:84px;resize:vertical}label{display:block;font-weight:500;margin:8px 0 4px}
.r{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.n{color:#6B6257;font-size:13px;margin:8px 0 0}
#msg{margin-top:12px;padding:10px 12px;background:#FFE7C7;white-space:pre-wrap}
</style>
<div id="box" hidden role="dialog" aria-label="Change this app">
  <h2>Change this app</h2>
  <div id="main">
    <div class="tabs"><button id="t-look" aria-pressed="true">Look and layout</button><button id="t-fix" aria-pressed="false">Device support</button></div>
    <div id="look">
      <label for="p-look">What would you like to change?</label>
      <textarea id="p-look" maxlength="4000" placeholder="Make it compact, with my mouse first and bigger battery numbers"></textarea>
      <div class="r"><button id="go">Show me</button><button id="undo" class="g">Undo</button><button id="reset" class="g">Original look</button></div>
      <p class="n">Sends your request, the page's code and your current design to Anthropic. Shift+Esc shows the original look at any time.</p>
    </div>
    <div id="fix" hidden>
      <label for="dev">Device</label><select id="dev"></select>
      <label for="p-fix">What isn't working?</label>
      <textarea id="p-fix" maxlength="4000" placeholder="The scroll wheel light doesn't change"></textarea>
      <div class="r"><button id="fixgo">Check it</button><button id="copy" class="g">Copy report</button><button id="unprof" class="g">Remove fix</button></div>
      <p class="n">Reads what the device supports, and sends that report and your request to Anthropic. Nothing on the device changes until you press Try it.</p>
    </div>
    <div id="msg" hidden role="status"></div>
    <div class="r" id="keepbar" hidden><button id="keep">Keep it</button><button id="drop" class="g">Discard</button></div>
    <div class="r" id="trybar" hidden><button id="try">Try it</button></div>
  </div>
  <div id="keybox">
    <label for="key">Anthropic API key</label>
    <input id="key" type="password" autocomplete="off" spellcheck="false" placeholder="sk-ant-…">
    <div class="r"><button id="savekey">Save key</button><button id="cancelkey" class="g">Cancel</button></div>
    <p class="n">Stored in a file on this computer that only your account can read. Requests are billed to your Anthropic account.</p>
  </div>
  <p class="n" id="keyline"><span id="tail"></span> <button id="chkey" class="g">Change</button> <button id="rmkey" class="g">Remove</button></p>
</div>
<button id="open" aria-expanded="false">Δ Change this app</button>`;
document.body.append(host);
const q=i=>root.getElementById(i),style=document.createElement('style');style.id='delta-css';document.head.append(style);
const original={};document.querySelectorAll('[data-t]').forEach(e=>original[e.dataset.t]=e.textContent);
let S={},preview=null,proposal=null,editKey=false;

function apply(d){
  style.textContent=d?d.css:'';
  const t=Object.fromEntries(((d&&d.texts)||[]).map(x=>[x.id,x.text]));
  document.querySelectorAll('[data-t]').forEach(e=>e.textContent=t[e.dataset.t]||original[e.dataset.t]);
}
// The banks: what every design has to leave usable. Returns what is missing, or ''.
function broken(){
  const seen=e=>{if(!e)return true;const r=e.getBoundingClientRect();
    return r.width>4&&r.height>4&&(!e.checkVisibility||e.checkVisibility({opacityProperty:true,visibilityProperty:true}))};
  const need={'the device cards':'.card[id^="c-"]','device status and warnings':'.card[id^="c-"] .sub','the battery bar':'.bat:not(.hidden)','the Apply buttons':'.apply',
    'the low-battery setting':'#s-alert','the Rescan button':'#rescan','the Quit button':'#quit','the logo':'header img'};
  for(const [n,s] of Object.entries(need))for(const e of document.querySelectorAll(s))if(!seen(e))return n;
  for(const s of ['.apply','#rescan','#quit','#s-alert'])for(const e of document.querySelectorAll(s))if(getComputedStyle(e).pointerEvents==='none')return 'working buttons';
  const b=q('open').getBoundingClientRect(),hit=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
  if(hit!==host||b.right>innerWidth+1||b.bottom>innerHeight+1)return 'the Change button';
  for(const e of [document.documentElement,document.body]){const c=getComputedStyle(e);if(+c.opacity<.9||c.filter!=='none')return 'a readable page'}
  return '';
}
function say(t){q('msg').hidden=!t;q('msg').textContent=t||''}
function draw(){
  const showKey=!S.has_key||editKey;
  q('main').hidden=showKey;q('keybox').hidden=!showKey;q('cancelkey').hidden=!S.has_key;q('keyline').hidden=showKey;
  q('tail').textContent='Key ending '+(S.key_tail||'')+' · '+(S.model||'');
  q('undo').disabled=!S.undo||!!preview;q('reset').disabled=!S.design||!!preview;
  q('keepbar').hidden=!preview;q('trybar').hidden=!proposal;
}
function current(){
  apply(S.design);const b=S.design&&broken();
  if(b){apply(null);say('Your saved design hides '+b+' at this window size, so the original look is showing.')}
}
async function send(u,b){try{const r=await post('/api/delta/'+u,b);if(!r.ok)say('Error: '+r.error);return r}catch(e){say('Error: Riverlight is not running');return{ok:false}}}
async function change(u,b,msg){const r=await send(u,b);if(r.ok){S=r;preview=null;current();say(msg)}draw();return r}
async function busy(btn,text,fn){const t=btn.textContent;btn.disabled=true;btn.textContent=text;try{return await fn()}finally{btn.disabled=false;btn.textContent=t;draw();show(true)}}
const frame=()=>new Promise(r=>setTimeout(r,60));

const show=o=>{q('box').hidden=!o;q('open').setAttribute('aria-expanded',o)};
// a click anywhere outside the panel closes it; what was typed, and any preview, stays
addEventListener('pointerdown',e=>{if(!q('box').hidden&&!e.composedPath().includes(host))show(false)},true);
q('open').onclick=()=>{const o=q('box').hidden;show(o);
  if(o){const v=q('dev').value;q('dev').replaceChildren(...DEV.map(d=>new Option(d.name,d.id)));if(v)q('dev').value=v;draw()}};
for(const t of ['look','fix'])q('t-'+t).onclick=()=>{for(const x of ['look','fix']){q(x).hidden=x!==t;q('t-'+x).setAttribute('aria-pressed',x===t)}proposal=null;say('');draw()};
q('savekey').onclick=async()=>{const r=await change('key',{key:q('key').value},'Key saved.');if(r.ok){q('key').value='';editKey=false;draw()}};
q('chkey').onclick=()=>{editKey=true;draw()};q('cancelkey').onclick=()=>{editKey=false;q('key').value='';draw()};
q('rmkey').onclick=()=>change('key',{key:''},'');
q('go').onclick=()=>busy(q('go'),'Working…',async()=>{
  say('This can take a minute.');
  const r=await send('design',{prompt:q('p-look').value,base:preview||S.design});if(!r.ok)return;
  const before=preview||S.design;apply(r.design);await frame();const b=broken();
  if(b){apply(before);say('That design would hide '+b+', so it was not applied. Try describing it differently.');return}
  preview=r.design;say(r.design.summary+'\n\nThis is a preview ('+r.tokens.toLocaleString()+' tokens). Ask for another change, or keep it.');
});
q('keep').onclick=()=>change('keep',{design:preview},'Saved. Undo brings back the previous look.');
q('drop').onclick=()=>{preview=null;current();say('Discarded.');draw()};
q('undo').onclick=()=>change('undo',{},'Went back one step.');
q('reset').onclick=()=>change('reset',{},'Original look restored. Undo brings your design back.');
q('fixgo').onclick=()=>busy(q('fixgo'),'Checking…',async()=>{
  proposal=null;say('Reading the device, then asking. This can take a minute.');
  const id=q('dev').value,r=await send('compat',{id,prompt:q('p-fix').value});if(!r.ok)return;
  proposal=r.profile&&{id,profile:r.profile};say(r.explanation);
});
q('try').onclick=()=>busy(q('try'),'Applying…',async()=>{
  const r=await send('profile',proposal);if(!r.ok)return;proposal=null;document.getElementById('c-'+q('dev').value)?.remove();await load();
  say('Applied. Pick a colour on the device card and press Apply to see whether the lights respond. Remove fix goes back.');
});
q('unprof').onclick=()=>busy(q('unprof'),'Removing…',async()=>{const id=q('dev').value,r=await send('profile',{id,profile:null});
  if(r.ok){document.getElementById('c-'+id)?.remove();await load();say('Using the built-in support for this device.')}});
q('copy').onclick=async()=>{const r=await(await fetch('/api/report?id='+encodeURIComponent(q('dev').value))).json();
  if(!r.ok)return say('Error: '+r.error);await navigator.clipboard.writeText(JSON.stringify(r.report,null,1));say('Report copied. It has no serial numbers.')};
addEventListener('keydown',e=>{if(e.shiftKey&&e.key==='Escape'){preview=null;apply(null);say('Showing the original look. Your saved design returns when you reload, or press Original look to drop it.');show(true);draw()}},true);
window.delta={apply,broken};
ready.then(async()=>{S=await(await fetch('/api/delta')).json();if(!new URLSearchParams(location.search).has('plain')){await frame();current()}draw();if(!q('msg').hidden)show(true)});
})();
