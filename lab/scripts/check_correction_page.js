// Logic smoke test of the correction page with jsdom: node check_correction_page.js <page.html> <dir containing node_modules/jsdom>
const {JSDOM}=require(process.argv[3]+'/node_modules/jsdom');const fs=require('fs');
const html=fs.readFileSync(process.argv[2],'utf8');let fails=0;const fail=m=>{console.log('FAIL',m);fails++};
const dom=new JSDOM(html,{runScripts:'dangerously',url:'https://example.test/',pretendToBeVisual:true});const w=dom.window,d=w.document;
w.HTMLMediaElement.prototype.pause=()=>{};w.HTMLMediaElement.prototype.play=()=>Promise.resolve();w.scrollTo=()=>{};w.alert=()=>{};
const vis=()=>[...d.querySelectorAll('.screen')].filter(s=>!s.hidden).map(s=>s.id).join();
if(vis()!=='welcome')fail('start '+vis());
d.getElementById('next').click();if(vis()!=='P01')fail('P01 '+vis());
const bar=d.querySelector('#P01 .bar');const cells=[...bar.querySelectorAll('.row:not(.rowhead) .cell')];
const blue=cells.filter(c=>c.classList.contains('p')).length;if(!blue)fail('no prefilled cells');
// remove a prefilled, add an empty
const pre=cells.find(c=>c.classList.contains('p'));pre.click();
const bar2=d.querySelector('#P01 .bar');const after=[...bar2.querySelectorAll('.row:not(.rowhead) .cell')];
const red=after.filter(c=>c.classList.contains('r')).length;if(red!==1)fail('red cells '+red);
const empty=after.find(c=>c.className==='cell'||c.className==='cell b');empty.click();
const green=[...d.querySelectorAll('#P01 .bar')[0].querySelectorAll('.cell.a')].length;if(green!==1)fail('green cells '+green);
// undo the removal returns to blue
[...d.querySelectorAll('#P01 .bar')[0].querySelectorAll('.cell.r')][0].click();
if([...d.querySelectorAll('#P01 .bar')[0].querySelectorAll('.cell.r')].length!==0)fail('undo removal');
// triplet mode switch
const r12=d.querySelector('#bar-P01-31 input[value="12"]');r12.checked=true;r12.dispatchEvent(new w.Event('change',{bubbles:true}));
const n12=d.querySelectorAll('#bar-P01-31 .row:not(.rowhead)')[0].querySelectorAll('.cell').length;if(n12!==12)fail('12 steps '+n12);
// verify bars + dots
d.querySelector('#bar-P01-31 .ver').checked=true;d.querySelector('#bar-P01-31 .ver').dispatchEvent(new w.Event('change',{bubbles:true}));
const st=JSON.parse(w.localStorage.getItem('correction-batteur-20261121'));if(!st.p.P01.bars['31'].verified)fail('verified not stored');
const ex=w.exportData();const m=ex.passages.P01.mesures[0];
if(m.decoupage!==12||!m.verifiee)fail('export mode '+m.decoupage);
if(Object.keys(m.coups).join()!=='GC,CC,CH,CY,TO')fail('lanes '+Object.keys(m.coups));
// payload
let sent=null;w.fetch=async(u,o)=>{sent=JSON.parse(o.body);return {ok:true}};
(async()=>{await w.sendAnswers();if(!sent||!sent.answers.passages.P08)fail('send payload');
 for(let i=0;i<9;i++)d.getElementById('next').click();if(vis()!=='end')fail('end '+vis());
 if(d.querySelectorAll('#status li').length!==8)fail('status');
 console.log('bars',d.querySelectorAll('.bar').length,'audio',d.querySelectorAll('audio').length,fails?'SOME FAILED':'ALL OK');})();
