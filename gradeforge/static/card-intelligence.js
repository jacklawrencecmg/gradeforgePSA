(() => {
const $id=id=>document.getElementById(id);
const root=$id('card-intelligence');if(!root)return;
const text=(id,s)=>{$id(id).textContent=s;};
const field=id=>$id(id).value.trim();
const front=()=>document.querySelector('#form input[name="front"]')?.files[0];
const back=()=>document.querySelector('#form input[name="back"]')?.files[0];
const request=async(url,files)=>{const data=new FormData();for(const [k,v] of Object.entries(files))data.append(k,v);return api(url,{method:'POST',body:data});};
async function ocr(side){
 const f=side==='front'?front():back();
 if(!f){text('ci-ocr-result','Select the '+side+' full-card photo first.');return;}
 const buttons=[$id('ci-ocr-front'),$id('ci-ocr-back')];buttons.forEach(b=>b.disabled=true);
 text('ci-ocr-result','Reading card text…');
 try{const r=await request('/api/card/identify',{photo:f});text('ci-ocr-result',r.status==='evaluated'?['Recognized text:',...r.recognized_lines,'Possible years: '+r.possible_years.join(', '),'Possible card numbers: '+r.possible_card_numbers.join(', '),r.note].join('\n'):r.reason||'OCR unavailable');}
 catch(e){text('ci-ocr-result',e.message);}finally{buttons.forEach(b=>b.disabled=false);}
}
$id('ci-ocr-front').onclick=()=>ocr('front');$id('ci-ocr-back').onclick=()=>ocr('back');
const identity=()=>['ci-name','ci-set','ci-number','ci-finish'].map(id=>id==='ci-number'&&field(id)?'#'+field(id).replace(/^#/,''):field(id)).filter(Boolean).join(' ');
$id('ci-save-label').onclick=()=>{const label=identity().slice(0,120);$id('ci-analysis-label').value=label;text('ci-label-status',label?'Analysis label: '+label:'Enter the confirmed card details first.');};
$id('ci-compare').onclick=async()=>{const a=front(),b=$id('ci-reference').files[0];if(!a||!b){text('ci-comparison','Select both the full front photo and reference.');return;}const button=$id('ci-compare');button.disabled=true;text('ci-comparison','Matching card regions…');try{const r=await request('/api/card/compare',{photo:a,reference:b});text('ci-comparison',r.status==='evaluated'?['Registration correlation: '+r.registration_cc.toFixed(3),'Overlap: '+(r.overlap_fraction*100).toFixed(1)+'%',...Object.entries(r.metrics||{}).map(([k,v])=>k.replaceAll('_',' ')+': '+Number(v).toFixed(3)),r.note].join('\n'):r.reason||'Comparison unavailable');}catch(e){text('ci-comparison',e.message);}finally{button.disabled=false;}};
for(const [id,suffix] of [['ci-sold-raw',' -PSA -BGS -CGC'],['ci-sold-9',' PSA 9'],['ci-sold-10',' PSA 10']])$id(id).onclick=()=>{if(!identity()){text('ci-economics','Enter confirmed card details before searching.');return;}const url=new URL('https://www.ebay.com/sch/i.html');url.searchParams.set('_nkw',identity()+suffix);url.searchParams.set('LH_Sold','1');url.searchParams.set('LH_Complete','1');window.open(url.href,'_blank','noopener,noreferrer');};
const money=n=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(n);
$id('ci-calculate').onclick=()=>{const ids=['ci-raw','ci-gem','ci-other','ci-cost','ci-fee'];const vals=ids.map(id=>field(id)===''?NaN:Number(field(id)));if(vals.some(v=>!Number.isFinite(v)||v<0)||vals[4]>100){text('ci-economics','Enter all five valid nonnegative amounts, with selling fee between 0 and 100%.');return;}const [raw,gem,other,baseCost,fee]=vals;
const extra=['ci-insurance','ci-extra'].map(id=>$id(id).validity.valid?Number(field(id)):NaN);
const cost=baseCost+extra[0]+extra[1];
if(!Number.isFinite(cost)){text('ci-economics','Enter nonnegative insurance and other costs or leave them blank.');return;}
const net=1-fee/100,high=(gem-raw)*net-cost,low=(other-raw)*net-cost;
if(!Number.isFinite(high)||!Number.isFinite(low)){
  text('ci-economics','Check your sale prices and costs.');return;
}
const out=['Incremental net versus selling raw:', 'PSA 10: '+money(high),'Non-10 scenario: '+money(low)];
if(Math.min(high,low)>=0)out.push('Both scenarios break even or better.');
else if(Math.max(high,low)<=0)out.push('Neither scenario is profitable at these inputs.');
else {
  const p=-low/(high-low);
  out.push('Break-even PSA 10 probability: '+(p*100).toFixed(1)+'%');
  out.push(high>low?'Only the PSA 10 scenario is profitable.':'Only the non-10 scenario is profitable. Check comparable sales.');
}
if(net>0 && Number.isFinite(raw+cost/net)){
  out.push('Graded sale price needed to break even: '+money(Math.ceil((raw+cost/net)*100)/100));
}
const q=field('ci-prob');
if(q!==''){
  const p=Number(q)/100;
  if(!Number.isFinite(p)||p<0||p>1){text('ci-economics','Probability must be between 0 and 100%.');return;}
  out.push('Assumption-weighted incremental net: '+money(p*high+(1-p)*low));
}
out.push('Scenario calculation only. Verify sold comps, costs and grade assumptions.');
text('ci-economics',out.join('\n'));
};
const KEY='ggiq-local-history-v1';
const validId=id=>typeof id==='string' && /^[a-zA-Z0-9]{1,80}$/.test(id);
function read(){
  try {
    const entries=JSON.parse(localStorage.getItem(KEY)||'[]');
    if(!Array.isArray(entries))return [];
    // Older browsers stored just the report ID.
    return entries.map(entry=>typeof entry==='string'?{id:entry}:entry)
        .filter(entry=>validId(entry?.id)).slice(0,30);
  } catch { return []; }
}
function remember(id,instance){
  if(!validId(id))return;
  try {
    const entries=[{id,instance},...read().filter(entry=>entry.id!==id)];
    localStorage.setItem(KEY,JSON.stringify(entries.slice(0,30)));
  } catch {}
}
window.GGIQHistory={remember};
function renderHistory(){const host=$id('ci-history');host.replaceChildren();const ids=read();text('ci-history-status',ids.length?ids.length+' saved report(s).':'No analysis reports saved on this browser yet.');for(const {id,instance} of ids){const row=document.createElement('div');row.className='ci-history-row';const label=document.createElement('span');label.textContent='Report '+id.slice(0,12);const open=document.createElement('button');open.type='button';open.className='btn btn-secondary';open.textContent='Open report';open.onclick=async()=>{open.disabled=true;try{const rec=await api('/api/history/'+encodeURIComponent(id),{headers:analysisHeaders(instance)});displayPSAData({...rec.result,id:rec.id,label:rec.label,analysis_instance:instance});document.querySelector('[data-tab="psa-data"]')?.click();window.scrollTo(0,0);}catch(e){text('ci-history-status',e.message);}finally{open.disabled=false;}};row.append(label,open);host.append(row);}}
$id('ci-history-refresh').onclick=renderHistory;$id('ci-history-clear').onclick=()=>{try{localStorage.removeItem(KEY);}catch{}renderHistory();};
document.querySelector('[data-tab="card-intelligence"]')?.addEventListener('click',renderHistory);
let stream=null,timer=null,generation=0;
const video=$id('ci-video'),wrap=$id('ci-camera-wrap');
function stop(){generation++;if(timer!==null)clearInterval(timer);timer=null;if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;video.srcObject=null;wrap.hidden=true;$id('ci-camera-start').disabled=false;text('ci-camera-status','Camera is off.');}
$id('ci-camera-stop').onclick=stop;
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});window.addEventListener('pagehide',stop);
document.querySelectorAll('.tab-button').forEach(b=>{if(b.dataset.tab!=='card-intelligence')b.addEventListener('click',stop);});
$id('ci-camera-start').onclick=async()=>{stop();const g=generation;$id('ci-camera-start').disabled=true;try{const s=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});if(g!==generation){s.getTracks().forEach(t=>t.stop());return;}stream=s;video.srcObject=s;wrap.hidden=false;await video.play();if(g!==generation)return;const canvas=document.createElement('canvas');canvas.width=160;canvas.height=120;const ctx=canvas.getContext('2d',{willReadFrequently:true});timer=setInterval(()=>{if(video.readyState<2)return;ctx.drawImage(video,0,0,160,120);const rgba=ctx.getImageData(0,0,160,120).data;const lum=(x,y)=>{const i=(y*160+x)*4;return .299*rgba[i]+.587*rgba[i+1]+.114*rgba[i+2];};let n=0,sum=0,grad=0,clip=0;for(let y=20;y<100;y++)for(let x=45;x<115;x++){const l=lum(x,y);sum+=l;grad+=Math.abs(l-lum(x+1,y))+Math.abs(l-lum(x,y+1));clip+=Number(l>245);n++;}const mean=sum/n;const hint=mean<45?'Add diffuse light.':clip/n>.12?'Reduce glare or exposure.':grad/n<4?'Hold steady and refocus.':'Lighting/detail appear usable; align all card edges inside the guide.';text('ci-camera-status',hint+' Preview heuristic only; final photo validation is separate.');},750);}catch(e){if(g===generation){stop();text('ci-camera-status','Camera unavailable or permission denied.');}}};

