(() => {
 const root=document.getElementById("duplicate-admin"); if(!root)return;
 const api="/api/admin/duplicates";
 const el=(tag,text,parent)=>{const n=document.createElement(tag);if(text!==null)n.textContent=text;if(parent)parent.append(n);return n;};
 const request=async(url,body)=>{const r=await fetch(url,{credentials:"same-origin",cache:"no-store",...(body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{})});if(!r.ok)throw Error((await r.json().catch(()=>({}))).detail||"Request failed");return r.json();};
 el("h3","Duplicate & physical defect review",root);
 const status=el("p","Administrator access required.",root);status.setAttribute("role","status");
 const content=el("div",null,root);
 let busy=false,offset=0;
 const button=(parent,label,fn)=>{const b=el("button",label,parent);b.type="button";b.addEventListener("click",async()=>{if(busy)return;busy=true;b.disabled=true;try{await fn();status.textContent="Ready";}catch(e){status.textContent=e.message;}finally{busy=false;b.disabled=false;}});return b;};
 button(root,"Load review queue",()=>{offset=0;return queue();});
 async function queue(){
  const data=await request(api+"?offset="+offset);content.replaceChildren();
  el("h4","Review queue",content);
  for(const c of data.cases)button(content,c.card_a+" / "+c.card_b+" — "+(c.decision||"Pending"),()=>detail(c.id));
  if(!data.cases.length)el("p","No cases on this page.",content);
  if(offset)button(content,"Previous",()=>{offset=Math.max(0,offset-100);return queue();});
  if(data.cases.length===100)button(content,"Next",()=>{offset+=100;return queue();});
 }
 async function detail(key){
  const url=api+"/"+encodeURIComponent(key),d=await request(url);content.replaceChildren();
  button(content,"Back to queue",queue);el("h4",d.card_a+" / "+d.card_b,content);
  el("p",Object.entries(d.quarantine).map(([k,v])=>k+": "+(v?"Quarantined":"Not quarantined")).join(" | "),content);
  el("p","Case: "+key,content);
  const grid=el("div",null,content);grid.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:16px";
  const e=d.evidence;
  for(const [role,aid] of [["reference",e.reference_analysis||e.other_analysis],["moving",e.moving_analysis||e.analysis_id]]){
   const pane=el("section",null,grid);el("h4",role+" — "+(aid||"Unavailable"),pane);
   const meta=d.images.find(x=>x.analysis===aid);if(!meta){el("p","Image unavailable or changed.",pane);continue;}
   const img=el("img",null,pane);img.src=url+"/image/"+role;img.alt=role+" rectified card";img.style.cssText="width:100%;height:auto;display:block;cursor:crosshair";
   const coords=el("p","Select a defect location on the photograph.",pane);
   const x=el("input",null,pane),y=el("input",null,pane);for(const [n,label] of [[x,"X pixel"],[y,"Y pixel"]]){n.type="number";n.step="any";n.placeholder=label;n.setAttribute("aria-label",label);}
   img.addEventListener("click",ev=>{const r=img.getBoundingClientRect();if(!img.naturalWidth)return;x.value=((ev.clientX-r.left)*img.naturalWidth/r.width).toFixed(2);y.value=((ev.clientY-r.top)*img.naturalHeight/r.height).toFixed(2);coords.textContent="Rectified pixels: "+x.value+", "+y.value;});
   const kind=el("select",null,pane);kind.setAttribute("aria-label","Defect category");for(const k of ["scratch","dent","stain","edge_damage","corner_damage"]){const o=el("option",k,kind);o.value=k;}
   const ref=el("select",null,pane);ref.setAttribute("aria-label","Corroboration reference");el("option","New observation",ref).value="";
   for(const o of meta.observations){el("p",o.kind+" @ "+o.point.join(", ")+" — "+o.id,pane).style.overflowWrap="anywhere";if(!o.corroborates&&o.reviewer!==d.reviewer)el("option",o.kind+" — "+o.id,ref).value=o.id;}
   button(pane,"Record observation",async()=>{if(x.value===""||y.value==="")throw Error("Select coordinates first");await request("/api/admin/defects/"+encodeURIComponent(aid)+"/"+meta.side,{kind:kind.value,point:[Number(x.value),Number(y.value)],image_sha:meta.sha,corroborates:ref.value||null});await detail(key);});
  }
  if(e.registered){const pane=el("section",null,grid);el("h4","Registered candidate (reference coordinates)",pane);const im=el("img",null,pane);im.src=url+"/image/registered";im.alt="Registered candidate";im.style.width="100%";}
  const details=el("details",null,content);el("summary","Immutable comparison evidence",details);const pre=el("pre",JSON.stringify(e,null,2),details);pre.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere";
  if(d.review){el("p","Recorded decision: "+d.review.decision+" — "+d.review.reason,content);return;}
  const decision=el("select",null,content);decision.setAttribute("aria-label","Review decision");for(const k of ["unresolved","duplicate","distinct"])el("option",k,decision).value=k;
  const reason=el("textarea",null,content);reason.placeholder="Document evidence and justification";reason.setAttribute("aria-label","Review justification");
  button(content,"Record immutable decision",async()=>{if(!reason.value.trim())throw Error("Justification required");if(!confirm("Record permanent decision? Other unresolved cases remain quarantined."))return;await request(url+"/review",{decision:decision.value,reason:reason.value});await detail(key);});
 }
})();
