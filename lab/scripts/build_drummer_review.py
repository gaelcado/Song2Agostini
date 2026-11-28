"""Build a single-file, non-technical review page for the drummer (prediction outputs only).

Inputs: manifest of the existing review package (passages, audio clips, alternatives).
Outputs (under --out):
  paquet/revue-batteur.html        self-contained page: audio + isolated score excerpts + questions
  PRIVE-cle-versions.json          secret A/B/C -> profile mapping (do NOT send)
  build-report.json                hashes, excerpt integrity checks
No reference score, no weights, no external service. Original files are only read.
"""
import argparse
import base64
import hashlib
import html
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'lab/scripts'))
sys.path.insert(0, str(ROOT / 'src'))
import excerpt_score  # noqa: E402
from drum_lab.rendering import render  # noqa: E402

THEMES = {
    'P01': ('Rythme : droit ou swingué ?', "Écoute si ça « balance » (swing/triolets) ou si c'est droit. La partition doit refléter cette sensation sans être surchargée."),
    'P02': ('Rythme : droit ou swingué ?', "Écoute si ça « balance » (swing/triolets) ou si c'est droit. La partition doit refléter cette sensation sans être surchargée."),
    'P03': ('Charleston et cymbales', "Le charleston (fermé, ouvert, pédale), la ride et les crashs sont-ils au bon endroit ? Manque-t-il des coups, y en a-t-il en trop ?"),
    'P04': ('Charleston et cymbales', "Le charleston (fermé, ouvert, pédale), la ride et les crashs sont-ils au bon endroit ? Manque-t-il des coups, y en a-t-il en trop ?"),
    'P05': ('Grosse caisse et caisse claire', "Le groove est-il là ? Les coups faibles de grosse caisse et de caisse claire sont-ils présents, sans coups inventés ?"),
    'P06': ('Grosse caisse et caisse claire', "Le groove est-il là ? Les coups faibles de grosse caisse et de caisse claire sont-ils présents, sans coups inventés ?"),
    'P07': ('Breaks et toms (batterie électronique, jazz)', "Les breaks, les toms et les cymbales sont-ils bien écrits et jouables ?"),
    'P08': ('Breaks et toms (batterie électronique, rock)', "Les breaks, les toms et les cymbales sont-ils bien écrits et jouables ?"),
}

