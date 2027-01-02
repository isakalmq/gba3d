// Map viewer: draws the map's graphics and toggleable data layers on a canvas.
// URL options (handy for screenshots): ?layers=tiles,walk,grid&zoom=24&mode=metatiles&select=1A
// (mode: map, both (the map beside its 3D render), metatiles, types, classify or 3d; view=game|se|sw|ne|nw picks the 3D view; ctx=1 shows a metatile's place on the map on hover;
// select=270,71 highlights metatiles; find=fallarbor 270 runs the metatile search). Heights come from tools/heights (docs/height-solver.md).
(() => {
  const M = window.MAP, S = window.SITE;
  const WALK = [
    { name: 'Blocked', color: [225, 70, 70] }, { name: 'Walkable', color: [70, 200, 100] },
    { name: 'Surfable', color: [70, 140, 235] }, { name: 'Ledge (one-way jump)', color: [240, 170, 40] },
    { name: 'Partly blocked (directional)', color: [175, 95, 225] },
  ];
  const LAYERS = [
    { id: 'tiles', label: 'Graphics' }, { id: 'walk', label: 'Walkable (incl. surfable)' },
    { id: 'elev', label: 'Elevation' }, { id: 'behav', label: 'Behaviours' },
    { id: 'meta', label: 'Metatile ID' }, { id: 'coord', label: 'Coordinates' }, { id: 'grid', label: 'Grid' },
    { id: 'role', label: 'Height role (tile type)' }, { id: 'height', label: 'Height (solved) + bends' },
    { id: 'ground', label: 'Ground class (faint: filled in)' },
  ];
  const GR = M.ground;           // ground classes per quarter tile (tools/heights/grounds.py), or null
  // a tile's four quarters' indices into GR.q, NW NE SW SE
  const quarters = (x, y) => [0, 1, 2, 3].map(q => (2 * y + (q >> 1)) * 2 * M.w + 2 * x + (q & 1));
  const HT = M.height;           // the height solver's data, or null (built with --no-heights)
  const solved = !!(HT && HT.h);
  // a role's colour: by its first part (face_s+face_e is a face_s)
  const ROLE_COLOR = { flat: [150, 160, 150], water: [70, 140, 235], face_s: [225, 70, 70], door_s: [255, 150, 200], face_e: [240, 140, 50],
    face_w: [240, 140, 50], lip: [175, 95, 225], ledge: [240, 210, 40], corner: [60, 200, 180], '': [40, 40, 48] };
  const roleKey = r => { const p = r.split('+')[0];
    return p.startsWith('lip_') ? 'lip' : p.startsWith('ledge_') ? 'ledge' : p.startsWith('corner_') ? 'corner' : p; };
  const roleColor = r => ROLE_COLOR[roleKey(r)] || [200, 200, 200];
  const roleName = r => r || 'unknown';
  const roleAbbr = r => !r ? '?' : r === 'flat' ? '' : r === 'water' ? '~' : r.split('+').map(p =>
    p.replace('face_', 'F').replace('ledge_', 'L').replace('lip_', 'l')).join('+');
  const SOURCE_TEXT = { tile: 'map tile override', map: 'map metatile override', rock: 'sea rock shelf or ridge', tileset: 'tileset table',
    behavior: 'behaviour default', walkable: 'walkable → flat', surfable: 'surfable → water', blocked: 'blocked, no role → unknown' };
  const heightColor = h => { const t = solved ? h / Math.max(1, HT.max) : 0; return `hsl(${240 - 240 * t} 75% 52%)`; };
  if (solved) HT.max = Math.max(0, ...HT.h);
  // yellow: a preference given up; cyan: a cliff hidden among unknown tiles; red: a contradiction
  const SOFT_BENDS = new Set(['ridge', 'ledge.level']);
  const bendColor = k => k.endsWith('.prefer') || k.endsWith('.steep') || SOFT_BENDS.has(k) ? '#ffd24a'
    : k === 'smooth.hidden' ? '#4ae0ff' : '#ff4a4a';
  const params = new URLSearchParams(location.search);
  const on = new Set((params.get('layers') || 'tiles,grid').split(',').filter(Boolean));
  // the public site (published.py) has the original only with a ROM: without one there is just the 3D
  const MODES = M.noRom ? ['3d'] : ['map', ...(M.render3d ? ['both'] : []), 'metatiles', 'types', 'classify', '3d'];
  const START = S.published && MODES.includes('both') ? 'both' : MODES[0];
  let mode = MODES.includes(params.get('mode')) ? params.get('mode') : START;
  const onMap = () => mode === 'map' || mode === 'both';   // modes with the map on the canvas
  const in3d = () => mode === '3d' || mode === 'both';
  const paneMode = () => mode === 'types' || mode === 'classify' || mode === '3d';   // modes that show a pane, not the canvas
  // highlighted metatiles (hex ids in the URL): a click picks one, the search can pick several
  let picked = new Set((params.get('select') || '').split(',').filter(Boolean).map(v => parseInt(v, 16)).filter(v => v >= 0));
  const savePicked = () => { picked.size ? params.set('select', [...picked].map(v => hex(v)).join(',')) : params.delete('select');
    history.replaceState(null, '', '?' + params); };
  const SH = M.sheet, LAYER_NAMES = ['normal', 'covered', 'split'];
  const elevColor = e => `hsl(${(e * 47 + 200) % 360} 70% 55%)`;
  const behColor = b => `hsl(${(b * 137.5) % 360} 65% 55%)`;
  const behName = b => S.behaviors[b] || 'UNKNOWN_' + b;
  const hex = (n, w = 1) => n.toString(16).toUpperCase().padStart(w, '0');
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;

  // ---- sidebar
  const side = document.createElement('div'); side.id = 'side';
  const stage = document.createElement('div'); stage.id = 'stage';
  const cv = document.createElement('canvas'); cv.id = 'cv';
  const hint = document.createElement('div'); hint.id = 'hint';
  const typesPane = document.createElement('div'); typesPane.id = 'types';
  const wizPane = document.createElement('div'); wizPane.id = 'wizard';
  const r3dPane = document.createElement('div'); r3dPane.id = 'r3d';
  stage.append(cv, hint, typesPane, wizPane, r3dPane); document.body.append(side, stage);

  const count = (arr, f) => { const c = new Map(); arr.forEach((v, i) => { const k = f(v, i); c.set(k, (c.get(k) || 0) + 1); }); return c; };
  const behCounts = count(M.behavior, b => b);
  const elevCounts = count(M.elevation, e => e);
  const walkCounts = count(M.walk, w => w);
  const roleCounts = HT ? count(HT.role, r => r) : new Map();
  const groundCounts = GR ? count(GR.q, c => c) : new Map();
  const legendRows = rows => `<div class="legend">${rows.map(r => `<span class="sw" style="background:${r[0]}"></span><span>${r[1]}</span><span class="n">${r[2]}</span>`).join('')}</div>`;

  const MODE_NAMES = { map: 'Map', both: 'Map and 3D', metatiles: `Metatiles (${SH.ids.length})`, types: 'Tile types', classify: 'Classify', '3d': '3D' };
  side.innerHTML = `
    <div class="sub"><a href="../index.html">← all maps</a></div>
    <h1>${M.name}</h1>
    <div class="sub">${M.group}.${M.num} · ${M.w}×${M.h} tiles · ${M.section} · layout ${M.layoutId}</div>
    ${S.published ? `<div class="sub"><a href="../../?at=${M.name}">Models on this map</a></div><div id="askrom"></div>` : ''}
    <h2>Mode</h2><div>${MODES.map(m => `<button data-mode="${m}">${MODE_NAMES[m]}</button>`).join(' ')}</div>
    <div id="original" ${M.noRom ? 'hidden' : ''}>
    <label id="ctxlbl"><input type="checkbox" id="ctxOn" ${params.get('ctx') === '1' ? 'checked' : ''}>On hover, show the metatile on the map (5×5)</label>
    <div id="sheetctl">
      <label><input type="checkbox" id="onlyUsed" ${params.get('used') === '1' ? 'checked' : ''}>Only metatiles used on this map</label>
      <select id="sortBy"><option value="id">Sort: id</option><option value="uses">Sort: uses, most first</option><option value="usesAsc">Sort: uses, fewest first</option><option value="behavior">Sort: behaviour</option></select>
    </div>
    <h2>Find metatile</h2><input type="text" id="find" placeholder="270 · 0x071-07D · fallarbor 270" value="${(params.get('find') || '').replace(/"/g, '&quot;')}">
    <div id="findres"></div>
    <h2>Go to map</h2><input type="text" id="flt" placeholder="filter…"><select id="sel" size="1"></select>
    <h2>Layers</h2>${LAYERS.map(l => `<label><input type="checkbox" data-l="${l.id}" ${on.has(l.id) ? 'checked' : ''}>${l.label}</label>`).join('')}
    <h2>Under cursor</h2><div id="info">–</div>
    ${GR ? `<h2>Ground classes</h2>${legendRows([...groundCounts].sort((a, b) => b[1] - a[1]).map(([c, n]) => [GR.colors[c], GR.names[c], n / 4]))}` : ''}
    ${HT ? `<h2>Height roles</h2>${legendRows([...roleCounts].sort((a, b) => b[1] - a[1]).map(([r, n]) => [rgba(roleColor(HT.roles[r]), 1), roleName(HT.roles[r]), n]))}
    <h2>Heights</h2>${solved ? `<div class="sub">${HT.max / 2} steps high (${HT.max} half-steps) · cost ${HT.cost.toLocaleString()} · ${HT.bends.length} bent constraints</div>
      <div id="bends">${HT.bends.map((b, k) => `<div class="bend" data-k="${k}"><span class="sw" style="background:${bendColor(b[4])}"></span>${b[4]} ${b[0]},${b[1]}→${b[2]},${b[3]} <span class="n">off ${b[6]}</span></div>`).join('')}</div>`
      : `<div class="sub">${HT.note}</div>`}` : ''}
    <h2>Walkable</h2>${legendRows(WALK.map((w, i) => [rgba(w.color, 1), w.name, walkCounts.get(i) || 0]))}
    <h2>Elevation</h2>${legendRows([...elevCounts].sort((a, b) => a[0] - b[0]).map(([e, n]) => [elevColor(e), 'level ' + e + (e === 0 ? ' (transition)' : e === 15 ? ' (multi-level)' : ''), n]))}
    <h2>Behaviours</h2>${legendRows([...behCounts].sort((a, b) => b[1] - a[1]).map(([b, n]) => [behColor(b), `${behName(b)} (0x${hex(b, 2)})`, n]))}</div>`;
  if (M.noRom) window.askForRom(side.querySelector('#askrom'));
  const info = side.querySelector('#info'), sel = side.querySelector('#sel'), flt = side.querySelector('#flt');
  function fillSel() {
    const f = flt.value.trim().toLowerCase();
    sel.size = 1;
    sel.innerHTML = S.maps.filter(m => !f || m.name.toLowerCase().includes(f) || `${m.g}.${m.n}` === f)
      .map(m => `<option value="${m.g}_${m.n}" ${m.g === M.group && m.n === M.num ? 'selected' : ''}>${m.name} (${m.g}.${m.n})</option>`).join('');
    sel.size = Math.min(8, Math.max(1, sel.options.length));
  }
  flt.oninput = fillSel; fillSel();
  const go = () => { if (sel.value) location.href = `${sel.value}.html${location.search}`; };
  sel.onchange = go;
  const syncMode = () => {
    side.querySelectorAll('button[data-mode]').forEach(b => b.style.borderColor = b.dataset.mode === mode ? 'var(--acc)' : '');
    side.querySelectorAll('input[data-l]').forEach(cb => {
      const ok = onMap() || (mode === 'metatiles' && ['tiles', 'behav', 'meta', 'grid'].includes(cb.dataset.l));
      cb.disabled = !ok; cb.parentElement.style.opacity = ok ? 1 : .4;
    });
    side.querySelector('#sheetctl').style.display = mode === 'metatiles' ? '' : 'none';
    side.querySelector('#ctxlbl').style.display = onMap() ? 'none' : '';
    hideCtx();
    typesPane.style.display = mode === 'types' ? '' : 'none';
    wizPane.style.display = mode === 'classify' ? '' : 'none';
    r3dPane.style.display = in3d() ? '' : 'none';
    stage.classList.toggle('both', mode === 'both');
    resize();
    cv.style.display = hint.style.display = paneMode() ? 'none' : '';
    if (mode === 'types') buildTypes();
    if (mode === 'classify') renderWizard();
    if (in3d()) build3d();
    hint.textContent = onMap() ? 'drag to pan · wheel to zoom · double-click to fit · click selects a metatile'
      : 'drag to pan · wheel to zoom · click selects a metatile (highlighted on the map) · dim = unused on this map';
    showInfo();
  };
  side.querySelectorAll('button[data-mode]').forEach(b => b.onclick = () => {
    setMode(b.dataset.mode);
  });
  function setMode(m) {
    mode = m; params.set('mode', mode); history.replaceState(null, '', '?' + params); syncMode();
    if (!paneMode()) { fit(); draw(); }
    if (r3dPane.fit3d && in3d()) { r3dPane.fit3d(); follow3d(); }
  }
  const showLayer = l => { on.add(l); const cb = side.querySelector(`input[data-l="${l}"]`); if (cb) cb.checked = true;
    params.set('layers', [...on].join(',')); history.replaceState(null, '', '?' + params); };

  // ---- tile types: every metatile on the map, grouped by the height role it got and where
  //      that role came from (a metatile can be in several groups: a tile override, say)
  const ROLE_ORDER = ['face_s', 'door_s', 'face_e', 'face_w', 'corner', 'lip', 'ledge', 'water', 'flat', ''];
  const thumb = (id, px) => {
    const i = SH.ids.indexOf(id); if (i < 0) return `<span class="thumb" style="width:${px}px;height:${px}px"></span>`;
    return `<span class="thumb" style="width:${px}px;height:${px}px;background-image:url(${SH.image});` +
      `background-position:${-(i % SH.cols) * px}px ${-Math.floor(i / SH.cols) * px}px;background-size:${SH.cols * px}px auto"></span>`;
  };
  let typesBuilt = false;
  function buildTypes() {
    if (typesBuilt) return; typesBuilt = true;
    if (!HT) { typesPane.innerHTML = '<p class="sub">This site was built without heights (--no-heights).</p>'; return; }
    const groups = new Map(), where = new Map();
    M.metatile.forEach((id, i) => {
      const key = HT.role[i] + '|' + HT.source[i];
      let g = groups.get(key); if (!g) groups.set(key, g = new Map());
      const e = g.get(id) || { n: 0, walk: 0 }; e.n++; e.walk += HT.walk[i]; g.set(id, e);
      (where.get(id) || where.set(id, new Set()).get(id)).add(key);
    });
    const rank = key => { const [r, src] = key.split('|').map(Number), k = ROLE_ORDER.indexOf(roleKey(HT.roles[r]));
      return [k < 0 ? 5.5 : k, HT.roles[r], src]; };
    const keys = [...groups.keys()].sort((a, b) => { const x = rank(a), y = rank(b);
      return x[0] - y[0] || (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0) || x[2] - y[2]; });
    typesPane.innerHTML = `<div class="tbar"><input type="text" id="tflt" placeholder="filter: role, source or metatile id…">
      <span class="sub">click a metatile to see it on the map</span></div>${RT ? `<div id="editbar"></div>` : ''}` + keys.map(key => {
      const [r, src] = key.split('|').map(Number), g = groups.get(key), role = HT.roles[r];
      const tiles = [...g.values()].reduce((a, e) => a + e.n, 0);
      const cards = [...g].sort((a, b) => b[1].n - a[1].n || a[0] - b[0]).map(([id, e]) =>
        `<div class="card${where.get(id).size > 1 ? ' mixed' : ''}" data-id="${id}" data-key="${key}" title="${where.get(id).size > 1 ? 'this metatile also has other roles on this map' : ''}">` +
        `${thumb(id, 48)}<b>${hex(id, 3)}</b><span>×${e.n}</span><span class="n">${e.walk ? (e.walk === e.n ? 'walkable' : e.walk + ' walkable') : 'blocked'}</span>` +
        `<span class="n">${behName(M.behavior[M.metatile.indexOf(id)])}</span>` +
        (RT ? `<select class="setrole" title="give this metatile a role">${roleOptions}</select><span class="edit"></span>` : '') + `</div>`).join('');
      return `<section data-f="${(roleName(role) + ' ' + HT.sources[src] + ' ' + [...g.keys()].map(id => hex(id, 3)).join(' ')).toLowerCase()}">
        <h3><span class="sw" style="background:${rgba(roleColor(role), 1)}"></span>${roleName(role)}
        <span class="n">· ${SOURCE_TEXT[HT.sources[src]] || HT.sources[src]} · ${tiles} tiles, ${g.size} metatiles</span></h3>
        <div class="cards">${cards}</div></section>`;
    }).join('');
    typesPane.querySelector('#tflt').oninput = e => {
      const f = e.target.value.trim().toLowerCase();
      typesPane.querySelectorAll('section').forEach(sec => {
        const words = f.split(/\s+/).filter(Boolean);
        sec.style.display = words.every(w => sec.dataset.f.includes(w)) ? '' : 'none';
      });
    };
    markCards();
    typesPane.querySelectorAll('.card').forEach(c => c.onclick = e => {
      if (e.target.closest('select')) return;
      picked = new Set([+c.dataset.id]); savePicked(); showLayer('role'); setMode('map');
    });
    typesPane.querySelectorAll('.setrole').forEach(el => el.onchange = () => {
      let v = el.value; el.value = '';
      if (!v) return;
      if (v === '__other') {
        v = prompt('Role, parts joined with + (for example ledge_s+ledge_e):', '');
        if (v == null) return;
        v = v.trim();
        const bad = v.split('+').filter(p => !RT.names.includes(p));
        if (v && bad.length) { alert('unknown role: ' + bad.join(', ')); return; }
      }
      const id = +el.closest('.card').dataset.id, role = v === '__default' ? null : v === '__unknown' ? '' : v;
      if (editScope() === 'tileset') setEdit('tileset', tsOf(id), id, role); else setEdit('map', M.name, id, role);
    });
    refreshEdits();
  }

  // ---- role edits: picked in the tile types pane, kept in the browser (all pages of the
  //      site share them), downloaded as an updated role table to put in tools/heights
  const RT = S.roles;   // { file, table, names }, or undefined (built with --no-heights)
  const EDITS = 'gba3d.roleEdits', SCOPE = 'gba3d.roleScope';
  let edits = {};
  try { edits = JSON.parse(localStorage.getItem(EDITS) || '{}') || {}; } catch { edits = {}; }
  const saveEdits = () => { try { localStorage.setItem(EDITS, JSON.stringify(edits)); } catch { } };
  const metaKey = id => '0x' + hex(id, 3);
  const tsOf = id => TS[here.t[id < 512 ? 0 : 1]];
  const editScope = () => (typesPane.querySelector('input[name=scope]:checked') || {}).value
    || (() => { try { return localStorage.getItem(SCOPE); } catch { return null; } })() || 'tileset';
  const roleRank = r => { const k = ROLE_ORDER.indexOf(roleKey(r)); return k < 0 ? 99 : k; };
  const roleOptions = !RT ? '' : `<option value="">set role…</option>` +
    [...RT.names].sort((a, b) => roleRank(a) - roleRank(b) || (a < b ? -1 : 1)).map(r => `<option value="${r}">${r}</option>`).join('') +
    `<option value="__unknown">unknown (inferred)</option><option value="__default">default (remove the entry)</option><option value="__other">other…</option>`;
  // a table entry's role ("" is unknown), or undefined if the table has none (keys may be
  // written 0x26A or 0x26a)
  function tableValue(scope, key, id) {
    const t = RT.table;
    const tab = scope === 'tileset' ? (t.tilesets || {})[key] : ((t.maps || {})[key] || {}).metatiles;
    const k = tab && Object.keys(tab).find(x => parseInt(x, 16) === id);
    return k === undefined ? undefined : tab[k];
  }
  if (RT) {   // edits the table already has (it was downloaded and the site rebuilt) are done
    for (const [k, e] of Object.entries(edits)) if ((e.role === null ? undefined : e.role) === tableValue(e.scope, e.key, e.id)) delete edits[k];
    saveEdits();
  }
  function setEdit(scope, key, id, role) {
    const k = `${scope}|${key}|${id}`;
    if ((role === null ? undefined : role) === tableValue(scope, key, id)) delete edits[k];
    else edits[k] = { scope, key, id, role };
    saveEdits(); refreshEdits();
  }
  function mergedTable() {
    const t = JSON.parse(JSON.stringify(RT.table));
    for (const e of Object.values(edits)) {
      let owner, tab;
      if (e.scope === 'tileset') { owner = t.tilesets ||= {}; tab = owner[e.key] ||= {}; }
      else { const m = (t.maps ||= {})[e.key] ||= {}; owner = m; tab = m.metatiles ||= {}; }
      for (const x of Object.keys(tab)) if (parseInt(x, 16) === e.id) delete tab[x];
      if (e.role !== null) tab[metaKey(e.id)] = e.role;
      const sorted = Object.fromEntries(Object.entries(tab).sort((a, b) => parseInt(a[0], 16) - parseInt(b[0], 16)));
      if (e.scope === 'tileset') { if (Object.keys(sorted).length) owner[e.key] = sorted; else delete owner[e.key]; }
      else { if (Object.keys(sorted).length) owner.metatiles = sorted; else delete owner.metatiles;
        if (!Object.keys(owner).length) delete t.maps[e.key]; }
    }
    return t;
  }
  function download() {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(mergedTable(), null, 1) + '\n'], { type: 'application/json' }));
    a.download = RT.file; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const editText = e => `${e.scope === 'tileset' ? e.key.replace(/^gTileset_/, '') : e.key + ' (map)'} 0x${hex(e.id, 3)} → ${e.role === null ? 'default' : roleName(e.role)}`;
  function refreshEdits() {
    const bar = typesPane.querySelector('#editbar');
    if (!bar) return;
    const list = Object.entries(edits), scope = editScope();
    bar.innerHTML = `<span>Set roles for</span>
      <label><input type="radio" name="scope" value="tileset" ${scope === 'tileset' ? 'checked' : ''}>the whole tileset</label>
      <label><input type="radio" name="scope" value="map" ${scope === 'map' ? 'checked' : ''}>this map only</label>
      <span class="sep"></span>
      ${list.length ? `<details><summary>${list.length} change${list.length > 1 ? 's' : ''} not in ${RT.file} yet</summary>
        ${list.map(([k, e]) => `<div class="pend">${editText(e)} <button data-k="${k}" title="undo">×</button></div>`).join('')}</details>
        <button id="dl">Download ${RT.file}</button> <button id="discard">Discard</button>
        <span class="n">put it in tools/heights/ and rebuild (make maps) to see the heights</span>`
        : `<span class="n">no changes · ${RT.file} as built</span>`}`;
    bar.querySelectorAll('input[name=scope]').forEach(r => r.onchange = () => { try { localStorage.setItem(SCOPE, r.value); } catch { } });
    bar.querySelectorAll('.pend button').forEach(b => b.onclick = () => { delete edits[b.dataset.k]; saveEdits(); refreshEdits(); });
    const dl = bar.querySelector('#dl'); if (dl) dl.onclick = download;
    const ds = bar.querySelector('#discard'); if (ds) ds.onclick = () => { if (confirm('Discard all role changes?')) { edits = {}; saveEdits(); refreshEdits(); } };
    // each card: the change that applies to it here (a map change wins over a tileset one)
    typesPane.querySelectorAll('.card').forEach(c => {
      const id = +c.dataset.id, e = edits[`map|${M.name}|${id}`] || edits[`tileset|${tsOf(id)}|${id}`];
      c.classList.toggle('edited', !!e);
      c.querySelector('.edit').textContent = e ? `→ ${e.role === null ? 'default' : roleName(e.role)} (${e.scope === 'map' ? 'map' : 'tileset'})` : '';
    });
  }
  let focus = null;   // a bent constraint picked in the sidebar: [ax, ay, bx, by, ...]
  side.querySelectorAll('.bend').forEach(el => el.onclick = () => {
    focus = HT.bends[+el.dataset.k]; showLayer('height');
    if (!onMap()) setMode('map');
    view.zoom = Math.max(view.zoom, 32);
    view.x = W / 2 - (focus[0] + focus[2] + 1) / 2 * view.zoom; view.y = H / 2 - (focus[1] + focus[3] + 1) / 2 * view.zoom; draw();
  });
  side.querySelectorAll('input[data-l]').forEach(cb => cb.onchange = () => {
    cb.checked ? on.add(cb.dataset.l) : on.delete(cb.dataset.l);
    params.set('layers', [...on].join(',')); history.replaceState(null, '', '?' + params); draw();
  });

  // ---- view
  const img = new Image(); img.onload = () => draw(); img.src = M.image;

  // ---- metatile search: ids (hex, 0x optional, ranges like 071-07D), optionally with words
  //      naming a tileset (fallarbor 270). Without a tileset it means this map's tilesets:
  //      ids below 0x200 the primary one, the rest the secondary one. Lists every map that
  //      uses each metatile, and highlights the ones on this map.
  const findIn = side.querySelector('#find'), findRes = side.querySelector('#findres');
  const here = S.maps.find(m => m.g === M.group && m.n === M.num);
  const TS = S.tilesets || [];
  const tsShort = i => (TS[i] || '?').replace(/^gTileset_/, '');
  const mapUses = (m, slot, ts, id) => m.t && m.t[slot] === ts && (m.us ||= new Set(m.u)).has(id);
  function parseFind(q) {
    const ids = [], words = [];
    for (const t of q.trim().split(/[\s,]+/).filter(Boolean)) {
      const r = t.match(/^(?:0x)?([0-9a-f]{1,3})(?:-(?:0x)?([0-9a-f]{1,3}))?$/i);
      if (!r) { words.push(t.toLowerCase()); continue; }
      const a = parseInt(r[1], 16), b = r[2] ? parseInt(r[2], 16) : a;
      for (let i = Math.min(a, b); i <= Math.max(a, b) && ids.length < 1024; i++) ids.push(i);
    }
    return { ids: [...new Set(ids)], words };
  }
  function rolesHere(id) {
    if (!HT) return '';
    const rs = new Set(); M.metatile.forEach((v, i) => { if (v === id) rs.add(roleName(HT.roles[HT.role[i]])); });
    return [...rs].join(', ');
  }
  function linkTo(m, id) {
    const q = new URLSearchParams(params); q.set('select', hex(id)); q.set('find', findIn.value.trim());
    return `<a href="${m.g}_${m.n}.html?${q}">${m.name}</a>`;
  }
  function runFind() {
    const q = findIn.value.trim();
    q ? params.set('find', q) : params.delete('find');
    if (!q) { findRes.innerHTML = ''; history.replaceState(null, '', '?' + params); return; }
    const { ids, words } = parseFind(q);
    let tsHits = null;
    if (words.length) {
      tsHits = TS.map((_, i) => i).filter(i => words.every(w => TS[i].toLowerCase().includes(w)));
      if (!tsHits.length) { findRes.innerHTML = `<div class="sub">no tileset matches “${words.join(' ')}”</div>`; return; }
    }
    if (!ids.length) {
      findRes.innerHTML = `<div class="sub">tileset ${tsHits.map(tsShort).join(', ')}: add a metatile id</div>`; return;
    }
    picked = new Set();
    const rows = [];
    for (const id of ids) {
      const slot = id < 512 ? 0 : 1;
      for (const ts of tsHits || (here && here.t ? [here.t[slot]] : [])) {
        const onHere = here && here.t && here.t[slot] === ts;
        const n = onHere ? M.metatile.reduce((a, v) => a + (v === id), 0) : 0;
        const others = S.maps.filter(m => m !== here && mapUses(m, slot, ts, id));
        if (!n && !others.length && ids.length > 1) continue;     // a range: skip metatiles nobody uses
        if (n) picked.add(id);
        const si = onHere ? SH.ids.indexOf(id) : -1;
        rows.push(`<div class="hit"><div>${onHere ? thumb(id, 24) : ''}<b>${tsShort(ts)} 0x${hex(id, 3)}</b>` +
          (onHere ? ` <span class="n">×${n} here${n ? ' · ' + rolesHere(id) : ''}${si >= 0 ? ' · ' + behName(SH.behavior[si]) : ''}</span>` : '') + `</div>` +
          (others.length ? `<details><summary>on ${others.length} other map${others.length > 1 ? 's' : ''}</summary>${others.map(m => linkTo(m, id)).join('<br>')}</details>`
            : `<div class="n">on no other map</div>`) + `</div>`);
      }
    }
    if (!TS.length) rows.unshift('<div class="sub">rebuild the site to search other maps</div>');
    findRes.innerHTML = rows.length ? rows.slice(0, 64).join('') + (rows.length > 64 ? `<div class="sub">… ${rows.length - 64} more</div>` : '')
      : '<div class="sub">no map uses these metatiles</div>';
    savePicked(); markCards(); revealPicked(); draw();
  }
  findIn.oninput = runFind;
  // bring the first highlighted metatile into view in the sheet or the tile types list
  function revealPicked() {
    const first = [...picked][0];
    if (first === undefined) return;
    if (mode === 'metatiles') {
      const p = order.indexOf(SH.ids.indexOf(first)); if (p < 0) return;
      const row = Math.floor(p / SH.cols), z = view.zoom;
      if (view.y + row * z < 0 || view.y + (row + 1) * z > H) view.y = H / 2 - (row + .5) * z;
    } else if (mode === 'types') {
      const c = typesPane.querySelector('.card.hit'); if (c) c.scrollIntoView({ block: 'center' });
    }
  }
  function markCards() { typesPane.querySelectorAll('.card').forEach(c => c.classList.toggle('hit', picked.has(+c.dataset.id))); }

  // ---- classify: a guided pass over the map's metatiles. First one step per category
  //      (click every metatile that is one; metatiles taken by an earlier category drop
  //      out), then one step per direction of the categories that have them. The result
  //      goes into the role changes (the Tile types pane's bar), ready to download.
  const DIAG = { ne: 'north and east', nw: 'north and west', se: 'south and east', sw: 'south and west' };
  const CATS = [
    { id: 'flat', what: 'flat', name: 'Flat', role: 'flat', help: 'level with the tiles around it (walkable ground is flat already)' },
    { id: 'unknown', what: 'unknown', name: 'Unknown', role: '', help: 'no height of its own: the solver works it out from the tiles around it, as for trees and buildings (blocked metatiles are unknown already)' },
    { id: 'face_s', what: 'a south face', name: 'South face', role: 'face_s', help: 'a row of cliff wall facing the camera: going north through it climbs a step' },
    { id: 'door_s', what: 'a door', name: 'Door', role: 'door_s', help: 'a door or cave mouth in a south face: it climbs a step like the face, but the player walks into it' },
    { id: 'side', what: 'a side face', name: 'Side face', help: 'the left or right wall of a plateau, seen edge-on as a narrow column of rock',
      dirs: [['face_e', 'looks east: the high ground is to its west'], ['face_w', 'looks west: the high ground is to its east']] },
    { id: 'corner_in', what: 'an inner corner', name: 'Inner corner', help: 'where the cliff bends around low ground: high ground beside it on two sides',
      dirs: Object.entries(DIAG).map(([d, t]) => [`corner_in_${d}`, `the high ground is beside it to the ${t}`]) },
    { id: 'corner_out', what: 'an outer corner', name: 'Outer corner', help: "a plateau's own corner: the high ground is diagonally behind it",
      dirs: Object.entries(DIAG).map(([d, t]) => [`corner_out_${d}`, `the high ground is diagonally to the ${t.replace(' and ', '-')}`]) },
    { id: 'lip', what: 'a lip', name: 'Lip', help: "the top edge of a drop whose wall you can't see: the ground beyond it is lower",
      dirs: [['lip_n', 'drops to the north'], ['lip_e', 'drops to the east'], ['lip_s', 'drops to the south'], ['lip_w', 'drops to the west']] },
  ];
  const catOf = r => r === '' ? 'unknown' : !r || r.includes('+') ? null : r === 'face_s' ? 'face_s' : r === 'door_s' ? 'door_s' : r === 'flat' ? 'flat'
    : r === 'face_e' || r === 'face_w' ? 'side'
    : r.startsWith('corner_in_') ? 'corner_in' : r.startsWith('corner_out_') ? 'corner_out' : r.startsWith('lip_') ? 'lip' : null;
  // a metatile's role as things stand: pending changes first, then the table (map, tileset)
  function currentRole(id) {
    const e = edits[`map|${M.name}|${id}`] || edits[`tileset|${tsOf(id)}|${id}`];
    if (e) return e.role;
    const m = tableValue('map', M.name, id);
    return m !== undefined ? m : tableValue('tileset', tsOf(id), id);
  }
  const usesOf = new Map(); M.metatile.forEach(id => usesOf.set(id, (usesOf.get(id) || 0) + 1));
  const blockedIds = new Set(); M.metatile.forEach((id, i) => { if (M.collision[i]) blockedIds.add(id); });
  // what to classify: the metatiles this map uses, or all of one of its two tilesets
  // (progress for a tileset is kept per tileset, so any map using it can carry on)
  const POOLKEY = 'gba3d.classifyPool';
  const hasIndex = !!(here && here.t && here.at);
  let poolKind = (() => { try { return localStorage.getItem(POOLKEY); } catch { return null; } })() || 'map';
  if (!hasIndex || !['map', 'primary', 'secondary'].includes(poolKind)) poolKind = 'map';
  const poolSlot = () => poolKind === 'primary' ? 0 : 1;
  const wkey = () => poolKind === 'map' ? 'gba3d.classify.' + M.name : 'gba3d.classify.ts.' + TS[here.t[poolSlot()]];
  function universe() {
    if (poolKind === 'map') return [...usesOf.keys()];
    const slot = poolSlot();
    return SH.ids.filter(id => (id < 512) === (slot === 0));
  }
  // the other maps of the site that use a metatile of this map's tilesets, with where
  const elsewhere = new Map();
  function mapsUsing(id) {
    if (!elsewhere.has(id)) {
      const slot = id < 512 ? 0 : 1, ts = here.t[slot], out = [];
      for (const m of S.maps) {
        if (m === here || !m.at || m.t[slot] !== ts) continue;
        const k = (m.ui ||= new Map(m.u.map((v, j) => [v, j]))).get(id);
        if (k !== undefined) out.push({ m, i: m.at[k] >> 1, blocked: m.at[k] & 1 });
      }
      elsewhere.set(id, out);
    }
    return elsewhere.get(id);
  }
  const shBehavior = id => { const k = SH.ids.indexOf(id); return k < 0 ? 0 : SH.behavior[k]; };
  const blockedSomewhere = id => blockedIds.has(id) || mapsUsing(id).some(u => u.blocked);
  const usedNowhere = id => !usesOf.has(id) && !mapsUsing(id).length;
  // hide metatiles that already have a role (in the table, or a change not downloaded yet)
  const HIDEKEY = 'gba3d.classifyHide';
  let hideDone = (() => { try { return localStorage.getItem(HIDEKEY) === '1'; } catch { return false; } })();
  const hasRole = id => { const r = currentRole(id); return r !== undefined && r !== null; };
  let WZ = null;
  function wizLoad() {
    try { WZ = JSON.parse(localStorage.getItem(wkey()) || 'null'); } catch { WZ = null; }
    if (WZ) return;
    WZ = { step: 0, walk: false, cat: {}, dir: {} };
    for (const id of universe()) {     // start from what the metatiles already are
      const r = currentRole(id), c = catOf(r);
      if (c) { WZ.cat[id] = c; if (CATS.find(x => x.id === c).dirs) WZ.dir[id] = r; }
    }
  }
  const wizSave = () => { try { localStorage.setItem(wkey(), JSON.stringify(WZ)); } catch { } };
  // the metatiles to classify: the blocked ones (ledges excluded: their behaviour sets
  // them), plus the walkable ones on request, plus any already in a category. For a whole
  // tileset, blocked means blocked on some map of the site; metatiles no map of the site
  // uses are listed too (last), as nothing says whether they're blocked
  function pool() {
    const tileset = poolKind !== 'map';
    const key = id => tileset ? (usesOf.has(id) ? 1e6 : 0) + mapsUsing(id).length * 1000 : usesOf.get(id);
    return universe().filter(id => {
      if (hideDone && hasRole(id)) return false;
      if (WZ.cat[id]) return true;
      const beh = behName(shBehavior(id));
      if (beh.startsWith('JUMP_')) return false;
      return WZ.walk || beh.includes('DOOR') || (tileset ? blockedSomewhere(id) || usedNowhere(id) : blockedIds.has(id));
    }).sort((a, b) => key(b) - key(a) || a - b);
  }
  function steps() {
    const out = CATS.map((c, k) => ({ kind: 'cat', cat: c, k }));
    for (const c of CATS) if (c.dirs && pool().some(id => WZ.cat[id] === c.id))
      c.dirs.forEach((d, k) => out.push({ kind: 'dir', cat: c, dir: d, k }));
    out.push({ kind: 'done' });
    return out;
  }
  const catById = c => CATS.find(x => x.id === c);
  const finalRole = id => !WZ.cat[id] ? undefined : catById(WZ.cat[id]).dirs ? WZ.dir[id] : catById(WZ.cat[id]).role;
  function stepPool(st) {
    const ci = c => CATS.findIndex(x => x.id === c);
    if (st.kind === 'cat') return pool().filter(id => !WZ.cat[id] || ci(WZ.cat[id]) >= st.k);
    const roles = st.cat.dirs.map(d => d[0]);
    return pool().filter(id => WZ.cat[id] === st.cat.id && (!WZ.dir[id] || roles.indexOf(WZ.dir[id]) >= st.k));
  }
  function goStep(n) {
    const all = steps(), way = n < WZ.step ? -1 : 1;
    n = Math.max(0, Math.min(n, all.length - 1));
    // a direction step with nothing left to pick (earlier directions took them all) is skipped
    while (all[n].kind === 'dir' && !stepPool(all[n]).length && n + way >= 0 && n + way < all.length) n += way;
    WZ.step = n;
    const st = all[WZ.step];
    // the last direction of a category: what's left is most likely it, so it starts picked
    if (st.kind === 'dir' && st.k === st.cat.dirs.length - 1)
      for (const id of stepPool(st)) if (!WZ.dir[id]) WZ.dir[id] = st.dir[0];
    wizSave(); renderWizard();
  }
  function wizChanges() {
    const ch = [];
    for (const id of universe()) {
      const was = currentRole(id), now = finalRole(id);
      if (now !== undefined && now !== was) ch.push({ id, was, now });
      else if (now === undefined && catOf(was) && !WZ.cat[id]) ch.push({ id, was, now: null });   // taken out of every category
    }
    return ch;
  }
  const usesText = id => usesOf.has(id) ? `×${usesOf.get(id)}${poolKind === 'map' ? '' : ' here'}`
    : mapsUsing(id).length ? `on ${mapsUsing(id).length} map${mapsUsing(id).length > 1 ? 's' : ''}` : 'no map';
  const wcard = (id, on, note) => `<div class="card wcard${on ? ' on' : ''}${usedNowhere(id) ? ' unused' : ''}" data-id="${id}">${thumb(id, 48)}<b>${hex(id, 3)}</b>` +
    `<span>${usesText(id)}</span><span class="n">${note || ''}</span></div>`;
  function renderWizard() {
    if (!RT) { wizPane.innerHTML = '<p class="sub">This site was built without heights (--no-heights).</p>'; return; }
    if (!WZ) wizLoad();
    const all = steps(), st = all[Math.min(WZ.step, all.length - 1)];
    const chips = all.map((x, n) => `<button class="chip${n === WZ.step ? ' cur' : ''}" data-n="${n}">${
      x.kind === 'cat' ? x.cat.name : x.kind === 'dir' ? x.cat.name + ': ' + x.dir[0].split('_').pop() : 'Summary'}</button>`).join('');
    let body;
    if (st.kind === 'done') {
      const ch = wizChanges(), unresolved = pool().filter(id => WZ.cat[id] && catById(WZ.cat[id]).dirs && !WZ.dir[id]);
      const byRole = new Map(); for (const id of pool()) { const r = finalRole(id); if (r !== undefined) (byRole.get(r) || byRole.set(r, []).get(r)).push(id); }
      body = `<h2>Summary</h2>
        ${[...byRole].sort((a, b) => a[0] < b[0] ? -1 : 1).map(([r, ids]) => `<h3><span class="sw" style="background:${rgba(roleColor(r), 1)}"></span>${roleName(r)}
          <span class="n">· ${ids.length}</span></h3><div class="cards">${ids.map(id => wcard(id, false, '')).join('')}</div>`).join('') || '<p class="sub">Nothing classified.</p>'}
        ${unresolved.length ? `<h3>No direction yet <span class="n">· not saved</span></h3><div class="cards">${unresolved.map(id => wcard(id, false, CATS.find(c => c.id === WZ.cat[id]).name)).join('')}</div>` : ''}
        <div class="wsave"><b>${ch.length} change${ch.length === 1 ? '' : 's'}</b> to the role table
          ${ch.length ? `<div class="pend-list">${ch.map(c => `<div>0x${hex(c.id, 3)}: ${c.was === undefined || c.was === null ? 'default' : roleName(c.was)} → ${c.now === null ? 'default' : roleName(c.now)}</div>`).join('')}</div>` : ''}
          <div>for <label><input type="radio" name="wscope" value="tileset" ${editScope() === 'tileset' || poolKind !== 'map' ? 'checked' : ''}> ${poolKind === 'map' ? `${tsShort(here.t[0])} / ${tsShort(here.t[1])}` : tsShort(here.t[poolSlot()])} (the whole tileset)</label>
          ${poolKind === 'map' ? `<label><input type="radio" name="wscope" value="map" ${editScope() === 'map' ? 'checked' : ''}> this map only</label>` : ''}</div>
          <button id="wapply" ${ch.length ? '' : 'disabled'}>Add to role changes</button>
          <button id="wdl" ${Object.keys(edits).length ? '' : 'disabled'}>Download ${RT.file}</button>
          <span class="n">${Object.keys(edits).length} change(s) pending in all · then put the file in tools/heights/ and rebuild</span></div>`;
    } else {
      const ids = stepPool(st), isOn = id => st.kind === 'cat' ? WZ.cat[id] === st.cat.id : WZ.dir[id] === st.dir[0];
      const note = id => st.kind === 'cat' && WZ.cat[id] && WZ.cat[id] !== st.cat.id ? 'now: ' + CATS.find(c => c.id === WZ.cat[id]).name
        : st.kind === 'dir' && WZ.dir[id] && WZ.dir[id] !== st.dir[0] ? 'now: ' + WZ.dir[id] : '';
      body = `<h2>${st.kind === 'cat' ? `${st.cat.name}` : `${st.cat.name}: ${st.dir[0]}`}</h2>
        <p>${st.kind === 'cat' ? `Click every metatile that is <b>${st.cat.what}</b>${st.cat.dirs ? ', whatever its direction' : ''}: ${st.cat.help}.`
          : `Click every ${st.cat.name.toLowerCase()} that <b>${st.dir[1]}</b>.` + (st.k === st.cat.dirs.length - 1 ? ' The ones left are picked for you; unpick any that aren\'t.' : '')}
          <span class="n">${ids.filter(isOn).length} of ${ids.length} picked · hover with “show the metatile on the map” on to see each in place</span></p>
        ${st.kind === 'cat' ? `<label class="wwalk"><input type="checkbox" id="wwalk" ${WZ.walk ? 'checked' : ''}> include walkable metatiles</label>` : ''}
        <div class="cards">${ids.map(id => wcard(id, isOn(id), note(id))).join('') || '<p class="sub">Nothing left to pick here.</p>'}</div>`;
    }
    wizPane.innerHTML = `<div class="wnav"><button id="wback" ${WZ.step ? '' : 'disabled'}>← Back</button>
      <button id="wnext" ${st.kind === 'done' ? 'disabled' : ''}>${st.kind === 'done' ? 'Done' : 'Next →'}</button>
      <span class="wpool">Classify <select id="wpool">
        <option value="map" ${poolKind === 'map' ? 'selected' : ''}>the metatiles on this map</option>
        ${hasIndex ? `<option value="primary" ${poolKind === 'primary' ? 'selected' : ''}>all of ${tsShort(here.t[0])} (primary tileset)</option>
        <option value="secondary" ${poolKind === 'secondary' ? 'selected' : ''}>all of ${tsShort(here.t[1])} (secondary tileset)</option>` : ''}
      </select></span>
      <label class="whide" title="metatiles with an entry in the role table, or a change not downloaded yet">
        <input type="checkbox" id="whide" ${hideDone ? 'checked' : ''}> hide metatiles that already have a role${hideDone ? ` <span class="n">(${universe().filter(hasRole).length} hidden)</span>` : ''}</label>
      <span class="sep"></span><button id="wreset" title="start over from the role table">Start over</button></div>
      <div class="chips">${chips}</div>${body}`;
    wizPane.querySelector('#wback').onclick = () => goStep(WZ.step - 1);
    wizPane.querySelector('#wnext').onclick = () => goStep(WZ.step + 1);
    wizPane.querySelector('#wreset').onclick = () => { if (confirm('Start over from the role table? Picks not added to the role changes are lost.')) { try { localStorage.removeItem(wkey()); } catch { } WZ = null; wizLoad(); wizSave(); renderWizard(); } };
    wizPane.querySelector('#whide').onchange = e => {
      hideDone = e.target.checked; try { localStorage.setItem(HIDEKEY, hideDone ? '1' : '0'); } catch { }
      renderWizard();
    };
    wizPane.querySelector('#wpool').onchange = e => {
      poolKind = e.target.value; try { localStorage.setItem(POOLKEY, poolKind); } catch { }
      WZ = null; renderWizard();
    };
    wizPane.querySelectorAll('.chip').forEach(b => b.onclick = () => goStep(+b.dataset.n));
    const ww = wizPane.querySelector('#wwalk'); if (ww) ww.onchange = () => { WZ.walk = ww.checked; wizSave(); renderWizard(); };
    if (st.kind !== 'done') wizPane.querySelectorAll('.wcard').forEach(c => c.onclick = () => {
      const id = +c.dataset.id;
      if (st.kind === 'cat') {
        if (WZ.cat[id] === st.cat.id) { delete WZ.cat[id]; delete WZ.dir[id]; }
        else { WZ.cat[id] = st.cat.id; if (!(st.cat.dirs || []).some(d => d[0] === WZ.dir[id])) delete WZ.dir[id]; }
      } else if (WZ.dir[id] === st.dir[0]) delete WZ.dir[id]; else WZ.dir[id] = st.dir[0];
      wizSave(); renderWizard();
    });
    const ap = wizPane.querySelector('#wapply');
    if (ap) ap.onclick = () => {
      const scope = wizPane.querySelector('input[name=wscope]:checked').value;
      try { localStorage.setItem(SCOPE, scope); } catch { }
      for (const c of wizChanges()) scope === 'tileset' ? setEdit('tileset', tsOf(c.id), c.id, c.now) : setEdit('map', M.name, c.id, c.now);
      renderWizard();
    };
    const dl = wizPane.querySelector('#wdl'); if (dl) dl.onclick = download;
  }

  // ---- context preview: one place a metatile is used, with the 24 tiles around it
  const CTX = 2, CS = 48, ctxSide = (2 * CTX + 1) * CS;   // 5x5 tiles, 48 px each
  const ctxBox = document.createElement('div'); ctxBox.id = 'ctxprev';
  const ctxCv = document.createElement('canvas'), ctxCap = document.createElement('div');
  ctxCv.style.width = ctxCv.style.height = ctxSide + 'px'; ctxCv.width = ctxCv.height = ctxSide * 2;
  ctxBox.append(ctxCv, ctxCap); document.body.append(ctxBox);
  const ctxOn = side.querySelector('#ctxOn');
  ctxOn.onchange = () => { ctxOn.checked ? params.set('ctx', '1') : params.delete('ctx'); history.replaceState(null, '', '?' + params); hideCtx(); };
  function hideCtx() { ctxBox.style.display = 'none'; }
  // the instance furthest from the map's edges (so the 5x5 fits), the first such in reading order
  function instanceOf(id, keep) {
    let best = -1, bestScore = -1, n = 0;
    for (let i = 0; i < M.metatile.length; i++) {
      if (M.metatile[i] !== id || (keep && !keep(i))) continue;
      n++;
      const x = i % M.w, y = Math.floor(i / M.w), sc = Math.min(x, y, M.w - 1 - x, M.h - 1 - y, CTX);
      if (sc > bestScore) { best = i; bestScore = sc; }
    }
    return { i: best, n };
  }
  function showCtx(id, keep, ev, what) {
    if (!ctxOn.checked) return hideCtx();
    lastCtx = { id, args: [id, keep, { clientX: ev.clientX, clientY: ev.clientY }, what] };
    const { i, n } = instanceOf(id, keep), c = ctxCv.getContext('2d');
    c.setTransform(2, 0, 0, 2, 0, 0); c.imageSmoothingEnabled = false;
    c.fillStyle = '#0c0d10'; c.fillRect(0, 0, ctxSide, ctxSide);
    if (i < 0) {   // not on this map: one place another map of the site uses it, if any
      const u = hasIndex ? mapsUsing(id)[0] : null;
      if (!u) ctxCap.textContent = `0x${hex(id, 3)}: not used on this map${hasIndex ? ' or any other' : ''}`;
      else {
        const im = otherImage(u.m, id), cx = u.i % u.m.w, cy = Math.floor(u.i / u.m.w);
        if (im.complete && im.naturalWidth) for (let dy = -CTX; dy <= CTX; dy++) for (let dx = -CTX; dx <= CTX; dx++) {
          const x = cx + dx, y = cy + dy;
          if (x >= 0 && y >= 0 && x < u.m.w && y < u.m.h) c.drawImage(im, x * 16, y * 16, 16, 16, (dx + CTX) * CS, (dy + CTX) * CS, CS, CS);
        }
        c.strokeStyle = '#ffd24a'; c.lineWidth = 2; c.strokeRect(CTX * CS + 1, CTX * CS + 1, CS - 2, CS - 2);
        ctxCap.textContent = `0x${hex(id, 3)} on ${u.m.name} at ${cx},${cy} · not on this map`;
      }
    } else {
      const cx = i % M.w, cy = Math.floor(i / M.w);
      for (let dy = -CTX; dy <= CTX; dy++) for (let dx = -CTX; dx <= CTX; dx++) {
        const x = cx + dx, y = cy + dy;
        if (x < 0 || y < 0 || x >= M.w || y >= M.h || !img.complete) continue;
        c.drawImage(img, x * 16, y * 16, 16, 16, (dx + CTX) * CS, (dy + CTX) * CS, CS, CS);
      }
      c.strokeStyle = '#ffd24a'; c.lineWidth = 2; c.strokeRect(CTX * CS + 1, CTX * CS + 1, CS - 2, CS - 2);
      ctxCap.textContent = `0x${hex(id, 3)} at ${cx},${cy} · used ${n}×${what ? ' ' + what : ''}`;
    }
    ctxBox.style.display = 'block';
    const bw = ctxBox.offsetWidth, bh = ctxBox.offsetHeight;
    ctxBox.style.left = Math.min(ev.clientX + 18, innerWidth - bw - 6) + 'px';
    ctxBox.style.top = Math.min(ev.clientY + 18, innerHeight - bh - 6) + 'px';
  }
  // other maps' images, for the preview: loaded on first use; a hover that's still on the
  // same metatile when one arrives is drawn again
  const otherImages = new Map();
  let lastCtx = null;
  function otherImage(m, id) {
    const key = `${m.g}_${m.n}`;
    if (!otherImages.has(key)) {
      const im = new Image();
      im.onload = () => { if (lastCtx && lastCtx.id === id && ctxBox.style.display === 'block') showCtx(...lastCtx.args); };
      im.src = `${key}.png`; otherImages.set(key, im);
    }
    return otherImages.get(key);
  }
  function updateCtx(e) {
    if (mode === 'metatiles' && e.target === cv && hover && !drag) return showCtx(SH.ids[hover.i], null, e, '');
    const card = paneMode() && e.target.closest ? e.target.closest('.card') : null;
    if (card && !card.dataset.key) return showCtx(+card.dataset.id, null, e, '');
    if (card) {   // a card stands for its group: show a tile that got this role from this source
      const [r, src] = card.dataset.key.split('|').map(Number);
      return showCtx(+card.dataset.id, i => HT.role[i] === r && HT.source[i] === src, e, `with this role`);
    }
    hideCtx();
  }
  const sheetImg = new Image(); sheetImg.onload = () => draw(); sheetImg.src = SH.image;
  let order = [], SROWS = 1;   // order: source index (into SH arrays) of each cell, after filter and sort
  function buildOrder() {
    const only = side.querySelector('#onlyUsed').checked, by = side.querySelector('#sortBy').value;
    order = SH.ids.map((_, i) => i).filter(i => !only || SH.used[i]);
    const key = { id: i => SH.ids[i], uses: i => -SH.used[i], usesAsc: i => SH.used[i], behavior: i => SH.behavior[i] }[by];
    order.sort((a, b) => key(a) - key(b) || SH.ids[a] - SH.ids[b]);
    SROWS = Math.max(1, Math.ceil(order.length / SH.cols));
    only ? params.set('used', '1') : params.delete('used'); by === 'id' ? params.delete('sort') : params.set('sort', by);
    history.replaceState(null, '', '?' + params);
  }
  side.querySelector('#sortBy').value = ['uses', 'usesAsc', 'behavior'].includes(params.get('sort')) ? params.get('sort') : 'id';
  buildOrder();
  side.querySelectorAll('#sheetctl input, #sheetctl select').forEach(el => el.onchange = () => { buildOrder(); if (mode === 'metatiles') { fit(); draw(); } });
  const views = { map: { zoom: 16, x: 0, y: 0 }, both: { zoom: 16, x: 0, y: 0 }, metatiles: { zoom: 3, x: 0, y: 0 } };
  views.types = views.classify = views.map;   // the tile types pane has no canvas; leaving it returns to the map as it was
  let view = views[mode];
  const ctx = cv.getContext('2d');
  let dpr = 1, W = 0, H = 0, hover = null;
  function fit() {
    view = views[mode];
    if (paneMode()) return;
    const cw = onMap() ? M.w : SH.cols, ch = onMap() ? M.h : SROWS;
    view.zoom = onMap() ? Math.max(2, Math.min(96, Math.floor(Math.min((W - 20) / cw, (H - 20) / ch))))
      : Math.max(8, Math.min(64, Math.floor((W - 20) / cw)));   // sheet: fit the width, scroll down
    view.x = (W - cw * view.zoom) / 2; view.y = onMap() ? (H - ch * view.zoom) / 2 : Math.max(10, (H - ch * view.zoom) / 2);
  }
  function resize() { dpr = window.devicePixelRatio || 1; W = cv.clientWidth; H = cv.clientHeight; cv.width = W * dpr; cv.height = H * dpr; draw(); }
  addEventListener('resize', () => { resize(); follow3d(); });

  function drawSheet() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#0c0d10'; ctx.fillRect(0, 0, W, H);
    const z = view.zoom, n = order.length;
    const tiles = on.has('tiles') && sheetImg.complete && sheetImg.naturalWidth;
    ctx.fillStyle = '#23252e'; ctx.fillRect(view.x, view.y, SH.cols * z, SROWS * z);
    ctx.imageSmoothingEnabled = false;
    const r0 = Math.max(0, Math.floor(-view.y / z)), r1 = Math.min(SROWS - 1, Math.floor((H - view.y) / z));
    const c1 = Math.min(SH.cols - 1, Math.floor((W - view.x) / z)), c0 = Math.max(0, Math.floor(-view.x / z));
    const text = ['meta', 'behav'].filter(l => on.has(l)).concat(side.querySelector('#sortBy').value.startsWith('uses') ? ['uses'] : []), lineH = z / Math.max(1, text.length);
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
      const p = r * SH.cols + c; if (p >= n) continue;
      const i = order[p], px = view.x + c * z, py = view.y + r * z, id = SH.ids[i], b = SH.behavior[i];
      if (tiles) ctx.drawImage(sheetImg, i % SH.cols * 16, Math.floor(i / SH.cols) * 16, 16, 16, px, py, z, z);
      if (on.has('behav') && b) { ctx.fillStyle = behColor(b).replace(')', ` / ${tiles ? .45 : .85})`); ctx.fillRect(px, py, z, z); }
      if (!SH.used[i]) { ctx.fillStyle = 'rgba(0,0,0,.55)'; ctx.fillRect(px, py, z, z); }
      text.forEach((l, k) => {
        let s = l === 'meta' ? hex(id, 3) : l === 'uses' ? '×' + SH.used[i] : (b ? behName(b) : '');
        if (l === 'behav' && s && fontFor(s, lineH) < 6) s = hex(b, 2);
        const fs = fontFor(s, lineH); if (!s || fs < 6) return;
        ctx.font = `${fs}px ui-monospace, monospace`;
        const cx = px + z / 2, cy = py + (k + .5) * lineH;
        ctx.lineWidth = Math.max(2, fs / 4); ctx.strokeStyle = 'rgba(0,0,0,.85)'; ctx.strokeText(s, cx, cy, z - 2);
        ctx.fillStyle = '#fff'; ctx.fillText(s, cx, cy, z - 2);
      });
    }
    if (on.has('grid')) {
      ctx.strokeStyle = 'rgba(255,255,255,.35)'; ctx.lineWidth = 1; ctx.beginPath();
      for (let c = c0; c <= c1 + 1; c++) { const px = Math.round(view.x + c * z) + .5; ctx.moveTo(px, view.y + r0 * z); ctx.lineTo(px, view.y + (r1 + 1) * z); }
      for (let r = r0; r <= r1 + 1; r++) { const py = Math.round(view.y + r * z) + .5; ctx.moveTo(view.x + c0 * z, py); ctx.lineTo(view.x + (c1 + 1) * z, py); }
      ctx.stroke();
    }
    const mark = (p, color) => { if (p < 0) return; ctx.strokeStyle = color; ctx.lineWidth = 2;
      ctx.strokeRect(view.x + (p % SH.cols) * z + 1, view.y + Math.floor(p / SH.cols) * z + 1, z - 2, z - 2); };
    for (const id of picked) mark(order.indexOf(SH.ids.indexOf(id)), '#ffd24a');
    if (hover) mark(hover.p, '#fff');
    if (!n) { ctx.fillStyle = '#8b90a0'; ctx.font = '14px system-ui'; ctx.fillText('no metatiles', view.x + 100, view.y + 30); }
  }

  function draw() {
    if (paneMode()) return;
    if (mode === 'metatiles') return drawSheet();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#0c0d10'; ctx.fillRect(0, 0, W, H);
    const z = view.zoom, mw = M.w * z, mh = M.h * z;
    const tiles = on.has('tiles') && img.complete && img.naturalWidth;
    if (tiles) { ctx.imageSmoothingEnabled = false; ctx.drawImage(img, view.x, view.y, mw, mh); }
    else { ctx.fillStyle = '#23252e'; ctx.fillRect(view.x, view.y, mw, mh); }
    const x0 = Math.max(0, Math.floor(-view.x / z)), x1 = Math.min(M.w - 1, Math.floor((W - view.x) / z));
    const y0 = Math.max(0, Math.floor(-view.y / z)), y1 = Math.min(M.h - 1, Math.floor((H - view.y) / z));
    const a = tiles ? 0.45 : 0.85;
    for (const layer of ['walk', 'elev', 'behav', 'role', 'height']) {
      if (!on.has(layer) || (layer === 'role' && !HT) || (layer === 'height' && !solved)) continue;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        const i = y * M.w + x;
        if (layer === 'walk') ctx.fillStyle = rgba(WALK[M.walk[i]].color, a);
        else if (layer === 'elev') ctx.fillStyle = elevColor(M.elevation[i]).replace(')', ` / ${a - 0.1})`);
        else if (layer === 'role') ctx.fillStyle = rgba(roleColor(HT.roles[HT.role[i]]), a);
        else if (layer === 'height') ctx.fillStyle = heightColor(HT.h[i]).replace(')', ` / ${a})`);
        else { if (!M.behavior[i]) continue; ctx.fillStyle = behColor(M.behavior[i]).replace(')', ` / ${a})`); }
        ctx.fillRect(view.x + x * z, view.y + y * z, z, z);
      }
    }
    if (on.has('ground') && GR) {
      const q = z / 2;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++)
        quarters(x, y).forEach((k, n) => {
          ctx.globalAlpha = GR.known[k] < 0 ? (tiles ? 0.3 : 0.45) : (tiles ? 0.75 : 1);
          ctx.fillStyle = GR.colors[GR.q[k]];
          ctx.fillRect(view.x + x * z + (n & 1) * q, view.y + y * z + (n >> 1) * q, q, q);
        });
      ctx.globalAlpha = 1;
    }
    if (on.has('ground') && GR) {
      const q = z / 2;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++)
        quarters(x, y).forEach((k, n) => {
          ctx.globalAlpha = GR.known[k] < 0 ? (tiles ? 0.3 : 0.45) : (tiles ? 0.75 : 1);
          ctx.fillStyle = GR.colors[GR.q[k]];
          ctx.fillRect(view.x + x * z + (n & 1) * q, view.y + y * z + (n >> 1) * q, q, q);
        });
      ctx.globalAlpha = 1;
    }
    if (on.has('grid')) {
      ctx.strokeStyle = 'rgba(255,255,255,.35)'; ctx.lineWidth = 1; ctx.beginPath();
      for (let x = x0; x <= x1 + 1; x++) { const px = Math.round(view.x + x * z) + .5; ctx.moveTo(px, view.y + y0 * z); ctx.lineTo(px, view.y + (y1 + 1) * z); }
      for (let y = y0; y <= y1 + 1; y++) { const py = Math.round(view.y + y * z) + .5; ctx.moveTo(view.x + x0 * z, py); ctx.lineTo(view.x + (x1 + 1) * z, py); }
      ctx.stroke();
    }
    if (on.has('height') && solved) {   // bent constraints: a bar on the edge between the two tiles
      ctx.lineCap = 'round';
      for (const b of HT.bends) {
        const [ax, ay, bx, by, kind] = b, ex = Math.max(ax, bx), ey = Math.max(ay, by);
        ctx.strokeStyle = bendColor(kind); ctx.lineWidth = Math.max(2, z / 6) * (b === focus ? 2 : 1);
        ctx.beginPath();
        if (ax !== bx) { ctx.moveTo(view.x + ex * z, view.y + ay * z + 2); ctx.lineTo(view.x + ex * z, view.y + (ay + 1) * z - 2); }
        else { ctx.moveTo(view.x + ax * z + 2, view.y + ey * z); ctx.lineTo(view.x + (ax + 1) * z - 2, view.y + ey * z); }
        ctx.stroke();
      }
      if (focus) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; const fx = Math.min(focus[0], focus[2]), fy = Math.min(focus[1], focus[3]);
        ctx.strokeRect(view.x + fx * z - 3, view.y + fy * z - 3, (Math.abs(focus[2] - focus[0]) + 1) * z + 6, (Math.abs(focus[3] - focus[1]) + 1) * z + 6); }
    }
    // text layers share the cell: one line each, in this order
    const text = ['coord', 'meta', 'elev', 'behav', 'role', 'height'].filter(l => on.has(l) && (l !== 'role' || HT) && (l !== 'height' || solved));
    if (text.length) {
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
      const lineH = z / text.length;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        const i = y * M.w + x;
        text.forEach((l, k) => {
          let s;
          if (l === 'coord') s = `${x},${y}`;
          else if (l === 'meta') s = hex(M.metatile[i], 3);
          else if (l === 'elev') s = 'e' + M.elevation[i];
          else if (l === 'role') { const r = HT.roles[HT.role[i]]; s = !r ? '?' : r === 'flat' || r === 'water' ? '' : r; if (!s) return; if (fontFor(s, lineH) < 6) s = roleAbbr(r); }
          else if (l === 'height') s = String(HT.h[i]);
          else { const b = M.behavior[i]; if (!b) return; s = behName(b); if (fontFor(s, lineH) < 6) s = hex(b, 2); }
          const fs = fontFor(s, lineH);
          if (fs < 6) return;
          ctx.font = `${fs}px ui-monospace, monospace`;
          const cx = view.x + (x + .5) * z, cy = view.y + y * z + (k + .5) * lineH;
          ctx.lineWidth = Math.max(2, fs / 4); ctx.strokeStyle = 'rgba(0,0,0,.85)'; ctx.strokeText(s, cx, cy, z - 2);
          ctx.fillStyle = '#fff'; ctx.fillText(s, cx, cy, z - 2);
        });
      }
    }
    if (picked.size) {
      ctx.strokeStyle = '#ffd24a'; ctx.fillStyle = 'rgba(255,210,74,.25)'; ctx.lineWidth = 2;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) if (picked.has(M.metatile[y * M.w + x])) {
        ctx.fillRect(view.x + x * z, view.y + y * z, z, z); ctx.strokeRect(view.x + x * z + 1, view.y + y * z + 1, z - 2, z - 2);
      }
    }
    if (hover) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.strokeRect(view.x + hover.x * z + 1, view.y + hover.y * z + 1, z - 2, z - 2); }
  }
  const fontFor = (s, lineH) => Math.floor(Math.min(lineH * 0.78, (view.zoom - 2) / (s.length * 0.62)));

  function cellAt(ev) {
    const r = cv.getBoundingClientRect(), x = Math.floor((ev.clientX - r.left - view.x) / view.zoom), y = Math.floor((ev.clientY - r.top - view.y) / view.zoom);
    if (mode === 'metatiles') { const p = y * SH.cols + x; return x >= 0 && y >= 0 && x < SH.cols && p < order.length ? { p, i: order[p] } : null; }
    return x >= 0 && y >= 0 && x < M.w && y < M.h ? { x, y } : null;
  }
  function showInfo() {
    if (!hover) { info.textContent = '–'; return; }
    if (mode === 'metatiles') {
      const i = hover.i, b = SH.behavior[i];
      info.textContent = `metatile   0x${hex(SH.ids[i], 3)} (${SH.ids[i]})\n` + `tileset    ${SH.ids[i] < 512 ? 'primary' : 'secondary'}\n` +
        `behaviour  ${behName(b)} (0x${hex(b, 2)})\nlayer type ${LAYER_NAMES[SH.layerType[i]] || SH.layerType[i]}\nused       ${SH.used[i]}× on this map`;
      return;
    }
    const i = hover.y * M.w + hover.x, b = M.behavior[i];
    info.textContent = `tile       ${hover.x}, ${hover.y}\nmetatile   0x${hex(M.metatile[i], 3)} (${M.metatile[i]})\n` +
      `elevation  ${M.elevation[i]}\ncollision  ${M.collision[i]}\nbehaviour  ${behName(b)} (0x${hex(b, 2)})\nwalk       ${WALK[M.walk[i]].name}` +
      (HT ? `\nrole       ${roleName(HT.roles[HT.role[i]])}\n  from     ${SOURCE_TEXT[HT.sources[HT.source[i]]]}` : '') +
      (solved ? `\nheight     ${HT.h[i]} half-steps (${HT.h[i] / 2} steps)` : '') +
      (GR ? (() => { const g = quarters(hover.x, hover.y).map(k => (GR.names[GR.q[k]] + (GR.known[k] < 0 ? '*' : '')).padEnd(14));
        return `\nground     ${g[0]}${g[1]}\n           ${g[2]}${g[3]}\n           (*: filled in from around)`; })() : '');
  }
  let drag = null;
  cv.onpointerdown = e => { drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false }; cv.classList.add('drag'); };
  addEventListener('pointerup', e => {
    if (drag && !drag.moved && e.target === cv) {   // a click: select the metatile under the cursor (again: deselect)
      const c = cellAt(e), id = !c ? -1 : onMap() ? M.metatile[c.y * M.w + c.x] : SH.ids[c.i];
      picked = id < 0 || (picked.size === 1 && picked.has(id)) ? new Set() : new Set([id]);
      savePicked(); markCards(); draw();
    }
    drag = null; cv.classList.remove('drag');
  });
  addEventListener('pointermove', e => {
    if (mode === '3d' || (mode === 'both' && !drag && e.target !== cv)) return;   // the 3D pane finds its own tile
    if (pinching) drag = null;
    if (drag && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) > 3) drag.moved = true;
    if (drag) { view.x = drag.vx + e.clientX - drag.x; view.y = drag.vy + e.clientY - drag.y; follow3d(); }
    hover = e.target === cv ? cellAt(e) : null; showInfo(); draw(); outline3d(); updateCtx(e);
  });
  cv.onpointerleave = () => { hover = null; showInfo(); draw(); outline3d(); hideCtx(); };
  cv.ondblclick = () => { fit(); draw(); follow3d(); };
  cv.addEventListener('wheel', e => {
    e.preventDefault();
    zoomMap(e.clientX, e.clientY, e.deltaY < 0 ? 1.15 : 1 / 1.15);
  }, { passive: false });
  function zoomMap(atX, atY, by) {
    const r = cv.getBoundingClientRect(), mx = atX - r.left, my = atY - r.top;
    const nz = Math.max(1, Math.min(128, view.zoom * by));
    view.x = mx - (mx - view.x) * nz / view.zoom; view.y = my - (my - view.y) * nz / view.zoom; view.zoom = nz; draw(); follow3d();
  }
  // two fingers zoom about the point between them, and drag nothing until both are up
  let pinching = false;
  function pinch(el, zoom) {
    let apart = 0;
    const size = t => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
    el.addEventListener('touchstart', e => { if (e.touches.length === 2) { pinching = true; apart = size(e.touches); } });
    el.addEventListener('touchmove', e => {
      if (e.touches.length !== 2) return;
      const now = size(e.touches), [a, b] = e.touches;
      zoom((a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2, now / Math.max(1, apart)); apart = now;
    });
    el.addEventListener('touchend', e => { if (!e.touches.length) pinching = false; });
  }
  pinch(cv, zoomMap);

  // ---- 3D: the client's own 3D view of the map (tools/mapviewer --3d, client/src/map_renderer.hpp),
  //      in a 2:1 dimetric projection from four sides; hovering finds the tile under the cursor
  const R3 = M.render3d;
  const VIEW_NAMES = { game: 'as in the game', se: 'from the south-east', sw: 'from the south-west', ne: 'from the north-east', nw: 'from the north-west' };
  let r3view = null, r3 = { x: 0, y: 0, z: 1 }, r3quads = null, r3drag = null;
  function build3d() {
    if (r3dPane.dataset.built) return;
    r3dPane.dataset.built = '1';
    if (!R3) {
      r3dPane.innerHTML = `<div class="r3note">No 3D renders for this map yet. Render them with the client
        (after <code>make client</code> and <code>make godot</code>):<pre>python3 tools/mapviewer/mapviewer.py --rom build/emerald.gba --3d --map ${M.name}</pre>
        That draws the map with the game's own 3D view, from four sides, and writes this site again with them.</div>`;
      return;
    }
    r3dPane.innerHTML = `<div class="r3bar">${R3.views.map(v => `<button data-v="${v.view}">${VIEW_NAMES[v.view] || v.view}</button>`).join(' ')}
      <span class="sub">drag to pan · wheel to zoom · double-click to fit · click selects the tile's metatile</span></div>
      <div class="r3view"><div class="r3wrap"><img alt=""><svg><polygon></polygon></svg></div></div>`;
    r3dPane.querySelectorAll('button[data-v]').forEach(b => b.onclick = () => show3d(b.dataset.v));
    const box = r3dPane.querySelector('.r3view'), wrap = r3dPane.querySelector('.r3wrap'), poly = r3dPane.querySelector('polygon');
    const place = () => wrap.style.transform = `translate(${r3.x}px, ${r3.y}px) scale(${r3.z})`;
    const fit3d = () => { const v = r3view, W = box.clientWidth, H = box.clientHeight;
      r3.z = Math.min(2, (W - 20) / v.width, (H - 20) / v.height); r3.x = (W - v.width * r3.z) / 2; r3.y = (H - v.height * r3.z) / 2; place(); };
    const tileAt = e => {
      if (!r3quads) return null;
      const r = box.getBoundingClientRect(), px = (e.clientX - r.left - r3.x) / r3.z, py = (e.clientY - r.top - r3.y) / r3.z;
      let best = null;
      for (let i = 0; i < M.w * M.h; i++) {
        const q = r3quads.pts[i];
        let inside = true;
        for (let k = 0; k < 4 && inside; k++) {
          const a = q[k], b = q[(k + 1) % 4], c = (b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0]);
          if (c * r3quads.sign < 0) inside = false;
        }
        if (inside && (!best || r3quads.depth[i] > r3quads.depth[best.i])) best = { i, x: i % M.w, y: Math.floor(i / M.w) };
      }
      return best;
    };
    box.onpointerdown = e => { r3drag = { x: e.clientX, y: e.clientY, vx: r3.x, vy: r3.y, moved: false }; box.classList.add('drag'); e.preventDefault(); };
    addEventListener('pointerup', e => {
      if (r3drag && !r3drag.moved && in3d() && !M.noRom) {
        const t = tileAt(e);
        if (t) { const id = M.metatile[t.i]; picked = picked.size === 1 && picked.has(id) ? new Set() : new Set([id]); savePicked(); draw(); }
      }
      r3drag = null; box.classList.remove('drag');
    });
    box.onpointermove = e => {
      if (pinching) r3drag = null;
      if (r3drag) {
        if (Math.hypot(e.clientX - r3drag.x, e.clientY - r3drag.y) > 3) r3drag.moved = true;
        r3.x = r3drag.vx + e.clientX - r3drag.x; r3.y = r3drag.vy + e.clientY - r3drag.y; place(); followMap();
      }
      const t = tileAt(e);
      hover = t ? { x: t.x, y: t.y } : null; showInfo(); draw(); outline3d();
    };
    box.onpointerleave = () => { hover = null; showInfo(); draw(); outline3d(); };
    box.ondblclick = () => { fit3d(); followMap(); };
    box.addEventListener('wheel', e => {
      e.preventDefault();
      zoom3d(e.clientX, e.clientY, e.deltaY < 0 ? 1.15 : 1 / 1.15);
    }, { passive: false });
    const zoom3d = (atX, atY, by) => {
      const r = box.getBoundingClientRect(), mx = atX - r.left, my = atY - r.top;
      const nz = Math.max(0.05, Math.min(8, r3.z * by));
      r3.x = mx - (mx - r3.x) * nz / r3.z; r3.y = my - (my - r3.y) * nz / r3.z; r3.z = nz; place(); followMap();
    };
    pinch(box, zoom3d);
    r3dPane.fit3d = fit3d; r3dPane.place = place;
    show3d(R3.views.some(v => v.view === params.get('view')) ? params.get('view') : R3.views[0].view);
  }
  function show3d(name) {
    r3view = R3.views.find(v => v.view === name);
    params.set('view', name); history.replaceState(null, '', '?' + params);
    r3dPane.querySelectorAll('button[data-v]').forEach(b => b.style.borderColor = b.dataset.v === name ? 'var(--acc)' : '');
    const v = r3view, img = r3dPane.querySelector('img'), svg = r3dPane.querySelector('svg');
    img.src = v.image; img.width = v.width; img.height = v.height;
    svg.setAttribute('width', v.width); svg.setAttribute('height', v.height);
    // each tile's top, as a quad in the image's pixels, and how near the camera it is
    const proj = p => [((p[0] - v.origin[0]) * v.right[0] + (p[1] - v.origin[1]) * v.right[1] + (p[2] - v.origin[2]) * v.right[2]) * v.scale,
                       ((p[0] - v.origin[0]) * v.down[0] + (p[1] - v.origin[1]) * v.down[1] + (p[2] - v.origin[2]) * v.down[2]) * v.scale];
    // towards the camera: right x up, with up = -down
    const back = [-(v.right[1] * v.down[2] - v.right[2] * v.down[1]), -(v.right[2] * v.down[0] - v.right[0] * v.down[2]), -(v.right[0] * v.down[1] - v.right[1] * v.down[0])];
    const pts = [], depth = [];
    for (let y = 0; y < M.h; y++) for (let x = 0; x < M.w; x++) {
      const g = R3.ground[y * M.w + x];
      pts.push([[x, g, y], [x + 1, g, y], [x + 1, g, y + 1], [x, g, y + 1]].map(proj));
      depth.push((x + 0.5) * back[0] + g * back[1] + (y + 0.5) * back[2]);
    }
    // the corners' winding on screen (the same for every tile of a view)
    const q = pts[0], sign = Math.sign((q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[1][1] - q[0][1]) * (q[2][0] - q[0][0])) || 1;
    r3quads = { pts, depth, sign };
    // where a place on the map at the map's middling height is in the image, for the two to move together
    const level = R3.ground.reduce((a, g) => a + g, 0) / R3.ground.length;
    const o = proj([0, level, 0]), ex = proj([1, level, 0]), ey = proj([0, level, 1]);
    r3flat = { o, x: [ex[0] - o[0], ex[1] - o[1]], y: [ey[0] - o[0], ey[1] - o[1]], scale: v.scale };
    r3dPane.fit3d();
    follow3d();
  }
  let r3flat;
  /** Outlines the tile under the cursor in the 3D render. */
  function outline3d() {
    const poly = r3dPane.querySelector('polygon');
    if (poly && r3quads) poly.setAttribute('points', hover && in3d() ? r3quads.pts[hover.y * M.w + hover.x].map(p => p.join(',')).join(' ') : '');
  }
  // In the mode with both, the map and its render show the same place at the same size.
  function follow3d() {
    if (mode !== 'both' || !r3flat) return;
    const box = r3dPane.querySelector('.r3view'), { o, x, y, scale } = r3flat;
    const tx = (W / 2 - view.x) / view.zoom, ty = (H / 2 - view.y) / view.zoom;
    r3.z = view.zoom / scale;
    r3.x = box.clientWidth / 2 - (o[0] + tx * x[0] + ty * y[0]) * r3.z;
    r3.y = box.clientHeight / 2 - (o[1] + tx * x[1] + ty * y[1]) * r3.z;
    r3dPane.place();
  }
  function followMap() {
    if (mode !== 'both' || !r3flat) return;
    const box = r3dPane.querySelector('.r3view'), { o, x, y, scale } = r3flat;
    const px = (box.clientWidth / 2 - r3.x) / r3.z - o[0], py = (box.clientHeight / 2 - r3.y) / r3.z - o[1];
    const d = x[0] * y[1] - x[1] * y[0];
    view.zoom = r3.z * scale;
    view.x = W / 2 - (px * y[1] - py * y[0]) / d * view.zoom; view.y = H / 2 - (py * x[0] - px * x[1]) / d * view.zoom; draw();
  }

  syncMode(); resize(); if (paneMode()) { const m = mode; mode = 'map'; fit(); mode = m; draw(); } else fit();
  if (findIn.value.trim()) runFind(); if (params.get('zoom')) { view.zoom = +params.get('zoom'); view.x = 20; view.y = 20; } draw(); follow3d();
})();
