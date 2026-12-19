// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Corsinvest Srl
//
// The page of Zerla: a file of the site, not a script inside index.html, so the Content-Security-Policy of the
// server takes only scripts of the site (script-src 'self'), never one written in the page.
{
const safe=s=>/^https?:\/\//i.test(String(s??''))?String(s):'#';
// An address on this site (the base of index in config.json) is read from where the page is open: a mirror, a tunnel
// or another domain serve the same files.
const here=u=>{const i=(CFG&&CFG.index)||'',b=i.endsWith('index/')?i.slice(0,-6):'';return b&&u&&u.startsWith(b)?u.slice(b.length):u};
// The keywords and the description come from the manifest of an author: a value of another type never stops the page.
const kwOf=p=>Array.isArray(p.keywords)?p.keywords.map(String):[],descOf=p=>String(p.description??'');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const idOf=n=>'p-'+n.toLowerCase().replace(/[^a-z0-9]+/g,'-');
const vidOf=v=>v.toLowerCase().replace(/[^a-z0-9]+/g,'-');
const nameHtml=n=>{const i=n.lastIndexOf('/');return i<0?esc(n):'<i>'+esc(n.slice(0,i+1))+'</i>'+esc(n.slice(i+1))};
const fmtDate=d=>{const [y,m,g]=d.split('-').map(Number);return new Date(y,m-1,g).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})};
const CPY='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/></svg>',OKI='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const ico='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M20 20l-4.8-4.8"/></svg>';
const root=document.documentElement,tb=document.getElementById('theme');
let mode='system';try{mode=localStorage.getItem('zerla-theme')||'system'}catch(e){}
const tbtn=document.getElementById('tbtn'),tmenu=document.getElementById('tmenu');
const paint=()=>{tmenu.querySelectorAll('[data-m]').forEach(b=>b.setAttribute('aria-checked',String(b.dataset.m===mode)));tbtn.innerHTML=tmenu.querySelector('[data-m="'+mode+'"] svg').outerHTML};
const openMenu=o=>{tmenu.hidden=!o;tbtn.setAttribute('aria-expanded',String(o));if(o)tmenu.querySelector('[aria-checked=true]').focus()};
tbtn.addEventListener('click',e=>{e.stopPropagation();openMenu(tmenu.hidden)});
document.addEventListener('click',e=>{if(!tb.contains(e.target))openMenu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!tmenu.hidden){openMenu(false);tbtn.focus()}});
const setMode=m=>{mode=m;if(m==='system')root.removeAttribute('data-theme');else root.setAttribute('data-theme',m);paint();try{if(m==='system')localStorage.removeItem('zerla-theme');else localStorage.setItem('zerla-theme',m)}catch(e){}};
setMode(mode);
tmenu.querySelectorAll('[data-m]').forEach(b=>b.addEventListener('click',()=>{setMode(b.dataset.m);openMenu(false);tbtn.focus()}));
const head=document.getElementById('head'),view=document.getElementById('view');
let all=[],byId={},query='',cache={};

const KW=new Set('import pub fn mut for in if else return match struct enum trait impl let const type while break continue true false none self take view try'.split(' '));
function hl(code){
  let out='',i=0;
  const re=/(\/\/[^\n]*)|("(?:\\.|[^"\\])*")|\b(\d[\d_.]*)\b|\b([A-Za-z_]\w*)\b|(:=|\?|=>)/g;let m;
  while((m=re.exec(code))){out+=esc(code.slice(i,m.index));
    if(m[1])out+='<span class="c">'+esc(m[1])+'</span>';else if(m[2])out+='<span class="s">'+esc(m[2])+'</span>';
    else if(m[3])out+='<span class="n">'+esc(m[3])+'</span>';else if(m[5])out+='<span class="o">'+esc(m[5])+'</span>';else{const w=m[4],nx=code[re.lastIndex];out+=KW.has(w)?'<span class="k">'+w+'</span>':/^[A-Z]/.test(w)?'<span class="t">'+w+'</span>':(nx==='('||nx==='<')?'<span class="f">'+w+'</span>':esc(w)}
    i=re.lastIndex}
  return out+esc(code.slice(i));
}
// The scripts are files of the site (vendor/): the page loads nothing from another origin.
const HLJS_URL='vendor/highlight.min.js';
const hljsReady=new Promise(res=>{
  const t=document.createElement('script');t.src=HLJS_URL;t.async=true;
  t.onload=()=>{const h=window.hljs;h.registerLanguage('maola',()=>({name:'Maola',keywords:{keyword:[...KW].filter(w=>!['true','false','none'].includes(w)),literal:['true','false','none']},
    contains:[h.C_LINE_COMMENT_MODE,h.QUOTE_STRING_MODE,h.C_NUMBER_MODE,
      {className:'type',begin:/\b[A-Z]\w*/},
      {className:'title.function',begin:/\b[a-z_]\w*(?=\s*[(<])/},
      {className:'operator',begin:/:=|\?|=>/}]}));res(h)};
  t.onerror=()=>res(null);document.head.appendChild(t);
});
let HL=null;
const loadJs=u=>new Promise(res=>{const t=document.createElement('script');t.src=u;t.async=true;t.onload=()=>res(true);t.onerror=()=>res(false);document.head.appendChild(t)});
const mdReady=Promise.all([loadJs('vendor/marked.min.js'),loadJs('vendor/purify.min.js')]).then(([a,b])=>a&&b&&window.marked&&window.DOMPurify?{marked:window.marked,purify:window.DOMPurify}:null);
function renderReadme(text,v,lib){
  if(!lib)return md(text);
  const html=lib.purify.sanitize(lib.marked.parse(text,{gfm:true}),{USE_PROFILES:{html:true},SANITIZE_NAMED_PROPS:true,FORBID_TAGS:['style','form','button','textarea','select','input'],FORBID_ATTR:['style','background','poster']});
  // An inert document: an <img> parsed here asks for nothing until the page keeps it.
  const box=document.implementation.createHTMLDocument('').body;box.innerHTML=html;
  const raw=(v.readme_raw||v.readme_url)?new URL(here(v.readme_raw||v.readme_url),location.href):null,page=v.readme_page?new URL(v.readme_page,location.href):null;
  // An image shows only from this site, the host of the repository of the package or the host of the registry: one
  // from any other host would tell it who opens the page. The others become a link the reader may open.
  const own=new Set([location.origin]);
  [v.readme_raw,(CFG.registry||{}).repository].forEach(u=>{try{if(u)own.add(new URL(u,location.href).origin)}catch(e){}});
  box.querySelectorAll('picture source').forEach(s=>s.remove());
  box.querySelectorAll('img').forEach(i=>{
    const src=i.getAttribute('src')||'';let u=null;try{u=new URL(src,raw||location.href)}catch(e){}
    i.removeAttribute('srcset');
    if(u&&(own.has(u.origin)||u.protocol==='data:')){i.src=u.href;i.loading='lazy';return}
    const a=box.ownerDocument.createElement('a');a.href=u&&/^https?:$/.test(u.protocol)?u.href:'#';a.textContent='image: '+(u?u.href:src);
    i.replaceWith(a);
  });
  box.querySelectorAll('a[href]').forEach(a=>{const h=a.getAttribute('href');if(h.startsWith('#'))return;a.target='_blank';
    if(page&&!/^[a-z][a-z0-9+.-]*:/i.test(h))a.href=new URL(h,page).href;a.rel='nofollow noopener'});
  box.querySelectorAll('pre code').forEach(c=>{const m=/language-([\w+-]+)/.exec(c.className||'');c.classList.add('hljs');c.innerHTML=code(c.textContent,m?m[1]:'')});
  return box.innerHTML;
}
function code(text,lang){
  lang=(lang||'').toLowerCase();
  if(HL&&lang&&HL.getLanguage(lang))return HL.highlight(text,{language:lang,ignoreIllegals:true}).value;
  return lang==='maola'?hl(text):esc(text);
}
function inline(t){
  let s=esc(t);
  s=s.replace(/`([^`]+)`/g,(_,c)=>'<code>'+c+'</code>');
  s=s.replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>');
  s=s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,(_,a,h)=>'<a href="'+h+'" target="_blank" target="_blank" rel="nofollow noopener">'+a+'</a>');
  return s;
}
function md(src){
  const L=src.replace(/\r/g,'').split('\n');let h='',i=0;
  while(i<L.length){const l=L[i];
    if(/^```/.test(l)){const lang=l.slice(3).trim();const b=[];i++;while(i<L.length&&!/^```/.test(L[i]))b.push(L[i++]);i++;
      h+='<pre><code class="hljs">'+code(b.join('\n'),lang)+'</code></pre>';continue}
    let m=l.match(/^(#{1,3})\s+(.*)/);if(m){h+='<h'+m[1].length+'>'+inline(m[2])+'</h'+m[1].length+'>';i++;continue}
    if(/^\|/.test(l)){const rows=[];while(i<L.length&&/^\|/.test(L[i]))rows.push(L[i++]);
      h+='<div style="overflow-x:auto"><table>'+rows.filter(r=>!/^\|[\s:|-]+\|$/.test(r)).map((r,k)=>'<tr>'+r.slice(1,-1).split('|').map(c=>(k?'<td>':'<th>')+inline(c.trim())+(k?'</td>':'</th>')).join('')+'</tr>').join('')+'</table></div>';continue}
    if(/^\s*[-*]\s/.test(l)){h+='<ul>';while(i<L.length&&/^\s*[-*]\s/.test(L[i])){let t=L[i++].replace(/^\s*[-*]\s/,'');while(i<L.length&&/^\s{2,}\S/.test(L[i])&&!/^\s*[-*]\s/.test(L[i]))t+=' '+L[i++].trim();h+='<li>'+inline(t)+'</li>'}h+='</ul>';continue}
    if(!l.trim()){i++;continue}
    const p=[];while(i<L.length&&L[i].trim()&&!/^(```|#{1,3}\s|\||\s*[-*]\s)/.test(L[i]))p.push(L[i++]);h+='<p>'+inline(p.join(' '))+'</p>';
  }
  return h;
}