CSS = """
:root{--fg:#1d1d1f;--mut:#5f6368;--bg:#f4f4ef;--card:#fff;--line:#dcdcd4;--acc:#1b5e9e;--accbg:#e8f0f8;--ok:#1f7a3a}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--fg);font:18px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:20;background:#fff;border-bottom:1px solid var(--line)}
.hrow{max-width:900px;margin:0 auto;padding:8px 16px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.hrow b{font-size:17px;white-space:nowrap}
#dots{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
#dots button{all:unset;cursor:pointer;width:30px;height:30px;border-radius:50%;border:2px solid var(--line);text-align:center;font-size:14px;line-height:26px;color:var(--mut);background:#fff}
#dots button.done{background:var(--ok);border-color:var(--ok);color:#fff}
#dots button.cur{border-color:var(--acc);box-shadow:0 0 0 2px var(--accbg);font-weight:700}
#dots button.done.cur{border-color:var(--acc)}
#track{height:4px;background:var(--line)}#fill{height:4px;background:var(--acc);width:0;transition:width .25s}
main{max-width:900px;margin:0 auto;padding:16px 16px 110px}
h1{font-size:30px;margin:.3em 0}h2{font-size:24px;margin:.15em 0 .2em}h3{font-size:19px;margin:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px;margin:14px 0}
.mut{color:var(--mut);font-size:16px}.tag{display:inline-block;background:var(--accbg);color:var(--acc);border-radius:99px;padding:2px 12px;font-size:15px}
.player{position:sticky;top:var(--hh,78px);z-index:10;box-shadow:0 2px 10px #0001}
.player audio{width:100%;display:block;margin:6px 0 2px}
.step{display:flex;align-items:center;gap:10px;margin:0 0 4px}.step i{font-style:normal;background:var(--acc);color:#fff;border-radius:50%;width:26px;height:26px;text-align:center;line-height:26px;font-size:15px;flex:none}
.q{margin:10px 0 4px}.q>b{display:block;margin-bottom:2px;font-size:17px}
.ver .vh{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px}
.ver .vh .letter{font-size:22px;font-weight:700;background:var(--acc);color:#fff;border-radius:10px;padding:0 14px}
.ver .vh .q{margin:0;display:flex;align-items:center;gap:6px;flex-wrap:wrap}.ver .vh .q>b{display:inline;margin:0 4px 0 0;font-weight:600}
.ver img{width:100%;height:auto;border:1px solid var(--line);background:#fff;border-radius:8px;cursor:zoom-in;display:block}
.hint{font-size:14px;color:var(--mut);margin:2px 0 6px}
label.o{display:inline-flex;align-items:center;gap:8px;margin:3px 8px 3px 0;padding:6px 12px;border:1px solid var(--line);border-radius:10px;cursor:pointer;background:#fff;font-size:16px}
label.o:has(input:checked){border-color:var(--acc);background:var(--accbg)}
input[type=radio],input[type=checkbox]{width:19px;height:19px;margin:0}
textarea,input.txt{width:100%;font:inherit;padding:10px;border:1px solid var(--line);border-radius:10px}textarea{min-height:64px}
input.txt{max-width:320px}
details summary{cursor:pointer;color:var(--acc);font-size:16px}details ul{margin:6px 0;padding-left:20px;font-size:15px}
button{font:inherit;padding:11px 22px;border-radius:10px;border:1px solid var(--acc);background:var(--acc);color:#fff;cursor:pointer;margin:4px 8px 4px 0}
button.sec{background:#fff;color:var(--acc)}button:disabled{opacity:.5}
nav{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);z-index:20}
nav .hrow{justify-content:space-between}nav button{margin:0;min-width:130px}
.done-t{color:var(--ok);font-weight:600}
.status li{margin:3px 0}.status button{padding:2px 12px;font-size:15px;margin-left:8px}
pre{white-space:pre-wrap;background:#f3f3ee;padding:12px;border-radius:10px;font-size:14px}
#zoom{position:fixed;inset:0;background:#000d;z-index:50;overflow:auto;padding:16px;cursor:zoom-out}#zoom img{max-width:none;width:1500px;background:#fff;border-radius:6px;display:block}
@media(max-width:600px){body{font-size:17px}#dots button{width:26px;height:26px;line-height:22px;font-size:12px}.card{padding:12px 14px}nav button{min-width:110px;padding:10px 14px}}
"""

