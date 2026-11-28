"""Build the drummer *correction* page: a step-sequencer view of a few bars per passage.

The drummer listens to a bar, sees what the computer heard (pre-filled cells), and fixes it. His verified bars
become an exhaustive human truth on real mixes (the missing piece for measuring false positives).

Inputs (prediction-side only, no manual reference):
  - COUPS-CONTESTES.json from the phase 8 research folder (candidate hits per source, grouped in time),
  - the Beat This grid.json of the shared F1/M02 grid (bar start times),
  - original audio (songs) or the 10 s review clips (electronic cases), plus the Demucs drums stem if present.
Pre-fill rule (fixed here, before any answer): a candidate is pre-filled if at least two independent model families
(ADTOF-based, YourMT3+, Dettato, STRUM, MuScriptor) detected it. Source names are never shown on the page.
Outputs under --out: paquet/correction-batteur.html, PRIVE-candidats.json (bar/candidate map), build-report.json.
"""
import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FFMPEG = ROOT / 'work/linux-runtime/tools/ffmpeg'
FAMILIES = {'ADTOF': ['C00', 'D01', 'D02', 'ACT'], 'YOURMT3': ['M02'], 'DETTATO': ['DT01'], 'STRUM': ['ST01'], 'MUSCRIPTOR': ['C10']}
LANES = {'kick': 'GC', 'snare': 'CC', 'hi-hat': 'CH', 'cymbals': 'CY', 'toms': 'TO'}

# passage id -> (case, window start, window end, title, theme, original audio relative path or None)
PASSAGES = [
    ('P01', 'md', 80, 90, 'Deluxe Michael · 1 min 20', 'Groupes de grosse caisse : y en a-t-il en trop ?', 'data/raw/audio/piece_01.mp3'),
    ('P02', 'ps', 210, 220, 'Perfect Strangers · 3 min 30', 'Caisse claire, charleston et cymbales', 'data/raw/audio/desktop-2026-10-17/Deep Purple - Perfect Strangers.mp3'),
    ('P03', 'ps', 50, 60, 'Perfect Strangers · 0 min 50', 'Caisse claire, charleston et cymbales', 'data/raw/audio/desktop-2026-10-17/Deep Purple - Perfect Strangers.mp3'),
    ('P04', 'heathens', 160, 170, 'Heathens · 2 min 40', 'Passage jugé injouable : que se passe-t-il vraiment ?', 'data/raw/audio/gmail-2026-10-10/twenty-one-pilots-heathens drums.MP3'),
    ('P05', 'md', 150, 160, 'Deluxe Michael · 2 min 30', 'Grosse caisse et caisse claire', 'data/raw/audio/piece_01.mp3'),
    ('P06', 'crazy', 120, 130, 'Crazy · 2 min', 'Grosse caisse, caisse claire et cymbales', 'data/raw/audio/gmail-2026-10-10/Simple Plan - Crazy.mp3'),
    ('P07', 'newtest_04', 20, 30, 'Batterie électronique jazz · extrait', 'Breaks, toms et cymbales', None),
    ('P08', 'newtest_05', 20, 30, 'Batterie électronique rock · extrait', 'Breaks, toms et cymbales', None),
]