// The README is never copied into the index: readme_url points to the file at the commit of the version.
async function showReadme(d,v){
  let text=null;
  if(v.readme_url){try{const r=await fetch(here(v.readme_url));if(r.ok)text=await r.text()}catch(e){}}
  const a=document.getElementById('readme');if(!a)return;
  if(text===null){a.innerHTML=v.readme_large?'<p class="empty">The README is larger than 512 KB: open it in the repository with the link below.</p>':v.readme_url?'<p class="empty">The README cannot be read now: open it in the repository with the link below.</p>':'<p class="empty">The package has no README.</p>';return}
  const [h,lib]=await Promise.all([hljsReady,mdReady]);HL=h;
  a.innerHTML=renderReadme(stripTitle(text,d.name),v,lib);
}
function stripTitle(t,name){const L=t.split(/\r?\n/);return L[0].trim()==='# '+name?L.slice(1).join('\n'):t}
// Downloads per day, as crates.io: the last 90 days of downloads/<name>.json (proposal .7), the 5 versions with
// most downloads and the others together; stacked areas, or one line per version.
async function showChart(d){
  const el=document.getElementById('dlchart');if(!el)return;
  let s;try{const r=await fetch('downloads/'+d.name.split('/').map(encodeURIComponent).join('/')+'.json');if(!r.ok)return;s=await r.json()}catch(e){return}
  const days=s.days.slice(-90);if(!days.length)return;
  const sum={};days.forEach(([,c])=>{for(const v in c)sum[v]=(sum[v]||0)+c[v]});
  // The last 5 versions with downloads in these days, the others together in Other, as crates.io.
  // Color follows the version, newest first: the same version keeps its color in both modes.
  // No download in these days: the line at zero of the latest version, as crates.io, and the total in the subtitle.
  const none=!Object.keys(sum).length,latestV=[...d.versions].reverse().find(v=>!v.yanked)||d.versions[d.versions.length-1];
  const top=none?[latestV.version]:Object.keys(sum).sort((a,b)=>cmpv(b,a)).slice(0,5);
  const rest=Object.keys(sum).filter(v=>!top.includes(v));
  const ser=top.map((v,i)=>({k:v,c:'var(--s'+(i+1)+')',f:c=>c[v]||0}));
  if(rest.length)ser.push({k:'Other',c:'var(--s6)',f:c=>rest.reduce((a,v)=>a+(c[v]||0),0)});
  // A version is drawn from the day before its release, as crates.io; Other from the first day.
  const released={};d.versions.forEach(v=>{if(v.date)released[v.version]=v.date.slice(0,10)});
  ser.forEach(x=>{const r=released[x.k];let k=0;if(r){const before=new Date(Date.parse(r+'T00:00:00Z')-864e5).toISOString().slice(0,10);k=days.findIndex(([dt])=>dt>=before);if(k<0)k=days.length}x.s0=k});
  const val=days.map(([,c])=>ser.map(x=>x.f(c)));
  // A click on a version in the legend hides it, a second click shows it again; the colors stay.
  let stacked=true;const off=new Set();
  el.innerHTML='<h2>Downloads</h2><p class="sub">'+(none?'No downloads in these '+days.length+' days; '+Object.values(s.totals||{}).reduce((a,b)=>a+b,0).toLocaleString('en-US')+' in all':'Per day, the last '+days.length+' days, counted by the archive host')+'</p><div class="bar"><div class="leg" role="group" aria-label="Versions">'+ser.map((x,j)=>'<button type="button" data-k="'+j+'" aria-pressed="true" title="Hide or show this version"><i style="background:'+x.c+'"></i>'+esc(x.k)+'</button>').join('')+'</div><div class="mode" role="group" aria-label="Display"><button type="button" data-m="1" aria-pressed="true">Stacked</button><button type="button" data-m="0" aria-pressed="false">Unstacked</button></div></div><div class="plot"><svg viewBox="0 0 720 240" role="img" aria-label="Downloads per day of '+esc(d.name)+'"></svg><div class="tip"></div></div>';
  const svg=el.querySelector('svg'),tip=el.querySelector('.tip'),W=720,H=240,L=44,R=8,T=8,B=24,pw=W-L-R,ph=H-T-B;
  const X=i=>L+(days.length<2?pw/2:i*pw/(days.length-1));
  // A smooth line through the points that never overshoots them (monotone cubic, Fritsch-Carlson): a day is never
  // drawn below zero or above its value. 'L' joins it to the path before it.
  function smooth(pts,join){
    const n=pts.length,f=v=>v.toFixed(1);if(n<2)return (join?'L':'M')+pts.map(q=>f(q[0])+','+f(q[1])).join(' ');
    const dx=[],m=[],t=[];for(let i=0;i<n-1;i++){dx[i]=pts[i+1][0]-pts[i][0];m[i]=(pts[i+1][1]-pts[i][1])/dx[i]}
    t[0]=m[0];t[n-1]=m[n-2];for(let i=1;i<n-1;i++)t[i]=m[i-1]*m[i]<=0?0:3*(dx[i-1]+dx[i])/((2*dx[i]+dx[i-1])/m[i-1]+(dx[i]+2*dx[i-1])/m[i]);
    let d=(join?'L':'M')+f(pts[0][0])+','+f(pts[0][1]);
    for(let i=0;i<n-1;i++){const h=dx[i]/3;d+='C'+f(pts[i][0]+h)+','+f(pts[i][1]+t[i]*h)+' '+f(pts[i+1][0]-h)+','+f(pts[i+1][1]-t[i+1]*h)+' '+f(pts[i+1][0])+','+f(pts[i+1][1])}
    return d;
  }
  function nice(m){if(m<=0)return 4;const p=Math.pow(10,Math.floor(Math.log10(m/4))),st=Math.max(1,[1,2,2.5,5,10].map(k=>k*p).find(k=>k*4>=m));return Math.ceil(st)*4}
  function draw(){
    const on=j=>!off.has(j),vals=val.map(r=>r.map((v,j)=>on(j)?v:0)),total=vals.map(r=>r.reduce((a,b)=>a+b,0));
    const max=nice(stacked?Math.max(...total):Math.max(...vals.flat())),Y=v=>T+ph-v/max*ph;
    let g='';
    for(let k=0;k<=4;k++){const v=max*k/4,y=Y(v);g+='<line class="grid" x1="'+L+'" x2="'+(W-R)+'" y1="'+y+'" y2="'+y+'"/><text class="ax" x="'+(L-6)+'" y="'+(y+4)+'" text-anchor="end">'+short(Math.round(v))+'</text>'}
    const few=days.length<=31;days.forEach(([dt],i)=>{if(few?(days.length-1-i)%7===0||i===0&&(days.length<=7||(days.length-1)%7>=3):dt.slice(8)==='01'){const t=new Date(dt+'T00:00:00').toLocaleDateString('en-GB',few?{day:'numeric',month:'short'}:{month:'short'});g+='<text class="ax" x="'+X(i)+'" y="'+(H-6)+'" text-anchor="'+(i===0?'start':i===days.length-1?'end':'middle')+'">'+t+'</text>'}});
    // As crates.io: each version a 2px line over a light area down to zero and a point on every day, drawn from the
    // day before its release; stacked adds the versions below it. The topmost band is drawn first, so none hides one.
    const ys=ser.map((x,j)=>vals.map((r,i)=>stacked?r.slice(0,j+1).reduce((a,b)=>a+b,0):r[j]));
    const pts=j=>ys[j].map((v,i)=>[X(i),Y(v)]).slice(ser[j].s0);
    for(let j=ser.length-1;j>=0;j--){const q=pts(j);if(!q.length||!on(j))continue;
      g+='<path d="'+smooth(q)+'L'+q[q.length-1][0].toFixed(1)+','+Y(0)+'L'+q[0][0].toFixed(1)+','+Y(0)+'Z" fill="'+ser[j].c+'" fill-opacity=".22"/>'
        +'<path d="'+smooth(q)+'" fill="none" stroke="'+ser[j].c+'" stroke-width="2" stroke-linejoin="round"/>'
        +q.map(o=>'<circle cx="'+o[0].toFixed(1)+'" cy="'+o[1].toFixed(1)+'" r="'+(days.length>45?2:3)+'" fill="'+ser[j].c+'"/>').join('')}
    g+='<line class="cross" x1="0" x2="0" y1="'+T+'" y2="'+(T+ph)+'" stroke="var(--ink)" stroke-width="1" opacity="0"/><g class="hov"></g><rect x="'+L+'" y="'+T+'" width="'+pw+'" height="'+ph+'" fill="transparent"/>';
    svg.innerHTML=g;
    const cross=svg.querySelector('.cross'),hit=svg.querySelector('rect'),hov=svg.querySelector('.hov');
    hit.addEventListener('mousemove',e=>{
      const b=svg.getBoundingClientRect(),x=(e.clientX-b.left)*W/b.width,i=Math.max(0,Math.min(days.length-1,Math.round((x-L)/pw*(days.length-1))));
      cross.setAttribute('x1',X(i));cross.setAttribute('x2',X(i));cross.setAttribute('opacity','.35');
      hov.innerHTML=ser.map((x_,j)=>i<x_.s0||!on(j)?'':'<circle cx="'+X(i).toFixed(1)+'" cy="'+Y(ys[j][i]).toFixed(1)+'" r="5" fill="'+x_.c+'" stroke="var(--bg)" stroke-width="2"/>').join('');
      tip.innerHTML='<b>'+esc(fmtDate(days[i][0]))+'</b>'+ser.map((s_,j)=>({s:s_,v:val[i][j]})).filter((o,j)=>i>=ser[j].s0&&on(j)).reverse().map(o=>'<div><span><i style="background:'+o.s.c+'"></i>'+esc(o.s.k)+'</span><span class="mono">'+o.v.toLocaleString('en-US')+'</span></div>').join('')+'<div class="tot"><span>Total</span><span class="mono">'+total[i].toLocaleString('en-US')+'</span></div>';
      tip.style.display='block';const px=X(i)*b.width/W,w=tip.offsetWidth;tip.style.left=(px+12+w>b.width?px-12-w:px+12)+'px'});
    hit.addEventListener('mouseleave',()=>{tip.style.display='none';cross.setAttribute('opacity','0');hov.innerHTML=''});
  }
  el.querySelectorAll('[data-m]').forEach(b=>b.addEventListener('click',()=>{stacked=b.dataset.m==='1';el.querySelectorAll('[data-m]').forEach(o=>o.setAttribute('aria-pressed',String(o===b)));draw()}));
  el.querySelectorAll('[data-k]').forEach(b=>b.addEventListener('click',()=>{const k=+b.dataset.k;off.has(k)?off.delete(k):off.add(k);b.setAttribute('aria-pressed',String(!off.has(k)));draw()}));
  draw();
}
// The strawberry of the hero jumps when clicked; clicks close together make it jump higher, up to a limit.
const hop={n:0,t:0};
document.addEventListener('click',e=>{
  const svg=e.target.closest&&e.target.closest('.hero .mw svg');if(!svg)return;
  const now=performance.now();hop.n=now-hop.t<900?Math.min(hop.n+1,7):0;hop.t=now;
  const h=14+hop.n*12,spin=hop.n>=5?360:0,ms=420+hop.n*50;
  if(matchMedia('(prefers-reduced-motion: reduce)').matches){svg.animate([{transform:'scale(1)'},{transform:'scale(1.15)'},{transform:'scale(1)'}],{duration:240});return}
  svg.getAnimations().filter(a=>a.id==='hop').forEach(a=>a.cancel());
  const a=svg.animate([
    {transform:'translateY(0) scale(1.12,.86)',easing:'ease-out'},
    {transform:'translateY(-'+h+'px) scale(.94,1.08) rotate('+spin/2+'deg)',offset:.45,easing:'ease-in'},
    {transform:'translateY(0) scale(1.14,.84) rotate('+spin+'deg)',offset:.85},
    {transform:'translateY(0) scale(1,1) rotate('+spin+'deg)'}],{duration:ms});
  a.id='hop';
});
function row(p){
  return '<li><a href="#'+idOf(p.name)+'"><span class="pn">'+nameHtml(p.name)+'</span><span class="pv">'+(p.deprecated?'<span class="tag warn">deprecated</span> ':'')+(p.gives||[]).map(k=>'<span class="tag">'+{tools:'tool',source_generators:'generator',analyzers:'analyzer'}[k]+'</span> ').join('')+esc(p.version)+'</span><span class="pd">'+esc(p.description)+'</span><span class="meta">'+esc(p.license)+' &middot; updated '+esc(fmtDate(p.updated))+(p.used_by?' &middot; used by '+p.used_by:'')+'</span></a></li>';
}
function score(p,q){
  const n=p.name.toLowerCase(),last=n.slice(n.lastIndexOf('/')+1);let s=0;
  for(const w of q.split(/\s+/).filter(Boolean)){let t=0;
    if(last===w)t=100;else if(last.startsWith(w))t=60;else if(n.includes(w))t=40;
    else if(kwOf(p).some(k=>k===w))t=30;else if(kwOf(p).some(k=>k.includes(w)))t=15;else if(descOf(p).toLowerCase().includes(w))t=10;
    if(!t)return 0;s+=t}
  return s+p.used_by/10;
}
function renderHome(){
  document.title=TITLE;
  const downloads=all.reduce((a,p)=>a+(p.downloads||0),0);
  const kws={};all.forEach(p=>kwOf(p).forEach(k=>kws[k]=(kws[k]||0)+1));
  const topK=Object.entries(kws).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,14);
  head.innerHTML='<div class="hero"><div class="lead"><h1>'+hero()+'</h1>'+((CFG.site||{}).description?'<p class="desc">'+esc(CFG.site.description)+'</p>':'')+'<div class="search">'+ico+'<input id="q" type="search" autocomplete="off" placeholder="name, keyword or description: sqlite, json, http&hellip;" aria-label="Search a package"></div></div><div class="side-r"><div class="stats"><div class="stat"><div><b>'+downloads.toLocaleString('en-US')+'</b><span>Downloads</span></div><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 18.5H6.5a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 17.6 8.6 4.5 4.5 0 0 1 17.5 18.5H17"/><path d="M12 11v8M8.8 15.8 12 19l3.2-3.2"/></svg></div><div class="stat"><div><b>'+all.length.toLocaleString('en-US')+'</b><span>Packages in stock</span></div><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M12 2.8 20.5 7.4v9.2L12 21.2 3.5 16.6V7.4z"/><path d="M3.5 7.4 12 12l8.5-4.6M12 12v9.2M7.8 5.1l8.4 4.6"/></svg></div></div></div></div>';
  const q=document.getElementById('q');q.value=query;
  q.addEventListener('input',()=>{query=q.value;renderResults()});
  renderResults(topK);
  if(query)q.focus();
}
function short(n){return n>=1e9?(n/1e9).toFixed(1).replace(/\.0$/,'')+'B':n>=1e6?(n/1e6).toFixed(1).replace(/\.0$/,'')+'M':n>=1e3?(n/1e3).toFixed(1).replace(/\.0$/,'')+'K':String(n)}
const dl='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 20h14"/></svg>';
function card(p,right){
  return '<li><a class="card" href="#'+idOf(p.name)+'"><span class="cn">'+nameHtml(p.name)+'</span><span class="cr">'+right+'</span><span class="cd">'+esc(p.description)+'</span></a></li>';
}
function renderResults(topK){
  const q=query.trim().toLowerCase();
  const kw=topK||renderResults.topK;renderResults.topK=kw;
  const kwHtml='<section class="kwband"><h2>Keywords</h2><div class="kw" style="margin:0">'+kw.map(([k,n])=>'<button type="button" class="chip" data-k="'+esc(k)+'">'+esc(k)+' '+n+'</button>').join('')+'</div></section>';
  if(q){const r=all.map(p=>[score(p,q),p]).filter(x=>x[0]>0).sort((a,b)=>b[0]-a[0]).map(x=>x[1]);
    view.innerHTML='<h2>'+r.length+' '+(r.length===1?'package':'packages')+' for &ldquo;'+esc(query.trim())+'&rdquo;</h2>'+(r.length?'<ul class="list">'+r.map(row).join('')+'</ul>':'<p class="empty">No package found. Try the full name, like <code>'+esc(((CFG.registry||{}).official||'acme.example/')+'db')+'</code>, or a word of the description.</p>');}
  else{
    const by=(f)=>[...all].sort((a,b)=>f(b,a)||a.name.localeCompare(b.name)).slice(0,6);
    const fresh=by((a,b)=>a.created.localeCompare(b.created)),most=by((a,b)=>a.downloads-b.downloads),upd=by((a,b)=>a.updated.localeCompare(b.updated));
    const col=(t,list,right)=>'<section><h2>'+t+'</h2><ul class="cards">'+list.map(p=>card(p,right(p))).join('')+'</ul></section>';
    view.innerHTML='<div class="three">'+col('New packages',fresh,p=>esc(p.version))+col('Most downloaded',most,p=>dl+' '+short(p.downloads))+col('Just updated',upd,p=>esc(p.version))+'</div>'+kwHtml;
  }
  view.querySelectorAll('[data-k]').forEach(b=>b.addEventListener('click',()=>{query=b.dataset.k;const i=document.getElementById('q');if(i)i.value=query;renderResults()}));
}
// The site of a registry: config.json, written by the bot from zerla.toml ([registry] and [site]) and from where the
// registry runs (its repository, its issues). Every value has a default, so a registry without [site] works.
let CFG={},TITLE='Zerla';
// The language of the packages and the manifest of a package, [registry] language and [manifest] of zerla.toml:
// Maola and maola.toml when config.json says nothing. HAS: a field the bot reads, so the page shows it.
const LANG=()=>(CFG.language&&CFG.language.name)||'Maola',LANGURL=()=>(CFG.language&&CFG.language.url)||'https://github.com/maola-lang/maola';
const MF=()=>(CFG.manifest&&CFG.manifest.file)||'maola.toml',HAS=f=>!CFG.manifest||(CFG.manifest.fields||[]).includes(f);
// The name of the registry as a name: "zerla" in zerla.toml, Zerla on the page, as Maola.
const NAME=()=>{const n=CFG.name||'zerla';return n.charAt(0).toUpperCase()+n.slice(1)};
const MW='<svg xmlns="http://www.w3.org/2000/svg" viewBox="14 6 172 234" aria-hidden="true"><path d="M100 62 C150 56 186 86 178 132 C170 182 125 216 100 234 C75 216 30 182 22 132 C14 86 50 56 100 62 Z" fill="#D7263D"/><path d="M43 75 C43 59 50 53 64 53 L82 53 C94 53 100 45 100 20 C100 45 106 53 118 53 L136 53 C150 53 157 59 157 75" fill="none" stroke="#2E7D4F" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/><g fill="#FFE1D2"><ellipse cx="70" cy="100" rx="4" ry="6"/><ellipse cx="108" cy="94" rx="4" ry="6"/><ellipse cx="144" cy="108" rx="4" ry="6"/><ellipse cx="54" cy="140" rx="4" ry="6"/><ellipse cx="92" cy="134" rx="4" ry="6"/><ellipse cx="130" cy="146" rx="4" ry="6"/><ellipse cx="160" cy="146" rx="4" ry="6"/><ellipse cx="76" cy="176" rx="4" ry="6"/><ellipse cx="114" cy="182" rx="4" ry="6"/><ellipse cx="100" cy="212" rx="4" ry="6"/></g></svg>';
function hero(){return esc((CFG.site||{}).heading||LANG()+' packages').replace(/\bMaola\b/,'<span class="mw">Maola'+MW+'</span>')}
function applyConfig(){
  const S=CFG.site||{},R=CFG.registry||{},root=document.documentElement;
  TITLE=S.title||NAME();document.title=TITLE;
  if(S.accent){root.style.setProperty('--red',S.accent);root.style.setProperty('--redd',S.accent)}
  const brand=document.querySelector('.brand');
  brand.querySelector('b.zr').textContent=NAME();
  brand.querySelector('small').textContent=S.tagline?', '+S.tagline:'';
  brand.setAttribute('aria-label',NAME()+', home');
  if(S.logo)brand.querySelector('svg').outerHTML='<img src="'+esc(S.logo)+'" alt="" width="52" height="52">';
  // The banner of [site]: plain text and an optional link; closed with its button, remembered until the text changes.
  const bn=document.getElementById('banner'),key='zerla-banner';
  if(S.banner&&localStorage.getItem(key)!==S.banner){
    bn.innerHTML='<div class="wrap"><span>'+(S.banner_link?'<a href="'+esc(safe(S.banner_link))+'" target="_blank" rel="noopener">'+esc(S.banner)+'</a>':esc(S.banner))+'</span><button type="button" aria-label="Close" title="Close">&times;</button></div>';
    bn.hidden=false;bn.querySelector('button').addEventListener('click',()=>{localStorage.setItem(key,S.banner);bn.hidden=true});
  }
  // The links of [site] in the header, before Publish: an intranet, a support page.
  const nav=document.querySelector('header nav');
  (S.links||[]).slice().reverse().forEach(l=>nav.insertAdjacentHTML('afterbegin','<a class="lnk" href="'+esc(safe(l.url))+'" target="_blank" rel="noopener">'+esc(l.text)+'</a>'));
  // The owner of the registry in the footer, with its site: the company that runs it.
  const ow=S.owner||{};
  const nm=ow.name||NAME();
  document.getElementById('owner').innerHTML='&copy; '+new Date().getFullYear()+' '+(ow.url?'<a href="'+esc(safe(ow.url))+'" target="_blank" rel="noopener">'+esc(nm)+'</a>':esc(nm));
  // The footer: the name and description of the registry, and its own links: the repository, a request, [site] links.
  document.getElementById('fname').textContent=NAME();
  document.getElementById('fdesc').textContent=S.description||'The packages of '+LANG()+': each version a git tag of its author, packed once and kept forever.';
  // The language in the footer, with its site: Maola unless [registry] language names another.
  document.querySelectorAll('.lang').forEach(a=>{a.href=safe(LANGURL());a.title=LANG();a.lastChild.textContent=LANG();if(LANG()!=='Maola'){const s=a.querySelector('svg');if(s)s.remove()}});
  const pol=S.policies||[];
  if(pol.length){document.getElementById('fpol').innerHTML=pol.map(n=>'<li><a href="#policies/'+esc(n)+'">'+esc(POLNAME[n]||n)+'</a></li>').join('');document.getElementById('fpolc').hidden=false}
  const li=(u,t)=>'<li><a href="'+esc(safe(u))+'" target="_blank" rel="noopener">'+esc(t)+'</a></li>';
  document.getElementById('freg').innerHTML=(R.repository?li(R.repository,'Repository'):'')+(R.issues?li(R.issues,'Open a request'):'')+(R.repository?li(R.repository.replace(/\/$/,'')+'/issues','Requests'):'')+(S.links||[]).map(l=>li(l.url,l.text)).join('');
}
// The parade of the footer: a strawberry hops along the top slat and jumps into the zerla; the zerla fills up, shakes
// and empties. Only while the footer is on screen, and never with reduced motion: then the zerla stays full.
{
  const lane=document.querySelector('.parade .wrap'),zb=lane.querySelector('.zb'),pile=zb.querySelector('.pile');
  const SPOTS=[[62,64],[110,66],[86,52],[132,50],[54,40],[104,36],[78,24]],BERRY='<svg viewBox="14 6 172 234">'+zb.querySelector('#zbb').innerHTML+'</svg>';
  let n=0,sent=0,seen=false,busy=false;  // n landed, sent on the way or landed
  const add=()=>{const [x,y]=SPOTS[n++];pile.insertAdjacentHTML('beforeend','<use href="#zbb" transform="translate('+x+' '+y+') scale(.3) rotate('+((n*37)%50-25)+' 100 130)"/>')};
  const empty=()=>{busy=true;zb.classList.add('shake');pile.querySelectorAll('use').forEach(u=>u.style.opacity=0);
    setTimeout(()=>{pile.innerHTML='';n=sent=0;zb.classList.remove('shake');busy=false},1100)};
  if(matchMedia('(prefers-reduced-motion: reduce)').matches||!lane.animate){while(n<SPOTS.length)add()}
  else{
    new IntersectionObserver(e=>{seen=e[0].isIntersecting}).observe(document.querySelector('footer'));
    const hop=()=>{
      if(!seen||busy||document.hidden||sent>=SPOTS.length)return;
      sent++;const b=document.createElement('div');b.className='b';b.innerHTML=BERRY;lane.appendChild(b);
      const inner=b.firstChild,L=b.getBoundingClientRect().left,Z=zb.getBoundingClientRect(),dx=Z.left-L-6,speed=150;
      const hopping=inner.animate([{transform:'translateY(0) scaleY(.9)'},{transform:'translateY(-16px) scaleY(1.05)',offset:.5},{transform:'translateY(0) scaleY(.9)'}],{duration:420,iterations:Infinity,easing:'ease-in-out'});
      const walk=b.animate([{transform:'translateX(0)'},{transform:'translateX('+dx+'px)'}],{duration:dx/speed*1000,easing:'linear'});
      walk.onfinish=()=>{hopping.cancel();
        const mx=Z.left+Z.width/2-L-9,my=-(Z.height*.62);
        b.animate([{transform:'translate('+dx+'px,0)'},{transform:'translate('+(dx+mx)/2+'px,'+(my-34)+'px) rotate(160deg)',offset:.55},{transform:'translate('+mx+'px,'+my+'px) rotate(300deg) scale(.6)'}],{duration:650,easing:'ease-out',fill:'forwards'}).onfinish=()=>{
          b.remove();add();if(n>=SPOTS.length)setTimeout(empty,1800)}};
    };
    setInterval(hop,1500);
  }
}
// The policies of the registry: policies/<name>.md on pages, written by the bot from policies/ of the registry.
const POLNAME={security:'Security',usage:'Usage',privacy:'Privacy'};
async function renderPolicy(n){
  const t=POLNAME[n]||n;document.title=t+' · '+TITLE;
  head.innerHTML='<div class="pkghead" style="padding-bottom:32px"><div class="crumbs"><a href="#home">Packages</a> / Policies</div><h1 style="font-family:Sora,sans-serif">'+esc(t)+'</h1></div>';
  view.innerHTML='<article class="readme" id="readme"><p class="empty">Loading&hellip;</p></article>';
  let text=null;try{const r=await fetch('policies/'+encodeURIComponent(n)+'.md');if(r.ok)text=await r.text()}catch(e){}
  if(location.hash!=='#policies/'+n)return;
  const a=document.getElementById('readme');
  if(text===null){a.innerHTML='<p class="empty">This registry has no '+esc(t.toLowerCase())+' policy.</p>';return}
  const [h,lib]=await Promise.all([hljsReady,mdReady]);HL=h;
  a.innerHTML=renderReadme(text.replace(/^(\s*<!--[\s\S]*?-->\s*)*#\s[^\n]*\n/,''),{},lib);
}
// How to publish, as the bot does it today (docs/publish.md in full): the name, register once, a tag per version, a
// version request, and what to do after a refusal.
function renderPublish(){
  document.title='Publish · '+TITLE;
  const R=CFG.registry||{};let host='<host>';try{host=new URL(R.repository).hostname}catch(e){}
  const guide=R.repository?R.repository.replace(/\/$/,'')+(/github\.com$/.test(host)?'/blob/main/':'/src/branch/main/')+'docs/publish.md':'';
  const issue=t=>R.issues?'<a href="'+esc(safe(R.issues))+'?title='+encodeURIComponent(t)+'" target="_blank" rel="noopener">'+esc(R.path||'the registry')+'</a>':esc(R.path||'the registry');
  const pre=t=>'<pre><code>'+esc(t)+'</code></pre>';
  head.innerHTML='<div class="pkghead" style="padding-bottom:32px"><div class="crumbs"><a href="#home">Packages</a> / Publish</div><h1 style="font-family:Sora,sans-serif">Publish a package</h1><p>The code stays in your repository; the registry keeps a zip of each version and its data.</p></div>';
  view.innerHTML='<div class="cols"><section class="readme"><ol class="steps">'
    +'<li><strong>The name.</strong> <code>'+esc(host)+'/&lt;account&gt;/&lt;package&gt;</code> for your account on '+esc(host)+', or <code>&lt;domain&gt;/&lt;package&gt;</code> for a domain you prove: the naming rules are next to these steps.</li>'
    +'<li><strong>Register it, once.</strong> Open an issue titled <code>register &lt;name&gt;</code> on '+issue('register ')+', with two lines:'+pre('repository: https://'+host+'/<account>/<repository>\ndirectory: packages/db')+'<code>repository</code> is the address of the repository as '+esc(host)+' shows it; <code>directory</code> is the folder of the package, empty for the whole repository. Open it as the owner of the repository, or as a member of a team that writes to it.</li>'
    +'<li><strong>Tag each version.</strong> A version is a tag <code>v1.2.0</code>, or <code>packages/db/v1.2.0</code> with a directory, and <code>version</code> in <code>'+esc(MF())+'</code> says the same.</li>'
    +'<li><strong>The bot reads it.</strong> It reads new tags every 30 minutes; for now, open an issue titled <code>version &lt;name&gt;</code> on '+issue('version ')+', with an empty body. It answers on the issue: published, or refused with the reason.</li>'
    +'<li><strong>After a refusal.</strong> Fix it, then move the tag (allowed while that version is not published) or make a new one, and open a new <code>version &lt;name&gt;</code> issue: the bot does not read comments.</li>'
    +'</ol><p class="hint2">'+(LANG()==='Maola'?'Later, a command, <code>maola publish</code>, will do the checks and open the issue for you.':'')+(guide?' The whole guide: <a href="'+esc(safe(guide))+'" target="_blank" rel="noopener">docs/publish.md</a>.':'')+'</p></section>'
    +'<aside class="side"><div class="box"><h2>Naming rules</h2><dl>'
    +'<dt>account</dt><dd><code>'+esc(host)+'/mario/db</code>: the account in lower case, of a-z, 0-9, <code>.</code> and <code>-</code></dd>'
    +'<dt>domain</dt><dd><code>acme.example/db</code>: a domain of a-z, 0-9, <code>.</code> and <code>-</code>, proven by the registry, by <code>/.well-known/maola</code> or by the TXT record <code>_maola.&lt;domain&gt;</code></dd>'
    +(R.official?'<dt>official</dt><dd><code>'+esc(R.official)+'db</code>: only the owners of the registry</dd>':'')
    +'<dt>parts</dt><dd>after the account or the domain, one or more parts of a-z, 0-9 and <code>_</code>, split by <code>/</code>; the last need not be the name of the repository</dd>'
    +'<dt>never</dt><dd><code>local/...</code>, capitals, a name that is the start of another one</dd></dl></div></aside></div>';
}
async function load(name){
  if(cache[name])return cache[name];
  const r=await fetch('index/'+name.split('/').map(encodeURIComponent).join('/')+'.json');
  if(!r.ok)throw new Error(r.status);
  return cache[name]=await r.json();
}
const I=(d,extra)=>'<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"'+(extra||'')+'>'+d+'</svg>';
const IC={
  date:I('<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>'),
  maola:'<svg viewBox="14 6 172 234" width="20" height="20" aria-hidden="true"><path d="M100 62 C150 56 186 86 178 132 C170 182 125 216 100 234 C75 216 30 182 22 132 C14 86 50 56 100 62 Z" fill="#D7263D"/><path d="M43 75 C43 59 50 53 64 53 L82 53 C94 53 100 45 100 20 C100 45 106 53 118 53 L136 53 C150 53 157 59 157 75" fill="none" stroke="#2E7D4F" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  license:I('<path d="M12 3v18M7 21h10M4 7h16M6 7l-3 7a3.5 3.5 0 0 0 6 0zM18 7l-3 7a3.5 3.5 0 0 0 6 0z"/>'),
  tag:I('<path d="M3 12V4h8l9.5 9.5-8 8z"/><circle cx="7.5" cy="8.5" r="1.4"/>'),
  commit:I('<circle cx="12" cy="12" r="3.5"/><path d="M3 12h5.5M15.5 12H21"/>'),
  target:I('<rect x="6" y="6" width="12" height="12" rx="1.5"/><path d="M9 6V3M15 6V3M9 21v-3M15 21v-3M6 9H3M6 15H3M21 9h-3M21 15h-3"/>'),
  hash:I('<path d="M9 3 7 21M17 3l-2 18M4 8.5h17M3 15.5h17"/>'),
  git:'<svg viewBox="0 0 16 16" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>',
  company:I('<path d="M4 21V5.5A1.5 1.5 0 0 1 5.5 4h7A1.5 1.5 0 0 1 14 5.5V21M14 10h4.5A1.5 1.5 0 0 1 20 11.5V21M3 21h18M7.5 8h3M7.5 12h3M7.5 16h3"/>'),
  person:I('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
  code:I('<path d="M8 6l-6 6 6 6M16 6l6 6-6 6"/>'),
  repo:I('<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5zM5 19.5A1.5 1.5 0 0 0 6.5 21H19"/>'),
};
function ago(d){const [y,m,g]=d.split('-').map(Number);const n=Math.round((Date.now()-new Date(y,m-1,g))/864e5);
  return n<=0?'today':n===1?'yesterday':n<45?n+' days ago':n<540?Math.round(n/30)+' months ago':Math.round(n/365)+' years ago'}
function meta(d,v){
  const r=(ic,html,title)=>'<li'+(title?' title="'+esc(title)+'"':'')+'>'+ic+'<span>'+html+'</span></li>';
  return '<div class="box"><h2>Metadata</h2><ul class="meta">'
    +r(IC.date,esc(ago(v.date)),fmtDate(v.date))
    +(HAS('maola_version')&&v.maola_version?r(LANG()==='Maola'?IC.maola:IC.code,esc(LANG())+' &ge; '+esc(v.maola_version),'The oldest '+LANG()+' that builds this version'):'')
    +(d.company&&d.company.name?r(IC.company,d.company.url?'<a href="'+esc(safe(d.company.url))+'" target="_blank" rel="nofollow noopener">'+esc(d.company.name)+'</a>':esc(d.company.name),'Company'):'')
    +((d.authors||[]).length?r(IC.person,esc(d.authors.join(', ')),'Authors'):'')
    +r(IC.license,esc(d.license).replace(/ (OR|AND) /g,' <small>$1</small> '),'License')
    +(HAS('targets')?r(IC.target,(v.targets||[]).length?esc(v.targets.join(', ')):'All targets','The targets its '+MF()+' names; every target when it names none'):'')
    +r(IC.tag,'<span class="mono">'+esc(v.tag)+'</span>','Git tag')
    +r(IC.commit,'<span class="mono">'+esc(v.commit.slice(0,12))+'</span>','Commit '+v.commit)
    +r(IC.hash,'<span class="mono">'+esc(v.hash.slice(0,19))+'&hellip;</span>',v.hash)
    +'</ul></div>';
}
function owners(d){
  if(!d.owners||!d.owners.length)return '';
  return '<div class="box"><h2>Owners</h2><ul class="owners">'+d.owners.map(o=>'<li><a href="'+esc(safe(o.url))+'" target="_blank" rel="nofollow noopener">'+(o.avatar?'<img src="'+esc(o.avatar)+'" alt="" width="32" height="32" loading="lazy">':'<span class="av">'+esc(o.login.slice(0,1).toUpperCase())+'</span>')+'<span>'+esc(o.login)+'</span></a></li>').join('')+'</ul></div>';
}
function cmpv(a,b){const x=a.split('.').map(Number),y=b.split('.').map(Number);for(let i=0;i<3;i++)if(x[i]!==y[i])return x[i]-y[i];return 0}
function covers(dep,ver){
  if(!dep)return false;
  const r=dep.versions.trim();
  if(r==='*')return true;
  const m=/^(<=?)\s*(\d+\.\d+\.\d+)$/.exec(r);
  return !!m&&(m[1]==='<'?cmpv(ver,m[2])<0:cmpv(ver,m[2])<=0);
}
const REASON={legacy:'This package is no longer maintained',bug:'These versions have a critical bug',other:'This package is deprecated'};
function banner(d,v){
  const dep=d.deprecated;
  if(!covers(dep,v.version))return '';
  return '<div class="depr" role="note"><b>'+esc(REASON[dep.reason]||REASON.other)+(dep.versions==='*'?'':' ('+esc(dep.versions)+')')+'.</b> '+esc(dep.message)
    +(dep.use?' <span>Use instead: <a href="#'+idOf(dep.use)+'">'+nameHtml(dep.use)+'</a></span>':'')+'</div>';
}
function size(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':Math.max(1,Math.round(n/1024))+' KB'}
function zip(v){
  const a=v.archive;if(!a||!a.url)return '';
  return '<p class="hint2 zip"><a href="'+esc(safe(a.url))+'" target="_blank" rel="nofollow noopener">Download '+esc(v.version)+'.zip</a> &middot; '+size(a.size)+'<br><span class="mono" title="sha256 of the zip">sha256 '+esc(a.sha256.slice(0,16))+'&hellip;</span></p>';
}
// What a project gets from the package besides its code (pacchetti.md, the three roles): the lines to write for a
// tool and a source generator; an analyzer runs by itself when the package is a dependency of the root (analizzatori.md).
function gives(d,v){
  const tools=v.tools||[],gens=v.source_generators||[],an=v.analyzers||[];
  if(!tools.length&&!gens.length&&!an.length)return '';
  const line=t=>'<div class="install"><code>'+esc(t)+'</code><button type="button" class="copy" aria-label="Copy" title="Copy" data-c="'+esc(t)+'">'+CPY+'</button></div>';
  const kebab=t=>t.replace(/(?!^)([A-Z])/g,'-$1').toLowerCase();
  return '<div class="box gives"><h2>Extends your project</h2>'
    +(tools.length?'<h3>Tools</h3><p class="hint2">Commands of <code>maola</code>, in <code>[tools]</code>:</p>'+tools.map(t=>line(t.command+' = { package = "'+d.name+'", type = "'+t.type+'" }')).join(''):'')
    +(gens.length?'<h3>Source generators</h3><p class="hint2">In <code>[source-generators]</code>:</p>'+gens.map(g=>line(kebab(g)+' = { by = "'+d.name+'", type = "'+g+'" }')).join(''):'')
    +(an.length?'<h3>Analyzers</h3><p class="hint2">'+an.map(a=>'<code>'+esc(a)+'</code>').join(', ')+(an.length>1?' run':' runs')+' in every build of a project that has this package in <code>[dependencies]</code> or <code>[dev-dependencies]</code>, not through another package. <code>analyzers = false</code> on that line turns '+(an.length>1?'them':'it')+' off, <code>[suppress]</code> one rule.</p>':'')
    +'</div>';
}
function side2(d,v){
  const all_=d.versions.reduce((a,x)=>a+(x.downloads||0),0);
  const days=Math.max(1,(Date.now()-new Date(d.versions[0].date))/864e5);
  return '<div class="box"><h2>Downloads</h2><dl><dt>All time</dt><dd class="mono">'+all_.toLocaleString('en-US')+'</dd><dt>This version</dt><dd class="mono">'+(v.downloads||0).toLocaleString('en-US')+'</dd>'+(days>=7?'<dt>Per day</dt><dd class="mono">'+Math.round(all_/days).toLocaleString('en-US')+'</dd>':'')+'</dl></div>'
    +((CFG.registry||{}).issues?'<p class="rep"><a href="'+esc(safe(CFG.registry.issues))+'?title='+encodeURIComponent('Report '+d.name)+'" target="_blank" rel="nofollow noopener">Report this package</a></p>':'');
}
// The repository under the description, in full width: owner/name and the folder of the package, the host in the
// title; the folder links to the code at the commit of the version.
function repoLine(d,v){
  let host='',path=d.repository;try{const u=new URL(d.repository);host=u.host;path=u.pathname.replace(/^\/|\.git$|\/$/g,'')}catch(e){}
  const dir=d.directory?' <span class="sep">/</span> '+(v.readme_page?'<a href="'+esc(safe(v.readme_page))+'" target="_blank" rel="nofollow noopener">'+esc(d.directory)+'</a>':esc(d.directory)):'';
  const links=[['homepage','Homepage'],['documentation','Documentation'],['issues','Issues']].filter(([k])=>d[k]).map(([k,t])=>' <span class="sep">&middot;</span> <a href="'+esc(safe(d[k]))+'" target="_blank" rel="nofollow noopener">'+t+'</a>').join('');
  return '<p class="repo">'+(host==='github.com'?IC.git:IC.repo)+'<a href="'+esc(safe(d.repository))+'" title="'+esc(d.repository)+'" target="_blank" rel="nofollow noopener">'+esc(path)+'</a>'+dir+links+'</p>';
}
// [use] of zerla.toml, in config.json: the commands that add a package, their placeholders filled in one pass with the
// name, the version shown (the latest unless another is chosen), the site and the name of the registry.
function useCommands(name,version){
  const cs=Array.isArray((CFG.use||{}).commands)?CFG.use.commands:[];
  const val={name:name,version:version,pages:(CFG.registry||{}).pages||'',registry:CFG.name||''};
  return cs.filter(c=>c&&typeof c.label==='string'&&typeof c.run==='string').map(c=>({label:c.label,run:c.run.replace(/\{(name|version|pages|registry)\}/g,(m,k)=>String(val[k]))}));
}
async function renderPkg(p,tab,vid){
  document.title=p.name+' &middot; '+TITLE;
  head.innerHTML='<div class="pkghead"><div class="crumbs"><a href="#home">Packages</a> / '+esc(p.name.split('/')[0])+'</div><h1>'+nameHtml(p.name)+'<span class="ver">'+esc(p.version)+'</span></h1><p>'+esc(p.description)+'</p></div>';
  view.innerHTML='<p class="empty">Loading <code>index/'+esc(p.name)+'.json</code>&hellip;</p>';
  let d;try{d=await load(p.name)}catch(e){view.innerHTML='<p class="empty">The package file cannot be read ('+esc(e.message)+').</p>';return}
  if(location.hash!=='#'+idOf(p.name)+(vid?'--'+vid:''))return;
  // A name registered with no version yet: not in the search, its page says so, with its repository and owner.
  if(!(d.versions||[]).length){
    head.querySelector('.ver').outerHTML='<span class="vtag">registered, no version yet</span>';
    head.querySelector('.pkghead').insertAdjacentHTML('beforeend',repoLine(d,{}));
    const t=(d.directory?d.directory+'/':'')+'v1.0.0';
    view.innerHTML='<div class="cols"><section><p class="empty">'+nameHtml(d.name)+' is registered: no version is published yet. A version is a tag of its repository, <code>'+esc(t)+'</code>, with the same version in its <code>'+esc(MF())+'</code>.</p></section><aside class="side">'+owners(d)+'</aside></div>';
    return;
  }
  const vs=[...d.versions].reverse(),latest=vs.find(v=>!v.yanked)||vs[0],cur=(vid&&vs.find(v=>vidOf(v.version)===vid))||latest;
  const sel=head.querySelector('.ver');sel.outerHTML='<select class="ver" id="vsel" aria-label="Version">'+vs.map(v=>'<option value="'+vidOf(v.version)+'"'+(v===cur?' selected':'')+'>'+esc(v.version)+'</option>').join('')+'</select>'+(cur===latest?'<span class="vtag">latest</span>':'<a class="vtag '+(cur.yanked?'no':'old')+'" href="#'+idOf(p.name)+'">'+(cur.yanked?'yanked &middot; ':'')+'latest is '+esc(latest.version)+' &rarr;</a>');
  head.querySelector('#vsel').addEventListener('change',e=>{const v=vs.find(x=>vidOf(x.version)===e.target.value);location.hash=idOf(p.name)+(v===latest?'':'--'+e.target.value)});
  const tabs=[['readme','Readme',null],['versions','Versions',vs.length],['deps','Dependencies',d.dependencies.length+d.c_dependencies.length],['used','Used by',d.used_by.length]];
  head.querySelector('.pkghead').insertAdjacentHTML('beforeend',repoLine(d,cur)+'<div class="kw">'+kwOf(d).map(k=>'<button type="button" class="chip" data-k="'+esc(k)+'">'+esc(k)+'</button>').join('')+'</div><div class="tabs" role="tablist">'+tabs.map(([k,t,n])=>'<button type="button" role="tab" id="tab-'+k+'" aria-selected="'+(k===tab)+'" data-t="'+k+'">'+esc(t)+(n===null?'':'<span class="cnt">'+n+'</span>')+'</button>').join('')+'</div>');
  head.querySelector('.tabs').insertAdjacentHTML('beforebegin',banner(d,cur));
  head.querySelectorAll('[data-t]').forEach(b=>b.addEventListener('click',()=>renderPkg(p,b.dataset.t,vid)));
  head.querySelectorAll('[data-k]').forEach(b=>b.addEventListener('click',()=>{query=b.dataset.k;location.hash='home'}));
  let body;
  if(tab==='readme')body='<article class="readme" id="readme"><p class="empty">Loading the README of '+esc(cur.version)+'&hellip;</p></article>'+(cur.readme_page?'<p class="src"><a href="'+esc(safe(cur.readme_page))+'" target="_blank" rel="nofollow noopener">README at '+esc(cur.version)+' in the repository</a></p>':'')+'<section class="dl" id="dlchart"></section>';
  else if(tab==='versions'){const ny=vs.filter(v=>v.yanked).length,ck=vs.some(v=>v.check),lv=HAS('maola_version');
    body=(ny?'<label class="filt"><input type="checkbox" id="showy"> Show yanked versions ('+ny+')</label>':'')+'<div class="scroll"><table class="tbl" id="vt"><thead><tr><th>Version</th><th>Date</th><th class="r">Downloads</th>'+(lv?'<th class="r">'+esc(LANG())+'</th>':'')+(ck?'<th class="r">Check</th>':'')+'<th class="r">Zip</th></tr></thead><tbody>'+vs.map(v=>'<tr class="'+(v.yanked?'yank':'')+(v===cur?' curv':'')+'"><td class="mono"><a href="#'+idOf(p.name)+(v===latest?'':'--'+vidOf(v.version))+'" title="tag '+esc(v.tag)+'">'+esc(v.version)+'</a>'+(v===cur?' <span class="tag shown">shown</span>':'')+(v===latest?' <span class="tag latest">latest</span>':'')+(v.yanked?' <span class="tag no">yanked</span>':'')+(covers(d.deprecated,v.version)?' <span class="tag warn" title="'+esc(d.deprecated.message)+'">deprecated</span>':'')+'</td><td style="white-space:nowrap">'+esc(fmtDate(v.date))+'</td><td class="r mono">'+(v.downloads||0).toLocaleString('en-US')+'</td>'+(lv?'<td class="r mono">'+(v.maola_version?'&ge; '+esc(v.maola_version):'-')+'</td>':'')+(ck?'<td class="r '+(v.check==='passed'?'ok':'no')+'">'+(v.check==='passed'?'passed':'failed')+'</td>':'')+'<td class="r">'+(v.archive&&v.archive.url?'<a href="'+esc(safe(v.archive.url))+'" target="_blank" rel="nofollow noopener" title="'+esc(v.version)+'.zip">'+size(v.archive.size)+'</a>':'-')+'</td></tr>').join('')+'</tbody></table></div>';}
  else if(tab==='deps')body=(d.dependencies.length?'<h2>Packages</h2><ul class="list">'+d.dependencies.map(x=>{const t=all.find(a=>a.name===x.name);return '<li><a href="#'+idOf(x.name)+'"><span class="pn">'+nameHtml(x.name)+'</span><span class="pv">&ge; '+esc(x.req)+'</span>'+(t?'<span class="pd">'+esc(t.description)+'</span>':'')+'</a></li>'}).join('')+'</ul>':'<p class="empty">No dependencies on other packages.</p>')+((d.dev_dependencies||[]).length?'<h2 style="margin-top:28px">Development</h2><p class="hint2">Only for the tests and the dev-tools of the package: they never reach your project.</p><ul class="list">'+d.dev_dependencies.map(x=>{const t=all.find(a=>a.name===x.name);return '<li><a href="#'+idOf(x.name)+'"><span class="pn">'+nameHtml(x.name)+'</span><span class="pv">'+(x.req?'&ge; '+esc(x.req):'')+'</span>'+(t?'<span class="pd">'+esc(t.description)+'</span>':'')+'</a></li>'}).join('')+'</ul>':'')+(d.c_dependencies.length?'<h2 style="margin-top:28px">C libraries</h2><div class="scroll"><table class="tbl"><thead><tr><th>Library</th><th>Version</th><th>License</th></tr></thead><tbody>'+d.c_dependencies.map(c=>'<tr><td class="mono">'+esc(c.name)+'</td><td class="mono">'+esc(c.version)+'</td><td>'+esc(c.license)+'</td></tr>').join('')+'</tbody></table></div>':'');
  else body=d.used_by.length?'<ul class="list">'+d.used_by.map(n=>all.find(a=>a.name===n)).filter(Boolean).sort((a,b)=>b.downloads-a.downloads).map(row).join('')+'</ul>':'<p class="empty">No package in the registry uses it yet.</p>';
  const cmds=useCommands(d.name,cur.version),line='"'+d.name+'" = "'+cur.version+'"';
  view.innerHTML='<div class="cols"><section>'+body+'</section><aside class="side"><div class="box"><h2>Install</h2>'+(cmds.length?'<p class="hint2">Run '+(cmds.length>1?'one of these commands':'this command')+' in the folder of your project:</p>'+cmds.map(c=>(cmds.length>1?'<p class="hint2">'+esc(c.label)+'</p>':'')+'<div class="install"><code>'+esc(c.run)+'</code><button type="button" class="copy" aria-label="Copy" title="Copy" data-c="'+esc(c.run)+'">'+CPY+'</button></div>').join(''):'')+(MF()==='maola.toml'?'<p class="hint2">'+(cmds.length?'Or add':'Add')+' this line to <code>[dependencies]</code> in <code>maola.toml</code>:</p><div class="install"><code>'+esc(line)+'</code><button type="button" class="copy" aria-label="Copy" title="Copy" data-c="'+esc(line)+'">'+CPY+'</button></div>':'')+zip(cur)+'</div>'+gives(d,cur)+meta(d,cur)+owners(d)+side2(d,cur)+'</aside></div>';
  if(tab==='readme'){showReadme(d,cur);showChart(d)}
  const sy=document.getElementById('showy'),vt=document.getElementById('vt');
  if(sy){vt.classList.add('hidey');sy.addEventListener('change',()=>vt.classList.toggle('hidey',!sy.checked))}
  view.querySelectorAll('[data-c]').forEach(b=>b.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(b.dataset.c);b.innerHTML=OKI;b.classList.add('done');b.title='Copied'}catch(e){b.title='Select it and copy'}clearTimeout(b._t);b._t=setTimeout(()=>{b.innerHTML=CPY;b.classList.remove('done');b.title='Copy'},1500)}));
}
function route(){
  const h=location.hash.slice(1);window.scrollTo(0,0);
  if(h==='publish')return renderPublish();
  if(h.startsWith('policies/'))return renderPolicy(h.slice(9));
  if(byId[h])return renderPkg(byId[h],'readme');
  const k=h.indexOf('--');if(k>0&&byId[h.slice(0,k)])return renderPkg(byId[h.slice(0,k)],'readme',h.slice(k+2));
  renderHome();
}
fetch('config.json').then(r=>r.ok?r.json():{}).catch(()=>({})).then(c=>{CFG=c;applyConfig();return fetch('search.json')}).then(r=>r.json()).then(s=>{
  all=Array.isArray(s.packages)?s.packages:[];all.forEach(p=>byId[idOf(p.name)]=p);
  // The names registered with no version yet: a page each, never a result of the search.
  (Array.isArray(s.registered)?s.registered:[]).forEach(n=>{if(!byId[idOf(n)])byId[idOf(n)]={name:String(n),version:'',description:''}});
  route();
  window.addEventListener('hashchange',route);
}).catch(e=>{view.innerHTML='<p class="empty">search.json cannot be read ('+esc(e.message)+').</p>'});
}