JS = r"""
const KEY='revue-batteur-20261107';let S=JSON.parse(localStorage.getItem(KEY)||'{}');
const screens=[...document.querySelectorAll('.screen')];const passages=screens.filter(s=>s.classList.contains('passage'));
let pos=Math.min(+(localStorage.getItem(KEY+'.pos')||0),screens.length-1);
function answered(id){return !!(S[id+'.rythme']||S[id+'.meilleure'])}
function load(){document.querySelectorAll('[data-k]').forEach(e=>{const v=S[e.dataset.k];
 if(e.type==='radio')e.checked=(v===e.value);else if(e.type==='checkbox')e.checked=Array.isArray(v)&&v.includes(e.value);else if(v!==undefined)e.value=v})}
function save(e){const k=e.dataset.k;if(e.type==='checkbox'){const a=new Set(S[k]||[]);e.checked?a.add(e.value):a.delete(e.value);S[k]=[...a]}
 else if(e.type==='radio'){if(e.checked)S[k]=e.value}else S[k]=e.value;localStorage.setItem(KEY,JSON.stringify(S));refresh()}
document.addEventListener('input',ev=>{if(ev.target.dataset&&ev.target.dataset.k)save(ev.target)});
function refresh(){const n=passages.length;const dots=document.getElementById('dots');dots.innerHTML='';
 passages.forEach((p,i)=>{const b=document.createElement('button');b.textContent=i+1;b.title=p.dataset.title;b.setAttribute('aria-label','Passage '+(i+1));
  b.className=(answered(p.id)?'done ':'')+(screens[pos]===p?'cur':'');b.onclick=()=>show(screens.indexOf(p));dots.appendChild(b)});
 const done=passages.filter(p=>answered(p.id)).length;
 document.getElementById('where').textContent=pos===0?'Bienvenue':pos===screens.length-1?'Pour finir':'Passage '+pos+' sur '+n+' · '+done+' rempli(s)';
 document.getElementById('fill').style.width=(pos/(screens.length-1)*100)+'%';
 document.getElementById('prev').hidden=pos===0;const nx=document.getElementById('next');nx.hidden=pos===screens.length-1;
 nx.textContent=pos===0?'Commencer →':pos===screens.length-2?'Terminer →':'Suivant →';
 const st=document.getElementById('status');if(st)st.innerHTML=passages.map((p,i)=>'<li>'+(answered(p.id)?'✅ ':'⬜ ')+(i+1)+'. '+p.dataset.title+'<button class="sec" onclick="show('+screens.indexOf(p)+')">'+(answered(p.id)?'Revoir':'Remplir')+'</button></li>').join('')}
function show(i){document.querySelectorAll('audio').forEach(a=>a.pause());pos=Math.max(0,Math.min(screens.length-1,i));
 screens.forEach((s,j)=>s.hidden=j!==pos);localStorage.setItem(KEY+'.pos',pos);refresh();window.scrollTo(0,0)}
document.getElementById('prev').onclick=()=>show(pos-1);document.getElementById('next').onclick=()=>show(pos+1);
document.addEventListener('click',ev=>{const im=ev.target.closest&&ev.target.closest('.ver img');if(im){const z=document.getElementById('zoom');z.innerHTML='';const c=im.cloneNode();c.removeAttribute('style');z.appendChild(c);z.hidden=false}
 else if(ev.target.closest&&ev.target.closest('#zoom'))document.getElementById('zoom').hidden=true});
function summary(){const L=['REVUE BATTEUR — réponses de '+(S.nom||'(sans nom)'),''];
 passages.forEach(p=>{const id=p.id;const vs=[...p.querySelectorAll('.ver')].map(v=>v.dataset.v);
  L.push('== '+p.dataset.title+' ('+id+') ==');L.push('Rythme entendu : '+(S[id+'.rythme']||'—'));L.push('Partition la plus fidèle : '+(S[id+'.meilleure']||'—'));
  vs.forEach(v=>{L.push('  Version '+v+' — jouable : '+(S[id+'.'+v+'.jouable']||'—')+' ; problèmes : '+((S[id+'.'+v+'.pb']||[]).join(', ')||'—'))});
  L.push('Confiance : '+(S[id+'.confiance']||'—'));if(S[id+'.com'])L.push('Commentaire : '+S[id+'.com']);L.push('')});
 if(S.general)L.push('Remarque générale : '+S.general);return L.join('\n')}
function dl(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click()}
function exportTxt(){dl('reponses-batteur.txt',summary(),'text/plain')}
function exportJson(){dl('reponses-batteur.json',JSON.stringify(S,null,1),'application/json')}
async function copyTxt(){try{await navigator.clipboard.writeText(summary());alert('Copié. Colle-le dans un message.')}catch(e){const t=document.getElementById('sum');t.hidden=false;t.textContent=summary();alert('Copie le texte affiché en bas de page.')}}
function reset(){if(confirm('Effacer toutes les réponses de cet appareil ?')){localStorage.removeItem(KEY);localStorage.removeItem(KEY+'.pos');S={};load();show(0)}}
async function sendAnswers(){const b=document.getElementById('send'),m=document.getElementById('sent');b.disabled=true;m.textContent='Envoi en cours…';
 try{const r=await fetch('api/reponses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({answers:S,text:summary()})});
  if(!r.ok)throw new Error(r.status);m.innerHTML='<span class="done-t">Réponses envoyées, merci !</span>'}catch(e){m.textContent="L'envoi a échoué. Utilise « Copier mes réponses » puis colle-les dans un message."}b.disabled=false}
if(location.protocol.startsWith('http'))document.getElementById('send').hidden=false;
function setHH(){document.documentElement.style.setProperty('--hh',document.querySelector('header').offsetHeight+'px')}
addEventListener('resize',setHH);load();show(pos);setHH();
"""


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def radios(key, options):
    return ''.join(f'<label class="o"><input type="radio" name="{key}" data-k="{key}" value="{html.escape(o)}">{html.escape(o)}</label>' for o in options)