CSS = """
:root{--fg:#1d1d1f;--mut:#5f6368;--bg:#f4f4ef;--card:#fff;--line:#dcdcd4;--acc:#1b5e9e;--accbg:#e8f0f8;--ok:#1f7a3a;--add:#2e9e55;--rem:#c0392b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:18px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:20;background:#fff;border-bottom:1px solid var(--line)}
.hrow{max-width:1000px;margin:0 auto;padding:8px 16px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
#dots{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
#dots button{all:unset;cursor:pointer;width:30px;height:30px;border-radius:50%;border:2px solid var(--line);text-align:center;font-size:14px;line-height:26px;color:var(--mut);background:#fff}
#dots button.done{background:var(--ok);border-color:var(--ok);color:#fff}#dots button.cur{border-color:var(--acc);box-shadow:0 0 0 2px var(--accbg);font-weight:700}
#track{height:4px;background:var(--line)}#fill{height:4px;background:var(--acc);width:0;transition:width .25s}
main{max-width:1000px;margin:0 auto;padding:16px 16px 110px}
h1{font-size:30px;margin:.3em 0}h2{font-size:24px;margin:.15em 0 .2em}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px;margin:14px 0}
.mut{color:var(--mut);font-size:16px}.tag{display:inline-block;background:var(--accbg);color:var(--acc);border-radius:99px;padding:2px 12px;font-size:15px}
.bar h3{margin:0 0 6px;font-size:19px}.ctl{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:6px 0}
button{font:inherit;padding:9px 16px;border-radius:10px;border:1px solid var(--acc);background:var(--acc);color:#fff;cursor:pointer}button.sec{background:#fff;color:var(--acc)}button:disabled{opacity:.5}
.grid{overflow-x:auto;padding-bottom:4px}.row{display:flex;align-items:center;min-width:560px}
.lab{width:112px;flex:none;font-size:15px;font-weight:600;padding-right:6px}
.cell{flex:1;min-width:26px;height:34px;margin:2px 1px;border-radius:6px;border:1px solid var(--line);background:#fff;cursor:pointer;position:relative;padding:0}
.cell.b{border-left:3px solid #9aa}.cell.p{background:var(--acc);border-color:var(--acc)}.cell.a{background:var(--add);border-color:var(--add)}
.cell.r{background:#fff;border:2px solid var(--rem)}.cell.r::after{content:"✕";color:var(--rem);position:absolute;inset:0;font-size:18px;line-height:30px}
.cell.now{box-shadow:0 0 0 3px #f2b73b}.rowhead .cell{border:0;background:none;height:22px;font-size:13px;color:var(--mut);cursor:default;text-align:center;line-height:22px}
.unsure{font-size:13px;color:var(--mut);margin-left:6px;white-space:nowrap}
.legend span{display:inline-flex;align-items:center;gap:6px;margin-right:14px;font-size:15px}.sw{width:18px;height:18px;border-radius:5px;display:inline-block;border:1px solid var(--line)}
textarea,input.txt{font:inherit;padding:9px;border:1px solid var(--line);border-radius:10px;width:100%}textarea{min-height:60px}input.txt{max-width:300px}
nav{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);z-index:20}nav .hrow{justify-content:space-between}nav button{min-width:130px}
label.o{display:inline-flex;align-items:center;gap:6px;margin-right:12px;font-size:16px}input[type=checkbox],input[type=radio]{width:19px;height:19px}
.done-t{color:var(--ok);font-weight:600}pre{white-space:pre-wrap;background:#f3f3ee;padding:12px;border-radius:10px;font-size:14px}
@media(max-width:600px){body{font-size:17px}.lab{width:78px;font-size:13px}.cell{min-width:22px}}
"""

