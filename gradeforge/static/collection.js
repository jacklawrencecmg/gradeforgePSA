(() => {
  const form=document.getElementById('ggiq-batch-form');
  if (!form) return;
  const input=document.getElementById('ggiq-batch-file'), submit=document.getElementById('ggiq-batch-submit'), status=document.getElementById('ggiq-batch-status'), results=document.getElementById('ggiq-batch-results'), body=document.getElementById('ggiq-batch-rows'), exportButton=document.getElementById('ggiq-batch-export');
  let rows=[];
  const cell=(row,value)=>{const td=document.createElement('td');td.textContent=String(value??'—');row.append(td);return td;};
  function render() {
    body.replaceChildren();
    for (const r of rows) {
      const tr=document.createElement('tr');
      cell(tr,r.card); cell(tr,r.conservative==null?'Unavailable':String(r.conservative)+(r.optimistic!=null?'–'+r.optimistic:''));cell(tr,String(r.psa10??r.status??'').replaceAll('_',' '));
      const td=cell(tr,'');td.textContent='';
      if (typeof r.id==='string' && /^[a-zA-Z0-9]+$/.test(r.id)) {
        const button=document.createElement('button');button.type='button';button.className='btn btn-secondary';button.textContent='View report';
        button.addEventListener('click',async()=>{button.disabled=true;try {const rec=await api('/api/history/'+encodeURIComponent(r.id),{headers:analysisHeaders(r.analysis_instance)});displayPSAData({...rec.result,id:rec.id,label:rec.label});document.querySelector('[data-tab="psa-data"]')?.click();window.scrollTo(0,0);}catch(err){status.textContent=err.message;}finally{button.disabled=false;}});
        td.append(button);
      }
      body.append(tr);
    }
    results.hidden=!rows.length;
  }
  form.addEventListener('submit',async e=>{
    e.preventDefault();
    if(submit.disabled||!input.files.length)return;
    if(input.files[0].size>30*1024*1024){status.textContent='ZIP exceeds the 30 MB upload limit.';return;}
    submit.disabled=true;input.disabled=true;status.textContent='Analyzing batch. Each card is inspected in sequence.';rows=[];render();
    try {
      const data=new FormData();data.append('archive',input.files[0]);
      const response=await api('/api/batch',{method:'POST',body:data});
      if(!Array.isArray(response.results))throw new Error('Unexpected batch response');
      rows=response.results;rows.forEach(r=>window.GGIQHistory?.remember(r.id,r.analysis_instance));render();status.textContent=rows.length+' card(s) analyzed. Limited photographic coverage may prevent a grade estimate.';
    }catch(err){status.textContent='Batch analysis failed: '+err.message;}
    finally{submit.disabled=false;input.disabled=false;}
  });
  exportButton.addEventListener('click',()=>{
    if(!rows.length)return;
    const quote=value=>{let s=String(value??'');if(/^[\s]*[=+\-@]/.test(s)||/^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
    const csv=[['Card','Analysis ID','Status','Conservative ceiling','Optimistic ceiling','PSA 10 assessment'],...rows.map(r=>[r.card,r.id,r.status,r.conservative,r.optimistic,r.psa10])].map(r=>r.map(quote).join(',')).join('\r\n');
    const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');a.href=url;a.download='gemgradeiq-batch.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
})();