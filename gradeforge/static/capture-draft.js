// Only a random reference, optional guidance choice and routing/retry information go into tab storage.
window.captureDraft = function({selected,valid,reverseLight,refresh,active,getStrategy,restoreStrategy}){
    const store='ggiq-capture-v1', endpoint='/api/smart/draft';
    const el=id=>document.getElementById(id);
    const save=el('draft-save'), resume=el('draft-resume'), discard=el('draft-delete');
    const note=el('draft-status');
    let draft, running=false, revision=0, snapshot, timeout;
    try {
        draft=JSON.parse(sessionStorage.getItem(store));
        sessionStorage.removeItem(store);
        if(draft?.expires>Date.now())sessionStorage.setItem(store,JSON.stringify(draft));
        else draft=null;
    } catch {return;}
    function render(){
        save.hidden=!selected().length;
        save.disabled=running || submitting || !selected().every(valid);
        resume.hidden=!draft || !!selected().length;
        discard.hidden=!draft;
        resume.disabled=discard.disabled=running || submitting;
    }
    function remember(value){
        clearTimeout(timeout);
        draft=value;
        if(value){
            sessionStorage.setItem(store,JSON.stringify(value));
            timeout=setTimeout(()=>{
                remember(null);
                note.textContent='Temporary save expired. Photos in this tab are unchanged.';
            },Math.max(0,value.expires-Date.now()));
        }else{
            snapshot=null;
            sessionStorage.removeItem(store);
        }
        render();
    }
    function headers(ref){
        return {...analysisHeaders(ref.analysis_instance),'X-Capture-Key':ref.key};
    }
    async function clear(){
        if(!draft)return;
        const ref=draft;
        remember(null);
        note.textContent='';
        try{
            const r=await fetch(endpoint,{method:'DELETE',headers:headers(ref),keepalive:true});
            if(!r.ok && r.status!==404)throw Error();
        }catch{
            note.textContent='Could not confirm deletion. The temporary copy expires automatically.';
        }
    }
    function track(){
        snapshot=new Map(photoInputs.map(p=>[p.id,p.files[0]]));
    }
    function matches(){
        return snapshot && photoInputs.every(p=>snapshot.get(p.id)===p.files[0]);
    }
    save.onclick=async()=>{
        if(running || submitting || !selected().length || !selected().every(valid))return;
        const version=revision, body=new FormData(), strategy=getStrategy?.();
        const edited=new FormData();
        window.smartCapture.prepare(edited);
        if(edited.has('label'))body.set('card_hint',edited.get('label'));
        for(const p of selected())body.set(p.id,p.files[0],captureMethods.get(p.files[0]) || 'library');
        running=true; render();
        note.textContent='Saving selected photos…';
        try{
            const r=await fetch(endpoint,{method:'POST',body,headers:analysisHeaders(draft?.analysis_instance)});
            if(!r.ok)throw Error();
            const ref=await r.json();
            remember({...ref,strategy,expires:Date.now()+ref.ttl*1000});
            if(version!==revision || submitting){await clear();return;}
            track();
            note.textContent='Photos saved for 15 minutes. Return to Smart Analysis in this tab to resume.';
        }catch{
            note.textContent='Could not save. Keep this tab open. Temporary saves allow up to 64 MB.';
        }finally{running=false;render();}
    };
    resume.onclick=async()=>{
        if(!draft || running || submitting || selected().length)return;
        const ref=draft, version=revision;
        running=true;render();
        note.textContent='Restoring photos…';
        try{
            const r=await fetch(endpoint,{headers:headers(ref)});
            if(r.status===404){remember(null);note.textContent='Temporary photos unavailable or expired.';return;}
            if(!r.ok)throw Error();
            const photos=await r.formData();
            const hint=photos.get('card_hint');
            photos.delete('card_hint');
            if(!active() || draft!==ref || version!==revision || selected().length || submitting){
                note.textContent='Resume cancelled. Your current selection is unchanged.';return;
            }
            if(photos.has('back_light_1'))reverseLight(true);
            const inputs=[];
            for(const [slot,photo] of photos){
                const input=el(slot);
                if(!photoInputs.includes(input) || !(photo instanceof File))throw Error();
                const files=new DataTransfer();
                files.items.add(new File([photo],slot+'.jpg',{type:photo.type}));
                inputs.push({input,files,method:photo.name});
            }
            restoreStrategy?.(ref.strategy);
            for(const {input,files,method} of inputs){
                input.files=files.files;
                if(method!=='library')input.dataset.method=method;
            }
            for(const {input} of inputs)input.dispatchEvent(new Event('change',{bubbles:true}));
            if(hint){
                el('smart-name').value=hint;
                el('smart-name').dispatchEvent(new Event('input',{bubbles:true}));
            }
            track();
            note.textContent=ref.retry?'Restored. Check saved reports before retrying your last submission.':'Photos restored. Review the card details before submitting.';
        }catch{note.textContent='Unable to resume. Try again in your original session.';}
        finally{running=false;refresh();}
    };
    discard.onclick=clear;
    el('form').addEventListener('change',event=>{
        if(!photoInputs.includes(event.target))return;
        revision++;
        if(!selected().length)clear();
        if(snapshot && !matches())note.textContent='Selection changed. Save again to update the temporary copy.';
        render();
    });
    if(draft)remember(draft);
    render();
    return {render,clear,
        attempt(attempt){
            if(!draft || !matches())return;
            if(draft.retry){
                attempt.key=draft.retry;
                if(draft.instance)attempt.instance=draft.instance;
                else if(attempt.instance)remember({...draft,instance:attempt.instance});
            }else{
                remember({...draft,retry:attempt.key,instance:attempt.instance});
            }
        }
    };
};