JS = r"""
const KEY='correction-batteur-20261121';const D=JSON.parse(document.getElementById('data').textContent);
let S=JSON.parse(localStorage.getItem(KEY)||'{}');S.p=S.p||{};
const LANES=D.lanes;const screens=[...document.querySelectorAll('.screen')];let pos=0;
const $=(s,r=document)=>r.querySelector(s);const persist=()=>localStorage.setItem(KEY,JSON.stringify(S));
function bs(pid,n){S.p[pid]=S.p[pid]||{bars:{}};S.p[pid].bars[n]=S.p[pid].bars[n]||{mode:16,verified:false,unsure:{},ed:{16:{},12:{}}};return S.p[pid].bars[n]}
function prefill(bar,mode){const out={};LANES.forEach(l=>out[l.k]=new Set());
 bar.cands.forEach(([lane,t,pre])=>{if(!pre)return;const st=Math.round((t-bar.start)/(bar.end-bar.start)*mode);if(st>=0&&st<mode)out[lane].add(st)});return out}
function finalSteps(pid,bar){const b=bs(pid,bar.n),m=b.mode,pf=prefill(bar,m),res={};
 LANES.forEach(l=>{const s=new Set(pf[l.k]);const ed=(b.ed[m][l.k]||{});Object.keys(ed).forEach(k=>{ed[k]?s.add(+k):s.delete(+k)});res[l.k]=[...s].sort((a,b)=>a-b)});return {m,pf,res}}
function renderBar(pid,bar){const root=$('#bar-'+pid+'-'+bar.n+' .grid');const b=bs(pid,bar.n),m=b.mode,pf=prefill(bar,m);root.innerHTML='';
 const head=document.createElement('div');head.className='row rowhead';head.innerHTML='<div class="lab"></div>';
 for(let i=0;i<m;i++){const c=document.createElement('div');c.className='cell'+(i%(m/4)===0?' b':'');const per=m/4,k=i%per;
  c.textContent=k===0?(i/per+1):(m===16?(['','e','+','a'][k]):(['','+','a'][k]));head.appendChild(c)}root.appendChild(head);
 LANES.forEach(l=>{const row=document.createElement('div');row.className='row';const lab=document.createElement('div');lab.className='lab';lab.textContent=l.n;row.appendChild(lab);
  const ed=(b.ed[m][l.k]=b.ed[m][l.k]||{});
  for(let i=0;i<m;i++){const c=document.createElement('button');c.type='button';c.dataset.step=i;const on=pf[l.k].has(i);const ov=ed[i];const fin=ov===undefined?on:!!ov;
   c.className='cell'+(i%(m/4)===0?' b':'')+(fin&&on?' p':fin&&!on?' a':!fin&&on?' r':'');c.setAttribute('aria-label',l.n+' pas '+(i+1));
   c.onclick=()=>{const cur=ov===undefined?on:!!ov;const nv=!cur;if(nv===on)delete ed[i];else ed[i]=nv?1:0;persist();renderBar(pid,bar);refresh()};row.appendChild(c)}
  const u=document.createElement('label');u.className='unsure';u.innerHTML='<input type="checkbox"> incertain';const cb=$('input',u);cb.checked=!!b.unsure[l.k];cb.onchange=()=>{b.unsure[l.k]=cb.checked;persist()};row.appendChild(u);root.appendChild(row)});
 $('#bar-'+pid+'-'+bar.n+' .ver').checked=b.verified;$$('#bar-'+pid+'-'+bar.n+' input[name=m-'+pid+'-'+bar.n+']').forEach(r=>r.checked=(+r.value===m))}
function $$(s,r=document){return [...r.querySelectorAll(s)]}
let curAudio=null,curBar=null,raf=null;
function audioFor(pid){const src=($('input[name=src-'+pid+']:checked')||{}).value||'mix';return document.getElementById('au-'+pid+'-'+src)||document.getElementById('au-'+pid+'-mix')}
function stopAll(){$$('audio').forEach(a=>a.pause());cancelAnimationFrame(raf);$$('.cell.now').forEach(c=>c.classList.remove('now'))}
function playBar(pid,bar,rate){stopAll();const P=D.passages.find(p=>p.id===pid);const a=audioFor(pid);const loop=$('#loop-'+pid).checked;
 a.playbackRate=rate;a.currentTime=bar.start-P.span_start;curAudio=a;curBar=bar;a.play();
 const tick=()=>{const t=a.currentTime+P.span_start;const m=bs(pid,bar.n).mode;
  if(t>=bar.end-0.02){if(loop){a.currentTime=bar.start-P.span_start}else{a.pause();stopAll();return}}
  const st=Math.floor((t-bar.start)/(bar.end-bar.start)*m);$$('#bar-'+pid+'-'+bar.n+' .cell.now').forEach(c=>c.classList.remove('now'));
  $$('#bar-'+pid+'-'+bar.n+' .row:not(.rowhead)').forEach(r=>{const c=r.querySelectorAll('.cell')[st];if(c)c.classList.add('now')});raf=requestAnimationFrame(tick)};tick()}
function playAll(pid){stopAll();const P=D.passages.find(p=>p.id===pid);const a=audioFor(pid);a.playbackRate=1;a.currentTime=0;a.play()}
function build(){const host=document.getElementById('passages');
 D.passages.forEach((P,pi)=>{const sec=document.createElement('section');sec.className='screen passage';sec.id=P.id;sec.dataset.title=P.title;sec.hidden=true;
  sec.innerHTML='<span class="tag">'+P.theme+'</span><h2>'+P.title+'</h2><p class="mut">'+P.hint+'</p>'+
  '<div class="card"><div class="ctl"><button class="sec" onclick="playAll(\''+P.id+'\')">▶ Écouter tout l\'extrait</button><button class="sec" onclick="stopAll()">■ Stop</button>'+
  '<label class="o"><input type="checkbox" id="loop-'+P.id+'" checked> en boucle</label>'+
  '<span class="o">Son :</span><label class="o"><input type="radio" name="src-'+P.id+'" value="mix" checked> Morceau complet</label>'+(P.has_drums?'<label class="o"><input type="radio" name="src-'+P.id+'" value="drums"> Batterie isolée (peut contenir des défauts)</label>':'')+'</div>'+
  '<audio id="au-'+P.id+'-mix" preload="metadata" src="'+P.audio_mix+'"></audio>'+(P.has_drums?'<audio id="au-'+P.id+'-drums" preload="metadata" src="'+P.audio_drums+'"></audio>':'')+'</div>';
  P.bars.forEach((bar,i)=>{const d=document.createElement('div');d.className='card bar';d.id='bar-'+P.id+'-'+bar.n;
   d.innerHTML='<h3>Mesure '+(i+1)+' sur '+P.bars.length+'</h3><div class="ctl"><button onclick="playBar(\''+P.id+'\','+i+',1)">▶ Écouter cette mesure</button><button class="sec" onclick="playBar(\''+P.id+'\','+i+',0.6)">▶ Au ralenti</button>'+
   '<span class="o">Découpage :</span><label class="o"><input type="radio" name="m-'+P.id+'-'+bar.n+'" value="16"> droit (16)</label><label class="o"><input type="radio" name="m-'+P.id+'-'+bar.n+'" value="12"> ternaire (12)</label></div>'+
   '<div class="grid"></div><div class="ctl"><label class="o"><input type="checkbox" class="ver"> <b>J\'ai vérifié cette mesure</b></label></div>';
   d.querySelector('button').onclick=()=>playBar(P.id,bar,1);d.querySelectorAll('button')[1].onclick=()=>playBar(P.id,bar,0.6);
   d.querySelector('.ver').onchange=e=>{bs(P.id,bar.n).verified=e.target.checked;persist();refresh()};
   d.querySelectorAll('input[type=radio]').forEach(r=>r.onchange=()=>{bs(P.id,bar.n).mode=+r.value;persist();renderBar(P.id,bar)});
   sec.appendChild(d)});
  const c=document.createElement('div');c.className='card';c.innerHTML='<b>Un commentaire sur ce passage ? (facultatif)</b><textarea></textarea>';const ta=$('textarea',c);
  ta.value=(S.p[P.id]||{}).com||'';ta.oninput=()=>{S.p[P.id]=S.p[P.id]||{bars:{}};S.p[P.id].com=ta.value;persist()};sec.appendChild(c);host.appendChild(sec)});
 D.passages.forEach(P=>P.bars.forEach(b=>renderBar(P.id,b)));screens.length=0;$$('.screen').forEach(s=>screens.push(s))}
function nver(P){return P.bars.filter(b=>bs(P.id,b.n).verified).length}
function refresh(){const dots=$('#dots');dots.innerHTML='';const ps=D.passages;
 ps.forEach((P,i)=>{const b=document.createElement('button');b.textContent=i+1;b.title=P.title;b.className=(nver(P)===P.bars.length?'done ':'')+(screens[pos]&&screens[pos].id===P.id?'cur':'');b.onclick=()=>show(screens.indexOf($('#'+P.id)));dots.appendChild(b)});
 const total=ps.reduce((a,P)=>a+P.bars.length,0),done=ps.reduce((a,P)=>a+nver(P),0);
 $('#where').textContent=pos===0?'Bienvenue':pos===screens.length-1?'Pour finir':'Extrait '+pos+' sur '+ps.length+' · '+done+'/'+total+' mesures vérifiées';
 $('#fill').style.width=(done/total*100)+'%';$('#prev').hidden=pos===0;const nx=$('#next');nx.hidden=pos===screens.length-1;nx.textContent=pos===0?'Commencer →':pos===screens.length-2?'Terminer →':'Suivant →';
 const st=$('#status');if(st)st.innerHTML=ps.map((P,i)=>'<li>'+(nver(P)===P.bars.length?'✅ ':nver(P)?'🟡 ':'⬜ ')+(i+1)+'. '+P.title+' : '+nver(P)+'/'+P.bars.length+' mesures <button class="sec" onclick="show('+screens.indexOf($('#'+P.id))+')">'+(nver(P)?'Revoir':'Remplir')+'</button></li>').join('')}
function show(i){stopAll();pos=Math.max(0,Math.min(screens.length-1,i));screens.forEach((s,j)=>s.hidden=j!==pos);localStorage.setItem(KEY+'.pos',pos);refresh();window.scrollTo(0,0)}
function exportData(){const out={nom:S.nom||'',general:S.general||'',passages:{}};
 D.passages.forEach(P=>{out.passages[P.id]={commentaire:(S.p[P.id]||{}).com||'',mesures:P.bars.map(bar=>{const b=bs(P.id,bar.n),f=finalSteps(P.id,bar);const pf={};LANES.forEach(l=>pf[l.k]=[...f.pf[l.k]].sort((a,c)=>a-c));
  return {mesure:bar.n,debut_s:bar.start,fin_s:bar.end,decoupage:f.m,verifiee:b.verified,incertain:Object.keys(b.unsure).filter(k=>b.unsure[k]),coups:f.res,propose:pf}})}});return out}
function summary(){const L=['CORRECTION BATTEUR — '+(S.nom||'(sans nom)'),''];D.passages.forEach(P=>{L.push(P.title+' : '+nver(P)+'/'+P.bars.length+' mesures vérifiées')});if(S.general)L.push('','Remarque : '+S.general);return L.join('\n')}
function dl(n,t,ty){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:ty}));a.download=n;a.click()}
function exportJson(){dl('correction-batteur.json',JSON.stringify(exportData(),null,1),'application/json')}
async function copyTxt(){const t=JSON.stringify(exportData());try{await navigator.clipboard.writeText(t);alert('Copié. Colle-le dans un message.')}catch(e){const p=$('#sum');p.hidden=false;p.textContent=t;alert('Copie le texte affiché en bas de page.')}}
function reset(){if(confirm('Effacer toutes les corrections de cet appareil ?')){localStorage.removeItem(KEY);localStorage.removeItem(KEY+'.pos');S={p:{}};location.reload()}}
async function sendAnswers(){const b=$('#send'),m=$('#sent');b.disabled=true;m.textContent='Envoi en cours…';
 try{const r=await fetch('api/reponses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({answers:exportData(),text:summary()})});if(!r.ok)throw new Error(r.status);m.innerHTML='<span class="done-t">Corrections envoyées, merci !</span>'}catch(e){m.textContent="L'envoi a échoué. Utilise « Copier » puis colle dans un message."}b.disabled=false}
$('#prev').onclick=()=>show(pos-1);$('#next').onclick=()=>show(pos+1);
$$('[data-g]').forEach(e=>{e.value=S[e.dataset.g]||'';e.oninput=()=>{S[e.dataset.g]=e.value;persist()}});
if(location.protocol.startsWith('http'))$('#send').hidden=false;
build();pos=Math.min(+(localStorage.getItem(KEY+'.pos')||0),screens.length-1);show(pos);
"""

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Correction batterie</title><style>__CSS__</style></head><body>
<header><div class="hrow"><b id="where">Bienvenue</b><div id="dots"></div></div><div id="track"><div id="fill"></div></div></header>
<main>
<section class="screen" id="welcome"><h1>Correction batterie</h1>
<div class="card"><p>Merci ! Un ordinateur a écouté des morceaux et a essayé de noter la batterie. <b>Ton oreille est la référence</b> : on te demande de corriger ce qu'il a entendu, mesure par mesure, sur 8 petits extraits.</p>
<ol><li>Clique sur <b>« Écouter cette mesure »</b> (en boucle). Utilise <b>« Au ralenti »</b> si besoin, ou <b>« Batterie isolée »</b> pour mieux entendre.</li>
<li>Le tableau montre, pour chaque instrument, les temps où l'ordinateur pense qu'il y a un coup (cases <b>bleues</b>).</li>
<li><b>Corrige</b> : clique sur une case vide pour <b>ajouter</b> un coup manquant (vert), sur une case bleue pour <b>retirer</b> un coup en trop (rouge ✕).</li>
<li>Quand la mesure te semble juste, coche <b>« J'ai vérifié cette mesure »</b>. Les mesures non cochées ne comptent pas.</li>
<li>Pas sûr d'un instrument ? Coche <b>« incertain »</b> sur sa ligne. Mieux vaut le dire que deviner.</li></ol>
<p class="mut">Les temps sont arrondis à la double croche (16 par mesure) ; si le rythme est ternaire (swing), choisis <b>« ternaire (12) »</b> pour la mesure. Tes corrections restent sur cet appareil : tu peux t'arrêter et reprendre. Compte 30 à 45 minutes ; commence par les premiers extraits.</p>
<div class="legend"><span><i class="sw" style="background:var(--acc)"></i>proposé par l'ordinateur</span><span><i class="sw" style="background:var(--add)"></i>ajouté par toi</span><span><i class="sw" style="border:2px solid var(--rem)"></i>retiré par toi</span></div>
<p class="legend mut">Lignes : <b>GC</b> grosse caisse · <b>CC</b> caisse claire · <b>CH</b> charleston · <b>CY</b> cymbales (ride, crash) · <b>TO</b> toms</p>
<div style="margin-top:10px"><b>Ton prénom :</b><br><input class="txt" data-g="nom" autocomplete="given-name"></div></div></section>
<div id="passages"></div>
<section class="screen" id="end" hidden><h1>Pour finir</h1>
<div class="card"><b>Ton avancement</b><ul id="status" style="list-style:none;padding:0"></ul></div>
<div class="card"><div><b>Remarque générale (facultatif)</b><textarea data-g="general"></textarea></div>
<p>Clique sur <b>« Envoyer mes corrections »</b>. Si ce bouton est absent, utilise « Copier » et colle le texte dans un message. Tu peux renvoyer plusieurs fois : c'est la dernière version qui compte.</p>
<button id="send" onclick="sendAnswers()" hidden>Envoyer mes corrections</button><span id="sent" class="mut"></span><br>
<button class="sec" onclick="copyTxt()">Copier mes corrections</button> <button class="sec" onclick="exportJson()">Télécharger (fichier)</button> <button class="sec" onclick="reset()">Tout effacer</button><pre id="sum" hidden></pre></div></section>
</main><nav><div class="hrow"><button class="sec" id="prev">← Précédent</button><button id="next">Commencer →</button></div></nav>
<script id="data" type="application/json">__DATA__</script><script>__JS__</script></body></html>"""


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cut(src, start, dur, dest):
    subprocess.run([str(FFMPEG), '-y', '-loglevel', 'error', '-ss', f'{start:.3f}', '-t', f'{dur:.3f}', '-i', str(src), '-ac', '1', '-b:a', '112k', str(dest)], check=True)


def data_uri(path):
    return 'data:audio/mpeg;base64,' + base64.b64encode(Path(path).read_bytes()).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--contested', default=str(ROOT / 'work/research/zoomout-20261121/COUPS-CONTESTES.json'))
    ap.add_argument('--grid-root', default=str(ROOT / 'work/research/fidelity-20261107/outputs/F1'))
    ap.add_argument('--clips', default=str(ROOT / 'work/verification/quality-20261030/revue-batteur-20261031-v2'))
    ap.add_argument('--stems', default=str(ROOT / 'work/research/overnight-20261023/runs/C00'))
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    out = Path(args.out)
    build = out / '_build'
    (out / 'paquet').mkdir(parents=True, exist_ok=True)
    build.mkdir(parents=True, exist_ok=True)
    contested = json.loads(Path(args.contested).read_text())
    report = {'passages': {}, 'prefill_rule': '>=2 independent families among ' + ', '.join(FAMILIES), 'contested_sha256': sha(args.contested)}
    private, passages = {}, []
    for pid, case, w0, w1, title, theme, orig in PASSAGES:
        grid = json.loads((Path(args.grid_root) / case / 'grid.json').read_text())
        beats, sidx, nbeats = grid['beat_times_seconds'], grid['bar_start_beat_indices'], grid['bar_beats']
        starts = [beats[i - 1] if sidx[0] == 1 else beats[i] for i in sidx]  # grids differ: 1-based or 0-based beat indices
        ends = [starts[k + 1] if k + 1 < len(starts) else starts[k] + 4 * (beats[-1] - beats[-2]) for k in range(len(starts))]
        lo, hi = (w0 - 0.15, w1 + 0.15)
        bars = [(k + 1, starts[k], ends[k]) for k in range(len(starts)) if starts[k] >= lo and ends[k] <= hi and nbeats[k] == 4]
        if not bars:
            raise RuntimeError(f'aucune mesure entière dans la fenêtre de {pid}')
        span0, span1 = bars[0][1], bars[-1][2]
        notes = contested['passages'][pid]['notes']
        mix_path = build / f'{pid}-mix.mp3'
        if orig:
            cut(ROOT / orig, span0, span1 - span0, mix_path)
        else:
            clip = next(Path(args.clips).glob(f'{pid}-*.wav'))
            cut(clip, span0 - w0, span1 - span0, mix_path)
        stem = Path(args.stems) / case / 'separation/drums.wav'
        drums_path = build / f'{pid}-drums.mp3'
        has_drums = bool(orig) and stem.is_file()
        if has_drums:
            cut(stem, span0, span1 - span0, drums_path)
        pbars, counts = [], {}
        for n, a, b in bars:
            cands = []
            for x in notes:
                if a - 0.5 * (b - a) / 16 <= x['time_s'] < b - 0.5 * (b - a) / 16:
                    fams = {f for f, srcs in FAMILIES.items() if any(x['source_votes'].get(s, 0) for s in srcs)}
                    cands.append([LANES[x['family']], round(x['time_s'], 4), 1 if len(fams) >= 2 else 0])
            pbars.append({'n': n, 'start': round(a, 4), 'end': round(b, 4), 'cands': cands})
            counts[n] = {'candidates': len(cands), 'prefilled': sum(c[2] for c in cands)}
        passages.append({'id': pid, 'title': title, 'theme': theme, 'hint': '', 'span_start': round(span0, 4), 'bars': pbars, 'has_drums': has_drums,
                         'audio_mix': data_uri(mix_path), 'audio_drums': data_uri(drums_path) if has_drums else ''})
        private[pid] = {'case': case, 'window': [w0, w1], 'bars': [{'n': n, 'start': a, 'end': b} for n, a, b in bars]}
        report['passages'][pid] = {'bars': [n for n, _, _ in bars], 'has_drums_stem': has_drums, 'counts': counts, 'audio_source_used': orig or 'review clip'}
    hints = {'P01': 'Plusieurs profils proposent des groupes de deux grosses caisses très rapprochées : écoute si ce sont deux vrais coups.',
             'P04': 'Le passage a été jugé injouable dans toutes les versions : dis-nous ce qui ne va pas (mesure presque vide ? trop de notes ?) dans le commentaire.'}
    for p in passages:
        p['hint'] = hints.get(p['id'], 'Écoute chaque mesure puis corrige le tableau.')
    lanes = [{'k': 'GC', 'n': 'GC · grosse caisse'}, {'k': 'CC', 'n': 'CC · caisse claire'}, {'k': 'CH', 'n': 'CH · charleston'}, {'k': 'CY', 'n': 'CY · cymbales'}, {'k': 'TO', 'n': 'TO · toms'}]
    data = json.dumps({'lanes': lanes, 'passages': passages}, ensure_ascii=False).replace('</', '<\\/')
    page = PAGE.replace('__CSS__', CSS).replace('__JS__', JS).replace('__DATA__', data)
    html_path = out / 'paquet/correction-batteur.html'
    html_path.write_text(page, encoding='utf-8')
    (out / 'PRIVE-candidats.json').write_text(json.dumps(private, indent=1))
    report.update({'html_sha256': sha(html_path), 'html_bytes': html_path.stat().st_size,
                   'note': 'prediction-side only; no reference; pre-fill is independent-family support, source names never shown'})
    (out / 'build-report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps({'html': str(html_path), 'bytes': html_path.stat().st_size, 'bars': {p['id']: len(p['bars']) for p in passages}}))


if __name__ == '__main__':
    main()
