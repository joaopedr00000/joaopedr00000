'use strict';
const owner='joaopedr00000';
const apps=[
['plus-vita','VitaPlus','vita','Cloud gaming and streaming for PS Vita.'],
['VitaFlux','VitaFlux','vita','Fluxer community client for PS Vita.'],
['ThePurpleChat','ThePurpleChat','vita','Community chat client for PS Vita.'],
['TwitchonVita','Twitch on Vita','vita','Watch Twitch on your handheld.'],
['YouTubeOnVita-NoAds','YouTube on Vita','vita','Community YouTube client.'],
['VitaSpot-nosponsor','VitaSpot','vita','Music streaming community project.'],
['Ps-vita-ps2-emu','PS2 Emulator Lab','vita','Experimental emulation research.'],
['VitaRed','VitaRed','vita','PS Vita community project.'],
['green-vita-xconsole','Green Vita XConsole','dev','PS Vita diagnostics and development tools.'],
['libvitahevc','libvitahevc','dev','HEVC decoding research and reusable library.'],
['orbital-pulse-android','Orbital Pulse','android','Android application.']
];
const $=id=>document.getElementById(id), labels={vita:'PS Vita',android:'Android',dev:'Developer tools'};
let filter='all', releases=new Map(), failed=0;
function el(tag,txt,cls){const e=document.createElement(tag);if(txt)e.textContent=txt;if(cls)e.className=cls;return e}
function link(txt,url,cls){const a=el('a',txt,cls);a.href=url;return a}
function render(){const q=$('search').value.toLowerCase().trim();$('catalog').replaceChildren();for(const [repo,name,category,desc] of apps){if(filter!=='all'&&category!==filter||!(name+' '+repo+' '+desc).toLowerCase().includes(q))continue;
const base='https://github.com/'+owner+'/'+repo,c=el('article','','app');c.append(el('span',labels[category],'tag'),el('h3',name),el('p',desc));const data=releases.get(repo),v=el('div','','versions');if(Array.isArray(data)){const stable=data.find(r=>!r.prerelease),beta=data.find(r=>r.prerelease);for(const [r,label] of [[stable,'Stable'],[beta,'Experimental / beta']]){if(!r)continue;v.append(el('strong',label+' · '+r.tag_name));const assets=(r.assets||[]).filter(a=>/\.(vpk|apk|zip|7z|tar\.gz|suprx|skprx)$/i.test(a.name));for(const a of assets){const url=new URL(a.browser_download_url);if(url.origin==='https://github.com'&&url.pathname.toLowerCase().startsWith('/'+owner.toLowerCase()+'/'+repo.toLowerCase()+'/releases/download/'))v.append(link('↓ '+a.name,url.href));}v.append(link('Release notes / all files',base+'/releases/tag/'+encodeURIComponent(r.tag_name)));}if(!stable&&!beta)v.append(el('span','No published release found.'));}else v.append(el('span',data===null?'Release API unavailable — use GitHub.':'Checking release metadata…'));c.append(v);const row=el('div','','actions');row.append(link('All releases',base+'/releases','download'),link('Source',base),link('Issues',base+'/issues'));c.append(row);$('catalog').append(c)}if(!$('catalog').children.length)$('catalog').append(el('p','No matching apps.'))}
async function load(repo){try{let cached;try{cached=JSON.parse(sessionStorage.getItem('cd-release-'+repo)||'null')}catch{}if(cached&&Date.now()-cached.time<600000&&Array.isArray(cached.data)){releases.set(repo,cached.data);return}const r=await fetch('https://api.github.com/repos/'+owner+'/'+repo+'/releases?per_page=30',{signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error('HTTP '+r.status);const d=await r.json();if(!Array.isArray(d))throw Error('Bad response');releases.set(repo,d);try{sessionStorage.setItem('cd-release-'+repo,JSON.stringify({time:Date.now(),data:d}))}catch{}}catch{failed++;releases.set(repo,null)}finally{render()}}
$('search').addEventListener('input',render);document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));render()}));render();Promise.all(apps.map(a=>load(a[0]))).then(()=>{$('status').textContent=failed?'Some release metadata is unavailable. Direct GitHub links remain available.':'Release information loaded from GitHub. Beta builds may be unstable.'});
fetch('config.json',{cache:'no-store'}).then(r=>r.json()).then(c=>{if(!c.diagnosticsUrl)return;const u=new URL(c.diagnosticsUrl);if(u.protocol!=='https:')return;return fetch(new URL('/health',u),{signal:AbortSignal.timeout(5000)}).then(r=>{if(!r.ok)throw Error();$('diag-state').textContent='Private diagnostics service available for enrolled applications.';$('admin').href=new URL('/admin',u).href;$('admin').hidden=false})}).catch(()=>{});