def checks(key, options):
    return ''.join(f'<label class="o"><input type="checkbox" data-k="{key}" value="{html.escape(o)}">{html.escape(o)}</label>' for o in options)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--package', required=True, help='existing review package dir (manifest.json, index.html, clips)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--seed', type=int, default=20261107)
    ap.add_argument('--extra-root', action='append', default=[], metavar='NAME=DIR',
                    help='extra candidate outputs: DIR/<case>/score.musicxml, same measure grid as M02')
    ap.add_argument('--drop', action='append', default=[], help='candidate names to leave out of the review (e.g. M02)')
    ap.add_argument('--rerender', action='store_true', help='re-render PNG excerpts even if present')
    args = ap.parse_args()
    pkg, out = Path(args.package), Path(args.out)
    build = out / '_build'
    (out / 'paquet').mkdir(parents=True, exist_ok=True)
    build.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((pkg / 'manifest.json').read_text())
    titles = dict(re.findall(r'<h2>(P\d\d) — (.*?)</h2>', (pkg / 'index.html').read_text()))
    sources = {f['file']: f['source'] for f in manifest['files']}
    ffmpeg = ROOT / 'work/linux-runtime/tools/ffmpeg'
    muse = (ROOT / 'work/linux-runtime/tools/musescore').resolve()
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    rng = random.Random(args.seed)
    extras = dict(item.split('=', 1) for item in args.extra_root)
    key, report, sections = {}, {'passages': {}}, []
    legend = {}  # instrument name -> ordered unique descriptions, shown once instead of in every image
    for p in manifest['passages']:
        pid = p['id']
        title = titles.get(pid, pid)
        theme, question = THEMES[pid]
        mp3 = build / f'{pid}.mp3'
        subprocess.run([str(ffmpeg), '-y', '-loglevel', 'error', '-i', str(pkg / p['audio_clip']), '-ac', '1', '-b:a', '112k', str(mp3)], check=True)
        alts = list(p['alternatives'])
        base = next(a for a in alts if a['candidate'] == 'M02')
        case = base['files'][0].split('/')[2]
        for name, root in extras.items():
            if (Path(root) / case / 'score.musicxml').is_file():
                alts.append({'candidate': name, 'expanded_measure_numbers': base['expanded_measure_numbers'],
                             'files': [None, str(Path(root) / case / 'score.musicxml')], 'external_source': True})
        alts = [a for a in alts if a['candidate'] not in args.drop]
        rng.shuffle(alts)
        labels = 'ABCD'[:len(alts)]
        key[pid] = {}
        vers, report['passages'][pid] = [], {}
        for label, alt in zip(labels, alts):
            xml_rel = alt['files'][1]
            src = Path(xml_rel) if alt.get('external_source') else Path(sources[xml_rel])
            notation = next((n for n in (src.parent / 'notation.json', src.parent / 'notation/notation.json') if n.is_file()), src.parent / 'notation.json')
            for line in excerpt_score.legend_lines(src):
                line = re.sub(r'^Légende\s*:\s*', '', line)
                if line.startswith('Brouillon') or ' : ' not in line:
                    continue
                name, desc = line.split(' : ', 1)
                legend.setdefault(name.strip(), [])
                if desc.strip() not in legend[name.strip()]:
                    legend[name.strip()].append(desc.strip())
            tree, s_src, s_out = excerpt_score.excerpt(src, notation if notation.is_file() else None, alt['expanded_measure_numbers'], ' ', with_legend=False)
            if s_src != s_out:
                raise RuntimeError(f'extrait non identique {pid} {label}')
            png = sorted(build.glob(f'{pid}-{label}-*.png'))
            xml_out = build / f'{pid}-{label}.musicxml'
            tree.write(xml_out, encoding='utf-8', xml_declaration=True)
            if args.rerender or not png:
                for old in png:
                    old.unlink()
                render([str(muse), '-o', str(build / f'{pid}-{label}.png'), '-r', '110', '-T', '10', str(xml_out)], env, build)
                png = sorted(build.glob(f'{pid}-{label}-*.png'))
            if not png:
                raise RuntimeError(f'rendu absent {pid} {label}')
            key[pid][label] = {'candidate': alt['candidate'], 'measures': alt['expanded_measure_numbers'], 'source_musicxml': str(src)}
            report['passages'][pid][label] = {'candidate': alt['candidate'], 'notes_and_rests_checked': sum(len(m) for m in s_out), 'identical_to_source': True, 'png_pages': len(png)}
            imgs = ''.join(f'<img alt="Partition, version {label} (toucher pour agrandir)" src="data:image/png;base64,{b64(f)}">' for f in png)
            vers.append(f'''<div class="card ver" data-v="{label}"><div class="vh"><span class="letter">{label}</span><div class="q"><b>Jouable ?</b>{radios(f"{pid}.{label}.jouable", ["Oui", "Avec retouches", "Non"])}</div></div>{imgs}
<div class="q"><b>Un souci ?</b>{checks(f"{pid}.{label}.pb", ["Il manque des coups", "Coups en trop", "Mauvais instrument", "Rythme mal placé", "Rien à signaler"])}</div></div>''')
        sections.append(f'''<section class="screen passage" id="{pid}" data-title="{html.escape(title)}" hidden>
<span class="tag">{html.escape(theme)}</span><h2>{html.escape(title)}</h2><p class="mut">{html.escape(question)}</p>
<div class="card player"><div class="step"><i>1</i><b>Écoute l'extrait (10 s), avant de regarder les partitions</b></div>
<audio controls preload="metadata" src="data:audio/mpeg;base64,{b64(mp3)}"></audio>
<div class="q"><b>Le rythme ressemble à :</b>{radios(f"{pid}.rythme", ["Droit", "Swing / balancé", "Triolets", "Autre / je ne sais pas"])}</div></div>
<div class="step" style="margin-top:18px"><i>2</i><b>Compare les partitions</b></div>
<p class="hint">Ordre aléatoire, sans nom de programme. Touche une partition pour l'agrandir.</p>
<details><summary>Légende des signes</summary><ul>{{LEGEND_HTML}}</ul></details>
{''.join(vers)}
<div class="step" style="margin-top:18px"><i>3</i><b>Ton verdict</b></div>
<div class="card"><div class="q"><b>Quelle version est la plus fidèle à ce que tu entends ?</b>{radios(f"{pid}.meilleure", [f"Version {l}" for l in labels] + ["Aucune"])}</div>
<div class="q"><b>Ta confiance :</b>{radios(f"{pid}.confiance", ["Sûr", "Moyennement sûr", "Pas sûr"])}</div>
<div class="q"><b>Un commentaire ? (facultatif)</b><textarea data-k="{pid}.com"></textarea></div></div></section>''')
    legend_html = ''.join(f'<li><b>{html.escape(n)}</b> : {html.escape(" / ".join(d))}</li>' for n, d in legend.items())
    report['legend_conflicts'] = {n: d for n, d in legend.items() if len(d) > 1}
    sections = [x.replace('{LEGEND_HTML}', legend_html) for x in sections]
    n = len(sections)
    page = f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revue batterie</title><style>{CSS}</style></head><body>
