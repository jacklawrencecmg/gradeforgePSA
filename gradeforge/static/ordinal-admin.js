(() => {
 const root=document.getElementById('ordinal-admin');
 if(!root)return;
 const base='/api/admin/ordinal';
 const el=(tag,text,parent=root)=>{const n=document.createElement(tag);n.textContent=text;parent.append(n);return n;};
 async function api(path,body){
   const r=await fetch(base+path,{credentials:'same-origin',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
   if(!r.ok)throw new Error('Request failed ('+r.status+')');
   return r.json();
 }
 let busy=false;
 function button(label,fn,parent=root){
   const b=el('button',label,parent);b.type='button';b.className='tab-button';
   b.onclick=async()=>{if(busy)return;busy=true;try{await fn();await refresh();}catch(e){el('p',e.message);}finally{busy=false;}};
 }
 async function refresh(){
   root.replaceChildren();el('h2','Ordinal PSA 1–10 model');
   const s=await api('/summary');
   el('p',s.production_authorized?'Authorized ordinal champion available':'Production predictions disabled');
   el('p','Register cards, link pre-grading photographs and verify PSA outcomes using the dataset controls above.');
   const table=el('table','');const head=el('tr','',table);
   ['Partition','Total','Minimum',...Array.from({length:10},(_,i)=>'PSA '+(i+1))].forEach(x=>el('th',x,head));
   for(const [name,p] of Object.entries(s.partitions)){
     const tr=el('tr','',table);[name,p.total,p.minimum,...Object.values(p.counts)].forEach(x=>el('td',String(x),tr));
     el('p',name+': '+(p.ready?'Count requirements met; eligibility still checked at training':'Insufficient grade coverage'));
   }
   button('Freeze verified dataset',()=>api('/snapshots',{}));
   el('h3','Snapshots');
   for(const id of s.snapshots){const row=el('div',id);button('Train candidate',()=>api('/snapshots/'+encodeURIComponent(id)+'/train',{}),row);}
   el('h3','Model versions');
   for(const v of s.versions){
     const row=el('div',v.id+' — '+v.status);
     if(v.evaluation)el('pre',JSON.stringify(v.evaluation,null,2),row);
     if(v.status==='candidate')button('Independent test',()=>confirm('Reserve this held-out cohort permanently?')?api('/models/'+encodeURIComponent(v.id)+'/test',{confirm:true}):Promise.resolve(),row);
     if(v.status==='research_evaluated')button('Request promotion',()=>confirm('Apply mandatory release policy?')?api('/models/'+encodeURIComponent(v.id)+'/promote',{confirm:true}):Promise.resolve(),row);
   }
   button('Rollback champion',()=>confirm('Restore previous authorized champion?')?api('/rollback',{confirm:true}):Promise.resolve());
 }
 button('Load ordinal administration',refresh);
})();