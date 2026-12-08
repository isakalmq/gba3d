// Map viewer: draws the map's graphics and toggleable data layers on a canvas.
// URL options (handy for screenshots): ?layers=tiles,walk,grid&zoom=24&mode=metatiles&select=1A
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
    { id: 'height', label: 'Height (unused)' },   // placeholder: toggles, but nothing draws it yet
  ];
  const params = new URLSearchParams(location.search);
  const on = new Set((params.get('layers') || 'tiles,grid').split(',').filter(Boolean));
  let mode = params.get('mode') === 'metatiles' ? 'metatiles' : 'map';
  let selected = params.has('select') ? parseInt(params.get('select'), 16) : -1;   // metatile id (hex in the URL)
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
  stage.append(cv, hint); document.body.append(side, stage);

  const count = (arr, f) => { const c = new Map(); arr.forEach((v, i) => { const k = f(v, i); c.set(k, (c.get(k) || 0) + 1); }); return c; };
  const behCounts = count(M.behavior, b => b);
  const elevCounts = count(M.elevation, e => e);
  const walkCounts = count(M.walk, w => w);
  const legendRows = rows => `<div class="legend">${rows.map(r => `<span class="sw" style="background:${r[0]}"></span><span>${r[1]}</span><span class="n">${r[2]}</span>`).join('')}</div>`;

  side.innerHTML = `
    <div class="sub"><a href="../index.html">← all maps</a></div>
    <h1>${M.name}</h1>
    <div class="sub">${M.group}.${M.num} · ${M.w}×${M.h} tiles · ${M.section} · layout ${M.layoutId}</div>
    <h2>Mode</h2><div><button data-mode="map">Map</button> <button data-mode="metatiles">Metatiles (${SH.ids.length})</button></div>
    <div id="sheetctl">
      <label><input type="checkbox" id="onlyUsed" ${params.get('used') === '1' ? 'checked' : ''}>Only metatiles used on this map</label>
      <select id="sortBy"><option value="id">Sort: id</option><option value="uses">Sort: uses, most first</option><option value="usesAsc">Sort: uses, fewest first</option><option value="behavior">Sort: behaviour</option></select>
    </div>
    <h2>Go to map</h2><input type="text" id="flt" placeholder="filter…"><select id="sel" size="1"></select>
    <h2>Layers</h2>${LAYERS.map(l => `<label><input type="checkbox" data-l="${l.id}" ${on.has(l.id) ? 'checked' : ''}>${l.label}</label>`).join('')}
    <h2>Under cursor</h2><div id="info">–</div>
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
      const ok = mode === 'map' || ['tiles', 'behav', 'meta', 'grid'].includes(cb.dataset.l);
      cb.disabled = !ok; cb.parentElement.style.opacity = ok ? 1 : .4;
    });
    side.querySelector('#sheetctl').style.display = mode === 'metatiles' ? '' : 'none';
    hint.textContent = mode === 'map' ? 'drag to pan · wheel to zoom · double-click to fit · click selects a metatile'
      : 'drag to pan · wheel to zoom · click selects a metatile (highlighted on the map) · dim = unused on this map';
    showInfo();
  };
  side.querySelectorAll('button[data-mode]').forEach(b => b.onclick = () => {
    mode = b.dataset.mode; params.set('mode', mode); history.replaceState(null, '', '?' + params); syncMode(); fit(); draw();
  });
  side.querySelectorAll('input[data-l]').forEach(cb => cb.onchange = () => {
    cb.checked ? on.add(cb.dataset.l) : on.delete(cb.dataset.l);
    params.set('layers', [...on].join(',')); history.replaceState(null, '', '?' + params); draw();
  });

  // ---- view
  const img = new Image(); img.onload = () => draw(); img.src = M.image;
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
  let view = views[mode];
  const ctx = cv.getContext('2d');
  let dpr = 1, W = 0, H = 0, hover = null;
  function fit() {
    view = views[mode];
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
    mark(order.indexOf(SH.ids.indexOf(selected)), '#ffd24a');
    if (hover) mark(hover.p, '#fff');
    if (!n) { ctx.fillStyle = '#8b90a0'; ctx.font = '14px system-ui'; ctx.fillText('no metatiles', view.x + 100, view.y + 30); }
  }

  function draw() {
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
    for (const layer of ['walk', 'elev', 'behav']) {
      if (!on.has(layer)) continue;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        const i = y * M.w + x;
        if (layer === 'walk') ctx.fillStyle = rgba(WALK[M.walk[i]].color, a);
        else if (layer === 'elev') ctx.fillStyle = elevColor(M.elevation[i]).replace(')', ` / ${a - 0.1})`);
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
    // text layers share the cell: one line each, in this order
    const text = ['coord', 'meta', 'elev', 'behav'].filter(l => on.has(l));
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
    if (selected >= 0) {
      ctx.strokeStyle = '#ffd24a'; ctx.fillStyle = 'rgba(255,210,74,.25)'; ctx.lineWidth = 2;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) if (M.metatile[y * M.w + x] === selected) {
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
      `elevation  ${M.elevation[i]}\ncollision  ${M.collision[i]}\nbehaviour  ${behName(b)} (0x${hex(b, 2)})\nwalk       ${WALK[M.walk[i]].name}`;
  }
  let drag = null;
  cv.onmousedown = e => { drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false }; cv.classList.add('drag'); };
  addEventListener('mouseup', e => {
    if (drag && !drag.moved && e.target === cv) {   // a click: select the metatile under the cursor (again: deselect)
      const c = cellAt(e), id = !c ? -1 : mode === 'map' ? M.metatile[c.y * M.w + c.x] : SH.ids[c.i];
      selected = id === selected ? -1 : id;
      selected >= 0 ? params.set('select', hex(selected)) : params.delete('select'); history.replaceState(null, '', '?' + params); draw();
    }
    drag = null; cv.classList.remove('drag');
  });
  addEventListener('mousemove', e => {
    if (drag && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) > 3) drag.moved = true;
    if (drag) { view.x = drag.vx + e.clientX - drag.x; view.y = drag.vy + e.clientY - drag.y; }
    hover = e.target === cv ? cellAt(e) : null; showInfo(); draw();
  });
  cv.onmouseleave = () => { hover = null; showInfo(); draw(); };
  cv.ondblclick = () => { fit(); draw(); };
  cv.addEventListener('wheel', e => {
    e.preventDefault();
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const nz = Math.max(1, Math.min(128, view.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
    view.x = mx - (mx - view.x) * nz / view.zoom; view.y = my - (my - view.y) * nz / view.zoom; view.zoom = nz; draw();
  }, { passive: false });

  syncMode(); resize(); fit(); if (params.get('zoom')) { view.zoom = +params.get('zoom'); view.x = 20; view.y = 20; } draw();
})();