$id('ci-market-active').onclick=async()=>{const q=identity();const button=$id('ci-market-active'),host=$id('ci-market-results');host.replaceChildren();if(!q){text('ci-market-status','Enter confirmed card details first.');return;}button.disabled=true;text('ci-market-status','Looking up active listings…');try{const r=await api('/api/card/asking-prices?q='+encodeURIComponent(q));text('ci-market-status',r.reason||r.note||'No results');for(const listing of r.listings||[]){const row=document.createElement('p');const link=document.createElement('a');const url=new URL(listing.url);if(url.protocol!=='https:'||!(url.hostname==='ebay.com'||url.hostname.endsWith('.ebay.com')))continue;link.href=url.href;link.target='_blank';link.rel='noopener noreferrer';link.textContent=listing.title+' — '+money(listing.asking_price)+' asking · match '+listing.match_score+'/100 · '+listing.matched.join(', ');row.append(link);host.append(row);}}catch(e){text('ci-market-status',e.message);}finally{button.disabled=false;}};
let height=null,surfaceMaps={};
$id('ci-map').onchange=()=>{
  const values=surfaceMaps[$id('ci-map').value];
  if(!values)return;
  const scale=Math.max(.00001,...values.flat().map(Math.abs));
  height=values.map(row=>row.map(v=>v==null?null:v/scale));
  drawSurface();
};
function drawSurface(){if(!height)return;const canvas=$id('ci-surface-canvas'),ctx=canvas.getContext('2d');ctx.clearRect(0,0,600,420);const a=Number($id('ci-surface-angle').value)*Math.PI/180;const project=(x,y,z)=>{const u=x-23.5,v=y-31.5;const X=u*Math.cos(a)-v*Math.sin(a),Y=u*Math.sin(a)+v*Math.cos(a);return [300+X*5.8,210+Y*2.6-z*38];};const cells=[];for(let y=0;y<height.length-1;y++)for(let x=0;x<height[y].length-1;x++){const zs=[height[y][x],height[y][x+1],height[y+1][x+1],height[y+1][x]];if(zs.some(z=>typeof z!=='number'||!Number.isFinite(z)))continue;const points=[project(x,y,zs[0]),project(x+1,y,zs[1]),project(x+1,y+1,zs[2]),project(x,y+1,zs[3])];cells.push({points,depth:(x-23.5)*Math.sin(a)+(y-31.5)*Math.cos(a),z:zs.reduce((s,z)=>s+z,0)/4});}cells.sort((a,b)=>a.depth-b.depth);for(const cell of cells){ctx.beginPath();cell.points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();ctx.fillStyle='hsl('+Math.round(180-cell.z*90)+' 65% 52%)';ctx.fill();ctx.strokeStyle='rgba(15,35,50,.16)';ctx.stroke();}}
$id('ci-surface-angle').oninput=drawSurface;
$id('ci-surface').onclick=async()=>{const keys=['right','left','bottom','top'];const files=Object.fromEntries(keys.map(k=>[k,$id('ci-light-'+k).files[0]]));if(Object.values(files).some(v=>!v)){text('ci-surface-status','Select all four calibrated views.');return;}const button=$id('ci-surface');button.disabled=true;$id('ci-surface-view').hidden=true;text('ci-surface-status','Reconstructing experimental relief…');try{const r=await request('/api/card/surface',files);text('ci-surface-status',r.note||r.reason||'Unavailable');if(r.status==='evaluated'&&Array.isArray(r.height)&&r.height.length===64&&r.height.every(row=>Array.isArray(row)&&row.length===48)){surfaceMaps={height:r.height,...r.maps};$id('ci-map').value='height';height=r.height;$id('ci-surface-view').hidden=false;drawSurface();}}catch(e){text('ci-surface-status',e.message);}finally{button.disabled=false;}};
renderHistory();
})();