<header><div class="hrow"><b id="where">Bienvenue</b><div id="dots"></div></div><div id="track"><div id="fill"></div></div></header>
<main>
<section class="screen" id="welcome">
<h1>Revue batterie</h1>
<div class="card"><p>Merci de relire ces partitions de batterie générées automatiquement à partir d'enregistrements. Il y a <b>{n} petits extraits de 10 secondes</b>, environ 30 minutes en tout. Un extrait par écran. Tu peux t'arrêter et reprendre plus tard : tes réponses restent sur cet appareil.</p>
<ol><li>Écoute l'extrait <b>avant</b> de regarder les partitions.</li><li>Compare les versions A, B, C… : ce sont des propositions différentes de l'ordinateur, sans indication de laquelle est « la bonne ».</li><li>Réponds avec ton oreille. En cas de doute, choisis « Pas sûr » plutôt que de deviner.</li></ol>
<p class="mut">Ce sont des brouillons : les mesures et le rythme sont estimés automatiquement. Une partition simplifiée peut omettre des coups sans que ce soit une erreur. Ton avis décide ce qu'on améliore ensuite.</p>
<div class="q"><b>Ton prénom :</b><input class="txt" data-k="nom" autocomplete="given-name"></div></div>
<div class="card"><details><summary>Légende des signes de la partition</summary><ul>{legend_html}</ul></details></div>
</section>
{''.join(sections)}
<section class="screen" id="end" hidden><h1>Pour finir</h1>
<div class="card"><b>Ton avancement</b><ul class="status" id="status" style="list-style:none;padding:0"></ul></div>
<div class="card"><div class="q"><b>Remarque générale (facultatif)</b><textarea data-k="general"></textarea></div>
<p>Clique sur <b>« Envoyer mes réponses »</b>. Si ce bouton est absent, utilise « Copier mes réponses » et colle-les dans un message. Tu peux renvoyer plusieurs fois : c'est la dernière version qui compte.</p>
<button id="send" onclick="sendAnswers()" hidden>Envoyer mes réponses</button><span id="sent" class="mut"></span><br><button class="sec" onclick="copyTxt()">Copier mes réponses</button><button class="sec" onclick="exportTxt()">Télécharger (texte)</button><button class="sec" onclick="exportJson()">Télécharger (fichier)</button><button class="sec" onclick="reset()">Tout effacer</button>
<pre id="sum" hidden></pre></div></section>
</main>
<nav><div class="hrow"><button class="sec" id="prev">← Précédent</button><button id="next">Commencer →</button></div></nav>
<div id="zoom" hidden></div>
<script>{JS.replace("revue-batteur-20261107", out.name)}</script></body></html>'''
    html_path = out / 'paquet/revue-batteur.html'
    html_path.write_text(page, encoding='utf-8')
    (out / 'PRIVE-cle-versions.json').write_text(json.dumps(key, indent=1, ensure_ascii=False))
    os.chmod(out / 'PRIVE-cle-versions.json', 0o600)
    report.update({'html_sha256': sha(html_path), 'html_bytes': html_path.stat().st_size, 'source_manifest_sha256': sha(pkg / 'manifest.json'), 'seed': args.seed,
                   'note': 'prediction outputs only; no reference, no weights; excerpts are note-identical to the source MusicXML measures'})
    (out / 'build-report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps({'html': str(html_path), 'bytes': html_path.stat().st_size, 'passages': len(sections)}))


if __name__ == '__main__':
    main()
