// Coordinates belong only to the stored, rectified side. Never annotate a raw upload.
(() => {
  'use strict';
  const label = value => String(value ?? 'unknown').replaceAll('_', ' ');
  function append(host, tag, text) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    host.append(node);
    return node;
  }
  function select(host, title, options) {
    const node = append(host, 'select');
    node.setAttribute('aria-label', title);
    node.style.cssText = 'max-width:100%;min-height:44px';
    for (const [value, text] of options) node.add(new Option(text, value));
    return node;
  }
  function validBox(box) {
    if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return false;
    const [x,y,w,h] = box;
    return x >= 0 && y >= 0 && w > 0 && h > 0 && x+w <= 1 && y+h <= 1;
  }

  window.renderCardTwin = (panel, result) => {
    const twin = result.digital_twin;
    if (!panel || !twin?.sides || !result.id) return;
    const faces = ['front','back'].filter(side => twin.sides[side] && result[side]?.ok);
    if (!faces.length) return;
    const root = '/api/history/' + encodeURIComponent(result.id);
    const headers = /^[a-f0-9]{14}$/.test(result.analysis_instance || '') ?
      {'Fly-Force-Instance-Id': result.analysis_instance} : {};
    panel.hidden = false;
    append(panel, 'summary', 'Inspect card photos and findings');
    const controls = append(panel, 'div');
    controls.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;margin:12px 0';
    const side = select(controls, 'Card side', faces.map(key => [key, key === 'front' ? 'Front' : 'Back']));
    const zoom = select(controls, 'Viewing zoom', [[1,'Fit'],[2,'2× view'],[4,'4× view']]);
    const body = append(panel, 'div');
    let controller;
    async function display() {
      controller?.abort();
      body.replaceChildren();
      if (!panel.open) return;
      const {signal} = controller = new AbortController();
      const face = side.value;
      const layer = twin.sides[face];
      const findings = (twin.defects || []).filter(row => row.side === face && row.status !== 'rejected');
      if (layer.exterior_screen?.status === 'possible_interference' && layer.exterior_screen.guidance)
        append(body, 'p', layer.exterior_screen.guidance);
      for (const group of twin.category_review || []) {
        if (group.side === face) append(body,'p',label(group.category)+' · '+group.summary);
      }
      const screens = (twin.review_screens || []).filter(r => r.side === face || r.side === 'both');
      if (screens.length) {
        const review = append(body,'details');
        append(review,'summary','Checks that still need a person');
        append(review,'p','These photo checks can flag areas for inspection. They cannot confirm the final condition.');
        for (const item of screens) {
          const entry = append(review,'p');
          append(entry,'strong',item.label);
          append(entry,'span',' · '+(item.observation || 'Unable to screen reliably from the available photos.'));
          if (item.sources.length) append(entry,'small',' Views used · '+item.sources.map(label).join(', '));
        }
      }
      const picker = select(body, 'Inspect finding', [['','No marker'], ...findings.map((row,i) =>
        [i, (i+1) + '. ' + label(row.category) + ' · ' + label(row.target) + ' · ' + label(row.status)])]);
      picker.hidden = !findings.length;
      const message = append(body, 'p', 'Loading photo…');
      message.setAttribute('role','status');
      const viewport = append(body,'div');
      viewport.style.cssText = 'overflow:auto;max-height:60vh;max-width:520px;margin:auto';
      viewport.tabIndex = 0;
      const frame = append(viewport, 'div');
      frame.style.position = 'relative';
      const image = append(frame,'img');
      image.alt = 'Rectified ' + face + ' photograph';
      image.style.cssText = 'display:block;width:100%;height:auto;max-height:none';
      const marker = append(frame,'div');
      marker.hidden = true;
      marker.style.cssText = 'position:absolute;pointer-events:none;box-shadow:0 0 0 3px #182236;outline:2px dashed #66EBCB';
      const details = append(body,'div');
      details.setAttribute('aria-live','polite');
      if (layer.coverage?.length) {
        const coverage = append(body,'details');
        append(coverage,'summary','Evidence coverage');
        const list = append(coverage,'ul');
        for (const row of layer.coverage) append(list,'li', label(row.region) + ' · ' + label(row.status));
      }
      let matched = false;
      function focus() {
        frame.style.width = Number(zoom.value)*100 + '%';
        const item = picker.value === '' ? null : findings[Number(picker.value)];
        marker.hidden = !matched || !validBox(item?.box);
        if (marker.hidden) return;
        const [x,y,w,h] = item.box;
        Object.assign(marker.style, {left:x*100+'%',top:y*100+'%',width:w*100+'%',height:h*100+'%',
          outlineStyle:item.status === 'confirmed' ? 'solid' : 'dashed'});
        viewport.scrollLeft = (x+w/2)*frame.clientWidth - viewport.clientWidth/2;
        viewport.scrollTop = (y+h/2)*frame.clientHeight - viewport.clientHeight/2;
      }
      zoom.onchange = focus;
      picker.onchange = () => {
        focus();
        details.replaceChildren();
        if (picker.value === '') return;
        const item = findings[Number(picker.value)];
        append(details,'p', label(item.status) + ' · Severity ' + label(item.severity) +
          (validBox(item.box) ? '' : ' · Location unavailable'));
        const source = result[face].findings?.find(f => f.id === item.finding_id);
        if (item.severity_rationale) append(details,'p',item.severity_rationale);
        if (item.measurement_scope) append(details,'p',item.measurement_scope);
        if (source?.summary) append(details,'p',source.summary);
        if (item.status === 'confirmed') append(details,'p','Confirmed during review of this assessment.');
        if (item.conflicts?.length) append(details,'p','Observations disagree. Inspect the original region before relying on this finding.');
        if (item.grade_impacts?.length) {
          const impacts = append(details,'details');
          append(impacts,'summary','Possible grading implications');
          const list = append(impacts,'ul');
          for (const row of item.grade_impacts) append(list,'li',label(row.characteristic) + ' · ' + label(row.impact));
        }
        const support = (layer.observations || []).filter(row =>
          row.verified && item.sources?.includes(row.sha256) && /^[a-z0-9_]+$/.test(row.role));
        for (const row of support) {
          const original = append(details,'a','Download supporting photo · ' + label(row.container));
          original.style.display = 'block';
          original.download = face + '_' + row.role;
          original.href = root + '/original/' + face + '/' + row.role;
        }
        for (const [key, meta] of Object.entries(source?.evidence?.files || {})) {
          if (!/^(primary_original|light_\w+|macro_\d+)$/.test(key) ||
              !/^\w+\.png$/.test(meta?.file) || !meta.file.startsWith(face+'_')) continue;
          const link = append(details, 'a', meta.label || label(key));
          link.style.display = 'block';
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.href = root + '/evidence/' + meta.file;
        }
      };
      try {
        const response = await fetch(root + '/image/' + face, {headers, signal});
        if (!response.ok) throw Error();
        const blob = await response.blob();
        if (signal.aborted) return;
        const url = URL.createObjectURL(blob);
        try {
          image.src = url;
          await image.decode();
        } finally { URL.revokeObjectURL(url); }
        if (signal.aborted) return;
        const canvas = layer.geometry?.canvas;
        matched = image.naturalWidth === canvas?.[0] && image.naturalHeight === canvas?.[1];
        message.textContent = !matched ? 'Image dimensions differ. Markers unavailable.' :
          findings.length ? 'Choose a finding to inspect its location. Dashed outlines need verification.' :
          'No findings listed for this side. Unassessed areas may still contain damage.';
        focus();
      } catch {
        if (signal.aborted) return;
        viewport.hidden = true;
        message.textContent = 'Photo unavailable. Close and reopen this section to retry.';
      }
    }
    panel.ontoggle = display;
    side.onchange = display;
  };
})();
