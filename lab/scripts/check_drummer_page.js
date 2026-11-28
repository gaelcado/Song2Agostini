// Logic smoke test of the drummer page with jsdom: node check_drummer_page.js <page.html> (jsdom installed in an isolated temp dir, path below).
const {JSDOM}=require('/tmp/rbtest/node_modules/jsdom');const fs=require('fs');
const html=fs.readFileSync(process.argv[2],'utf8');
const dom=new JSDOM(html,{runScripts:'dangerously',url:'https://example.test/',pretendToBeVisual:true});
const w=dom.window,d=w.document;const fail=m=>{console.log('FAIL',m);process.exitCode=1};
w.HTMLMediaElement.prototype.pause=()=>{};w.alert=()=>{};
const vis=()=>[...d.querySelectorAll('.screen')].filter(s=>!s.hidden).map(s=>s.id);
if(vis().join()!=='welcome')fail('start '+vis());
d.getElementById('next').click();if(vis().join()!=='P01')fail('after next '+vis());
if(d.getElementById('prev').hidden)fail('prev hidden on P01');
// answer P01
const r=d.querySelector('input[name="P01.rythme"][value="Droit"]');r.checked=true;r.dispatchEvent(new w.Event('input',{bubbles:true}));
const b=d.querySelector('input[name="P01.meilleure"]');b.checked=true;b.dispatchEvent(new w.Event('input',{bubbles:true}));
const pb=d.querySelectorAll('input[data-k="P01.A.pb"]');pb[0].checked=true;pb[0].dispatchEvent(new w.Event('input',{bubbles:true}));pb[1].checked=true;pb[1].dispatchEvent(new w.Event('input',{bubbles:true}));
const nm=d.querySelector('[data-k="nom"]');nm.value='Test';nm.dispatchEvent(new w.Event('input',{bubbles:true}));
const done=[...d.querySelectorAll('#dots button.done')].length;if(done!==1)fail('done dots '+done);
for(let i=0;i<7;i++)d.getElementById('next').click();if(vis().join()!=='P08')fail('P08 '+vis());
d.getElementById('next').click();if(vis().join()!=='end')fail('end '+vis());
if(!d.getElementById('next').hidden)fail('next visible on end');
if(d.querySelectorAll('#status li').length!==8)fail('status items');
if(d.getElementById('send').hidden)fail('send hidden over https');
const st=JSON.parse(w.localStorage.getItem('revue-batteur-20261107'));
if(st['P01.rythme']!=='Droit'||st['P01.A.pb'].length!==2)fail('storage '+JSON.stringify(st));
d.querySelector('#dots button').click();if(vis().join()!=='P01')fail('dot jump');
// reload persists
const dom2=new JSDOM(html,{runScripts:'dangerously',url:'https://example.test/',pretendToBeVisual:true,beforeParse(win){win.localStorage.setItem('revue-batteur-20261107',JSON.stringify(st));win.localStorage.setItem('revue-batteur-20261107.pos','3');win.HTMLMediaElement.prototype.pause=()=>{}}});
const d2=dom2.window.document;if([...d2.querySelectorAll('.screen')].filter(s=>!s.hidden)[0].id!=='P03')fail('resume pos');
if(!d2.querySelector('input[name="P01.rythme"][value="Droit"]').checked)fail('restore radio');
if(!d2.querySelector('[data-k="nom"]').value==='Test')fail('restore name');
// summary text
let sent=null;w.fetch=async(u,o)=>{sent=JSON.parse(o.body);return {ok:true}};
(async()=>{await w.sendAnswers();if(!sent||!sent.text.includes('Test')||!sent.text.includes('Rythme entendu : Droit'))fail('send payload');
 const imgs=d.querySelectorAll('.ver img').length;const vers=d.querySelectorAll('.ver').length;console.log('screens',d.querySelectorAll('.screen').length,'versions',vers,'images',imgs,'audio',d.querySelectorAll('audio').length);
 console.log(process.exitCode?'SOME FAILED':'ALL OK');})();
