/* File inputs stay authoritative in both modes. Only transient advice lives here. */
(async()=>{
    'use strict';
    const el=id=>document.getElementById(id);
    if(!el('capture-modes')) return;
    let settings;
    try {
        const response=await fetch('/api/smart',{cache:'no-store'});
        if(!response.ok) return;
        settings=await response.json();
        if(!settings.enabled) return;
    } catch { return; }

    const form=el('form'), start=el('smart-start'), more=el('smart-more'), guide=el('smart-guidance');
    const required=new Set(photoInputs.filter(p=>p.required));
    const foundation=['front_full','back_full'];
    const side=id=>id.startsWith('back_')?'back':'front';
    const file=id=>el(id).files[0];
    const title=id=>el(id).getAttribute('aria-label');
    const comprehensive=el('mode-description').textContent;
    const smart='Start with the front and back of your card. GemGradeIQ will guide you through any additional photographs needed for a reliable grading assessment.';
    const evidence=el('smart-evidence');
    let active=false, expanded=false, next=null, revision=0, busy=false, pending=Promise.resolve();
    let assessed=new Map();
    let advice={}, controller, baseline=[], confirmed='', profiles=[];
    // Count trusted controls only, without recording text or photo contents.
    let began=null, actions=0, requests=0;
    document.addEventListener('click',event=>{
        if(!event.isTrusted || !event.target.closest('#form button,#guided-camera button,#form .upload-area'))return;
        began??=performance.now();
        actions++;
    },true);
    const selected=()=>photoInputs.filter(p=>p.files.length);
    const valid=p=>['ready','warning'].includes(uploadStates.get(p).status);
    const statuses=['centering','corners','edges','surface'];
    let draft;
    function blockReason(){
        const reason=photoBlock();
        if(reason)return reason;
        if(busy)return 'Checking your photos for grading. Please wait.';
        if(!retry.hidden)return 'The photo check was interrupted. Retry below. Your photos are still here.';
        if(next?.priority===100)return next.message;
        return '';
    }
    function refresh(){
        evidence.setAttribute("aria-busy",String(active && busy));
        draft?.render();
        if(!active)return;
        for(const p of photoInputs){
            const hide=!expanded && !foundation.includes(p.id) && !file(p.id) && next?.slot!==p.id;
            p.closest('.upload-item').classList.toggle('smart-fold',hide);
        }
        for(const section of form.querySelectorAll('.photo-section'))
            section.classList.toggle('smart-fold',!section.querySelector('.upload-item:not(.smart-fold)'));
        const reason=blockReason();
        el('go').disabled=submitting || !!reason;
        retryCheck.hidden=submitting || retry.hidden || !!photoBlock();
        if(!submitting)submitStatus.textContent=reason || 'Ready to analyze. '+(next?.message || '');
        el('smart-discard').hidden=!selected().length;
        el('smart-discard').disabled=submitting;
        start.disabled=busy || submitting;
        start.hidden=!window.guidedSession || (!nextSlot() && !busy);
        start.textContent=busy?'Checking photos…':next?'Capture '+title(next.slot):selected().length?'Resume guided capture':'Start guided capture';
    }
    // A supplemental lighting exposure is separate from all 23 standard views.
    // Reuse the upload lifecycle and preserve its assignment on mode changes.
    function reverseLight(show){
        const existing=el('back_light_1');
        if(existing){
            if(!show && !existing.files.length){
                photoInputs.splice(photoInputs.indexOf(existing),1);
                uploadStates.delete(existing);
                existing.closest('.upload-item').remove();
            }
            return;
        }
        if(!show)return;
        const item=document.createElement('div');
        item.className='upload-item';
        item.innerHTML=`<div class="upload-item-left"><label class="upload-area">
            <div class="upload-label">Back · side lighting</div>
            <div class="upload-hint"></div><div class="upload-instruction">Choose photo</div>
            <input type="file" id="back_light_1" name="back_light" accept="image/*">
            </label></div><div class="upload-item-right"><div class="upload-item-description">
            Keep the entire back in view. Move the light to one side without moving the card.</div></div>`;
        el('back_full').closest('.photo-section').append(item);
        const input=el('back_light_1');
        photoInputs.push(input);
        setupPhoto(input);
        window.bindCaptureCamera?.(input);
    }
    function display(){
        evidence.replaceChildren();
        const suggestions=Object.values(advice).flatMap(s=>s.suggestions).sort((a,b)=>b.priority-a.priority);
        next=suggestions[0]||null;
        if(next)requests++;
        reverseLight(next?.slot==='back_light_1' || expanded);
        for(const key of statuses){
            const tile=document.createElement('div'), label=document.createElement('strong');
            label.textContent=key[0].toUpperCase()+key.slice(1);
            const ready=['front','back'].every(s=>advice[s]?.ready[key]);
            tile.append(label,suggestions.some(s=>s.category===key)?'Photo recommended':ready?'Ready':'Unable to assess reliably');
            evidence.append(tile);
        }
        const limit=Object.values(advice).flatMap(s=>s.limitations || [])[0];
        guide.textContent=(next?.message || limit || 'Review your photos or select Analyze Card.')+
            ' Visible areas only. A limited report can use a credit. A single grade depends on verified evidence from both sides.';
    }
    let captureCard=null;
    function resetIdentity(){
        captureCard=null;
        profiles=[];
        el('smart-name').value=confirmed='';
        el('smart-options').replaceChildren();
        el('smart-match').textContent='';
        el('smart-identity').hidden=true;
    }
    function identify(result){
        captureCard=result.identified ? result.capture_card : null;
        el('smart-identity').hidden=false;
        const names=result.choices || [];
        confirmed=result.identified && names.length?names[0]:'';
        el('smart-match').textContent=confirmed?'We found your card. Check the match above.':
            names.length?'Possible matches. Choose a name or leave blank.':'You can continue without a card name.';
        el('smart-options').replaceChildren(...names.map(name=>new Option(name,name)));
        if(confirmed) el('smart-name').value=confirmed.slice(0,120);
    }
    async function check(current,changed){
        const request=new FormData();
        const pair=foundation.map(file);
        const inventory=new Map(selected().map(p=>[p.id,file(p.id)]));
        // A side-only check may retain advice only for an unchanged opposite side.
        const otherChanged=changed && [...new Set([...inventory.keys(),...assessed.keys()])]
            .some(id=>side(id)!==side(changed) && inventory.get(id)!==assessed.get(id));
        const both=otherChanged || changed?.endsWith("_closeup") || pair.some((v,i)=>v!==baseline[i]) || !changed || !advice.front || !advice.back;
        const slots=[...inventory.keys()].filter(id=>both || side(id)===side(changed)).sort();
        for(const id of slots)request.set(id,inventory.get(id));
        request.set('identify',both?'1':'0');
        request.set('finish',el('card_description').value);
        request.set('profiles',profiles.join('|'));
        const abort=controller=new AbortController();
        // Release guided capture as well as the button even if a stalled
        // transport ignores cancellation or never finishes reading the body.
        const timeout=setTimeout(()=>abort.abort(),60000);
        const cancelled=new Promise((_,reject)=>abort.signal.addEventListener(
            'abort',()=>reject(new Error('Check interrupted')),{once:true}));
        try{
            let response;
            for(const delay of [0,800,1800]){
                if(delay)await new Promise(resolve=>setTimeout(resolve,delay));
                if(current!==revision)return;
                response=await Promise.race([cancelled,fetch('/api/smart/check',
                    {method:'POST',body:request,signal:abort.signal})]);
                if(response.status!==429)break;
            }
            if(!response.ok)throw Error();
            const result=await Promise.race([cancelled,response.json()]);
            if(current!==revision || !active)return;
            if(selected().length!==inventory.size || selected().some(p=>inventory.get(p.id)!==file(p.id))){
                schedule();
                return;
            }
            const expectedSides=both?['back','front']:[side(changed)];
            if(JSON.stringify(result.slots)!==JSON.stringify(slots) ||
               JSON.stringify(Object.keys(result.sides).sort())!==JSON.stringify(expectedSides))
                throw Error('Incomplete photo check');
            if(both){
                if(pair.some((v,i)=>v!==baseline[i]) || changed?.endsWith("_closeup")){
                    const userName=el('smart-name').value;
                    const edited=userName && userName!==confirmed;
                    if(!edited)el('smart-name').value='';
                    identify(result);
                    if(edited){
                        el('smart-name').value=userName;
                        el('smart-match').textContent='Your entry is kept. Check it against the suggested matches.';
                    }
                }
                profiles=result.profiles || [];
                baseline=pair;
            }
            assessed=inventory;
            Object.assign(advice,result.sides);
            evidenceWarnings(advice);
            display();
        }catch{
            if(current!==revision)return;
            assessed.clear(); advice={}; baseline=[]; next=null;
            evidence.replaceChildren();
            guide.textContent='Check interrupted. Your photos are here. Retry the check before submitting a grading request.';
            el('smart-retry').hidden=false;
        }finally{
            clearTimeout(timeout);
            if(current===revision){busy=false;refresh();}
        }
    }
    function evidenceWarnings(sides) {
        const warnings = Object.assign({}, ...Object.values(sides).map(s=>s.photo_warnings || {}));
        for(const input of photoInputs){
            const state = uploadStates.get(input);
            if(!state?.evidenceNote) continue;
            const message = input.files.length && warnings[input.id];
            state.evidenceNote.hidden = !message;
            state.evidenceNote.textContent = message ? 'Review recommended. ' + message : '';
            state.qualityStatus.hidden = Boolean(message && state.status === 'ready');
        }
    }
    function schedule(changed){
        evidenceWarnings({});
        revision++;
        controller?.abort();
        if(!active){busy=false;return;}
        const current=revision;
        next=null; busy=false;
        el('smart-retry').hidden=true;
        evidence.replaceChildren();
        if(foundation.some((k,i)=>file(k)!==baseline[i]))resetIdentity();
        const missing=foundation.find(id=>!file(id));
        if(missing){
            reverseLight(expanded);
            assessed.clear(); advice={};baseline=[];
            guide.textContent=missing==='front_full'?'Photograph the front of your card.':'Flip the card over and photograph the back.';
            refresh();return;
        }
        // Replace stale checks as one unit when multiple inputs change at once.

        busy=true;guide.textContent='Checking the selected photos…';refresh();
        pending=(async()=>{
            await new Promise(resolve=>setTimeout(resolve,180));
            if(current!==revision)return;
            const deadline=performance.now()+30000;
            while(performance.now()<deadline && selected().some(p=>uploadStates.get(p).status==='pending')){
                await new Promise(resolve=>setTimeout(resolve,60));
                if(current!==revision)return;
            }
            if(!selected().every(valid)){
                retry.hidden=false;
                guide.textContent='Replace unreadable photos or retry the check.';
                busy=false;refresh();return;
            }
            await check(current,changed);
        })();
    }
    function mode(on){
        if(submitting || on===active)return;
        active=on; expanded=false; next=null;

        form.toggleAttribute('data-smart',on);
        el('smart-panel').hidden=!on;
        el('mode-smart').setAttribute('aria-pressed',String(on));
        el('mode-comprehensive').setAttribute('aria-pressed',String(!on));
        el('mode-description').textContent=on?smart:comprehensive;
        more.setAttribute('aria-expanded','false');
        more.textContent='Add more photos';
        for(const p of photoInputs){
            p.required=on?foundation.includes(p.id):required.has(p);
            p.closest('.ggiq-upload-card').querySelector('.upload-hint').textContent=
                p.required?'Required':on?'Additional view':'Optional';
        }

        el('card_description').closest('.form-section').classList.toggle('smart-fold',on);
        if(!on){reverseLight(false);assessed.clear(); advice={}; baseline=[]; resetIdentity();}
        schedule();
        updateReadiness();
    }
    const retry=document.createElement('button');
    retry.id='smart-retry';retry.type='button';retry.hidden=true;retry.textContent='Retry check';
    retry.onclick=()=>schedule();guide.after(retry);
    el('mode-smart').onclick=()=>mode(true);
    el('mode-comprehensive').onclick=()=>mode(false);
    more.onclick=()=>{
        expanded=!expanded;
        reverseLight(expanded || next?.slot==='back_light_1');
        more.setAttribute('aria-expanded',String(expanded));
        more.textContent=expanded?'Show fewer photos':'Add more photos';
        el('card_description').closest('.form-section').classList.toggle('smart-fold',!expanded);
        refresh();
    };
    el('smart-discard').onclick=()=>el('clear-photos').click();
    form.addEventListener('change',e=>{
        if(photoInputs.includes(e.target)){
            if(!selected().length){began=null;actions=requests=0;}
            else began??=performance.now();
        }
        if(!active)return;
        if(photoInputs.includes(e.target)) schedule(busy?null:e.target.id);
        if(e.target.id==='card_description')schedule();
    });

    function nextSlot(){
        return foundation.find(id=>!file(id)) || next?.slot;
    }
    start.onclick=()=>{const id=nextSlot(); if(id)window.guidedSession(el(id));};
    draft=window.captureDraft?.({selected,valid,reverseLight,refresh,active:()=>active});
    window.smartCapture={draft,
        priorLight(id){
            if(!['angled_1','angled_2'].includes(id))return null;
            const slots=['angled_1','angled_2'].filter(k=>file(k));
            const other=slots.find(k=>k!==id);
            if(!other || assessed.get(other)!==file(other) || assessed.get('front_full')!==file('front_full'))return null;
            return advice.front?.illumination?.['light'+(slots.indexOf(other)+1)]?.direction;
        },
        get captureCard(){return confirmed && el('smart-name').value===confirmed.slice(0,120) ? captureCard : null;},
        get lightingProfiles(){return profiles.slice();},
        get active(){return active;},refresh,blockReason,
        offer(slot){
            if(slot==='back_light_1')reverseLight(true);
            const target=el(slot);
            if(!active || !photoInputs.includes(target))return;
            if(!expanded && !foundation.includes(slot))more.click();
            target.closest('.upload-item').scrollIntoView({block:'center'});
            if(window.guidedSession)window.guidedSession(target);
            else target.click();
        },
        get instruction(){return next?.message || '';},
        async advance(target){
            for(let i=0;i<150 && uploadStates.get(target).status==='pending';i++)
                await new Promise(resolve=>setTimeout(resolve,60));
            if(!valid(target))return;
            if(!active)return;
            const missing=foundation.find(id=>!file(id));
            if(missing)return el(missing);
            const current=revision;
            await pending;
            if(current!==revision)return;
            if(active && next && !file(next.slot))return el(next.slot);
        },
        metrics(){
            if(began===null)return {};
            return {'X-Capture-Summary':[Math.round((performance.now()-began)/1000),actions,requests].join(',')};
        },
        prepare(body){
            // Do not feed auto-generated matches back into the OCR evidence.
            const name=el('smart-name').value.trim();
            if(name && name!==confirmed.slice(0,120))body.set('label',name);
        }
    };
    // A late configuration response must not submit already selected files for preview.
    if(settings.default && !selected().length && !submitting &&
       !el('card_description').value && !el('card_condition').value) mode(true);
    el('capture-modes').hidden=false;
})();
