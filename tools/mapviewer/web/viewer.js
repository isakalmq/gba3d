// Map viewer: draws the map's graphics and toggleable data layers on a canvas.
// URL options (handy for screenshots): ?layers=tiles,walk,grid&zoom=24&mode=metatiles&select=1A
// (mode: map, metatiles or types; ctx=1 shows a metatile's place on the map on hover;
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
  ];
  const HT = M.height;           // the height solver's data, or null (built with --no-heights)
  const solved = !!(HT && HT.h);
  // a role's colour: by its first part (face_s+face_e is a face_s)
  const ROLE_COLOR = { flat: [150, 160, 150], water: [70, 140, 235], face_s: [225, 70, 70], face_e: [240, 140, 50],
    face_w: [240, 140, 50], lip: [175, 95, 225], ledge: [240, 210, 40], corner: [60, 200, 180], '': [40, 40, 48] };
  const roleKey = r => { const p = r.split('+')[0];
    return p.startsWith('lip_') ? 'lip' : p.startsWith('ledge_') ? 'ledge' : p.startsWith('corner_') ? 'corner' : p; };
  const roleColor = r => ROLE_COLOR[roleKey(r)] || [200, 200, 200];
  const roleName = r => r || 'unknown';
  const roleAbbr = r => !r ? '?' : r === 'flat' ? '' : r === 'water' ? '~' : r.split('+').map(p =>
    p.replace('face_', 'F').replace('ledge_', 'L').replace('lip_', 'l')).join('+');
  const SOURCE_TEXT = { tile: 'map tile override', map: 'map metatile override', tileset: 'tileset table',
    behavior: 'behaviour default', walkable: 'walkable → flat', surfable: 'surfable → water', blocked: 'blocked, no role → unknown' };
  const heightColor = h => { const t = solved ? h / Math.max(1, HT.max) : 0; return `hsl(${240 - 240 * t} 75% 52%)`; };
  if (solved) HT.max = Math.max(0, ...HT.h);
  const bendColor = k => k.endsWith('.prefer') ? '#ffd24a' : k === 'smooth.hidden' ? '#4ae0ff' : '#ff4a4a';
  const params = new URLSearchParams(location.search);
  const on = new Set((params.get('layers') || 'tiles,grid').split(',').filter(Boolean));
  let mode = ['metatiles', 'types'].includes(params.get('mode')) ? params.get('mode') : 'map';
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
  stage.append(cv, hint, typesPane); document.body.append(side, stage);

  const count = (arr, f) => { const c = new Map(); arr.forEach((v, i) => { const k = f(v, i); c.set(k, (c.get(k) || 0) + 1); }); return c; };
  const behCounts = count(M.behavior, b => b);
  const elevCounts = count(M.elevation, e => e);
  const walkCounts = count(M.walk, w => w);
  const roleCounts = HT ? count(HT.role, r => r) : new Map();
  const legendRows = rows => `<div class="legend">${rows.map(r => `<span class="sw" style="background:${r[0]}"></span><span>${r[1]}</span><span class="n">${r[2]}</span>`).join('')}</div>`;

  side.innerHTML = `
    <div class="sub"><a href="../index.html">← all maps</a></div>
    <h1>${M.name}</h1>
    <div class="sub">${M.group}.${M.num} · ${M.w}×${M.h} tiles · ${M.section} · layout ${M.layoutId}</div>
    <h2>Mode</h2><div><button data-mode="map">Map</button> <button data-mode="metatiles">Metatiles (${SH.ids.length})</button> <button data-mode="types">Tile types</button></div>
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
    ${HT ? `<h2>Height roles</h2>${legendRows([...roleCounts].sort((a, b) => b[1] - a[1]).map(([r, n]) => [rgba(roleColor(HT.roles[r]), 1), roleName(HT.roles[r]), n]))}
    <h2>Heights</h2>${solved ? `<div class="sub">${HT.max / 2} steps high (${HT.max} half-steps) · cost ${HT.cost.toLocaleString()} · ${HT.bends.length} bent constraints</div>
      <div id="bends">${HT.bends.map((b, k) => `<div class="bend" data-k="${k}"><span class="sw" style="background:${bendColor(b[4])}"></span>${b[4]} ${b[0]},${b[1]}→${b[2]},${b[3]} <span class="n">off ${b[6]}</span></div>`).join('')}</div>`
      : `<div class="sub">${HT.note}</div>`}` : ''}
    <h2>Walkable</h2>${legendRows(WALK.map((w, i) => [rgba(w.color, 1), w.name, walkCounts.get(i) || 0]))}
    <h2>Elevation</h2>${legendRows([...elevCounts].sort((a, b) => a[0] - b[0]).map(([e, n]) => [elevColor(e), 'level ' + e + (e === 0 ? ' (transition)' : e === 15 ? ' (multi-level)' : ''), n]))}
    <h2>Behaviours</h2>${legendRows([...behCounts].sort((a, b) => b[1] - a[1]).map(([b, n]) => [behColor(b), `${behName(b)} (0x${hex(b, 2)})`, n]))}`;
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
      const ok = mode === 'map' || (mode === 'metatiles' && ['tiles', 'behav', 'meta', 'grid'].includes(cb.dataset.l));
      cb.disabled = !ok; cb.parentElement.style.opacity = ok ? 1 : .4;
    });
    side.querySelector('#sheetctl').style.display = mode === 'metatiles' ? '' : 'none';
    side.querySelector('#ctxlbl').style.display = mode === 'map' ? 'none' : '';
    hideCtx();
    typesPane.style.display = mode === 'types' ? '' : 'none';
    cv.style.display = hint.style.display = mode === 'types' ? 'none' : '';
    if (mode === 'types') buildTypes();
    hint.textContent = mode === 'map' ? 'drag to pan · wheel to zoom · double-click to fit · click selects a metatile'
      : 'drag to pan · wheel to zoom · click selects a metatile (highlighted on the map) · dim = unused on this map';
    showInfo();
  };
  side.querySelectorAll('button[data-mode]').forEach(b => b.onclick = () => {
    setMode(b.dataset.mode);
  });
  function setMode(m) {
    mode = m; params.set('mode', mode); history.replaceState(null, '', '?' + params); syncMode();
    if (mode !== 'types') { fit(); draw(); }
  }
  const showLayer = l => { on.add(l); const cb = side.querySelector(`input[data-l="${l}"]`); if (cb) cb.checked = true;
    params.set('layers', [...on].join(',')); history.replaceState(null, '', '?' + params); };

  // ---- tile types: every metatile on the map, grouped by the height role it got and where
  //      that role came from (a metatile can be in several groups: a tile override, say)
  const ROLE_ORDER = ['face_s', 'face_e', 'face_w', 'corner', 'lip', 'ledge', 'water', 'flat', ''];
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
    if (mode !== 'map') setMode('map');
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
    const { i, n } = instanceOf(id, keep), c = ctxCv.getContext('2d');
    c.setTransform(2, 0, 0, 2, 0, 0); c.imageSmoothingEnabled = false;
    c.fillStyle = '#0c0d10'; c.fillRect(0, 0, ctxSide, ctxSide);
    if (i < 0) ctxCap.textContent = `0x${hex(id, 3)}: not used on this map${what ? ' ' + what : ''}`;
    else {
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
  function updateCtx(e) {
    if (mode === 'metatiles' && e.target === cv && hover && !drag) return showCtx(SH.ids[hover.i], null, e, '');
    const card = mode === 'types' && e.target.closest ? e.target.closest('.card') : null;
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
  const views = { map: { zoom: 16, x: 0, y: 0 }, metatiles: { zoom: 3, x: 0, y: 0 } };
  views.types = views.map;   // the tile types pane has no canvas; leaving it returns to the map as it was
  let view = views[mode];
  const ctx = cv.getContext('2d');
  let dpr = 1, W = 0, H = 0, hover = null;
  function fit() {
    view = views[mode];
    if (mode === 'types') return;
    const cw = mode === 'map' ? M.w : SH.cols, ch = mode === 'map' ? M.h : SROWS;
    view.zoom = mode === 'map' ? Math.max(2, Math.min(96, Math.floor(Math.min((W - 20) / cw, (H - 20) / ch))))
      : Math.max(8, Math.min(64, Math.floor((W - 20) / cw)));   // sheet: fit the width, scroll down
    view.x = (W - cw * view.zoom) / 2; view.y = mode === 'map' ? (H - ch * view.zoom) / 2 : Math.max(10, (H - ch * view.zoom) / 2);
  }
  function resize() { dpr = window.devicePixelRatio || 1; W = stage.clientWidth; H = stage.clientHeight; cv.width = W * dpr; cv.height = H * dpr; draw(); }
  addEventListener('resize', resize);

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
    if (mode === 'types') return;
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
      (solved ? `\nheight     ${HT.h[i]} half-steps (${HT.h[i] / 2} steps)` : '');
  }
  let drag = null;
  cv.onmousedown = e => { drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false }; cv.classList.add('drag'); };
  addEventListener('mouseup', e => {
    if (drag && !drag.moved && e.target === cv) {   // a click: select the metatile under the cursor (again: deselect)
      const c = cellAt(e), id = !c ? -1 : mode === 'map' ? M.metatile[c.y * M.w + c.x] : SH.ids[c.i];
      picked = id < 0 || (picked.size === 1 && picked.has(id)) ? new Set() : new Set([id]);
      savePicked(); markCards(); draw();
    }
    drag = null; cv.classList.remove('drag');
  });
  addEventListener('mousemove', e => {
    if (drag && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) > 3) drag.moved = true;
    if (drag) { view.x = drag.vx + e.clientX - drag.x; view.y = drag.vy + e.clientY - drag.y; }
    hover = e.target === cv ? cellAt(e) : null; showInfo(); draw(); updateCtx(e);
  });
  cv.onmouseleave = () => { hover = null; showInfo(); draw(); hideCtx(); };
  cv.ondblclick = () => { fit(); draw(); };
  cv.addEventListener('wheel', e => {
    e.preventDefault();
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const nz = Math.max(1, Math.min(128, view.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
    view.x = mx - (mx - view.x) * nz / view.zoom; view.y = my - (my - view.y) * nz / view.zoom; view.zoom = nz; draw();
  }, { passive: false });

  syncMode(); resize(); if (mode === 'types') { mode = 'map'; fit(); mode = 'types'; draw(); } else fit();
  if (findIn.value.trim()) runFind(); if (params.get('zoom')) { view.zoom = +params.get('zoom'); view.x = 20; view.y = 20; } draw();
})();
