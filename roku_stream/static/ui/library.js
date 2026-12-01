// The Media Library on the Sources page (2026-11-30): the file on master with a transport to
// move it, and the library to pick from.
//   Transport  The library file on master. A scrub bar the length of the file shows its picture
//              under the pointer, the part being played and the show's ad breaks. Let go to move
//              master there. It also has −5m −30s +30s +5m, back to the top, and the next
//              episode. Every move is master's own (POST v1/master/seek, master_worker._seek_step):
//              the picture holds for a moment and everyone watching sees the jump. A show in one
//              of its ad breaks waits for the break to end.
//   Browser    Collections (the library's folders) as tabs. Shows, programmes and folders are
//              tiles, each with a picture. A show opens to its seasons and episodes, each episode
//              with a picture and its ad breaks. Play now, Add to queue and More (part of the
//              file, schedule for later) are OnAir's; + Add ads is the show's ad breaks.
window.Library = (() => {
  'use strict';
  const {h, api, fmt, toast, icon, ICONS, same} = VV;
  const naturally = new Intl.Collator(undefined, {numeric: true, sensitivity: 'base'});
  const target = item => ({source_id: 'library', channel_id: item.id});

  /* The library as collections, groups, sections ---------------------------------------------------- */
  // A collection is a root (TV Recordings, Jellyfin TV, Cab Rides). In it, a group is a show (its
  // seasons as sections), a programme TV-Thing recorded (Jeopardy!, newest first) or a folder
  // (a cab ride region).
  function catalog(data) {
    const roots = new Map((data.roots || []).map(r => [r.id, {...r, groups: new Map(), items: 0}]));
    for (const item of data.items || []) {
      if (!roots.has(item.root)) roots.set(item.root, {id: item.root, name: item.root, groups: new Map(), items: 0});
      const root = roots.get(item.root), parts = item.path.split('/'), e = item.episode;
      let kind, name, section = null;
      if (e || item.ad_breaks) {
        kind = 'show'; name = e?.series || (parts.length > 1 ? parts[0] : root.name);
        section = e ? 'Season ' + e.season : parts.length > 2 ? parts.slice(1, -1).join(' / ') : null;
      } else if (item.aired) { kind = 'programme'; name = item.title; }
      else { kind = 'folder'; name = item.collection || root.name; }
      const key = root.id + '|' + kind + '|' + name;
      if (!root.groups.has(key)) root.groups.set(key, {key, root, kind, name, items: [], sections: new Map()});
      const group = root.groups.get(key);
      group.items.push(item); root.items++;
      item._section = section;
    }
    for (const root of roots.values()) {
      for (const g of root.groups.values()) {
        g.items.sort(g.kind === 'programme' ? (a, b) => (b.aired || 0) - (a.aired || 0) || naturally.compare(a.path, b.path)
          : (a, b) => naturally.compare(a._section || '', b._section || '') || (a.episode?.number ?? 1e9) - (b.episode?.number ?? 1e9) || naturally.compare(a.path, b.path));
        for (const item of g.items) {
          if (!g.sections.has(item._section)) g.sections.set(item._section, []);
          g.sections.get(item._section).push(item);
        }
        g.seconds = g.items.reduce((sum, i) => sum + (i.duration || 0), 0);
      }
      root.list = [...root.groups.values()].sort((a, b) => naturally.compare(a.name, b.name));
    }
    return [...roots.values()];
  }
  const groupOf = (roots, id) => { for (const r of roots) for (const g of r.list) if (g.items.some(i => i.id === id)) return g; return null; };
  // What follows an item in its group: the next episode, the next ride. Not for recordings (newest first).
  function nextOf(roots, id) {
    const g = groupOf(roots, id);
    if (!g || g.kind === 'programme') return null;
    const at = g.items.findIndex(i => i.id === id);
    return g.items.slice(at + 1).find(i => i.playable !== false) || null;
  }
  const countText = g => {
    const named = [...g.sections.keys()].filter(Boolean).length;
    const noun = g.kind === 'show' ? 'episode' : g.kind === 'programme' ? 'recording' : 'file';
    return [named > 1 ? named + ' seasons' : null, g.items.length + ' ' + noun + (g.items.length === 1 ? '' : 's'), g.seconds ? fmt.mins(g.seconds) : null].filter(Boolean).join(' · ');
  };
  const sectionShort = name => name ? name.replace(/^Season\s+/i, 'S') : 'Other';

  /* The transport: the library file on master ----------------------------------------------------- */
  function transport(host) {
    const STEPS = [[-300, '−5m', 'Back 5 minutes'], [-30, '−30s', 'Back 30 seconds'], [30, '+30s', 'Forward 30 seconds'], [300, '+5m', 'Forward 5 minutes']];
    const still = h('img', {alt: ''}), jump = h('div', {class: 'tp-jump', hidden: true}, h('span'));
    const title = h('strong', {class: 'tp-title clip'}), chips = h('span', {class: 'row tp-chips'});
    const pos = h('span', {class: 'tp-pos mono'}), dur = h('span', {class: 'tp-dur mono'}), left = h('span', {class: 'tp-left muted small'});
    const played = h('i', {class: 'tp-played'}), head = h('i', {class: 'tp-head'}), outA = h('i', {class: 'tp-out'}), outB = h('i', {class: 'tp-out'});
    const ticks = h('span', {class: 'tp-ticks'});
    const hoverImg = h('img', {alt: ''}), hoverTime = h('span', {class: 'mono'}), hover = h('div', {class: 'tp-hover', hidden: true}, hoverImg, hoverTime);
    const track = h('div', {class: 'tp-track', role: 'slider', tabindex: '0', 'aria-label': 'Where the file on master is', 'aria-valuemin': '0'},
      h('i', {class: 'tp-rail'}), outA, outB, played, ticks, head, hover);
    const top = h('button', {type: 'button', class: 'sm', title: 'From the top (of the part being played)'}, '⏮ Top');
    const steps = STEPS.map(([by, text, aria]) => { const b = h('button', {type: 'button', class: 'sm tp-step', 'aria-label': aria, title: aria, data: {by: String(by)}}, text); b.onclick = () => nudge(by); return b; });
    const nextNow = h('button', {type: 'button', class: 'sm take'}), nextQueue = h('button', {type: 'button', class: 'sm'}, '+ Queue it');
    const nextBox = h('div', {class: 'tp-next row', hidden: true}, h('span', {class: 'label'}, 'Next'), nextNow, nextQueue);
    const note = h('p', {class: 'tp-note small', role: 'status'});
    const root = h('section', {class: 'panel live tp', hidden: true, 'aria-label': 'The library file on master'},
      h('div', {class: 'head'}, h('span', {class: 'lamp pgm'}), h('h2', 'On master'), title, chips),
      h('div', {class: 'tp-body'}, h('div', {class: 'tp-still'}, still, jump),
        h('div', {class: 'tp-main'}, h('div', {class: 'tp-times'}, pos, left, dur), track,
          h('div', {class: 'tp-buttons row'}, top, ...steps, nextBox), note)));
    host.append(root);

    // What master said last, and when; a seek on its way (jump) or being gathered (pending).
    const S = {data: null, onAir: null, item: null, at: 0, pos: 0, full: 0, start: 0, end: 0, held: false, breaks: [], jump: null, pending: null, drag: null, next: null, roots: []};
    const now = () => Date.now();
    const clamp = t => Math.max(0, Math.min(S.end - 3, t));
    function position() {
      if (S.drag != null) return S.drag;
      if (S.pending) return S.pending.to;
      if (S.jump) return Math.min(S.end, S.jump.to + (S.held ? 0 : (now() - S.jump.at) / 1000));
      return Math.min(S.end, S.pos + (S.held ? 0 : (now() - S.at) / 1000));
    }
    const pct = t => S.full ? 100 * Math.max(0, Math.min(S.full, t)) / S.full + '%' : '0%';

    function update(master, data) {
      const onAir = master?.on_air?.source_id === 'library' && master.state === 'live' ? master.on_air : null;
      root.hidden = !onAir;
      if (!onAir) { clearTimeout(S.pending?.timer); S.onAir = null; S.jump = S.pending = null; return; }
      if (data?.items && data !== S.data) { S.data = data; S.roots = catalog(data); }
      const media = onAir.media || {}, changed = S.onAir?.id !== onAir.id;
      S.onAir = onAir; S.item = VV.libraryItem(onAir.channel_id);
      S.full = media.file_seconds || media.duration_seconds || S.item?.duration || 0;
      S.start = media.start_seconds || 0; S.end = media.duration_seconds || S.full;
      S.held = onAir.break_plan?.state === 'held';
      S.breaks = onAir.ad_breaks && S.item?.ad_breaks?.state === 'ok' ? S.item.ad_breaks.at : [];
      if (media.position_seconds != null) {
        S.pos = media.position_seconds; S.at = now();
        // Master has made the jump (or never will): its own position from here.
        if (S.jump && (Math.abs(S.pos - (S.jump.to + (now() - S.jump.at) / 1000)) < 4 || now() - S.jump.at > 9000)) { S.jump = null; jump.hidden = true; }
      }
      if (changed) { clearTimeout(S.pending?.timer); S.jump = S.pending = null; jump.hidden = true; note.textContent = ''; }
      title.textContent = S.item ? VV.mediaName(S.item) : VV.label(onAir).replace(/^Library · /, '');
      const plan = onAir.break_plan, part = VV.partText({start: media.start_seconds, end: media.end_seconds});
      VV.fill(chips, part ? h('span', {class: 'chip rec'}, 'Part ' + part) : null,
        plan ? h('span', {class: 'chip ' + (S.held ? 'warn' : 'pvw')}, S.held ? 'In an ad break' : 'Ad breaks · ' + plan.aired + ' of ' + plan.count + ' done') : null);
      VV.fill(ticks, ...S.breaks.map(t => h('i', {class: 'tp-tick', title: 'Ad break at ' + fmt.dur(t), data: {at: String(t)}, style: {left: pct(t)}})));
      outA.style.left = '0'; outA.style.width = pct(S.start);
      outB.style.left = pct(S.end); outB.style.width = S.full ? 100 * Math.max(0, S.full - S.end) / S.full + '%' : '0';
      track.setAttribute('aria-valuemax', String(Math.round(S.full)));
      const next = S.roots.length ? nextOf(S.roots, onAir.channel_id) : null;
      if (next?.id !== S.next?.id) {
        S.next = next;
        nextBox.hidden = !next;
        if (next) {
          const item = OnAir.recordingItem(next);
          VV.fill(nextNow, '▶ ', next.episode ? VV.episodeCode(next.episode) + (next.episode.name ? ' ' + next.episode.name : '') : next.title);
          nextNow.title = 'Play ' + VV.mediaName(next) + ' now (or pick part of it)';
          nextNow.onclick = () => OnAir.open(item, {action: 'now'});
          nextQueue.onclick = async () => { nextQueue.disabled = true; try { await OnAir.add(item); } catch (e) { toast(e.message, {error: true}); } finally { nextQueue.disabled = false; } };
        }
      }
      const locked = S.held;
      for (const b of [top, ...steps]) b.disabled = locked;
      track.classList.toggle('locked', locked);
      track.setAttribute('aria-disabled', String(locked));
      if (locked) note.textContent = 'In an ad break: the show comes back where it stopped, then it can be moved.';
      else if (note.dataset.kind !== 'error') note.textContent = '';
      draw();
    }

    function draw() {
      if (!S.onAir) return;
      const t = position();
      played.style.width = pct(Math.max(S.start, t)); played.style.left = '0';
      head.style.left = pct(t);
      pos.textContent = fmt.dur(t); dur.textContent = fmt.dur(S.full);
      const rest = Math.max(0, S.end - t) + (S.onAir.break_plan?.left_seconds || 0);
      left.textContent = '−' + fmt.dur(Math.max(0, S.end - t)) + (S.end < S.full - 1 ? ' to the part’s end' : '') + ' · ends ' + fmt.clock(new Date(now() + rest * 1000));
      track.setAttribute('aria-valuenow', String(Math.round(t))); track.setAttribute('aria-valuetext', fmt.dur(t) + ' of ' + fmt.dur(S.full));
      for (const tick of ticks.children) tick.classList.toggle('past', Number(tick.dataset.at) < t);
      // The picture where the file is, every 10 seconds of it.
      if (S.item && !S.jump) VV.stillInto(still, S.item.id, Math.floor(Math.max(0, t - 1) / 10) * 10, 320);
    }
    setInterval(() => { if (!document.hidden && S.onAir) draw(); }, 250);

    async function seekTo(t) {
      t = clamp(t);
      S.jump = {to: t, at: now()}; S.pending = null;
      if (S.item) {
        jump.hidden = false; jump.querySelector('span').textContent = 'Jumping to ' + fmt.dur(t) + '…';
        VV.still(S.item.id, Math.floor(t / 10) * 10, 320).then(url => { if (S.jump?.to === t) jump.style.backgroundImage = url ? 'url("' + url + '")' : ''; });
      }
      draw();
      try {
        const result = await api('v1/master/seek', {seconds: Math.round(t * 10) / 10});
        if (result?.accepted === false) throw Error(result.reason || 'Master did not move');
        note.dataset.kind = ''; note.textContent = '';
      } catch (e) {
        S.jump = null; jump.hidden = true; note.dataset.kind = 'error'; note.textContent = e.message; draw();
        setTimeout(() => { if (note.dataset.kind === 'error') { note.dataset.kind = ''; note.textContent = ''; } }, 8000);
        return;
      }
      setTimeout(() => VV.poke('v1/master'), 700);
    }
    // Presses gather: three quick +30s are one jump of 90 s.
    function nudge(by) {
      if (!S.onAir || S.held) return;
      const base = S.pending ? S.pending.to : position();
      clearTimeout(S.pending?.timer);
      S.pending = {to: clamp(base + by)};
      S.pending.timer = setTimeout(() => { if (S.pending) seekTo(S.pending.to); }, 450);
      draw();
    }
    top.onclick = () => seekTo(S.start);

    // The bar: hover for pictures, press and drag, let go to move master.
    const at = e => { const r = track.getBoundingClientRect(); return [S.full * Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(r.width, Math.max(0, e.clientX - r.left)), r.width]; };
    let hoverTimer = 0;
    function preview(t, x, width) {
      if (!S.item) return;
      hover.hidden = false;
      hover.style.left = Math.min(width - 90, Math.max(90, x)) + 'px';
      hoverTime.textContent = fmt.dur(t);
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => VV.stillInto(hoverImg, S.item.id, Math.floor(t / 10) * 10, 320), 90);
    }
    track.addEventListener('pointermove', e => {
      if (!S.onAir || S.held) return;
      const [t, x, w] = at(e);
      if (S.drag != null) { S.drag = t; draw(); }
      if (e.pointerType !== 'touch' || S.drag != null) preview(t, x, w);
    });
    track.addEventListener('pointerleave', () => { if (S.drag == null) hover.hidden = true; });
    track.addEventListener('pointerdown', e => {
      if (!S.onAir || S.held || e.button !== 0) return;
      const [t, x, w] = at(e);
      S.drag = t; track.setPointerCapture(e.pointerId); preview(t, x, w); draw(); e.preventDefault();
    });
    const release = e => {
      if (S.drag == null) return;
      const t = S.drag; S.drag = null; hover.hidden = true;
      if (e.type === 'pointerup') seekTo(t); else draw();
    };
    track.addEventListener('pointerup', release); track.addEventListener('pointercancel', release);
    track.addEventListener('keydown', e => {
      const by = {ArrowLeft: -10, ArrowRight: 10, ArrowDown: -10, ArrowUp: 10, PageDown: -300, PageUp: 300}[e.key];
      if (by != null) { e.preventDefault(); nudge(by * (e.shiftKey ? 6 : 1)); }
      else if (e.key === 'Home') { e.preventDefault(); seekTo(S.start); }
    });
    return {update, root};
  }

  /* The browser -------------------------------------------------------------------------------------- */
  // A show's ad breaks (a folder set up for them: Jellyfin's). "+ Add ads" on an episode opens its
  // strip: how long each break runs (15 s steps up to 3 min) and the scan that finds the breaks
  // (only when asked; what it found is kept). Play and Queue then ask for ad breaks, once the scan
  // found some.
  const BREAK = {least: 15, most: 180, step: 15};
  const SCANNING = ['scanning', 'waiting'];
  function browser({reload, rerender}) {
    const ads = new Map();   // item ID -> seconds of ads at each break, while Add ads is on for it
    const root = h('div', {class: 'lib'});
    const open = VV.store.get('libraryOpen', {});          // collection -> the group open in it
    const sections = VV.store.get('librarySections', {});  // group -> the season shown
    let collection = VV.store.get('libraryCollection', 'all'), last = '', ctx = null, data = null, roots = [];

    function showItem(file) {
      const item = OnAir.recordingItem(file);
      Object.defineProperty(item, 'target', {enumerable: true, get() {
        const found = file.ad_breaks, seconds = ads.get(file.id);
        return {source_id: 'library', channel_id: file.id, ...(seconds && found?.state === 'ok' ? {ad_breaks: seconds} : {})};
      }});
      if (file.ad_breaks?.state === 'ok') item.ad_count = file.ad_breaks.at.length;
      return item;
    }
    const itemFor = file => file.ad_breaks ? showItem(file) : OnAir.recordingItem(file);
    function adsButton(file) {
      const on = ads.has(file.id);
      const b = h('button', {type: 'button', class: 'sm' + (on ? ' primary' : ' quiet'), 'aria-pressed': String(on), 'aria-label': (on ? 'Remove ads from ' : 'Add ads to ') + VV.mediaName(file)},
        on ? '✓ Ads' : '+ Ads');
      b.title = on ? 'My ads at its ad breaks: click to play it straight through' : 'Play My ads at its ad breaks';
      b.onclick = () => { if (on) ads.delete(file.id); else ads.set(file.id, VV.store.get('adBreakSeconds', 60)); rerender(); };
      return b;
    }
    function breakFinding(found) {
      const n = found.at.length;
      return {ok: n + (n === 1 ? ' ad break' : ' ad breaks') + ' · at ' + found.at.map(t => fmt.dur(t)).join(', '),
        none: 'No ad breaks found in this file: it plays straight through.',
        failed: 'The scan failed' + (found.reason ? ': ' + found.reason : '') + '.',
        scanning: 'Scanning for ad breaks… about half a minute.', waiting: 'Waiting to scan…',
        not_scanned: 'Not scanned yet: the scan finds where the show fades to black for its breaks.'}[found.state] || found.state;
    }
    function adsStrip(file) {
      const seconds = ads.get(file.id), found = file.ad_breaks;
      const shown = h('strong', {class: 'mono'}, fmt.dur(seconds));
      const length = h('input', {type: 'range', min: BREAK.least, max: BREAK.most, step: BREAK.step, value: seconds,
        'aria-label': 'How long each ad break runs', style: {width: '160px'}});
      length.oninput = () => { const v = Number(length.value); ads.set(file.id, v); VV.store.set('adBreakSeconds', v); shown.textContent = fmt.dur(v); };
      const scanning = SCANNING.includes(found.state);
      const scan = h('button', {type: 'button', class: 'sm' + (found.state === 'not_scanned' ? ' primary' : ' quiet'), disabled: scanning},
        found.state === 'not_scanned' ? 'Scan for ad breaks' : scanning ? 'Scanning…' : 'Scan again');
      scan.onclick = async () => {
        scan.disabled = true;
        try { replaceItem(await api('v1/sources/library/scan', {channel_id: file.id})); rerender(); watchScans(); }
        catch (e) { toast(e.message, {error: true}); scan.disabled = false; }
      };
      const finding = h('small', {class: found.state === 'failed' ? 'warn' : '', role: 'status'}, breakFinding(found),
        found.state !== 'ok' && !scanning ? ' Until it has breaks, Play and Queue put it on without ads.' : '');
      return h('li', {class: 'media-ads'},
        h('label', {class: 'ads-length'}, h('span', {class: 'label'}, 'Each break'), length, shown),
        h('div', {class: 'ads-scan'}, scan, finding));
    }
    function replaceItem(item) { if (data?.items) data.items = data.items.map(i => i.id === item.id ? item : i); }
    let scanTimer = null;
    function watchScans() {
      if (scanTimer) return;
      scanTimer = setInterval(async () => {
        try {
          const fresh = await api('v1/sources/library/programs');
          reload(fresh);
          if (!(fresh.items || []).some(i => SCANNING.includes(i.ad_breaks?.state))) { clearInterval(scanTimer); scanTimer = null; }
        } catch {}
      }, 3000);
    }
    async function queueAll(items, button) {
      button.disabled = true;
      try {
        for (const item of items) await api('v1/queue', {target: itemFor(item).target, release_type: 'after_current'});
        toast('Added ' + items.length + ' to the end of Up next, in order.', {ok: true});
      } catch (e) { toast(e.message, {error: true}); }
      finally { button.disabled = false; VV.poke('v1/queue'); }
    }

    // One file: its picture, what it is, how long, its ad breaks, what master is doing with it.
    function row(item, {group = null} = {}) {
      const t = target(item), master = ctx.master || {};
      const onAir = same(master.on_air, t), prepared = same(master.prepared, t);
      const img = h('img', {alt: '', loading: 'lazy'});
      VV.stillInto(img, item.id, VV.posterAt(item), 160, {lazy: true});
      const e = item.episode;
      const code = e ? VV.episodeCode(e) : item.aired ? fmt.day(item.aired) : null;
      const name = e ? e.name || 'Episode ' + e.number
        : item.aired ? [item.channel, fmt.clock(item.aired), item.variant ? '(' + item.variant + ')' : null].filter(Boolean).join(' · ')
        : item.title;
      const found = item.ad_breaks?.state === 'ok' ? item.ad_breaks.at : [];
      const facts = [item.probe === 'pending' ? 'Checking file…' : item.duration ? fmt.dur(item.duration) : 'Length unknown',
        item.video?.height ? item.video.height + 'p' : null, item.bytes ? (item.bytes / 1e9).toFixed(item.bytes >= 1e10 ? 0 : 1) + ' GB' : null,
        found.length ? found.length + (found.length === 1 ? ' ad break' : ' ad breaks') : null, group ? group.name + (item._section ? ' · ' + item._section : '') : null];
      const bar = item.duration ? h('div', {class: 'lib-mini'}, onAir && master.on_air.media?.position_seconds != null
        ? h('i', {class: 'lib-mini-fill', style: {width: Math.min(100, 100 * master.on_air.media.position_seconds / item.duration) + '%'}}) : null,
        ...found.map(at => h('b', {style: {left: 100 * at / item.duration + '%'}, title: 'Ad break at ' + fmt.dur(at)}))) : null;
      const status = onAir ? h('small', {class: 'lib-status pgm'}, 'On master · ' + fmt.dur(master.on_air.media?.position_seconds) + ' / ' + fmt.dur(master.on_air.media?.file_seconds || master.on_air.media?.duration_seconds))
        : prepared ? h('small', {class: 'lib-status pvw'}, master.prepared.after_input_id ? 'Cued · plays when the current file ends' : 'Cued at its start for Up next')
        : item.playable === false ? h('small', {class: 'lib-status warn'}, 'Cannot play: ' + (item.reason || 'unsupported')) : null;
      const playable = ctx.queue?.master_queue && item.playable !== false;
      const actions = playable ? OnAir.buttons(itemFor(item)) : h('div', {class: 'actions'});
      if (playable && item.ad_breaks) actions.append(adsButton(item));
      const li = h('li', {class: 'lib-row', data: {live: String(onAir), cued: String(prepared), id: item.id}},
        h('div', {class: 'lib-thumb'}, img, onAir ? h('span', {class: 'chip solid pgm lib-onair'}, 'On air') : null),
        h('div', {class: 'lib-what'}, h('div', {class: 'lib-name'}, code ? h('span', {class: 'lib-code mono'}, code) : null, h('strong', name)),
          h('small', {class: 'muted'}, facts.filter(Boolean).join(' · ')), bar, status),
        actions);
      return [li, playable && item.ad_breaks && ads.has(item.id) ? adsStrip(item) : null];
    }

    function tile(group, active, showRoot) {
      const live = group.items.find(i => same(ctx.master?.on_air, target(i)));
      const cued = !live && group.items.some(i => same(ctx.master?.prepared, target(i)));
      const face = live || group.items.find(i => i.playable !== false && i.duration) || group.items[0];
      const img = h('img', {alt: '', loading: 'lazy'});
      VV.stillInto(img, face.id, VV.posterAt(face), 320, {lazy: true});
      const b = h('button', {type: 'button', class: 'lib-tile', 'aria-pressed': String(active), 'aria-expanded': String(active), data: {group: group.key}},
        h('div', {class: 'lib-thumb'}, img, live ? h('span', {class: 'chip solid pgm lib-onair'}, 'On air') : cued ? h('span', {class: 'chip pvw lib-onair'}, 'Cued') : null),
        h('strong', {class: 'clip'}, group.name), h('small', {class: 'muted'}, (showRoot ? group.root.name + ' · ' : '') + countText(group)));
      b.onclick = () => { open[collection] = active ? null : group.key; VV.store.set('libraryOpen', open); last = ''; rerender(); };
      return b;
    }

    function groupPanel(group) {
      const names = [...group.sections.keys()];
      const live = group.items.find(i => same(ctx.master?.on_air, target(i)));
      let shown = sections[group.key];
      if (names.length > 1 && (shown === undefined || (shown !== '*' && !names.includes(shown)))) shown = live ? live._section : names[0];
      if (names.length <= 1) shown = '*';
      const items = shown === '*' ? group.items : group.sections.get(shown) || [];
      const seg = names.length > 1 ? h('div', {class: 'seg lib-seasons', role: 'tablist', 'aria-label': 'Seasons of ' + group.name}) : null;
      if (seg) {
        for (const [value, text] of [...names.map(n => [n, sectionShort(n) + ' · ' + group.sections.get(n).length]), ['*', 'All']]) {
          const on = value === shown, b = h('button', {type: 'button', role: 'tab', 'aria-selected': String(on)}, text);
          if (live && value === live._section) b.append(h('span', {class: 'lamp pgm', style: {marginLeft: '6px', width: '7px', height: '7px'}}));
          b.onclick = () => { sections[group.key] = value; VV.store.set('librarySections', sections); last = ''; rerender(); };
          seg.append(b);
        }
      }
      const playable = items.filter(i => i.playable !== false);
      const tools = h('div', {class: 'end'});
      if (ctx.queue?.master_queue && playable.length) {
        const surprise = h('button', {type: 'button', class: 'sm', title: 'A random ' + (group.kind === 'show' ? 'episode' : 'one') + ' from ' + (shown === '*' ? group.name : shown)}, '🎲 Surprise me');
        surprise.onclick = () => OnAir.open(itemFor(playable[Math.floor(Math.random() * playable.length)]), {action: 'now'});
        tools.append(surprise);
        if (playable.length > 1) {
          const ordered = group.kind === 'programme'   // recordings oldest first
            ? [...playable].sort((a, b) => (a.aired || 0) - (b.aired || 0) || naturally.compare(a.path, b.path)) : playable;
          const all = h('button', {type: 'button', class: 'sm', 'aria-label': 'Add all of ' + (shown === '*' ? group.name : group.name + ' ' + shown) + ' to the queue in order'},
            '+ Add ' + playable.length + ' to queue');
          all.title = 'To the end of Up next, ' + (group.kind === 'programme' ? 'oldest first' : 'in order');
          all.onclick = () => queueAll(ordered, all); tools.append(all);
        }
      }
      const list = h('ol', {class: 'lib-rows'});
      for (const item of items) list.append(...row(item).filter(Boolean));
      return h('div', {class: 'lib-group', data: {group: group.key}},
        h('div', {class: 'lib-group-head'}, h('div', h('h3', group.name), h('small', {class: 'muted'}, group.root.name + ' · ' + countText(group))), tools),
        seg, items.length ? list : h('p', {class: 'hint', style: {padding: '12px 16px'}}, 'Nothing here.'));
    }

    // A search: every file it finds, by group, the first 150.
    function results(query) {
      const words = query.split(/\s+/).filter(Boolean), out = h('div', {class: 'lib-results'});
      let shown = 0, total = 0;
      for (const r of roots) for (const g of r.list) {
        if (collection !== 'all' && r.id !== collection) continue;
        const found = g.items.filter(i => { const text = [g.name, i._section, i.title, VV.mediaName(i), i.channel, i.path].filter(Boolean).join(' ').toLowerCase(); return words.every(w => text.includes(w)); });
        if (!found.length) continue;
        total += found.length;
        if (shown >= 150) continue;
        const list = h('ol', {class: 'lib-rows'});
        for (const item of found.slice(0, 150 - shown)) { list.append(...row(item).filter(Boolean)); shown++; }
        out.append(h('div', {class: 'lib-group-head'}, h('div', h('h3', g.name), h('small', {class: 'muted'}, r.name + ' · ' + found.length + ' found'))), list);
      }
      if (!total) out.append(h('p', {class: 'hint', style: {padding: '14px 16px'}}, 'No matching files.'));
      else if (total > shown) out.append(h('p', {class: 'hint', style: {padding: '10px 16px'}}, total - shown + ' more: add a word to narrow it.'));
      return out;
    }

    function render(head, body, fresh, context) {
      data = fresh; ctx = context;
      if (data.roots) head.append(h('small', {class: 'muted'}, data.roots.map(r => r.name + ' · ' + (r.available ? r.count + ' files' : r.error || 'unavailable')).join(' · ')));
      const m = ctx.master || {};
      const signature = JSON.stringify([collection, ctx.query, open, sections, !!ctx.queue?.master_queue, [...ads], m.on_air?.channel_id, m.on_air?.id,
        m.prepared?.channel_id, m.prepared?.after_input_id, data.error, data.roots,
        (data.items || []).map(i => [i.id, i.probe, i.playable, i.duration, i.ad_breaks?.state, i.ad_breaks?.at?.length])]);
      if (signature !== last) { last = signature; build(); }
      body.append(root);
    }
    function build() {
      roots = catalog(data);
      if (collection !== 'all' && !roots.some(r => r.id === collection)) collection = 'all';
      const problems = [data.error, ...(data.roots || []).filter(r => r.error).map(r => r.name + ': ' + r.error)].filter(Boolean);
      const seg = h('div', {class: 'seg', role: 'tablist', 'aria-label': 'Library collections'});
      for (const [value, text, count] of [['all', 'All', roots.reduce((n, r) => n + r.items, 0)], ...roots.map(r => [r.id, r.name, r.items])]) {
        const b = h('button', {type: 'button', role: 'tab', 'aria-selected': String(value === collection)}, text, h('span', {class: 'count'}, ' ' + count));
        b.onclick = () => { collection = value; VV.store.set('libraryCollection', value); last = ''; rerender(); };
        seg.append(b);
      }
      const parts = [h('div', {class: 'lib-bar'}, seg),
        problems.length ? h('div', {style: {padding: '0 16px 10px'}}, problems.map(p => h('p', {class: 'note warn small'}, p))) : null];
      if (!(data.items || []).length) parts.push(h('p', {class: 'hint', style: {padding: '14px 16px'}}, 'No finished files in the library yet. Recordings appear here once TV-Thing finishes them.'));
      else if (ctx.query) parts.push(results(ctx.query));
      else {
        const shelf = h('div', {class: 'lib-shelf'}), here = roots.filter(r => collection === 'all' || r.id === collection);
        const groups = here.flatMap(r => r.list);
        const want = open[collection], active = groups.find(g => g.key === want) || null;
        for (const g of groups) shelf.append(tile(g, g === active, collection === 'all' && roots.length > 1));
        parts.push(shelf);
        if (active) parts.push(groupPanel(active));
        else parts.push(h('p', {class: 'hint lib-pick'}, 'Pick a show or folder for its episodes. Search ( / ) finds any file.'));
      }
      VV.fill(root, ...parts);
    }
    return {render, root, catalog: () => roots};
  }

  return {transport, browser, catalog, nextOf};
})();
