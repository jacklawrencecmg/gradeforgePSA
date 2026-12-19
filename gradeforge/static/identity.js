/* Shared by saved reports and the optional report link in Card Economics. */
(() => {
  'use strict';
  const node = (tag, text, cls) => {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  const value = x => Array.isArray(x) ? x.join(', ') : x ?? '';
  const pretty = k => k.replaceAll('_', ' ');
  function button(label, fn) {
    const b = node('button', label, 'btn btn-secondary');
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }
  function link(label, url) {
    const a = node('a', label);
    a.href = url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }
  const details = title => {
    const d = node('details');
    d.append(node('summary', title));
    return d;
  };
  const title = card => [card.year, card.subject, card.set || card.product, card.number && '#' + card.number,
    card.tier, card.insert, card.parallel, card.edition, card.language, card.rarity, card.autograph,
    card.memorabilia, value(card.finish)].filter(Boolean).join(' · ');
  function record(data) {
    const id = data.id;
    const instance = data.analysis_instance || '';
    const headers = /^[a-f\d]{14}$/.test(instance) ? {'Fly-Force-Instance-Id':instance} : {};
    return async (path, body) => {
      const r = await fetch('/api/history/' + encodeURIComponent(id) + path,
        body ? {method:'POST', headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(body)} : {headers});
      const json = await r.json();
      if (!r.ok) throw new Error(typeof json.detail === 'string' ? json.detail : 'Unable to access this report.');
      return json;
    };
  }
  function offers(host, data, economics) {
    const rec = data.identification;
    const actions = node('div', undefined, 'ggiq-intel-actions');
    const status = node('p');
    status.setAttribute('role','status');
    const rows = node('div');
    let current = 0;
    function reset() { ++current; rows.replaceChildren(); status.textContent = ''; }
    async function search(company, grade) {
      reset();
      const token = current;
      status.textContent = 'Matching active eBay listings…';
      const params = new URLSearchParams({company,revision:rec.revision});
      if (grade) params.set('grade',grade);
      try {
        const r = await record(data)('/market?' + params);
        if (token !== current) return;
        status.textContent = r.reason || (r.accepted + ' matched · ' + r.rejected + ' excluded. ' + r.note);
        const sales=r.completed_sales;
        if (sales) {
          rows.append(node('p', sales.count+' completed sales · '+sales.sources.join(', ')+' · '+sales.first+' to '+sales.last),
            node('p','Sold range '+sales.range_usd.map(v=>'$'+v.toFixed(2)).join(' to ')+' · median $'+sales.median_usd.toFixed(2)),
            node('small','Up to 500 exact catalog and condition matches over 90 days. Historical prices only.'));
          if (economics) rows.append(button('Use sold median in calculator',()=>{
            const field=document.getElementById(company==='raw'?'rawValue':'gradedValue');
            field.value=sales.median_usd.toFixed(2);
            field.dispatchEvent(new Event('input',{bubbles:true}));
          }));
        }
        if (r.asking_range_usd) rows.append(node('p', 'Active asking range · ' +
          r.asking_range_usd.map(n => '$' + Number(n).toFixed(2)).join(' to ') + ' · ' + r.source));
        if (r.asking_median_usd != null) rows.append(node('p', 'Median ask $' + Number(r.asking_median_usd).toFixed(2) +
          (r.observed_at ? ' · Retrieved ' + new Date(r.observed_at * 1000).toLocaleString() : '')));
        const flags = r.listings.filter(item => item.outlier).length;
        if (flags) rows.append(node('p', flags + ' unusual asking prices retained in range and median (1.5 × IQR).'));
        for (const [why, count] of Object.entries(r.rejections || {})) rows.append(node('p', why + ' · ' + count));
        for (const item of r.listings) {
          const u = new URL(item.url);
          if (u.protocol !== 'https:' || !/(^|\.)ebay\.com$/.test(u.hostname) || u.username || u.password) continue;
          const line = node('p');
          line.append(link(item.title + ' · $' + Number(item.asking_price).toFixed(2) + ' asking',u.href),
            node('small', ' Match score ' + item.match_score + '/100 · ' + item.matched.join(', ')));
          rows.append(line);
        }
        if (r.rejected) rows.append(node('small','Exclusions by reason · ' + Object.entries(r.rejections).map(([k,n])=>k+' '+n).join(', ')));
      } catch(e) { if (token === current) status.textContent = e.message; }
    }
    if (rec.requires_confirmation || !rec.market_query) {
      host.append(node('p','Confirm the subject, year, product and card number before searching for matching offers.'));
      return;
    }
    actions.append(button('Raw asking prices', () => search('raw')));
    if (economics) {
      const company = document.getElementById('company'), grade = document.getElementById('grade');
      for (const e of [company,grade]) e.addEventListener('change',reset);
      actions.append(button('Selected grade asking prices', () => search(company.value === 'beckett' ? 'BGS' : company.value.toUpperCase(),grade.value)));
    } else {
      actions.append(button('PSA 9 asking prices',()=>search('PSA',9)),button('PSA 10 asking prices',()=>search('PSA',10)));
      actions.append(link('Open Card Economics','/profitability-calc#report=' + data.id + '&instance=' + (data.analysis_instance || '')));
    }
    host.append(actions,status,rows);
  }
  const fields = {subject:'Subject',manufacturer:'Manufacturer',year:'Year',brand:'Brand',product:'Product',set:'Set',
    subset:'Subset',number:'Card number',language:'Language',edition:'Edition',tier:'Tier',insert:'Insert',
    parallel:'Parallel',color:'Color',pattern:'Pattern',finish:'Finish',construction:'Construction',artwork:'Artwork',
    serial_number:'Serial numerator',print_run:'Print run',autograph:'Autograph',memorabilia:'Memorabilia',rarity:'Rarity',
    domain:'Sport or game',team:'Team',season:'Season',channel:'Distribution',image_variation:'Image variation'};
  function catalogSearch(host, apply, action) {
    const form = node('form', undefined, 'gg-catalog');
    form.setAttribute('role','search');
    form.setAttribute('aria-label','Card identities and variants');
    const fields = node('div', undefined, 'ggiq-intel-fields');
    function field(label, hint, limit) {
      const wrap = node('label', label);
      const input = node('input');
      input.type = 'search';
      input.placeholder = hint;
      input.maxLength = limit;
      wrap.append(input);
      fields.append(wrap);
      return input;
    }
    const query = field('Name, year, set or card number', 'Ohtani, Topps Chrome or #199/165', 120);
    const variant = field('Variant, finish or rarity', 'Zebra, reverse holo or rare', 80);
    const submit = node('button','Search catalog','btn btn-primary');
    submit.type = 'submit';
    const message = node('p','Enter either field to search the catalog.');
    message.setAttribute('role','status');
    const results = node('div');
    const actions = node('div',undefined,'ggiq-intel-actions');
    let request;
    function reset() {
      request?.abort();
      results.replaceChildren();
      message.textContent = 'Enter either field to search the catalog.';
    }
    actions.append(submit,button('Clear',()=>{
      form.reset();
      reset();
      query.focus();
    }));
    form.addEventListener('input',reset);
    form.addEventListener('submit',e=>{ e.preventDefault(); search(0); });
    async function search(offset) {
      reset();
      if (!query.value.trim() && !variant.value.trim()) return;
      request = new AbortController();
      const {signal} = request;
      message.textContent = 'Searching…';
      try {
        const response = await fetch('/api/card/catalog/search',{
          method:'POST', headers:{'Content-Type':'application/json'},signal,
          body:JSON.stringify({text:query.value,variant:variant.value,offset})
        });
        if (!response.ok) throw new Error();
        const {items,total} = await response.json();
        if (signal.aborted) return;
        const end = offset + items.length;
        message.textContent = total ? (offset+1)+'–'+end+' of '+total+' catalog variants' :
          'No matches. Try a shorter name or remove the variant filter.';
        for (const card of items) {
          const row = node('div', undefined, 'gg-catalog-row');
          const info = node('div');
          info.append(node('strong',title(card)),node('div',[card.team,card.subset,
            value(card.color),value(card.pattern),value(card.variation),card.print_run && '/'+card.print_run]
            .filter(Boolean).join(' · ')));
          row.append(info,button(action,()=>apply(card)));
          results.append(row);
        }
        const pages = node('div',undefined,'ggiq-intel-actions');
        if (offset) pages.append(button('Previous',()=>search(offset-10)));
        if (end < total) pages.append(button('Next',()=>search(end)));
        results.append(pages);
        if (offset || document.activeElement === document.body) results.querySelector('button')?.focus();
      } catch {
        if (!signal.aborted) message.textContent='Catalog search failed. Please try again.';
      }
    }
    form.append(fields,actions,message,results);
    host.append(form);
  }
  const catalog = document.getElementById('ci-catalog');
  if (catalog) {
    catalog.append(node('h3','Search card identities and variants'));
    catalogSearch(catalog,card=>{
      const set = [card.year,card.set,card.subset].filter(Boolean).join(' ');
      const finish = [card.parallel,card.finish,card.color,card.pattern,card.rarity,card.autograph,
        card.memorabilia,card.variation].map(value).filter(Boolean).join(' ');
      for (const [key,v] of Object.entries({name:card.subject,set,number:card.number,finish})) {
        document.getElementById('ci-'+key).value = v || '';
      }
      document.getElementById('ci-label-status').textContent='Review these details, then use the card label for analysis.';
      document.getElementById('ci-name').focus();
    },'Fill card details');
  }
  function render(data) {
    const host = document.getElementById('ci-result');
    const rec = data.identification;
    if (!host || !rec) return;
    const selected = rec.identity || {};
    const confirmed = rec.status === 'confirmed';
    const uncertain = rec.requires_confirmation;
    const heading = node('h3', confirmed ? 'Card confirmed by you' : (uncertain ? 'Check the card identity' : 'Identified card'));
    heading.tabIndex = -1;
    host.append(heading,node('p',selected.subject ? title(selected) : 'No reliable checklist match. Add the card details below or try clearer photos of both sides.'));
    const score=rec.confidence.identity;
    if (typeof score==='number') host.append(node('p','Identification evidence · ' + rec.status + ' · ' + score + '/100. This is not a probability.'));
    if (uncertain) host.append(node('p','Needs review · ' + rec.unresolved.map(pretty).join(', ')));
    const info = node('dl');
    for (const key of ['manufacturer','year','product','set','number','parallel','finish','rarity','language','insert','edition','tier','autograph','memorabilia']) {
      if (key==='rarity' && (!selected[key] || !selected.variant_id)) continue;
      if (!selected[key] && ['tier','autograph','memorabilia','insert','edition'].includes(key)) continue;
      info.append(node('dt',fields[key]),node('dd',value(selected[key]) || 'Unknown'));
    }
    info.append(node('dt','Serial numbering'),node('dd',selected.print_run ? (selected.serial_number || '?')+'/'+selected.print_run : 'Unknown'));
    host.append(info);
    const evidence = details('Evidence and inspection profile');
    evidence.append(node('p',rec.methodology),node('p', 'Inspection · '+data.inspection_profile.profiles.join(' · ')));
    for (const text of data.inspection_profile.instructions) evidence.append(node('p',text));
    if (data.inspection_profile.review.length) evidence.append(node('p',data.inspection_profile.review.length+' finding(s) need comparison with the manufactured design. No defect has been discarded.'));
    const scores = node('dl');
    for (const [k,v] of Object.entries(rec.confidence)) {
      if (k==='calibrated' || k==='probability') continue;
      scores.append(node('dt',pretty(k)),node('dd',v==null?'Unavailable':v+'/100'));
    }
    evidence.append(scores,node('p',rec.grade_confidence_note + ' ' + rec.market_confidence_note));
    if (selected.sources?.length) {
      evidence.append(node('p', 'Catalog ' + rec.catalog_version + ' · ' + pretty(selected.verification) + ' · reviewed ' + selected.last_verified));
      selected.sources.forEach((s,i)=>{ if (s.startsWith('https://')) evidence.append(link('Reference ' + (i+1),s),document.createTextNode(' ')); });
    }
    host.append(evidence);
    const status = node('p');
    status.setAttribute('role','status');
    let saving=false;
    async function save(changes) {
      if (saving) return;
      saving=true;
      status.textContent='Updating this analysis…';
      try {
        const updated=await record(data)('/identity',{...changes,revision:rec.revision});
        if (!host.isConnected) return;
        displayPSAData({...updated,analysis_instance:data.analysis_instance});
        document.querySelector('#ci-result h3')?.focus();
      } catch(e) {status.textContent=e.message;} finally {saving=false;}
    }
    if (uncertain && selected.variant_id) host.append(button('Confirm this card',()=>save({
      variant_id:selected.variant_id, fields:selected.serial_number ? {serial_number:selected.serial_number} : {}
    })));
    const alternatives=node('div',undefined,'ggiq-intel-actions');
    function option(row) {
      const card=row.identity;
      if (!card.variant_id) return;
      const b=button('Use '+title(card),()=>save({variant_id:card.variant_id}));
      alternatives.append(b);
    }
    if (uncertain && rec.alternatives.length) {
      host.append(node('h4','Other possible matches'));
      rec.alternatives.forEach(option);
    }
    host.append(alternatives);
    const browse=details('Search card identities and variants');
    catalogSearch(browse,card=>save({variant_id:card.variant_id}),'Apply to this report');
    host.append(browse);
    const edit=details('Correct card details');
    const form=node('form');
    const inputs=node('div',undefined,'ggiq-intel-fields');
    for (const [key,label] of Object.entries(fields)) {
      const wrap=node('label',label);
      const input=node('input');
      input.name=key;
      input.maxLength=120;
      input.required=key==='subject';
      if (['year','serial_number','print_run'].includes(key)) {
        input.type='number'; input.min=1; input.step=1;
      }
      input.value=value(selected[key]);
      wrap.append(input);
      inputs.append(wrap);
    }
    const submit=node('button','Save for this analysis','btn btn-primary');
    submit.type='submit';
    form.append(node('p','Only enter details you can confirm. Leave unknown fields empty. This will refresh the inspection and market search for this report only.'),inputs,submit);
    form.onsubmit=e=>{
      e.preventDefault();
      const changes={};
      for (const [key,val] of new FormData(form)) {
        const trimmed=val.trim();
        changes[key]=!trimmed ? null : ['year','serial_number','print_run'].includes(key) ? Number(trimmed) : trimmed;
      }
      save({fields:changes});
    };
    edit.append(form);
    host.append(edit,status);
    offers(host,data,false);
  }
  window.GemIdentity={render};
  const panel = document.getElementById('ci-economics-report');
  if (panel) {
    const params = new URLSearchParams(location.hash.slice(1));
    const id=params.get('report'), instance=params.get('instance');
    if (!/^[a-f0-9]{12}$/.test(id||'')) return;
    panel.hidden=false;
    record({id,analysis_instance:instance})('').then(r=>{
      const data={...r.result,id,analysis_instance:instance};
      panel.append(node('h3',title(data.identification.identity)),node('p','Live offers are for research only. Enter your own sale assumptions below.'));
      offers(panel,data,true);
    }).catch(()=>{panel.textContent='Reopen the saved report to load its card details.';});
  }
})();
