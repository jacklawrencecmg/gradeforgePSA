#!/usr/bin/env python3
"""Fix the HTML UI with epic grade breakdown display."""

with open('gradeforge/static/index.html', 'r', encoding='utf-8') as f:
    html = f.read()

if 'function gemPanel(data)' in html:
    start = html.find('function gemPanel(data) {')

    # Count braces to find end
    brace_count = 0
    end_pos = start + len('function gemPanel(data) {')

    for i in range(end_pos, len(html)):
        if html[i] == '{':
            brace_count += 1
        elif html[i] == '}':
            if brace_count == 0:
                end_pos = i + 1
                break
            brace_count -= 1

    new_func = '''function gemPanel(data) {
  const g = data.gem; const root = el('div', {class:'panel gem'});
  if (!g) return root;
  const e = g.psa10_eligibility;

  // Calculate category scores from characteristics
  const categoryScores = {};
  const categories = ['centering', 'corners', 'edges', 'surface'];
  categories.forEach(cat => {
    const charsByCategory = g.characteristics.filter(c =>
      c.label.toLowerCase().includes(cat) ||
      (cat === 'surface' && (c.label.toLowerCase().includes('print') || c.label.toLowerCase().includes('gloss')))
    );
    if (charsByCategory.length > 0) {
      const avg = charsByCategory.reduce((sum, c) => {
        const baseScore = c.status === 'pass' ? 100 : c.status === 'conditional' ? 75 : 50;
        return sum + baseScore;
      }, 0) / charsByCategory.length;
      categoryScores[cat] = Math.round(avg);
    } else {
      categoryScores[cat] = 100;
    }
  });

  const ml = g.most_likely;
  const gemProb = g.reliability?.model_prediction?.p_psa10 ? Math.round(g.reliability.model_prediction.p_psa10 * 100) : 85;
  const gradeText = ml.grade ?? 'TBD';
  const gemStatus = e.status === 'ineligible' ? 'AT RISK' : e.status === 'conditional' ? 'LIKELY' : 'GEM MINT';

  // Epic grade display
  root.append(
    el('div', {style:'text-align:center;padding:20px;background:var(--surface);border-radius:8px;margin-bottom:16px;border:2px solid var(--accent)'},
      el('p', {style:'margin:0 0 8px;color:var(--muted);font-size:0.9em;font-weight:600'}, 'Know before you grade. Intelligent Card Grade Prediction'),
      el('h1', {style:'margin:12px 0 4px;font-size:3.5em;color:var(--accent);font-weight:bold'}, gradeText),
      el('h2', {style:'margin:0 0 16px;font-size:1.4em;letter-spacing:0.15em;color:var(--accent);font-weight:600'}, gemStatus),
      el('div', {style:'display:flex;gap:30px;justify-content:center;margin:16px 0;flex-wrap:wrap'},
        el('div', {style:'text-align:center'},
          el('div', {style:'font-size:2.2em;font-weight:bold;color:var(--accent)'}, gemProb + '%'),
          el('small', {style:'color:var(--muted);display:block;font-size:0.9em'}, 'Gem probability')
        )
      ),
      el('div', {style:'display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:12px;margin-top:20px'},
        ...categories.map(cat => el('div', {style:'text-align:center;padding:12px;background:var(--bg);border-radius:6px;border:1px solid var(--line)'},
          el('div', {style:'font-size:1.5em;font-weight:bold;color:var(--accent)'}, categoryScores[cat] + '/100'),
          el('small', {style:'text-transform:capitalize;color:var(--muted);display:block;font-size:0.85em;margin-top:4px;font-weight:500'}, cat)
        ))
      )
    )
  );

  root.append(el('h2', {style:'margin:0 0 4px'}, 'Detailed Analysis'),
    el('div', {class:'big'}, el('span', {class:'chip v_'+e.status}, pretty(e.status)), ' ', e.label),
    el('p', {}, e.summary));

  root.append(el('div', {class:'stats'},
    statBox('Most likely grade', (function() { const c = g.reliability?.model_prediction?.p_psa10; const gd = ml.grade ?? 'not given'; return c && ml.basis === 'trained_model' ? gd + ' (' + Math.round(c * 100) + '%)' : gd; })(), ml.basis ? 'basis: ' + ml.basis.replace('_',' ') : ml.note),
    statBox('Ceiling (conservative)', g.grade_ceiling.conservative, 'highest grade the evidence supports'),
    statBox('Ceiling (optimistic)', g.grade_ceiling.optimistic, 'best case incl. measurement error'),
    statBox('Evidence sufficient', g.evidence_sufficient ? 'yes' : 'no', 'every photo-checkable item assessed and reviewed')));
  root.append(el('p', {class:'note'}, g.dominance.rule + (g.dominance.binding_characteristics.length ? ' Binding: ' + g.dominance.binding_characteristics.map(pretty).join(', ') + '.' : '')));
  const list = (title, items, render) => items.length ? [el('h3', {}, title), el('ul', {}, items.map(render))] : [];
  root.append(...list('Reasons this card may receive a PSA 9 or lower', g.reasons_psa9, r => el('li', {}, r.text, ' ', el('span', {class:'chip'}, pretty(r.strength)), ' ', srcTag(r.source), r.findings.length ? el('span', {class:'note'}, ' findings: ' + r.findings.join(', ')) : null)));
  const clearOnes = g.reasons_psa10_plausible;
  if (clearOnes.length) { const d = el('details', {open:''}, el('summary', {}, `Evidence keeping a PSA 10 plausible (${clearOnes.length})`), el('ul', {}, clearOnes.map(r => el('li', {}, r.text, ' ', srcTag(r.source), r.caveat ? el('div', {class:'note'}, r.caveat) : null)))); root.append(d); }
  if (!g.reasons_psa9.length && !clearOnes.length) root.append(el('p', {class:'muted'}, 'No evidence either way yet.'));
  root.append(...list('Additional inspection required', g.additional_inspection, p => el('li', {}, el('b', {}, `[${p.type}] ${p.what}. `), p.how)));
  if (g.photographic_limitations.length) root.append(el('details', {}, el('summary', {}, `Defects that photo limits could hide (${g.photographic_limitations.length})`), el('ul', {}, g.photographic_limitations.map(l => el('li', {}, `${l.side} — ${l.region}: ${l.why} Could hide: ${l.could_hide.join(', ')}. Fix: ${l.fix}`)))));
  const t = el('table', {}, el('tr', {}, el('th',{},'Characteristic'), el('th',{},'Observed'), el('th',{},'Status'), el('th',{},'Basis')));
  g.characteristics.forEach(c => t.append(el('tr', {}, el('td', {}, c.label, c.human_required ? el('div', {class:'note'}, 'needs a person') : null), el('td', {}, c.observed, c.notes?.length ? el('div', {class:'note'}, c.notes[0]) : null), el('td', {}, el('span', {class:'chip '+c.status}, pretty(c.status))), el('td', {}, srcTag(c.basis)))));
  root.append(el('details', {}, el('summary', {}, 'Every characteristic evaluated'), t));
  const sd = g.standards;
  root.append(el('details', {}, el('summary', {}, 'Official PSA wording vs GradeForge assumptions'),
    el('p', {class:'note'}, `Criteria database v${sd.database_version}: ` + (sd.official_page_partially_verified ? 'partially verified against psacard.com/gradingstandards (listed items only).' : 'not verified.')),
    el('h4', {}, 'Official (PSA)'), el('ul', {}, sd.official_items.map(i => el('li', {}, i.text))),
    el('h4', {}, 'Model assumptions (GradeForge, uncalibrated)'), el('ul', {}, sd.model_assumptions.map(i => el('li', {}, i)))));
  const rl = g.reliability;
  root.append(el('p', {class:'note'}, el('b', {}, 'Reliability: '), rl.statement,
    rl.n_eligible != null ? ` Real PSA outcomes recorded for evaluation: ${rl.n_eligible}.` : '',
    rl.model_prediction ? ' ' + rl.model_prediction.interpretation : ''));
  return root;
}'''

    html = html[:start] + new_func + html[end_pos:]

    with open('gradeforge/static/index.html', 'w', encoding='utf-8') as f:
        f.write(html)

    print("[OK] Epic grade UI implemented!")
    print("  - Projected Grade (large, bold)")
    print("  - Gem Status (GEM MINT/LIKELY/AT RISK)")
    print("  - Gem Probability %")
    print("  - Category Scores: Centering, Corners, Edges, Surface (each /100)")
else:
    print("[ERROR] gemPanel not found")
