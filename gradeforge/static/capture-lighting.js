/* Sample only the guide interior. These are preview cues, never grade inputs. */
(() => {
  'use strict';
  const directional=id=>id.startsWith('angled_') || id==='back_light_1';
  function profile(id, profiles=[]) {
    const kind=directional(id)?'directional':id.includes('_corner_')?'corner':
      id.includes('_edge_')?'edge':id.endsWith('_full')?'full':'surface';
    const shiny=profiles.some(p=>/gloss|chrome|foil|holo|optic|prizm|reflect|refract|metal|emboss|texture|acetate|mosaic|specialty|pattern/i.test(p));
    const diffuse=!shiny && profiles.some(p=>/paper|matte|vintage/i.test(p));
    return {kind,shiny,diffuse,clip:kind==='full' ? .04 : shiny ? .045 : diffuse ? .095 : .07,
      min:{corner:54,edge:50,full:48,surface:46,directional:42}[kind]};
  }

  // Weak keys automatically invalidate the previous sample on remove or replace.
  const samples=new WeakMap();
  function remember(file,m){
    if(file && m)samples.set(file,m.tiles.map(t=>t.mean));
  }
  function unchanged(file,m){
    const a=file && samples.get(file);
    if(!a || !m)return false;
    const avg=a.reduce((s,v)=>s+v,0)/a.length;
    let variance=0,covariance=0;
    for(let i=0;i<a.length;i++){
      variance+=(a[i]-avg)**2;
      covariance+=(a[i]-avg)*(m.tiles[i].mean-m.mean);
    }
    if(variance<a.length*25)return false;
    const gain=covariance/variance;
    return gain>0 && a.every((v,i)=>Math.abs(m.tiles[i].mean-m.mean-gain*(v-avg))<2);
  }
  function inspect(id,guide,w,h,gray,rgba,profiles) {
    const p=profile(id,profiles);
    const [a,b]=guide.segments[0], sides=guide.sides||[];
    let left=a[0],right=b[0],top=a[1],bottom=guide.segments[2]?.[0][1];
    if(sides.length){
      const extent=p.kind==='corner' ? .44 : .24;
      left=sides.includes('left')?a[0]:sides.includes('right')?a[0]-extent*w:.08*w;
      right=sides.includes('right')?a[0]:sides.includes('left')?a[0]+extent*w:.92*w;
      top=sides.includes('top')?a[1]:sides.includes('bottom')?a[1]-extent*h:.08*h;
      bottom=sides.includes('bottom')?a[1]:sides.includes('top')?a[1]+extent*h:.92*h;
    }
    const tiles=[];
    let n=0,white=0,black=0,total=0;
    // Sparse exposure samples can miss every transition on repeating artwork.
    // Measure adjacent contrast across the preview interior, excluding the outline.
    let differences=0,pixels=0;
    const span=right-left;
    for(let x=Math.max(1,Math.ceil(left+.025*span));x<Math.min(w,right-.025*span);x++){
      const start=guide.angle?a[1]+(b[1]-a[1])*(x-left)/span:top;
      const extent=guide.angle?h-2*start:bottom-start;
      for(let y=Math.max(1,Math.ceil(start+.025*extent));y<Math.min(h,start+.975*extent);y++){
        const k=y*w+x;
        differences+=Math.abs(gray[k]-gray[k-1])+Math.abs(gray[k]-gray[k-w]);
        pixels++;
      }
    }
    const contrast=differences/Math.max(1,pixels);
    for(let j=0;j<5;j++)for(let i=0;i<5;i++){
      let sum=0,hi=0,lo=0,red=0,blue=0;
      const x=left+(right-left)*(i+.5)/5;
      // Angled guides are trapezoids. Sample inside each column independently.
      const t=guide.angle?a[1]+(b[1]-a[1])*(i+.5)/5:top;
      const height=guide.angle?h-2*t:bottom-t;
      const y=t+height*(j+.5)/5;
      for(let v=-3;v<=3;v++)for(let u=-3;u<=3;u++){
        const k=Math.floor(y+v*height/40)*w+Math.floor(x+u*(right-left)/40);
        const l=gray[k];
        sum+=l; hi+=Number(Math.min(rgba[4*k],rgba[4*k+1],rgba[4*k+2])>=250);
        lo+=Number(l<=9); red+=rgba[k*4];blue+=rgba[k*4+2];
        n++;
      }
      tiles.push({x,y,mean:sum/49,clip:hi/49,shadow:lo/49,color:(red-blue)/49});
      white+=hi;black+=lo;total+=sum;
    }
    const mean=total/n,clip=white/n,shadow=black/n;
    const bright=tiles.reduce((a,b)=>a.clip>b.clip?a:b);
    const dark=tiles.reduce((a,b)=>a.mean<b.mean?a:b);
    const peak=Math.max(...tiles.map(v=>v.mean));
    const risky=tiles.filter(v=>v.clip>.36 || v.shadow>.6);
    let issue='',level='ready',arrow='';
    if(mean<p.min || shadow>.35){issue='Too dark — add more light.';level='close';}
    else if(clip>p.clip || mean>236 || bright.clip>.65){
      issue='Glare detected — adjust the angle.'; level='close';arrow=bright.x<w/2?'→':'←';
    }else if(dark.mean<26 && peak-dark.mean>80 && dark.shadow>.35){
      issue='Light the shaded area.';arrow=dark.x<w/2?'←':'→';
    }else if(p.kind!=='directional' && peak-dark.mean>160 && dark.mean<48 && mean>100){
      issue='Spread the light evenly across the card.';
    }else if(contrast<1.1)issue='Image blurry — hold still.';
    return {p,mean,clip,shadow,color:tiles.reduce((sum,t)=>sum+t.color,0)/tiles.length,contrast,tiles,risky,issue,arrow,level:issue&&level==='ready'?'far':level};
  }

  // Never infer support from the browser name. Verify settings after every request.
  function control(track,button,notice) {
    let caps={};
    try {caps=track.getCapabilities?.()||{};} catch {}
    let active=true,pending=false,unresponsive=false,autoAttempted=false,mode='off',last=-Infinity,darkSince=0,adjustments=0;
    const settings=()=>{try{return track.getSettings?.()||{};}catch{return {};}};
    const supported=typeof track.applyConstraints==='function';
    const torch=supported && (caps.torch===true || caps.torch?.includes?.(true));
    button.hidden=!torch;
    function label(){
      button.textContent='Torch · '+(mode==='auto'?'Auto':settings().torch?'On':'Off');
      button.setAttribute('aria-label',button.textContent+'. Switch to '+(mode==='off'?'automatic':mode==='auto'?'on':'off'));
    }
    async function adjust(values) {
      if(!active||pending||!supported||!Object.keys(values).length)return;
      pending=true;button.disabled=true;notice.textContent='Adjusting camera…';
      let timeout;
      try{
        await Promise.race([track.applyConstraints({advanced:[values]}),new Promise((_,reject)=>{
          timeout=setTimeout(()=>{unresponsive=true;reject(new Error('Camera setting timed out'));},1800);
        })]);
        if(active)notice.textContent=Object.keys(values).every(k=>settings()[k]===values[k])?'':'Adjust lighting by hand.';
      }catch{if(active)notice.textContent='Adjust lighting by hand.';}
      finally{clearTimeout(timeout);if(active){pending=false;last=performance.now();button.disabled=false;label();}}
    }
    const continuous={};
    for(const key of ['focusMode','whiteBalanceMode','exposureMode'])
      if(caps[key]?.includes('continuous') && settings()[key]!=='continuous')continuous[key]='continuous';
    if(torch && settings().torch)continuous.torch=false;
    button.disabled=false;label();adjust(continuous);
    button.onclick=()=>{
      if(pending)return;
      autoAttempted=false;mode=mode==='off'?'auto':mode==='auto'?'on':'off';
      label();adjust({torch:mode==='on'});
    };
    return {
      update(m){
        const now=performance.now(),s=settings();
        if(!active||pending||unresponsive)return pending;
        if(m.mean>=m.p.min)darkSince=0;
        else if(!darkSince)darkSince=now;
        if(torch && mode==='auto' && s.torch && (m.clip>.02 || !m.p.diffuse || m.p.kind==='directional')){
          mode='off';adjust({torch:false});return true;
        }
        if(now-last<900)return now-last<350;
        const dim=darkSince && now-darkSince>750;
        if(torch && mode==='auto' && !autoAttempted && !s.torch && dim && m.p.diffuse && m.p.kind!=='directional' && m.clip<.005){
          autoAttempted=true;adjust({torch:true});return true;
        }
        // Continuous exposure owns ISO and shutter. Do not force manual
        // sensor settings, which can introduce motion blur and noise.
        const range=caps.exposureCompensation;
        if(supported && range && Number.isFinite(s.exposureCompensation) && adjustments<3 &&
            (dim || m.mean>236) && m.p.kind!=='directional'){
          const step=range.step>0?range.step:.33;
          const value=Math.min(range.max,Math.max(range.min,s.exposureCompensation+(dim?1:-1)*step));
          if(Number.isFinite(value)&&value!==s.exposureCompensation){
            adjustments++;adjust({exposureCompensation:value});return true;
          }
        }
        // Some cameras start in manual mode. Only trim an existing
        // manual exposure within the advertised hardware steps.
        if(supported && s.exposureMode==='manual' && !range && adjustments<3 &&
            (dim || m.mean>236) && m.p.kind!=='directional'){
          for(const key of ['exposureTime','iso']){
            const bounds=caps[key];
            if(!bounds || !Number.isFinite(s[key]) || !(bounds.step>0))continue;
            const value=s[key]+(dim?1:-1)*bounds.step;
            if(value<bounds.min || value>bounds.max)continue;
            adjustments++;adjust({[key]:value});return true;
          }
        }
        return false;
      },
      stop(){active=false;button.hidden=true;button.onclick=null;notice.textContent='';}
    };
  }
  window.captureLighting={inspect,profile,control,remember,unchanged};
})();
