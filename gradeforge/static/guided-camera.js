/* Preview coordinates only. The saved frame never includes the guide or sample canvas. */
(() => {
  'use strict';
  const slotFor = target => target.dataset.slot || target.id;
  const slots = document.querySelectorAll('#form .upload-area input[type=file]');
  if (!slots.length || !window.HTMLDialogElement?.prototype.showModal) return;
  const dialog = document.createElement('dialog');
  dialog.id = 'guided-camera';
  dialog.setAttribute('aria-labelledby','gc-title');
  dialog.innerHTML = `
    <header><h2 id="gc-title"></h2><button type="button" id="gc-close" aria-label="Close camera">✕</button></header>
    <p id="gc-help"></p>
    <div id="gc-frame" hidden>
      <video muted autoplay playsinline></video><canvas id="gc-lines" aria-hidden="true"></canvas>
      <canvas id="gc-still" hidden aria-label="Captured photo"></canvas>
    </div>
    <p role="status" id="gc-status"></p>
    <p id="gc-capability" hidden></p>
    <progress max="1" value="0" aria-label="Hold steady for automatic capture"></progress>
    <small id="gc-adjust" role="status"></small>
    <footer>
      <button type="button" id="gc-torch" hidden>Torch · Off</button>
      <button type="button" id="gc-shoot" disabled>Take photo now</button>
      <button type="button" id="gc-again" hidden>Retake</button>
      <button type="button" id="gc-use" hidden>Use photo</button>
      <button type="button" id="gc-switch" hidden>Switch camera</button>
      <button type="button" id="gc-voice" hidden aria-pressed="false">Voice off</button>
      <button type="button" id="gc-file">Choose file</button>
    </footer>`;
  document.body.append(dialog);
  const el = selector => dialog.querySelector(selector);
  const video=el('video'), frame=el('#gc-frame'), lines=el('#gc-lines'), still=el('#gc-still');
  const shoot=el('#gc-shoot'), again=el('#gc-again'), use=el('#gc-use'), meter=el('progress');
  const sample=document.createElement('canvas'), liveContext=sample.getContext('2d',{willReadFrequently:true});
  let session=0, stream, timer, input, previous, locked, lastTime;
  const voice=el('#gc-voice');
  let speech, speaking, cueTimer;
  try {
    speech=window.speechSynthesis;
    voice.hidden=!(speech && window.SpeechSynthesisUtterance);
  } catch { voice.hidden=true; }
  function quiet(){
    clearTimeout(cueTimer);
    if(speaking){
      speaking=null;
      try { speech.cancel(); } catch {}
    }
  }
  function cue(text){
    quiet();
    if(voice.getAttribute('aria-pressed')!=='true')return;
    // Wait for a stable visual cue, never enqueue stale directions.
    cueTimer=setTimeout(()=>{
      if(!dialog.open || speech.speaking || speech.pending)return;
      try {
        const line=new SpeechSynthesisUtterance(text);
        line.lang='en-US';
        line.onend=line.onerror=()=>{if(speaking===line)speaking=null;};
        speaking=line;
        speech.speak(line);
      } catch { speaking=null; }
    },350);
  }
  voice.onclick=()=>{
    const on=voice.getAttribute('aria-pressed')!=='true';
    voice.setAttribute('aria-pressed',String(on));
    voice.textContent=on?'Voice on':'Voice off';
    cue(el('#gc-status').textContent);
  };
  const say = text => {
    if(el('#gc-status').textContent===text)return;
    el('#gc-status').textContent=text;
    cue(text);
  };

  let lighting,controls,capturedLight;
  const colors={close:'#ff4949',far:'#ffbf36',ready:'#32e77b'};
  const rules={fullFit:.87, holdMs:550, maxGap:320, minPixels:400, minHits:13, tiltHits:12, cornerHits:12};
  let lastSample=0, deviceId='', cameraTuned=false, reviewBlob=null;
  const initialVideo={width:3840,height:2160};
  let requestedVideo=initialVideo;
  const switcher=el('#gc-switch');
  async function listCameras(mine, preferred) {
    try {
      const cameras=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='videoinput' && d.deviceId);
      if(mine!==session || cameras.length<2) return;
      const track=stream.getVideoTracks()[0];
      const current=track.getSettings().deviceId;
      // Only override an explicitly identified auxiliary lens. Respect manual selection.
      const auxiliary=/ultra[ -]?wide|telephoto|macro|0[.,]5[x×]/i;
      const standard=cameras.find(d=>d.deviceId!==current && /rear|back|environment/i.test(d.label)
        && !auxiliary.test(d.label) && !/dual|triple|depth/i.test(d.label));
      if(!deviceId && !preferred && auxiliary.test(track.label) && standard && !lastSample) {
        start(standard.deviceId);
        return;
      }
      switcher.onclick=()=>{
        deviceId=cameras[(cameras.findIndex(d=>d.deviceId===current)+1)%cameras.length].deviceId;
        start();
      };
      switcher.hidden=false;
    } catch { /* The default camera still works without a device list. */ }
  }
  const near='Too close. Move back slightly.', far='Too far away. Move closer.';
  function feedback(text) {
    const state=lighting?.issue && text===lighting.issue?lighting.level:text?.startsWith(near)?'close':text===far?'far':text?'adjust':'ready';
    dialog.dataset.signal=state;
    say((lighting?.arrow && text===lighting.issue?lighting.arrow+' ':'')+(text || 'Perfect — hold still.'));
    return state;
  }

  // Catalog size is a framing hint only. Never infer physical scale from pixels.
  function cardRatio() {
    const card=window.GemIdentity?.captureCard?.() || window.smartCapture?.captureCard;
    const w=Number(card?.width_mm),h=Number(card?.height_mm);
    const ratio=Math.min(w,h)/Math.max(w,h);
    if(w>0 && h>0 && ratio>.25 && ratio<.98) return ratio;
    const label=[card?.domain,card?.product,card?.set,card?.subject].join(' ');
    if(/yu[ -]?gi[ -]?oh/i.test(label)) return 59/86;
    if(/pok[eé]mon|magic[: ]+the gathering/i.test(label)) return 63/88;
    return 5/7;
  }

  function layout(id,w,h,ratio=cardRatio(),fullFit=rules.fullFit) {
    const corner=id.includes('_corner_'), edge=id.includes('_edge_');
    const part=id.split('_').pop(), detail=id==='detail', angle=id.startsWith('angled_');
    if (corner || edge) {
      const sides=corner ? [part[0]==='t'?'top':'bottom',part[1]==='l'?'left':'right'] : [part];
      const x=sides.includes('right') ? .79 : .21, y=sides.includes('bottom') ? .79 : .21;
      const segments=sides.map(side=>{
        const vertical=side==='left'||side==='right';
        const a=corner?[x*w,y*h]:vertical?[x*w,.08*h]:[.08*w,y*h];
        const b=vertical?[x*w,(corner && y>.5 ? .06 : .94)*h]:[(corner && x>.5 ? .06 : .94)*w,y*h];
        return [a,b];
      });
      return {segments,sides,help:corner?'Match the tip and both edges to the L. Include some artwork.':
        'Match the '+part+' edge to the line. Center the middle of that edge.'};
    }
    if(angle) ratio*=.91;
    const fill=id.endsWith('_closeup') ? .93 : detail ? .68 : id.endsWith("_full") ? fullFit : .80;
    const width=Math.min(w,h*ratio)*fill, height=width/ratio;
    const prior=angle && window.smartCapture?.priorLight?.(id);
    const opposite={left:'right',right:'left',top:'bottom',bottom:'top'}[prior];
    const tilt=angle?(id==='angled_1'?1:-1)*.065:0;
    const points=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>
      [(w+x*width)/2,h/2+y*height*(.5+x*tilt)]);
    return {segments:points.map((p,i)=>[p,points[(i+1)%4]]),detail,angle,
      help:opposite?'Keep the card still. Move the light toward the '+opposite+'.':id==='back_light_1'?'Keep the back flat. Move the light sideways to reveal surface marks.':detail?'Center a textured surface detail inside the guide. Hold steady for a sharp photo.':
      angle?'Tilt the '+(tilt>0?'right':'left')+' side toward you. Fit all four edges inside the tilted guide.':
      id.endsWith('_full')?'Fill the outline and leave a small gap around all four edges.':
      fill>.9?'Move closer. Keep all four corners inside the outline.':'Fit all four edges to the outline on a contrasting background.'};
  }

  function outline(guide,state) {
    const pen=lines.getContext('2d');
    pen.clearRect(0,0,lines.width,lines.height);
    pen.beginPath();
    for (const [a,b] of guide.segments) { pen.moveTo(...a); pen.lineTo(...b); }
    pen.lineCap='round';
    pen.setLineDash([1,6]);
    pen.lineWidth=5; pen.strokeStyle='#182236'; pen.stroke();
    if(lighting && state && state!=='ready'){
      pen.save();pen.setLineDash([]);pen.lineWidth=2;
      for(const tile of lighting.risky.slice(0,6)){
        pen.beginPath();pen.strokeStyle=tile.clip>.36?colors.close:colors.far;
        pen.arc(tile.x,tile.y,6,0,2*Math.PI);pen.stroke();
      }
      pen.restore();pen.beginPath();
      for(const [a,b] of guide.segments){pen.moveTo(...a);pen.lineTo(...b);}
    }
    pen.lineWidth=3; pen.strokeStyle=colors[state] || colors.far; pen.stroke();
    const tracked=guide.perimeter?.points;
    if(tracked){
      pen.save();pen.setLineDash([]);pen.lineWidth=1.5;
      pen.beginPath();pen.moveTo(...tracked[0]);
      for(const point of tracked.slice(1))pen.lineTo(...point);
      pen.closePath();pen.stroke();pen.restore();
    }
    if(guide.segments.length!==4)return;
    pen.save();
    pen.setLineDash([]);
    const x=lines.width/2,y=lines.height/2;
    pen.beginPath();
    for(const [[ax,ay],[bx,by]] of guide.segments){
      pen.moveTo(x,y);pen.lineTo((ax+bx)/2,(ay+by)/2);
    }
    pen.lineWidth=1;pen.globalAlpha=.45;pen.stroke();
    pen.globalAlpha=1;
    pen.beginPath();
    for(const [a,b] of guide.segments){
      for(const [start,end] of [[a,b],[b,a]]){
        pen.moveTo(...start);
        pen.lineTo(...start.map((v,i)=>v+.14*(end[i]-v)));
      }
    }
    pen.lineWidth=5;pen.stroke();
    pen.beginPath();pen.moveTo(x-7,y);pen.lineTo(x+7,y);
    pen.moveTo(x,y-7);pen.lineTo(x,y+7);
    pen.lineWidth=2;pen.stroke();
    pen.restore();
  }

  // Search for a coherent boundary along each requested segment. A single
  // bright spot or text stroke cannot satisfy an entire side.
  function boundary([a,b],gray,w,h) {
    const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);
    const nx=-dy/len,ny=dx/len;
    const at=(x,y)=>gray[Math.round(y)*w+Math.round(x)];
    let best=0, offset=0;
    const radius=Math.max(3,Math.round(Math.min(w,h)*.068));
    // Search a shallow fan of lines so a slightly rotated card can still
    // match each side without requiring its edges to be pixel-parallel.
    const drift=Math.min(radius, len*.035);
    for(const slope of [0, -drift/2, drift/2, -drift, drift]) {
      for(let d=-radius;d<=radius;d++) {
        let hits=0;
        for(let j=1;j<=22;j++) {
          const delta=d+slope*(2*j/23-1);
          const x=a[0]+dx*j/23+nx*delta,y=a[1]+dy*j/23+ny*delta;
          if(x<3||y<3||x>=w-3||y>=h-3) continue;
          const center=at(x,y);
          // A narrow rim may return to background brightness within two
          // pixels. Sample both spans at the same location along the guide.
          const nearSpan=Math.abs(at(x+nx,y+ny)-at(x-nx,y-ny));
          const wideSpan=Math.abs(at(x+nx*2,y+ny*2)-at(x-nx*2,y-ny*2));
          if(nearSpan>24 || (wideSpan>24 && Math.max(Math.abs(center-at(x+nx,y+ny)),Math.abs(center-at(x-nx,y-ny)))>10)) hits++;
        }
        if(hits>best || (hits===best && Math.abs(d)<Math.abs(offset))) { best=hits; offset=d; }
      }
    }
    return {hits:best,offset};
  }

  // When the narrow guide misses, estimate the outer silhouette from
  // several scanlines. Ignore isolated differences and require consensus.
  function silhouette(gray,w,h) {
    function side(vertical,reverse) {
      const n=vertical?w:h, span=vertical?h:w, offsets=[];
      for(let j=3;j<=7;j++) {
        const cross=Math.floor(span*j/10);
        const pixel=d=>{
          const i=reverse?n-1-d:d;
          return gray[vertical?cross*w+i:i*w+cross];
        };
        const base=(pixel(0)+pixel(1)+pixel(2))/3;
        for(let d=3;d<n*.65;d++) {
          if(Math.abs(pixel(d)-base)>25 && Math.abs(pixel(d+1)-base)>25) {
            offsets.push({cross,d});break;
          }
        }
      }
      if(offsets.length<3) return null;
      // Robust line slope from independent background-to-card transitions.
      const slopes=[];
      offsets.forEach((p,i)=>{
        for(const q of offsets.slice(i+1))slopes.push((q.d-p.d)/(q.cross-p.cross));
      });
      const median=values=>values.sort((a,b)=>a-b)[Math.floor(values.length/2)];
      const slope=median(slopes);
      const centers=offsets.map(p=>p.d-slope*(p.cross-span/2));
      const distance=median(centers);
      if(centers.filter(d=>Math.abs(d-distance)<Math.max(2,n*.015)).length<3)return null;
      return {distance,slope};
    }
    const sides=[side(true,false),side(true,true),side(false,false),side(false,true)];
    const [left,right,top,bottom]=sides.map(s=>s?.distance ?? null);
    const margin={left,right,top,bottom};
    if(sides.includes(null))return {margin};
    const [l,r,t,b]=sides.map(s=>s.slope);
    const ratio=(w-left-right)/(h-top-bottom);
    const rotation=Math.atan((t-b+r-l)/4);
    const perspective=Math.max(Math.abs(l+r),Math.abs(t+b));
    // Intersect the four observed scan lines in preview coordinates.
    // The detector and still image never receive the overlay.
    function corner(x,dx,y,dy){
      const X=(x+dx*(y-h/2-dy*w/2))/(1-dx*dy);
      return [X,y+dy*(X-w/2)];
    }
    const points=[corner(left,l,top,t),corner(w-1-right,-r,top,t),
                  corner(w-1-right,-r,h-1-bottom,-b),corner(left,l,h-1-bottom,-b)];
    const tracked=ratio>0 && perspective<.35 &&
      points.every(([x,y])=>x>=0 && x<w && y>=0 && y<h) &&
      points[0][0]<points[1][0] && points[3][0]<points[2][0] &&
      points[0][1]<points[3][1] && points[1][1]<points[2][1];
    return {margin,ratio,rotation,perspective,points:tracked?points:null};
  }

  function framing(gray,w,h,guide) {
    const {margin}=guide.perimeter || silhouette(gray,w,h);
    if(guide.sides) {
      for(const key of guide.sides) {
        const size=['left','right'].includes(key)?w:h;
        if(margin[key]===null || margin[key]<size*.15) return near;
        if(margin[key]>size*.27) return far;
      }
      return 'Straighten the card.';
    }
    const {left:l,right:r,top:t,bottom:b}=margin;
    if(Object.values(margin).includes(null)) return 'Show all four edges on a contrasting background.';
    const [a,c]=guide.segments[0], expectedW=c[0]-a[0], expectedH=h-a[1]-c[1];
    const x=(w-l-r)/expectedW,y=(h-t-b)/expectedH;
    if(x>1.1 && y<.88) return 'Straighten the card.';
    if(x>1.075 || y>1.075 || Math.min(l,r,t,b)<4) return near;
    if(x<.88 || y<.88) return far;
    if(Math.abs(l-r)>.09*w) return l>r?'Move left.':'Move right.';
    if(Math.abs(t-b)>.09*h) return t>b?'Move up.':'Move down.';
    return guide.angle?'Match the tilted guide.':'Straighten the card.';
  }

  // Match a single small displacement on the preview grid only. Compare to
  // the start of the hold so a slow pan cannot accumulate into a valid shot.
  function steadyFrame(gray,w,h,mean) {
    if(!previous || previous.gray.length!==gray.length) return false;
    const exposure=mean-previous.mean;
    if(Math.abs(exposure)>15) return false;
    const patch=(g,i)=>g[i-w-1]+g[i-w]+g[i-w+1]+g[i-1]+g[i]+g[i+1]+g[i+w-1]+g[i+w]+g[i+w+1];
    const radius=Math.min(2,Math.floor(Math.min(w,h)/90));
    const step=Math.max(4,Math.floor(Math.min(w,h)/36));
    for(let dy=-radius;dy<=radius;dy++) for(let dx=-radius;dx<=radius;dx++) {
      let error=0, samples=0;
      for(let y=4;y<h-4;y+=step) for(let x=4;x<w-4;x+=step) {
        const i=y*w+x;
        error+=Math.abs(patch(gray,i)-patch(previous.gray,i+dy*w+dx)-9*exposure);
        samples++;
      }
      if(samples && error<9*8.8*samples) return true;
    }
    return false;
  }

  function evaluate(guide,w,h,source=video,ctx=liveContext,checkMotion=source===video,id=input?.dataset.slot || input?.id) {
    ctx.drawImage(source,0,0,w,h);
    const rgba=ctx.getImageData(0,0,w,h).data;
    const gray=new Uint8Array(w*h);
    let count=0,light=0,glare=0,sharp=0;
    for(let i=0;i<gray.length;i++) {
      const p=4*i,v=gray[i]=(rgba[p]*3+rgba[p+1]*6+rgba[p+2])/10;
      const x=i%w,y=Math.floor(i/w);
      if(x<w*.27||x>w*.73||y<h*.27||y>h*.73) continue;
      count++; light+=v;
      if(v>=251) glare++;
      if(Math.abs(v-gray[i-1])+Math.abs(v-gray[i-w])>28) sharp++;
    }
    if(!guide.sides && !guide.detail){
      const perimeter=silhouette(gray,w,h);
      const {ratio,rotation,perspective}=perimeter;
      if(ratio>.25 && ratio<4 && Math.abs(rotation)<.17 && (guide.angle || perspective<.18)){
        const short=Math.min(ratio,1/ratio);
        const nominal=cardRatio();
        // Keep normal framing stable. Adapt to coherent specialty outlines only.
        const aspect=!guide.angle && short<.98 && Math.abs(short-nominal)>.05 ? short : nominal;
        const oriented=ratio>1 ? 1/aspect : aspect;
        // Use the measured silhouette to retain the old working distance for
        // phones with longer minimum focus distances. No lens or image zoom.
        const {top,bottom,left,right}=perimeter.margin;
        const occupied=Math.max((w-left-right)/w,(h-top-bottom)/h);
        const fit=Math.max(.80, Math.min(rules.fullFit, occupied));
        Object.assign(guide,layout(id,w,h,oriented,fit));
      }
      guide.perimeter=perimeter;
    }
    const sampleLight=window.captureLighting?.inspect(id,guide,w,h,gray,rgba,window.smartCapture?.lightingProfiles);
    const colorShift=lighting && sampleLight && Math.abs(lighting.color-sampleLight.color)>12;
    if(source===video || source===still) lighting=sampleLight;
    if(sampleLight && source!==video && source!==still)
      window.captureLighting.remember(document.getElementById(id)?.files?.[0],sampleLight);
    const adjusting=source===video && sampleLight && controls?.update(sampleLight);
    const steady=!checkMotion || steadyFrame(gray,w,h,light/count);
    if(source===video && (!locked || !steady)) previous={gray,mean:light/count};
    // Compare the central artwork on every frame, even after an intervening hand.
    if(continuous && (source===video || source===still)) {
      signature=[];
      for(let y=2;y<14;y++) for(let x=3;x<13;x++) {
        let sum=0;
        for(let dy=0;dy<4;dy++) for(let dx=0;dx<4;dx++)
          sum+=gray[Math.floor((y+dy/4)*h/16)*w+Math.floor((x+dx/4)*w/16)];
        signature.push(sum/16);
      }
      const mean=signature.reduce((a,b)=>a+b)/signature.length;
      signature=signature.map(v=>v-mean);
      if(anchor){
        const delta=signature.map((v,i)=>v-anchor[i]);
        const meanChange=delta.reduce((sum,v)=>sum+Math.abs(v),0)/delta.length;
        // A small printed panel can distinguish otherwise similar sides.
        // Require a coherent two-by-two patch. This only admits a frame
        // to the server's independent comparison with the original front.
        const reverse=input.id==='back_full';
        const panel=reverse && delta.some((v,i)=>i%10<9 && i<110 &&
          [i,i+1,i+10,i+11].every(j=>delta[j]*Math.sign(v)>40));
        if(!panel && meanChange<(sampleLight?.p.kind==='directional'?2:12))
          return reverse?'Flip your card over.':'Show the next view.';
      }
    }
    if(sampleLight?.level==='close')return sampleLight.issue;
    if(!sampleLight && light/count<38) return 'Too dark — add more light.';
    if(!sampleLight && (glare/count>(guide.angle ? .36 : .28) || light/count>236)) return 'Glare detected — adjust the angle.';
    if(guide.perimeter && !guide.angle){
      const {rotation,perspective}=guide.perimeter;
      // A wide card can exceed the guide while internal artwork still matches it.
      const {left,right,top,bottom}=guide.perimeter.margin;
      const [start,end]=guide.segments[0];
      if(guide.perimeter.ratio>1 && w<h && w-left-right>Math.min((end[0]-start[0])*1.1,id.endsWith('_full')?w*.91:w))
        return near+' Straighten the card within the wide guide.';
      // A printed inner border can align while the physical rim is clipped.
      if(id.endsWith('_full') && [left,right,top,bottom].every(Number.isFinite) &&
         (Math.min(left,right)<w*.03 || Math.min(top,bottom)<h*.03))return near;
      if(perspective>.14)return 'Hold the camera parallel to the card.';
      if(Math.abs(rotation)>.08)return rotation>0?'Rotate the card counterclockwise.':'Rotate the card clockwise.';
    }
    if(!guide.detail) {
      const edges=guide.segments.map(segment=>boundary(segment,gray,w,h));
      const minimum=guide.angle?rules.tiltHits:edges.length===2?rules.cornerHits:rules.minHits;
      if(edges.some(e=>e.hits<minimum) || (edges.length===2 && edges[0].hits+edges[1].hits<28))
        return framing(gray,w,h,guide);
      if(edges.length===4) {
        const sums=[edges[0].offset+edges[2].offset,edges[1].offset+edges[3].offset];
        // Compare each pair against its own guide span, including portrait video.
        const spans=[guide.segments[1][1][1]-guide.segments[1][0][1],
                     guide.segments[0][1][0]-guide.segments[0][0][0]];
        if(sums.some((sum,i)=>sum < -spans[i]*.079)) return near;
        if(sums.some((sum,i)=>sum > spans[i]*.11)) return far;
      }
    }
    const pixels=Math.min(source.videoWidth||source.naturalWidth||source.width,source.videoHeight||source.naturalHeight||source.height);
    if(pixels<rules.minPixels) return 'Choose a higher resolution camera.';
    if(sharp/count<.018) return 'Image blurry — hold still.';
    if(sampleLight?.issue)return sampleLight.issue;
    if(sampleLight?.p.kind==='directional'){
      const references=id==='back_light_1'?['back_full']:['front_full',id==='angled_1'?'angled_2':'angled_1'];
      if(references.some(k=>window.captureLighting.unchanged(document.getElementById(k)?.files?.[0],sampleLight))){
        sampleLight.issue='Keep the card flat and move the light sideways.';
        sampleLight.level='far';
        return sampleLight.issue;
      }
    }
    if(adjusting || (checkMotion && colorShift))return 'Hold steady.';
    return steady?'':'Hold steady.';
  }

  // Match cv.quality.MIN_PX_FINE for a whole card fitted to this guide.
  // A lower-resolution photo can still support a partial inspection.
  function resolutionHint(id,guide,scale) {
    if(!id.endsWith('_full')) return '';
    const [a,b]=guide.segments[0];
    const [c,d]=guide.segments[1];
    return Math.min(b[0]-a[0],d[1]-c[1])*scale<900?
      'Use a higher resolution image for fine corner and edge detail.':'';
  }

  // Library previews use the same slot geometry, without touching the live stability sample.
  window.checkPhotoRegion=(id,img)=>{
    const canvas=document.createElement('canvas');
    const scale=320/Math.max(img.naturalWidth,img.naturalHeight);
    const w=canvas.width=Math.round(img.naturalWidth*scale);
    const h=canvas.height=Math.round(img.naturalHeight*scale);
    if(Math.min(w,h)<16) return 'Include more of the surrounding area.';
    const guide=layout(id,w,h);
    const issue=evaluate(guide,w,h,img,canvas.getContext('2d'),false,id);
    return issue || resolutionHint(id,guide,1/scale);
  };

  let playbackDeadline, checkController, lastFrameAt=0;
  function stop() {
    clearTimeout(playbackDeadline);
    checkController?.abort();
    checkController=null;
    controls?.stop();controls=null;lighting=null;
    session++;
    switcher.hidden=true;
    delete dialog.dataset.signal;
    clearInterval(timer);
    stream?.getTracks().forEach(t=>t.stop());
    stream=null; video.srcObject=null;
    previous=null; locked=0; sample.width=0; meter.value=0; shoot.disabled=true;
  }
  let autoFinish=false, continuous=false, waiting=false, anchor=null, signature;
  let rejectedCaptures=0;
  function close() {
    quiet();
    continuous=waiting=switcher.disabled=false;
    anchor=null;signature=null;capturedLight=null;rejectedCaptures=0;
    stop(); reviewBlob=null; input=null; still.width=0; sample.width=0;
    if(dialog.open) dialog.close();
  }
  function fail() {
    waiting=switcher.disabled=false;
    deviceId=''; stop(); frame.hidden=true; meter.hidden=true; again.hidden=false;
    shoot.hidden=use.hidden=true;
    say('Camera unavailable. Allow camera access and retry, or choose a photo from your device.');
  }
  // The sampled grid is rounded for speed. It must never set the display ratio.
  let nativeWidth=0, nativeHeight=0;
  function syncFrame() {
    const w=video.videoWidth, h=video.videoHeight;
    if(!stream || !w || !h || (nativeWidth===w && nativeHeight===h)) return;
    nativeWidth=w; nativeHeight=h;
    frame.style.aspectRatio=w+'/'+h;
    frame.style.setProperty('--gc-ratio',w/h);
    const k=320/Math.max(w,h);
    sample.width=lines.width=Math.max(1,Math.round(w*k));
    sample.height=lines.height=Math.max(1,Math.round(h*k));
    previous=null; locked=0; lastTime=-1; meter.value=0;
    feedback('Hold steady.');
    outline(layout(slotFor(input),sample.width,sample.height),false);
    if(stream)reportCamera(stream.getVideoTracks()[0],false);
    return true;
  }
  video.addEventListener('loadedmetadata',syncFrame);
  video.addEventListener('resize',syncFrame);

  function attach(target,blob,verifiedReference,verified=false,scan=null) {
    if(!blob) throw new Error();
    const files=new DataTransfer();
    files.items.add(new File([blob],target.id+'.jpg',{type:blob.type}));
    target.files=files.files;
    window.captureLighting?.remember(target.files[0],capturedLight);
    if(verified)window.capturePreflight?.set(target.files[0],{slot:target.id,reference:verifiedReference,scan});
    target.dataset.captureWarning=still.dataset.warning;
    target.dataset.method=still.dataset.method;
    const report=window.scanCameraReport;
    target.dataset.deliveredWidth=String(report?.still_width || still.width);
    target.dataset.deliveredHeight=String(report?.still_height || still.height);
    try { navigator.vibrate?.(30); } catch {}
    target.dispatchEvent(new Event('change',{bubbles:true}));
  }
  function automaticRetryAllowed(warning){
    return rejectedCaptures<2 && !/unavailable|primary changed/i.test(warning);
  }
  function advance(reviewOnly=false){
    const mine=session,target=input;
    waiting=shoot.disabled=switcher.disabled=true;
    locked=meter.value=0;
    say('Checking captured photo…');
    photograph().then(async blob=>{
      if(mine!==session)return;
      try {
        if(!blob)throw Error('camera frame unavailable');
        if(reviewOnly)return review(blob,still.dataset.warning);
        let verifiedReference,scan;
        {
          const body=new FormData();
          body.set('photo',blob,target.id+'.jpg');
          body.set('slot',target.id);
          if(target.id==='front_full' && window.smartCapture?.active)body.set('scan','1');
          const primary=window.GemPhotos.referenceInput(target);
          verifiedReference=primary!==target?primary?.files[0]:undefined;
          if(verifiedReference)body.set('primary',verifiedReference);
          const abort=checkController=new AbortController();
          const timeout=setTimeout(()=>abort.abort(),15000);
          let warning='';
          try {
            const response=await fetch('/api/photo/capture-check',{method:'POST',body,signal:abort.signal});
            if(!response.ok)throw Error();
            const result=await response.json();
            scan=result.scan;
            if(result.accepted!==true)
              warning=result.reason || 'Card detail is insufficient. Retake this view.';
          } catch { warning='Backend photo check unavailable. Retake or explicitly use this photo for a limited assessment.'; }
          finally { clearTimeout(timeout); if(checkController===abort)checkController=null; }
          if(mine!==session)return;
          if(primary!==target && primary?.files[0]!==verifiedReference)warning='Primary changed. Retake this view.';
          if(warning && continuous && automaticRetryAllowed(warning)){
            rejectedCaptures++;
            previous=null; locked=0; lastTime=-1; lastSample=0;
            waiting=switcher.disabled=false;
            say(warning);
            return;
          }
          if(warning || !continuous){
            return review(blob,warning);
          }
        }
        rejectedCaptures=0;
        anchor=signature;
        attach(target,blob,verifiedReference,true,scan);
        const next=await window.smartCapture.advance(target,autoFinish,()=>mine===session);
        if(mine!==session)return;
        if(!next){
          const submit=autoFinish;
          close();
          if(submit)window.smartCapture.finishScan();
          return;
        }
        input=next;
        el('#gc-title').textContent=input.getAttribute('aria-label');
        const suggestion=scan?.choices?.[0];
        const flip=suggestion?'Possible match: '+suggestion+'. Flip to check the back. ':'Great! Now flip your card over. ';
        el('#gc-help').textContent=(input.id==='back_full'?flip:window.smartCapture.instruction+' ')+layout(slotFor(input),1,1).help;
        previous=null; lastTime=-1; lastSample=0;
        outline(layout(slotFor(input),lines.width,lines.height),false);
        waiting=switcher.disabled=false;
        say('Show the next view.');
      } catch { if(mine===session)fail(); }
    }).catch(()=>{if(mine===session)fail();});
  }
  function review(blob,warning){
    reviewBlob=blob;
    frame.style.aspectRatio=still.width+'/'+still.height;
    frame.style.setProperty('--gc-ratio',still.width/still.height);
    still.dataset.warning=warning;
    waiting=switcher.disabled=false;
    stop();
    video.hidden=lines.hidden=shoot.hidden=meter.hidden=true;
    still.hidden=again.hidden=use.hidden=false;
    say(warning?'Review recommended. '+warning+' Retake or use this photo.':'Photo captured.');
  }
  function frameBlob(){
    return new Promise(resolve=>still.toBlob(resolve,'image/jpeg',.97));
  }
  // On browsers without usable still capture, encode the frozen frame,
  // never a later video frame. A late device response cannot change a new scan.
  async function photograph(){
    const track=stream?.getVideoTracks?.()[0], mine=session;
    const report=window.scanCameraReport || {};
    delete report.still_width;
    delete report.still_height;
    if(typeof ImageCapture!=='function' || !track)return frameBlob();
    let timeout, expire;
    const deadline=new Promise(resolve=>{
      expire=()=>{timeout=null;resolve(null);};
      // Some video-only sources expose ImageCapture but never answer
      // capability queries. Bound that separately from photo encoding.
      timeout=setTimeout(expire,900);
    });
    const pending=(async()=>{
      const camera=new ImageCapture(track);
      let settings;
      try {
        const caps=await camera.getPhotoCapabilities?.();
        const w=caps?.imageWidth?.max, h=caps?.imageHeight?.max;
        if(Number.isInteger(w) && Number.isInteger(h) && w>0 && h>0 &&
           Math.max(w,h)<=16384 && w*h<=52000000 && w*h>=still.width*still.height)
          settings={imageWidth:w,imageHeight:h};
      } catch { /* Some implementations only support default still settings. */ }
      if(session!==mine || !timeout)return null;
      clearTimeout(timeout);
      timeout=setTimeout(expire,3000);
      const blob=settings?await camera.takePhoto(settings):await camera.takePhoto();
      if(!blob?.size || blob.size>30*1024*1024 || !timeout || mine!==session)return null;
      const image=new Image(), url=URL.createObjectURL(blob);
      try {
        image.src=url;
        await image.decode();
        const w=image.naturalWidth,h=image.naturalHeight;
        if(Math.max(w,h)>16384 || w*h>52000000 || w*h<still.width*still.height)return null;
        return {image,blob,w,h};
      } finally { URL.revokeObjectURL(url); }
    })();
    try {
      const result=await Promise.race([pending,deadline]);
      if(session!==mine)return null;
      if(result){
        const {blob,image,w,h}=result;
        // Display a bounded review while retaining the original device file.
        const scale=Math.min(1,Math.max(still.width,still.height)/Math.max(w,h));
        still.width=Math.round(w*scale); still.height=Math.round(h*scale);
        still.getContext('2d').drawImage(image,0,0,still.width,still.height);
        window.scanCameraReport={...window.scanCameraReport,still_width:w,still_height:h};
        return blob;
      }
    } catch { /* Unsupported, rejected or undecodable still. */ }
    finally { clearTimeout(timeout); timeout=null; }
    if(session!==mine)return null;
    el('#gc-capability').textContent='Still capture unavailable. Using the original live frame.';
    return frameBlob();
  }
  function reportCamera(track,tune){
    try{
      const caps=track?.getCapabilities?.()||{};
      const settings=track?.getSettings?.()||{};
      const maxW=Number(caps.width?.max), maxH=Number(caps.height?.max);
      const current=Number(settings.width)||video.videoWidth||0;
      if(tune && !cameraTuned && Number.isFinite(maxW) && maxW>current && maxW<=8192 && track.applyConstraints){
        cameraTuned=true;
        requestedVideo={width:maxW,height:Number.isFinite(maxH)?maxH:initialVideo.height};
        Promise.resolve().then(()=>track.applyConstraints({width:{ideal:maxW},height:{ideal:requestedVideo.height}}))
          .then(()=>{if(stream?.getVideoTracks()[0]===track)reportCamera(track,false);}).catch(()=>{});
      }
      const supports={device_orientation:'DeviceOrientationEvent' in window,device_motion:'DeviceMotionEvent' in window};
      if('ImageCapture' in window)supports.image_capture=typeof ImageCapture==='function';
      if('torch' in caps)supports.torch=caps.torch===true || caps.torch?.includes?.(true)===true;
      if(caps.focusMode)supports.focus_mode=true;
      if(caps.exposureCompensation!=null)supports.exposure_compensation=true;
      if(caps.whiteBalanceMode)supports.white_balance=true;
      if(caps.zoom!=null)supports.zoom=true;
      window.scanCameraReport={
        requested_width:requestedVideo.width,
        requested_height:requestedVideo.height,
        negotiated_width:Number(settings.width)||undefined,
        negotiated_height:Number(settings.height)||undefined,
        video_width:video.videoWidth||undefined,
        video_height:video.videoHeight||undefined,
        supports
      };
      const cap=el('#gc-capability');
      const live=video.videoWidth?`Live preview ${video.videoWidth}×${video.videoHeight}. `:'';
      cap.hidden=false;
      cap.textContent=live+(supports.image_capture
        ?'A still photo is requested when this camera allows it. The preview is not treated as that still.'
        :'This browser has no still-photo capture. Automatic photos use the live frame, or upload a full-resolution picture.');
    }catch{ /* A missing capability report must not stop the camera. */ }
  }
  function capture(automatic=false) {
    if(waiting)return;
    if(!stream || !video.videoWidth || video.readyState<2) return;
    if(syncFrame() && automatic===true) return;
    still.width=video.videoWidth; still.height=video.videoHeight;
    still.getContext('2d').drawImage(video,0,0);
    const guide=layout(slotFor(input),sample.width,sample.height);
    const issue=evaluate(guide,sample.width,sample.height,still,liveContext,automatic===true);
    if(issue && automatic===true) {
      locked=0; meter.value=0; feedback(issue);
      return;
    }
    capturedLight=lighting;
    still.dataset.warning=issue || resolutionHint(slotFor(input),guide,still.width/sample.width);
    still.dataset.method=automatic===true?'automatic':'manual';
    return advance(Boolean(issue) || (!continuous && lighting?.p.kind!=='directional'));
  }
  function tick() {
    const now=performance.now();
    if(waiting){lastFrameAt=now;return;}
    if(now-lastFrameAt>6000){fail();return;}
    if(now-lastSample>rules.maxGap) {
      previous=null; locked=0; meter.value=0;
      if(lastSample) { outline(layout(slotFor(input),lines.width,lines.height),false); feedback('Hold steady.'); }
    }
    if(!stream || video.readyState<2 || !video.videoWidth || !video.videoHeight) return;
    syncFrame();
    if(video.currentTime===lastTime || (lighting?.issue && now-lastSample<170)) return;
    lastFrameAt=lastSample=now;
    lastTime=video.currentTime;
    const w=sample.width, h=sample.height;
    frame.hidden=false; shoot.disabled=false;
    const guide=layout(slotFor(input),w,h);
    const hint=evaluate(guide,w,h);
    outline(guide,feedback(hint));
    locked=hint?0:(locked || now);
    meter.value=locked?Math.min(1,(now-locked)/rules.holdMs):0;
    if(meter.value===1) capture(true);
  }
  async function start(preferred='') {
    stop();
    cameraTuned=false; reviewBlob=null; requestedVideo=initialVideo; window.scanCameraReport=null;
    const mine=session;
    nativeWidth=nativeHeight=0; still.width=0; lastTime=-1; lastSample=0;
    // Keep the inline video visible during startup on mobile Safari.
    frame.hidden=false;
    frame.style.aspectRatio='3/4';
    frame.style.setProperty('--gc-ratio',.75);
    lines.width=240; lines.height=320;
    outline(layout(slotFor(input),240,320),false);
    again.hidden=use.hidden=still.hidden=true;
    lines.hidden=video.hidden=shoot.hidden=meter.hidden=false;
    use.disabled=false;
    say('Allow camera access to begin. Live video stays on this device.');
    try {
      const s=await navigator.mediaDevices.getUserMedia({audio:false,video:{
        ...(deviceId ? {deviceId:{exact:deviceId}} : {
          facingMode:{ideal:'environment'},
          ...(preferred ? {deviceId:{ideal:preferred}} : {})
        }),
        width:{ideal:initialVideo.width},height:{ideal:initialVideo.height}}});
      if(session!==mine) { s.getTracks().forEach(t=>t.stop()); return; }
      stream=s; video.muted=true; video.playsInline=true; video.srcObject=s;
      s.getVideoTracks()[0].onended=()=>{if(session===mine) fail();};
      controls=window.captureLighting?.control(s.getVideoTracks()[0],el('#gc-torch'),el('#gc-adjust'));
      // A granted stream can stall both before and after playback starts.
      playbackDeadline=setTimeout(()=>{if(session===mine)fail();},8000);
      await video.play();
      if(session!==mine)return;
      clearTimeout(playbackDeadline);
      lastFrameAt=performance.now();
      if(session===mine)reportCamera(s.getVideoTracks()[0],true);
      if(session===mine) listCameras(mine,preferred);
      if(session===mine) timer=setInterval(()=>{try { tick(); } catch { fail(); }},110);
    } catch { if(session===mine) fail(); }
  }
  shoot.onclick=capture; again.onclick=()=>start();
  el('#gc-close').onclick=close;
  let fileTarget=null;
  function chooseFile(target) {
    fileTarget=target;
    try { target.click(); } finally { fileTarget=null; }
  }
  el('#gc-file').onclick=()=>{ const target=input; close(); chooseFile(target); };
  dialog.oncancel=e=>{e.preventDefault(); close();};
  window.addEventListener('pagehide',close);
  document.addEventListener('visibilitychange',()=>{if(document.hidden && dialog.open) close();});
  use.onclick=()=>{
    if(use.disabled || !input) return;
    use.disabled=true;
    try {
      attach(input,reviewBlob);
      close();
    } catch { say('Could not attach the photo. Choose a file instead.'); use.disabled=false; }
  };
  let guided=false, requestedFinish=false;
  window.guidedSession=(target,finish=false)=>{
    requestedFinish=finish===true;
    guided=true;
    try {target.click();} finally {guided=requestedFinish=false;}
  };
  function bindCamera(target) {
    const launch=document.createElement('button');
    if(target.dataset.captureId) launch.id=target.dataset.captureId;
    launch.type='button'; launch.className='gc-launch';
    launch.textContent='Take a photo';
    const title=target.getAttribute('aria-label') || target.id.replaceAll('_',' ');
    launch.setAttribute('aria-label','Take a photo — '+title);
    launch.onclick=()=>{
      const nativeCamera=document.getElementById(target.dataset.nativeCamera);
      if(!navigator.mediaDevices?.getUserMedia && nativeCamera)return nativeCamera.click();
      autoFinish=guided && requestedFinish;
      continuous=guided || (window.smartCapture?.active && !target.files.length && target.id==='front_full');
      input=target;
      el('#gc-title').textContent=title;
      el('#gc-help').textContent=layout(slotFor(input),1,1).help+' Hold still for auto capture.';
      dialog.showModal();
      start();
    };
    // Label taps, keyboard activation and Replace Photo all activate the
    // original input. Only an explicit file choice opens the OS picker.
    target.addEventListener('click', event=>{
      if(fileTarget===target) return;
      event.preventDefault();
      launch.click();
    });
    const area=target.closest('.upload-area');
    const placeholder=area.querySelector('.upload-placeholder span');
    if(placeholder)placeholder.textContent='Fit the card to the dotted guide';
    area.querySelector('.upload-instruction').textContent='Automatic capture';
    const library=document.createElement('button');
    library.type='button'; library.className='gc-library';
    library.textContent='Choose from library';
    library.setAttribute('aria-label','Choose from library — '+title);
    library.onclick=()=>chooseFile(target);
    target.closest('.upload-item-left').append(launch,library);
  }
  window.bindCaptureCamera=bindCamera;
  slots.forEach(bindCamera);
})();
