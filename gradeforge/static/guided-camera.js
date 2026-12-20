/* Preview coordinates only. The saved frame never includes the guide or sample canvas. */
(() => {
  'use strict';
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
    <progress max="1" value="0" aria-label="Hold steady for automatic capture"></progress>
    <footer>
      <button type="button" id="gc-shoot" disabled>Take photo now</button>
      <button type="button" id="gc-again" hidden>Retake</button>
      <button type="button" id="gc-use" hidden>Use photo</button>
      <button type="button" id="gc-file">Choose file</button>
    </footer>`;
  document.body.append(dialog);
  const el = selector => dialog.querySelector(selector);
  const video=el('video'), frame=el('#gc-frame'), lines=el('#gc-lines'), still=el('#gc-still');
  const shoot=el('#gc-shoot'), again=el('#gc-again'), use=el('#gc-use'), meter=el('progress');
  const sample=document.createElement('canvas'), ctx=sample.getContext('2d',{willReadFrequently:true});
  let session=0, stream, timer, input, previous, locked, lastTime;
  const say = text => { if (el('#gc-status').textContent!==text) el('#gc-status').textContent=text; };

  function layout(id,w,h) {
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
      return {segments,help:corner?'Match the tip and both edges to the L. Include some artwork.':
        'Match the '+part+' edge to the line. Center the middle of that edge.'};
    }
    const ratio=detail ? 1 : angle ? .65 : 5/7;
    const fill=id.endsWith('_closeup') ? .93 : detail ? .68 : .80;
    const width=Math.min(w,h*ratio)*fill, height=width/ratio;
    const tilt=angle?(id==='angled_1'?1:-1)*.065:0;
    const points=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>
      [(w+x*width)/2,h/2+y*height*(.5+x*tilt)]);
    return {segments:points.map((p,i)=>[p,points[(i+1)%4]]),detail,angle,
      help:detail?'Center a textured surface detail in the square. Hold steady for a sharp photo.':
      angle?'Tilt the '+(tilt>0?'right':'left')+' side toward you. Fit all four edges inside the tilted guide.':
      fill>.9?'Move closer. Keep all four corners inside the outline.':'Fit all four edges to the outline on a contrasting background.'};
  }

  function outline(guide,ready) {
    const pen=lines.getContext('2d');
    pen.clearRect(0,0,lines.width,lines.height);
    pen.beginPath();
    for (const [a,b] of guide.segments) { pen.moveTo(...a); pen.lineTo(...b); }
    pen.lineCap='round';
    pen.setLineDash([1,6]);
    pen.lineWidth=5; pen.strokeStyle='#182236'; pen.stroke();
    pen.lineWidth=3; pen.strokeStyle=ready?'#66EBCB':'#76C7FF'; pen.stroke();
  }

  // Search for a coherent boundary along each requested segment. A single
  // bright spot or text stroke cannot satisfy an entire side.
  function boundary([a,b],gray,w,h) {
    const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);
    const nx=-dy/len,ny=dx/len;
    const at=(x,y)=>gray[Math.round(y)*w+Math.round(x)];
    let best=0, offset=0;
    const radius=Math.max(3,Math.round(Math.min(w,h)*.04));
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
          const across=Math.abs(at(x+nx*2,y+ny*2)-at(x-nx*2,y-ny*2));
          if(across>24 && Math.max(Math.abs(center-at(x+nx,y+ny)),Math.abs(center-at(x-nx,y-ny)))>10) hits++;
        }
        if(hits>best || (hits===best && Math.abs(d)<Math.abs(offset))) { best=hits; offset=d; }
      }
    }
    return {hits:best,offset};
  }

  function evaluate(guide,w,h) {
    ctx.drawImage(video,0,0,w,h);
    const rgba=ctx.getImageData(0,0,w,h).data;
    const gray=new Uint8Array(w*h);
    let count=0,light=0,glare=0,sharp=0,change=0;
    for(let i=0;i<gray.length;i++) {
      const p=4*i,v=gray[i]=(rgba[p]*3+rgba[p+1]*6+rgba[p+2])/10;
      const x=i%w,y=Math.floor(i/w);
      if(x<w*.27||x>w*.73||y<h*.27||y>h*.73) continue;
      count++; light+=v;
      if(v>=251) glare++;
      if(Math.abs(v-gray[i-1])+Math.abs(v-gray[i-w])>28) sharp++;
      if(previous) change+=Math.abs(v-previous[i]);
    }
    const steady=previous && change/count<5;
    previous=gray;
    if(light/count<38) return 'Add more even lighting.';
    if(glare/count>.28 || light/count>236) return 'Reduce glare or move away from direct light.';
    if(sharp/count<.018) return 'Let the camera focus or move slightly farther away.';
    if(!guide.detail) {
      const edges=guide.segments.map(segment=>boundary(segment,gray,w,h));
      if(edges.some(e=>e.hits<13)) return 'Line up the card with the dotted guide.';
      if(edges.length===4 && edges.some((e,i)=>Math.abs(e.offset+edges[(i+2)%4].offset)>Math.min(w,h)*.06))
        return 'Adjust your distance to fit the outline.';
    }
    return steady?'':'Hold the camera steady.';
  }

  function stop() {
    session++;
    clearInterval(timer);
    stream?.getTracks().forEach(t=>t.stop());
    stream=null; video.srcObject=null;
    previous=null; locked=0; sample.width=0; meter.value=0; shoot.disabled=true;
  }
  function close() {
    stop(); input=null; still.width=0; sample.width=0;
    if(dialog.open) dialog.close();
  }
  function fail() {
    stop(); frame.hidden=true; meter.hidden=true; again.hidden=false;
    shoot.hidden=use.hidden=true;
    say('Camera unavailable. Allow camera access and retry, or choose a photo from your device.');
  }
  function capture() {
    if(!stream || !video.videoWidth || video.readyState<2) return;
    still.width=video.videoWidth; still.height=video.videoHeight;
    still.getContext('2d').drawImage(video,0,0);
    stop();
    video.hidden=lines.hidden=shoot.hidden=meter.hidden=true;
    still.hidden=again.hidden=use.hidden=false;
    say('Review the photo. Check the focus and reflections before using it.');
  }
  function tick() {
    if(!stream || video.readyState<2 || !video.videoWidth || video.currentTime===lastTime) return;
    lastTime=video.currentTime;
    const k=320/Math.max(video.videoWidth,video.videoHeight);
    const w=Math.round(video.videoWidth*k), h=Math.round(video.videoHeight*k);
    if(sample.width!==w || sample.height!==h) {
      sample.width=lines.width=w; sample.height=lines.height=h;
      previous=null; locked=0;
      frame.style.aspectRatio=w+'/'+h;
      frame.style.setProperty('--gc-ratio',w/h);
    }
    frame.hidden=false; shoot.disabled=false;
    const guide=layout(input.id,w,h);
    const hint=evaluate(guide,w,h);
    outline(guide,!hint || hint==='Hold the camera steady.');
    locked=hint?0:locked+1;
    meter.value=locked/8;
    say(hint || 'Aligned. Hold still for automatic capture…');
    if(locked>=8) capture();
  }
  async function start() {
    stop();
    const mine=session;
    still.width=0; lastTime=-1;
    // Keep the inline video visible during startup on mobile Safari.
    frame.hidden=false;
    frame.style.aspectRatio='3/4';
    frame.style.setProperty('--gc-ratio',.75);
    lines.width=240; lines.height=320;
    outline(layout(input.id,240,320),false);
    again.hidden=use.hidden=still.hidden=true;
    lines.hidden=video.hidden=shoot.hidden=meter.hidden=false;
    use.disabled=false;
    say('Allow camera access to begin. Live video stays on this device.');
    try {
      const s=await navigator.mediaDevices.getUserMedia({audio:false,video:{
        facingMode:{ideal:'environment'},width:{ideal:2560},height:{ideal:1920}}});
      if(session!==mine) { s.getTracks().forEach(t=>t.stop()); return; }
      stream=s; video.muted=true; video.playsInline=true; video.srcObject=s;
      s.getVideoTracks()[0].onended=()=>{if(session===mine) fail();};
      await video.play();
      if(session===mine) timer=setInterval(()=>{try { tick(); } catch { fail(); }},110);
    } catch { if(session===mine) fail(); }
  }
  shoot.onclick=capture; again.onclick=start;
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
    const target=input, mine=session;
    use.disabled=true;
    still.toBlob(blob=>{
      if(mine!==session || !dialog.open) return;
      try {
        if(!blob) throw new Error();
        const files=new DataTransfer();
        files.items.add(new File([blob],target.id+'.jpg',{type:blob.type}));
        target.files=files.files;
        target.dispatchEvent(new Event('change',{bubbles:true}));
        close();
      } catch { say('Could not attach the photo. Choose a file instead.'); use.disabled=false; }
    },'image/jpeg',.97);
  };
  for(const target of slots) {
    const launch=document.createElement('button');
    launch.type='button'; launch.className='gc-launch';
    launch.textContent='Take a photo';
    const title=target.getAttribute('aria-label') || target.id.replaceAll('_',' ');
    launch.setAttribute('aria-label','Take a photo — '+title);
    launch.onclick=()=>{
      input=target;
      el('#gc-title').textContent=title;
      el('#gc-help').textContent=layout(input.id,1,1).help+' Hold still for auto capture.';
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
    area.querySelector('.upload-placeholder span').textContent='Fit the card to the dotted guide';
    area.querySelector('.upload-instruction').textContent='Automatic capture';
    const library=document.createElement('button');
    library.type='button'; library.className='gc-library';
    library.textContent='Choose from library';
    library.setAttribute('aria-label','Choose from library — '+title);
    library.onclick=()=>chooseFile(target);
    target.closest('.upload-item-left').append(launch,library);
  }
})();
