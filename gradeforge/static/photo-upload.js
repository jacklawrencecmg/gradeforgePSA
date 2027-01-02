// One controller per page. The original File remains the only upload source.
window.GemPhotos = (() => {
    'use strict';
    function select(input,file){
        if(!file)return;
        const transfer=new DataTransfer();
        transfer.items.add(file);
        input.files=transfer.files;
        input.dispatchEvent(new Event('change',{bubbles:true}));
    }
    // A reverse full view uses the front only to rule out a repeated face.
    // Reverse close-ups still register against the reverse full view.
    function referenceInput(input) {
        return document.getElementById(input.id.startsWith('back_') && input.id!=='back_full'?'back_full':'front_full');
    }
    function mount(analysisForm,{
        onStatus, primaryOnly=false, endpoint='/api/photo/capture-check',
        accepted=result=>result.accepted===true,
        readyText='Ready for submission. Final grading verifies all evidence.',
        timeoutText='Backend check timed out. Final grading will verify this photo.'
    }){
        const photoInputs = Array.from(analysisForm.querySelectorAll('.upload-area input[type="file"]'));
        const uploadStates = new Map();
        const captureMethods = new WeakMap();
        const capturePreflight = window.capturePreflight = new WeakMap();
        // Bound simultaneous CPU-heavy preflights; cancelled queued requests never upload.
        let preflightActive=0;
        const preflightQueue=[];
        function drainPreflight(){
            while(preflightActive<2 && preflightQueue.length){
                const job=preflightQueue.shift();
                if(job.signal.aborted || performance.now()>=job.deadline){job.reject(new Error('Cancelled'));continue;}
                preflightActive++;
                fetch(endpoint,{method:'POST',body:job.body,signal:job.signal})
                    .then(job.resolve,job.reject).finally(()=>{preflightActive--;drainPreflight();});
            }
        }
        function queuedPreflight(body,signal){
            return new Promise((resolve,reject)=>{preflightQueue.push({body,signal,resolve,reject,deadline:performance.now()+15000});drainPreflight();});
        }
        const referenceFor = input => primaryOnly ? input : referenceInput(input);

        function inspectPhoto(img) {
            const warnings = [];
            const w = img.naturalWidth, h = img.naturalHeight;
            if (Math.min(w, h) < 600) warnings.push('Low resolution: use a higher-resolution photo.');
            // Sample a small copy; never modify the original evidence sent for grading.
            const canvas = document.createElement('canvas');
            const scale = Math.min(1, 256 / Math.max(w, h));
            canvas.width = Math.max(1, Math.round(w * scale));
            canvas.height = Math.max(1, Math.round(h * scale));
            const ctx = canvas.getContext('2d', {willReadFrequently: true});
            if (!ctx) return {warnings, score:null};
            ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
            const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
            const cw = canvas.width, ch = canvas.height, n = cw * ch;
            const gray = new Float32Array(n);
            let sum = 0, white = 0, dark = 0;
            for (let i = 0; i < n; i++) {
                const p = i * 4;
                const y = .299 * pixels[p] + .587 * pixels[p+1] + .114 * pixels[p+2];
                gray[i] = y; sum += y;
                if (y > 250) white++;
                if (y < 12) dark++;
            }
            if (sum/n < 42 || dark/n > .65) warnings.push('Possible poor lighting: use bright indirect light.');
            if (white/n > .45) warnings.push('Possible overexposure or glare: adjust the light and check the card surface.');
            let a = 0, b = 0, count = 0;
            for (let y=1; y<ch-1; y++) for (let x=1; x<cw-1; x++) {
                const i = y*cw+x, lap = 4*gray[i]-gray[i-1]-gray[i+1]-gray[i-cw]-gray[i+cw];
                a += lap; b += lap*lap; count++;
            }
            const sharpness = count ? Math.max(0,b/count-(a/count)**2) : 0;
            if (sharpness < 30) warnings.push('Possible blur: steady the camera and refocus.');
            const clamp = n => Math.max(0,Math.min(1,n));
            const score=Math.round(100*(.35*clamp(Math.min(w,h)/1200)+.35*clamp(sharpness/60)+.15*clamp((sum/n)/70)+.15*clamp(1-white/n)));
            return {warnings,score};
        }

        const viewer=document.createElement('dialog');
        viewer.id='photo-viewer';
        viewer.setAttribute('aria-label','Enlarged photo');
        viewer.innerHTML='<form method="dialog"><button type="button" class="btn" aria-pressed="false">Zoom</button><button class="btn">Close</button></form><div><img alt=""></div>';
        document.body.append(viewer);
        const zoom=viewer.querySelector('button'), large=viewer.querySelector('img');
        zoom.onclick=()=>zoom.setAttribute('aria-pressed',large.classList.toggle('magnified'));
        viewer.onclose=()=>{large.removeAttribute('src');large.classList.remove('magnified');zoom.setAttribute('aria-pressed','false');};
        function setupPhoto(input) {
            const area = input.closest('.upload-area');
            const slot = input.dataset.slot || input.id;
            if(!area.querySelector('.upload-label')){
                for(const key of ['label','hint','instruction']){
                    const part=document.createElement('div');
                    part.className='upload-'+key;
                    part.textContent=key==='label'?input.getAttribute('aria-label'):'';
                    area.insertBefore(part,input);
                }
            }
            const host = input.closest('.upload-item-left');
            const instruction = area.querySelector('.upload-instruction');
            const title = area.querySelector('.upload-label').textContent.trim();
            host.classList.add('ggiq-upload-card');
            const kind=input.required?'required':'optional';
            host.dataset.photoRequirement=kind;
            const hint=area.querySelector('.upload-hint');
            hint.classList.remove('ggiq-photo-required','ggiq-photo-optional');
            hint.classList.add('ggiq-photo-tag','ggiq-photo-'+kind);
            hint.textContent=input.required?'Required':'Optional';
            hint.id=input.id+'-requirement';
            input.setAttribute('aria-describedby', [input.getAttribute('aria-describedby'),hint.id].filter(Boolean).join(' '));
            input.setAttribute('aria-label', title);
            const frame = document.createElement('div');
            frame.className = 'upload-frame';
            const placeholder = document.createElement('div');
            placeholder.className = 'upload-placeholder';
            placeholder.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="3" y="5" width="18" height="15" rx="3"/><circle cx="12" cy="12.5" r="4"/><path d="M8 5l1.5-2h5L16 5"/></svg><span>Choose or take a photo</span>';
            const img = document.createElement('img');
            img.alt = title + ' photo preview'; img.hidden = true;
            frame.append(placeholder, img);
            if(viewer.showModal) {
                img.tabIndex=0;
                img.setAttribute('role','button');
                img.setAttribute('aria-label','Enlarge '+title);
                img.onclick=event=>{
                    event.preventDefault();
                    large.alt=img.alt; large.src=img.src;
                    viewer.showModal();
                    large.parentElement.scrollTo(0,0);
                };
                img.onkeydown=event=>{
                    if(['Enter',' '].includes(event.key)){event.preventDefault();img.click();}
                };
            }
            area.insertBefore(frame, input);
            const status = document.createElement('div');
            status.className = 'photo-status';
            status.setAttribute('role', 'status');
            const actions = document.createElement('div');
            actions.className = 'photo-actions'; actions.hidden = true;
            const replace = document.createElement('button');
            replace.type = 'button'; replace.textContent = 'Replace Photo';
            replace.setAttribute('aria-label','Replace Photo — '+title);
            const remove = document.createElement('button');
            if(input.dataset.removeId)remove.id=input.dataset.removeId;
            remove.type = 'button'; remove.textContent = 'Remove Photo'; remove.className = 'remove-photo-btn';
            remove.setAttribute('aria-label','Remove '+title+' photo');
            remove.innerHTML='<span aria-hidden="true">✕</span> Remove';
            const quality=document.createElement('div'); quality.hidden=true;
            const qualityLabel=document.createElement('p');
            const gauge=document.createElement('progress'); gauge.className='photo-quality-gauge'; gauge.max=100; gauge.setAttribute('aria-label','Photo quality indicator');
            quality.append(qualityLabel,gauge);
            actions.append(remove); host.append(actions,status,quality,replace);
            replace.hidden=true; replace.className='btn';
            replace.style.marginTop='10px';
            const state = {url:null, version:0, status:'empty'};
            state.evidenceNote = document.createElement("div");
            state.evidenceNote.className = "evidence-note";
            state.evidenceNote.dataset.state = "warning";
            state.evidenceNote.hidden = true;
            state.evidenceNote.setAttribute("role", "status");
            status.after(state.evidenceNote);
            state.qualityStatus = status;
            uploadStates.set(input, state);
            const setStatus = (kind, message) => {
                clearTimeout(state.timer);
                if(kind==='pending')state.timer=setTimeout(()=>{
                    if(state.status!=='pending')return;
                    const message=state.decoded?timeoutText:'Photo could not be decoded in time. Replace to retry.';
                    state.abort?.abort();
                    if(!state.decoded)input.setCustomValidity(message);
                    setStatus(state.decoded?'warning':'error',message);
                },25000);
                else if(kind==='ready'||kind==='warning') input.setCustomValidity('');
                if(state.verdict?.scan && (kind==='ready'||kind==='warning'))
                    window.smartCapture?.frontResult?.(input,state.verdict.scan);
                state.status=kind; status.dataset.state=kind; status.textContent=message; onStatus(input,state,img); };
            function clearPreview() {
                state.version++;
                state.decoded=false; state.verdict=null;
                state.abort?.abort();
                img.onload=null; img.onerror=null;
                img.removeAttribute('src'); img.hidden=true;
                if (state.url) URL.revokeObjectURL(state.url);
                state.url=null; placeholder.hidden=false; actions.hidden=true; quality.hidden=true; replace.hidden=true; host.classList.remove('has-photo');
                instruction.textContent=host.querySelector('.gc-launch')?'Automatic capture':'Click to upload photo';
                setStatus('empty','');
                input.setCustomValidity('');
            }
            if(input.dataset.drop!==undefined){
                area.addEventListener('dragover',event=>event.preventDefault());
                area.addEventListener('drop',event=>{
                    event.preventDefault();
                    select(input,event.dataTransfer.files[0]);
                });
            }
            replace.addEventListener('click', () => input.click());
            remove.addEventListener('click', () => { input.value=''; input.dispatchEvent(new Event('change',{bubbles:true})); input.focus(); });
            input.addEventListener('change', () => {
                clearPreview();
                const file=input.files[0];
                const captureWarning=input.dataset.captureWarning;
                delete input.dataset.captureWarning;
                if(file && input.dataset.method) captureMethods.set(file,input.dataset.method);
                delete input.dataset.method;
                if (!file) return;
                const version=state.version;
                actions.hidden=false; replace.hidden=false; host.classList.add('has-photo');
                instruction.textContent=file.name;
                setStatus('pending','Checking photo quality…');
                state.url=URL.createObjectURL(file);
                img.onload=async () => {
                    if (version !== state.version) return;
                    state.decoded=true;
                    img.hidden=false; placeholder.hidden=true;
                    let warnings=[], score=null;
                    try { const measured=inspectPhoto(img); warnings=measured.warnings; score=measured.score; } catch (_) { warnings=['Automatic quality check unavailable. Inspect the photo manually.']; }
                    if(captureWarning) warnings.unshift(captureWarning);
                    else if(!captureMethods.has(file)) {
                        try {
                            const issue=window.checkPhotoRegion(slot,img);
                            if(issue) warnings.unshift(issue);
                        } catch (_) { warnings.push('Check the framing before submitting.'); }
                    }
                    if (score !== null) { quality.hidden=false; qualityLabel.textContent='Preview quality'; gauge.value=score; }
                    if (file.size > 30*1024*1024 || file.size === 0) { const message='Retake required: choose a nonempty image under 30 MB.'; setStatus('error',message); input.setCustomValidity(message); return; }
                    // Guided capture already checks the same original bytes before attachment.
                    const primary=referenceFor(input);
                    const reference=primary===input?undefined:primary?.files[0];
                    const verified=primaryOnly ? null : capturePreflight.get(file);
                    if(verified?.scan)state.verdict={scan:verified.scan};
                    if (verified?.slot!==slot || verified.reference!==reference) {
                        const body=new FormData();
                        if(!primaryOnly && slot==='front_full' && window.smartCapture?.active)
                            body.set('scan','1');
                        body.set('slot',slot); body.set('photo',file);
                        if(primary!==input && reference)body.set('primary',reference);
                        const abort=state.abort=new AbortController();
                        const timeout=setTimeout(()=>abort.abort(),15000);
                        try {
                            const response=await queuedPreflight(body,abort.signal);
                            if(!response.ok)throw Error();
                            const result=await response.json();
                            if(version!==state.version || state.status!=='pending')return;
                            state.verdict=result;
                            if(!accepted(result))warnings.unshift(result.reason || 'Backend evidence check incomplete.');
                            else if(version===state.version && (primary===input || primary?.files[0]===reference))capturePreflight.set(file,{slot,reference,scan:result.scan});
                        } catch { warnings.unshift('Backend check unavailable. Review this photo before analysis.'); }
                        finally {clearTimeout(timeout);}
                        if(version!==state.version || state.status!=='pending')return;
                        if(primary!==input && primary?.files[0]!==reference)warnings.unshift('Primary photo changed. Region matching must be verified during analysis.');
                    }
                    setStatus(warnings.length?'warning':'ready', warnings.length?'Review recommended. '+warnings[0]:readyText);
                };
                img.onerror=() => {
                    if (version !== state.version) return;
                    const message='Retake required: image cannot be decoded. Choose a JPEG, PNG or supported image.';
                    setStatus('error',message); input.setCustomValidity(message);
                };
                img.src=state.url;
            });
        }
        photoInputs.forEach(setupPhoto);
        analysisForm.addEventListener('change',event=>{
            const primary=event.target;
            if(!['front_full','back_full'].includes(primary.id))return;
            for(const dependent of photoInputs){
                if(dependent!==primary && dependent.files[0] && referenceFor(dependent)===primary)
                    dependent.dispatchEvent(new Event('change',{bubbles:true}));
            }
        });
        return {photoInputs,uploadStates,captureMethods,setupPhoto};
    }
    return {mount,select,referenceInput};
})();
