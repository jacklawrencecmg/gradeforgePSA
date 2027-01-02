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
    const smart='Place the card on a clean flat surface and hold the phone above it. Follow the guides and flip the card once. Photos are taken automatically when the camera is ready. Use Photo upload for pictures you already have.';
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
    // A strategy changes navigation only. Never drop evidence, alter the
    // submission contract or treat a shorter guided session as complete.
    const pilot=settings.adaptive_profiles===true;
    const choice=el('capture-strategy');
    const strategies=new Map([
        ['quick','Screen first. Guidance pauses for optional single-area details. A limited assessment may have no grade.'],
        ['smart','Follow one recommendation at a time as each photo is checked.'],
        ['precision','Review every recommended view together. Follow the priority order or choose a specific area.']
    ]);
    let strategy='smart', outstanding=new Set(), experience='flat', scanReport=null;
    function chooseStrategy(value){
        strategy=pilot && strategies.has(value)?value:'smart';
        choice.value=strategy;
        el('strategy-note').textContent=strategies.get(strategy);
    }
    if(pilot){
        el('capture-profiles').hidden=false;
        chooseStrategy('smart');
        choice.onchange=()=>{
            chooseStrategy(choice.value);
            // Rerank only a complete, current response. An in-flight check will
            // render using the new choice when its inventory has been verified.
            if(active && !busy && retry.hidden && advice.front && advice.back)display(false);
            refresh();
        };
    }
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
            const expose=strategy==='precision' && outstanding.has(p.id);
            const hide=!expose && !expanded && !foundation.includes(p.id) && !file(p.id) && next?.slot!==p.id;
            p.closest('.upload-item').classList.toggle('smart-fold',hide);
        }
        for(const section of form.querySelectorAll('.photo-section'))
            section.classList.toggle('smart-fold',!section.querySelector('.upload-item:not(.smart-fold)'));
        const reason=blockReason();
        el('go').disabled=submitting || !!reason;
        retryCheck.hidden=submitting || retry.hidden || !!photoBlock();
        if(!submitting)submitStatus.textContent=reason || next?.message || 'Select Analyze Card to continue.';
        el('smart-discard').hidden=!selected().length;
        el('smart-discard').disabled=submitting;
        choice.disabled=submitting;
        start.disabled=busy || submitting;
        start.hidden=!window.guidedSession || (!nextSlot() && !busy);
        start.textContent=busy?'Checking photos…':next?'Capture '+title(next.slot):selected().length?'Resume guided capture':'Scan Card';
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
    // Count actionable views once. One exposure can resolve several gaps,
    // and the estimate must be discarded whenever the inventory changes.
    const attempts=new Map();
    let remaining=0;
    function actionable(items){
        // One supplemental exposure and one deliberate retry for an unchanged
        // gap. A refresh is not an attempt. A new gap or primary starts fresh.
        for(const key of attempts.keys()){
            if(!items.some(item=>item.slot===key))attempts.delete(key);
        }
        return items.filter(item=>{
            const key=item.slot;
            if(foundation.includes(key) || item.priority===100)return true;
            const exposure=el(key)?.files[0];
            if(!exposure){attempts.delete(key);return true;}
            const gap=JSON.stringify([item.category,item.targets,item.message]);
            const last=attempts.get(key);
            const count=last?.gap===gap ? last.count+Number(last.exposure!==exposure) : 1;
            attempts.set(key,{gap,exposure,count});
            return count<2;
        });
    }
    function estimate(){
        const n=remaining;
        if(!n)return '';
        return n===1?'1 photo recommended now.':n+' photos recommended now.';
    }
    function priority(a,b){
        const gain=item=>new Set(item.targets || []).size;
        const important=item=>foundation.includes(item.slot) || item.priority>=85;
        // Never put an optional detail ahead of a blocked primary or flagged
        // defect. Prefer broad-coverage shots during screening.
        if(strategy==='quick' && !important(a) && !important(b) && gain(a)!==gain(b))
            return gain(b)-gain(a);
        return b.priority-a.priority || gain(b)-gain(a);
    }
    function screeningPause(){
        return strategy==='quick' && next && !foundation.includes(next.slot) &&
            next.priority<85 && (next.targets?.length || 0)<2;
    }
    function wantsReverse(){
        return expanded || next?.slot==='back_light_1' ||
            (strategy==='precision' && outstanding.has('back_light_1'));
    }
    function display(countRequest=true){
        evidence.replaceChildren();
        const all=Object.values(advice).flatMap(s=>s.suggestions);
        const suggestions=actionable(all).sort(priority);
        outstanding=new Set(suggestions.map(item=>item.slot));
        remaining=outstanding.size;
        const paused=suggestions.length<all.length;
        next=suggestions[0]||null;
        if(next && countRequest)requests++;
        reverseLight(wantsReverse());
        for(const key of statuses){
            const tile=document.createElement('div'), label=document.createElement('strong');
            label.textContent=key[0].toUpperCase()+key.slice(1);
            const ready=['front','back'].every(s=>advice[s]?.ready[key]);
            tile.append(label,suggestions.some(s=>s.category===key)?'Photo recommended':ready?'Ready':'Unable to assess reliably');
            evidence.append(tile);
        }
        const faces=['front','back'].map(side=>advice[side]);
        const outlines=faces.filter(s=>s.structure==='visible_outline_only').length;
        const complete=outlines===2 && !paused && !next && faces.every(s=>statuses.every(key=>s.ready[key]));
        const scope=document.createElement('p');
        scope.id='smart-scope';
        scope.style.gridColumn='1 / -1';
        const structure=['Unable to assess','Visible outline on one side only','Visible outlines only'][outlines];
        const overall=next?estimate():complete?'Ready for analysis.':'Limited assessment only.';
        scope.textContent='Structure: '+structure+'. Grading evidence: '+overall;
        evidence.append(scope);
        const limit=paused?'The same evidence is still missing. Review your photos or proceed with a limited assessment.':faces.flatMap(s=>s.limitations || [])[0];
        guide.textContent=(screeningPause()?'Screening paused. Continue for more detail. ':'')+
            (next?.message || limit || 'Review your photos or select Analyze Card.')+
            ' Visible areas only. A limited report can use a credit. A single grade depends on verified evidence from both sides.';
    }
    let captureCard=null, identityFront=null, selection='';
    el('smart-name').addEventListener('input',()=>{selection=el('smart-name').value;});
    function resetIdentity(){
        captureCard=null;
        if(identityFront!==file('front_full'))selection='';
        identityFront=file('front_full');
        el('scan-candidates').replaceChildren();
        profiles=[];
        confirmed='';el('smart-name').value=selection;
        el('smart-options').replaceChildren();
        el('smart-match').textContent='';
        el('smart-identity').hidden=true;
    }
    function identify(result){
        captureCard=result.identified ? result.capture_card : null;
        el('smart-identity').hidden=false;
        const names=result.choices || [];
        confirmed=result.identified && names.length?names[0]:'';
        const status=el('smart-match');
        const messages={
            reverse:'This looks like the back. Check the front photo.',
            printing:'Check the parallel or finish before choosing a match.',
            probable:'Possible match. Check the card number and finish.',
            corroborated:'Artwork and printed details agree. Check the match.',
            set:'Only the set or product was recognized. The back may help.',
            unavailable:'Card scan unavailable. You can still analyze your photos.'
        };
        status.textContent=(!names.length && partialCardText(result)) || messages[result.scan_status] ||
            (names.length?'Choose a possible match or leave blank.':'No reliable match yet. You can still analyze your photos.');
        el('smart-options').replaceChildren(...names.map(name=>new Option(name,name)));
        const list=el('scan-candidates');
        list.replaceChildren();
        for(const [i,name] of names.slice(0,3).entries()){
            const button=document.createElement('button');
            button.type='button';
            const thumb=result.thumbnails?.[i];
            if(thumb){
                const img=new Image();
                img.alt='Catalog reference';img.width=56;
                img.src='data:image/jpeg;base64,'+thumb;
                button.append(img);
            }
            button.append(document.createTextNode('Use '+name));
            button.onclick=()=>{
                el('smart-name').value=selection=name;
                status.textContent='Your selection is saved for this scan. Edit the name to correct it.';
                list.replaceChildren();
            };
            list.append(button);
        }
        el('smart-name').value=selection || confirmed.slice(0,120);
        if(selection)status.textContent='Your entry is kept. Check it against the suggested matches.';
    }
    async function check(current,changed,frontOnly=false){
        const request=new FormData();
        const pair=foundation.map(file);
        const inventory=new Map(selected().map(p=>[p.id,file(p.id)]));
        // A side-only check may retain advice only for an unchanged opposite side.
        const otherChanged=changed && [...new Set([...inventory.keys(),...assessed.keys()])]
            .some(id=>side(id)!==side(changed) && inventory.get(id)!==assessed.get(id));
        const both=document.getElementById("guided-camera")?.open || otherChanged || changed?.endsWith("_closeup") || pair.some((v,i)=>v!==baseline[i]) || !changed || !advice.front || !advice.back;
        const slots=[...inventory.keys()].filter(id=>both || side(id)===side(changed)).sort();
        for(const id of slots)request.set(id,inventory.get(id));
        request.set('identify',both && !frontOnly?'1':'0');
        request.set('finish',el('card_description').value);
        request.set('profiles',profiles.join('|'));
        request.set('experience',experience);
        if(window.scanCameraReport){
            try{
                const packed=JSON.stringify(window.scanCameraReport);
                if(packed.length<=800)request.set('camera',packed);
            }catch{}
        }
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
            const expectedSides=frontOnly?['front']:both?['back','front']:[side(changed)];
            if(JSON.stringify(result.slots)!==JSON.stringify(slots) ||
               JSON.stringify(Object.keys(result.sides).sort())!==JSON.stringify(expectedSides))
                throw Error('Incomplete photo check');
            if(frontOnly){
                // An interim face cannot authorize a grade or overwrite a match.
                const face=result.sides.front;
                const candidates=face.suggestions.filter(item=>side(item.slot)==='front' &&
                    photoInputs.includes(el(item.slot)) && !file(item.slot));
                const stop=result.readiness?.capture_limit_reached || face.suggestions.some(item=>item.priority===100);
                next=stop ? null : candidates.sort(priority)[0] || null;
                remaining=stop ? 0 : candidates.length;
                if(next)requests++;
                guide.textContent=next?.message || 'Flip the card once and scan the back.';
                return;
            }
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
            // A partial response cannot certify the whole inventory or request a flip.
            scanReport=both ? result.readiness || null : null;
            showReadiness(scanReport);
            evidenceWarnings(advice);
            display();
        }catch{
            if(current!==revision)return;
            assessed.clear(); advice={}; baseline=[]; next=null; scanReport=null;
            evidence.replaceChildren();
            showReadiness(null);
            guide.textContent='Check interrupted. Your photos are here. Retry the check before submitting a grading request.';
            el('smart-retry').hidden=false;
        }finally{
            clearTimeout(timeout);
            if(current===revision){busy=false;refresh();}
        }
    }
    function showReadiness(report){
        const node=el('scan-readiness');
        if(!node)return;
        if(!active || !report?.summary){node.hidden=true;node.textContent='';return;}
        const parts=[report.summary];
        if(report.camera?.note)parts.push(report.camera.note);
        if(Number.isFinite(report.coverage))
            parts.push(Math.round(report.coverage*100)+'% of listed checks assessed. '+(report.coverage_meaning || ''));
        node.textContent=parts.join(' ');
        node.hidden=false;
    }
    function setExperience(value){
        experience=value==='stand'?'stand':'flat';
        el('scan-flat')?.setAttribute('aria-pressed',String(experience==='flat'));
        el('scan-stand')?.setAttribute('aria-pressed',String(experience==='stand'));
        const note=el('scan-experience-note');
        if(note)note.textContent=experience==='stand'
            ?'Keep the stand outside the card. Covered areas stay uninspected and are not marked clean.'
            :'Place the card on a clean, flat, non-reflective surface. Hold the phone above it. Flip the card once.';
        form.dataset.scan=experience;
    }
    el('scan-flat')?.addEventListener('click',()=>setExperience('flat'));
    el('scan-stand')?.addEventListener('click',()=>setExperience('stand'));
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
        scanReport=null;
        showReadiness(null);
        evidenceWarnings({});
        revision++;
        controller?.abort();
        if(!active || !changed || foundation.includes(changed))attempts.clear();
        if(!active){busy=false;return;}
        const current=revision;
        next=null; busy=false; outstanding.clear(); remaining=0;
        el('smart-retry').hidden=true;
        evidence.replaceChildren();
        if(identityFront!==file('front_full') || file('back_full')!==baseline[1])resetIdentity();
        if(file('front_full') && !file('back_full')){
            const scan=uploadStates.get(el('front_full')).verdict?.scan;
            if(scan)identify(scan);
        }
        const missing=foundation.find(id=>!file(id));
        if(missing){
            reverseLight(expanded);
            assessed.clear(); advice={};baseline=[]; scanReport=null;
            showReadiness(null);
            guide.textContent=missing==='front_full'?'Place the card face up and hold the phone above it.':'Flip the card once and scan the back.';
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
        reverseLight(wantsReverse());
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
    start.onclick=()=>{const id=nextSlot(); if(id)window.guidedSession(el(id),true);};
    draft=window.captureDraft?.({selected,valid,reverseLight,refresh,active:()=>active,
        getStrategy:()=>pilot?strategy:undefined,restoreStrategy:chooseStrategy});
    window.smartCapture={draft,
        frontResult(target,result){
            if(!active || target!==el('front_full') || file('back_full') || !file('front_full'))return;
            identify(result);
        },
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
        get instruction(){return next ? next.message+' '+estimate() : '';},
        finishScan(){
            if(!active || submitting || document.hidden || next || blockReason() ||
               scanReport?.status!=='ready_to_analyze' || scanReport.next ||
               scanReport.capture_limit_reached || scanReport.photographs!==selected().length ||
               selected().length!==assessed.size || !foundation.every(file) ||
               !selected().every(p=>assessed.get(p.id)===file(p.id) && valid(p)))return;
            scanReport=null;
            form.requestSubmit(el('go'));
        },
        async advance(target, guided=false, stillCurrent=()=>true){
            for(let i=0;i<150 && uploadStates.get(target).status==='pending';i++)
                await new Promise(resolve=>setTimeout(resolve,60));
            if(!valid(target) || !active || !stillCurrent())return;
            const missing=foundation.find(id=>!file(id));
            const current=revision;
            if(missing){
                // Before the flip, only commit to more front views when the scan
                // supports the side assignment. Unknown cards can still proceed.
                const scan=uploadStates.get(el('front_full')).verdict?.scan;
                if(guided && missing==='back_full' && strategy!=='quick' &&
                   scan && scan.scan_status!=='reverse' && (scan.choices?.length || scan.partial_identity?.product?.length) &&
                   selected().every(p=>side(p.id)==='front' && valid(p))){
                    busy=true;
                    refresh();
                    await check(current,target.id,true);
                    if(current!==revision || !active || !stillCurrent() || !retry.hidden)return;
                    if(next)return el(next.slot);
                }
                return el(missing);
            }
            await pending;
            if(current!==revision || scanReport?.capture_limit_reached)return;
            if(active && next && !screeningPause() && !file(next.slot))return el(next.slot);
        },
        metrics(){
            if(began===null)return {};
            return {...(pilot && active?{'X-Capture-Strategy':strategy}:{}),'X-Capture-Summary':[Math.round((performance.now()-began)/1000),actions,requests].join(',')};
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
