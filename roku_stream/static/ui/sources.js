// Sources: every channel, game and recording, with the three ways on air beside each.
(() => {
  'use strict';
  const {h, api, fmt, toast, label, same, ROKU, icon, ICONS} = VV;
  const id = name => document.getElementById(name);
  const state = {sources: [], programs: VV.known.programs, filter: VV.store.get('sourcesFilter', 'all'), query: '', busy: false, master: {}, queue: null};
  const isRoku = sid => ROKU.includes(sid);
  const matchesSource = sid => state.filter === 'all' || state.filter === sid || (state.filter === 'roku' && isRoku(sid));
  UpNext.mount(id('queue-host'), {compact: true});
  OnAir.configure({refresh: async () => {}});

  // What a row puts on air: OnAir names channels, games, programs and recordings alike.
  const {guideItem, recordingItem} = OnAir;

  function sourceGroups() {
    const groups = state.sources.filter(s => !isRoku(s.id)), roku = state.sources.filter(s => isRoku(s.id));
    if (roku.length) groups.push({id: 'roku', name: 'Roku', configured: roku.some(s => s.configured), availability: roku.filter(s => s.configured).map(s => s.name).join(' · ')});
    return groups;
  }
  function selectedTarget(group, select) {
    if (group.id === 'roku') { try { return JSON.parse(select.value); } catch { return null; } }
    return {source_id: group.id, channel_id: select.value};
  }
  function cardItem(group, select) {
    const target = selectedTarget(group, select); if (!target) return null;
    const source = state.sources.find(s => s.id === target.source_id), data = state.programs.get(target.source_id);
    const channel = data?.channels?.find(c => String(c.id) === String(target.channel_id));
    return source && channel ? guideItem(source, channel, data) : null;
  }

  /* The source list ------------------------------------------------------------------------------------- */
  function renderNav() {
    const nav = id('sources'); nav.replaceChildren();
    for (const s of [{id: 'all', name: 'All sources', availability: 'Everything'}, ...sourceGroups(), {id: 'sports', name: 'Sports', availability: 'Games by league'}]) {
      const b = h('button', {type: 'button', 'aria-pressed': String(s.id === state.filter), data: {source: s.id}}, h('strong', s.name), h('small', s.configured === false ? 'Not configured' : s.availability || ''));
      b.onclick = () => { state.filter = s.id; VV.store.set('sourcesFilter', s.id); renderNav(); renderGuide(); renderCards(); };
      nav.append(b);
    }
  }

  /* Source cards: a channel picker and a live preview per source ------------------------------------------- */
  const cards = new Map();
  function stopInput(card) {
    card.generation++; if (card.player) { card.player.destroy(); card.player = null; }
    card.video.pause(); card.video.removeAttribute('src'); card.video.load(); card.key = null; card.started = 0;
  }
  async function startInput(card, target) {
    stopInput(card); card.key = target.id; const mine = card.generation;
    card.status.textContent = 'Loading source preview…';
    try {
      const player = await VV.play(card.video, 'v1/inputs/' + encodeURIComponent(target.id) + '/media/index.m3u8',
        {backBufferLength: 0, maxBufferLength: 4, maxMaxBufferLength: 8, liveSyncDurationCount: 1});
      if (card.generation !== mine) { player.destroy(); return; }
      card.player = player;
      player.on?.(window.Hls?.Events.ERROR, (_e, data) => { if (data.fatal && card.generation === mine) { stopInput(card); card.failed = target.id; card.status.textContent = 'Preview unavailable · retry'; renderCards(); } });
      player.on?.(window.Hls?.Events.MANIFEST_PARSED, () => { if (card.generation === mine) card.video.play().catch(() => { card.status.textContent = 'Press play to preview'; }); });
    } catch (e) { if (card.generation === mine) { card.status.textContent = e.message; card.failed = target.id; } }
  }
  function renderCards() {
    const sports = state.filter === 'sports';
    id('source-cards').hidden = sports;
    for (const group of sourceGroups().filter(s => s.configured && s.id !== 'library')) {
      const roku = group.id === 'roku';
      let card = cards.get(group.id);
      if (!card) {
        const select = h('select', {'aria-label': roku ? 'Roku channel or game' : group.name + ' channel'});
        const play = h('button', {class: 'take sm', type: 'button', 'aria-label': 'Play the selected ' + group.name + ' channel now'}, '▶ Play now');
        const queue = h('button', {class: 'sm', type: 'button', 'aria-label': 'Add the selected ' + group.name + ' channel to the queue'}, '+ Add to queue');
        const retry = h('button', {class: 'sm quiet', type: 'button'}, 'Retry preview');
        const status = h('small', {class: 'tiny muted', role: 'status'}, 'Preview idle');
        const video = h('video', {controls: true, muted: true, playsInline: true, hidden: true, 'aria-label': group.name + ' source preview'});
        const lamp = h('span', {class: 'lamp'}), note = h('p', {class: 'small muted'});
        const offAir = TestCard.create(roku ? 'roku' : group.id);
        const known = roku ? h('p', {class: 'tiny muted'}) : null;
        const root = h('article', {class: 'panel input-card', data: {source: group.id}},
          h('div', {class: 'head'}, lamp, h('h2', group.name)),
          h('div', {class: 'body stack tight'}, select, h('div', {class: 'screen'}, offAir, video), status, note, known, h('div', {class: 'actions'}, play, queue, retry)));
        card = {root, select, play, queue, retry, video, status, offAir, lamp, note, known, generation: 0, key: null, failed: null, signature: null, started: 0};
        cards.set(group.id, card); id('source-cards').append(root);
        play.onclick = () => { const item = cardItem(group, select); if (item) OnAir.open(item, {action: 'now'}); };
        queue.onclick = async () => { const item = cardItem(group, select); if (!item) return; queue.disabled = true; try { await OnAir.add(item); } catch (e) { toast(e.message, {error: true}); } finally { queue.disabled = false; } };
        select.onchange = () => renderCards();
        retry.onclick = () => { card.failed = null; stopInput(card); renderCards(); };
        video.addEventListener('timeupdate', () => { card.started = Date.now(); status.textContent = 'Previewing · ' + (video.muted ? 'muted' : 'listening'); });
        video.addEventListener('volumechange', () => { if (!video.muted) document.querySelectorAll('video').forEach(v => { if (v !== video) v.muted = true; }); });
      }
      const providers = roku ? state.sources.filter(s => isRoku(s.id) && s.configured) : [group];
      const choices = providers.flatMap(provider => {
        const data = state.programs.get(provider.id);
        return (data?.channels || []).map(c => ({label: (c.number ? c.number + ' · ' : '') + c.name, provider: provider.name,
          target: {source_id: provider.id, channel_id: String(c.id), ...(['mlb', 'sunday-ticket', 'thursday-night-football', 'nhl', 'nwsl'].includes(provider.id) && data.date ? {date: data.date} : {})}}));
      });
      const signature = JSON.stringify(choices);
      if (signature !== card.signature) {
        const old = card.select.value; card.select.replaceChildren(); let optgroup;
        for (const choice of choices) {
          if (roku && optgroup?.label !== choice.provider) { optgroup = h('optgroup'); optgroup.label = choice.provider; card.select.append(optgroup); }
          const option = new Option(choice.label, roku ? JSON.stringify(choice.target) : choice.target.channel_id);
          (roku ? optgroup : card.select).append(option);
        }
        if ([...card.select.options].some(o => o.value === old)) card.select.value = old;
        else if (roku) { const current = state.master.roku_last_prepared?.target || state.master.prepared || state.master.on_air; const match = choices.find(c => same(c.target, current)); if (match) card.select.value = JSON.stringify(match.target); }
        card.signature = signature;
      }
      const belongs = target => roku ? isRoku(target?.source_id) : target?.source_id === group.id;
      const prepared = belongs(state.master.prepared) ? state.master.prepared : null;
      const onAir = belongs(state.master.on_air) ? state.master.on_air : null;
      const target = prepared || onAir;
      card.root.hidden = !matchesSource(group.id) || state.filter === 'sports';
      card.queue.hidden = card.play.hidden = !state.queue?.master_queue; card.queue.disabled = card.play.disabled = !choices.length;
      card.root.dataset.live = String(!!onAir);
      card.lamp.className = 'lamp ' + (onAir ? 'pgm' : prepared ? 'pvw' : '');
      card.note.textContent = target ? (prepared ? 'Prepared for Up next · ' : 'On master · ') + label(target)
        : state.master.operation?.state === 'pending' && belongs(state.master.operation.target) ? 'Preparing for Up next…'
        : roku ? 'One Roku: ' + providers.map(p => p.name).join(', ') + ' share this preview.' : 'Choose a channel, then play it now or add it to the queue.';
      if (roku) {
        const known = state.master.roku_last_prepared, selected = selectedTarget(group, card.select);
        const recent = known?.reusable && Date.now() / 1000 - known.prepared_at >= 0 && Date.now() / 1000 - known.prepared_at <= known.max_age_seconds;
        card.known.textContent = known ? 'Last known: ' + label(known.target) + ' · verified ' + fmt.when(known.prepared_at) + (!recent ? ' · ' + (known.reason || 'expired') : same(selected, known.target) ? ' · queuing it reuses this without navigating' : '') : 'No verified Roku state yet.';
      }
      if (!target || card.root.hidden) { if (card.key) stopInput(card); card.video.hidden = true; card.status.textContent = target ? 'Preview hidden' : 'Preview idle · shows while Up next prepares it or it is on master'; }
      else { card.video.hidden = false; if (card.key !== target.id && card.failed !== target.id) startInput(card, target); }
      card.offAir.hidden = !!target;
      card.retry.hidden = !target || card.failed !== target.id;
    }
    renderRoku();
  }
  setInterval(() => { for (const card of cards.values()) if (card.key && card.started && Date.now() - card.started > 3000) card.status.textContent = card.video.paused ? 'Preview paused' : 'Preview buffering…'; }, 1000);
  window.addEventListener('pagehide', () => { for (const c of cards.values()) stopInput(c); if (rokuTimer) clearInterval(rokuTimer); });

  /* Roku: TV Thing's Roku lane since 2026-10-06 -------------------------------------------------------------- */
  // The Roku's live picture (menus and all), its remote and its calibration are on TV Thing; this panel
  // says what the Roku is doing for master control and links there.
  let rokuPanel = null, rokuTimer = null;
  const tvThing = path => location.protocol + '//' + location.hostname + '/tv/' + path;
  function buildRoku() {
    const status = h('p', {class: 'small muted', id: 'roku-live-detail', role: 'status'}, 'Asking TV Thing…');
    const stop = h('button', {class: 'sm danger', type: 'button', id: 'stop-roku', hidden: true}, 'Stop');
    rokuPanel = h('section', {class: 'panel', id: 'roku-live', 'aria-label': 'The Roku in TV Thing'},
      h('div', {class: 'head'}, h('span', {class: 'lamp', id: 'roku-lamp'}), h('h2', 'Roku · TV Thing'),
        h('div', {class: 'end'}, stop, h('a', {class: 'btn sm', href: tvThing('#roku'), target: '_blank', rel: 'noopener'}, 'Watch and drive it →'))),
      h('div', {class: 'body stack tight'}, status,
        h('p', {class: 'tiny muted'}, 'TV Thing shows the Roku live, menus and all, with a remote and its own lock; its calibration is on ',
          h('a', {href: tvThing('roku.html'), target: '_blank', rel: 'noopener'}, 'TV Thing’s Roku page'), '.')));
    id('roku-host').append(rokuPanel);
    stop.onclick = async () => { try { await api('v1/operation/cancel', {}); loadRoku(); } catch (e) { status.textContent = e.message; } };
  }
  async function loadRoku() {
    try {
      const op = await api('v1/operation');
      const who = op.lock ? ' · held by ' + op.lock.owner : '';
      id('roku-live-detail').textContent = (op.active ? 'Navigating: ' + (op.message || op.phase) : op.selection?.manual ? 'Manual Roku (someone is using the remote)'
        : op.selection ? 'Showing ' + label({source_id: op.selection.source_id, channel_id: op.selection.channel_id}) : op.message || 'Roku idle') + who;
      id('roku-lamp').className = 'lamp ' + (op.active ? 'warn blink' : op.selection && !op.selection.manual ? 'pvw' : '');
      id('stop-roku').hidden = !op.active;
    } catch (e) { id('roku-live-detail').textContent = e.message; }
  }
  function renderRoku() {
    const configured = state.sources.some(s => isRoku(s.id) && s.configured);
    if (configured && !rokuPanel) buildRoku();
    if (!rokuPanel) return;
    const visible = state.sources.some(s => isRoku(s.id) && s.configured && matchesSource(s.id)) && state.filter !== 'sports' && state.filter !== 'all';
    const pending = state.master.operation?.state === 'pending' ? state.master.operation.target : null;
    const selecting = pending && isRoku(pending.source_id);
    rokuPanel.hidden = !(visible || selecting);
    if (!rokuPanel.hidden && !rokuTimer) { loadRoku(); rokuTimer = setInterval(() => { if (!document.hidden) loadRoku(); }, 3000); }
    else if (rokuPanel.hidden && rokuTimer) { clearInterval(rokuTimer); rokuTimer = null; }
  }

  /* The guide ------------------------------------------------------------------------------------------- */
  let sportsView = null;
  const PREVIEW_ROWS = 8, expanded = new Set();
  function programCell(program, title, source, channel, data) {
    const cell = h('div', {class: 'prog'}, h('span', {class: 'label'}, title));
    // An internet stream is live around the clock and has no listings.
    if (!program) { cell.append(h('small', data?.guide?.kind === 'streams' ? (title === 'Now' ? 'Live stream' : 'No listings') : 'Listings unavailable')); return cell; }
    cell.append(h('strong', program.title), h('small', fmt.when(program.start) + (program.end ? ' – ' + fmt.clock(program.end) : '')));
    if (program.status) cell.append(h('small', program.status));
    if (program.preferred_source) cell.append(h('small', 'Suggested source: ' + (program.preferred_source.label || program.preferred_source.provider)));
    if (program.end && program.start <= Date.now() / 1000 && program.end > Date.now() / 1000)
      cell.append(h('div', {class: 'meter'}, h('i', {style: {width: 100 * (Date.now() / 1000 - program.start) / (program.end - program.start) + '%'}})));
    if (state.queue?.master_queue && source && program.id && !channel.game && program.start > Date.now() / 1000) cell.append(OnAir.buttons(guideItem(source, channel, data, program)));
    return cell;
  }
  function renderGuide() {
    const sports = state.filter === 'sports';
    id('sports-view').hidden = !sports; id('search').hidden = sports;
    if (sports) {
      id('heading').textContent = 'Sports'; id('guide').replaceChildren();
      if (!sportsView && state.queue) { sportsView = OnAir.sports(id('sports-view')); sportsView.load(); }
      return;
    }
    id('heading').textContent = state.filter === 'all' ? 'All sources' : sourceGroups().find(s => s.id === state.filter)?.name || 'Sources';
    const guide = id('guide'); guide.replaceChildren();
    for (const source of state.sources.filter(s => matchesSource(s.id))) {
      const data = state.programs.get(source.id);
      const head = h('div', {class: 'head guide-head'}, h('h2', source.name));
      const body = h('div', {class: 'body flush'});
      const section = h('section', {class: 'panel source', data: {source: source.id}}, head, body);
      guide.append(section);
      if (source.selection) head.append(h('small', {class: 'muted'}, 'Tuner: ' + (source.selection.name || source.selection.number || 'unknown')));
      if (!source.configured) { body.append(h('p', {class: 'hint', style: {padding: '14px 16px'}}, 'Not configured.')); continue; }
      if (!data) { body.append(h('p', {class: 'hint', style: {padding: '14px 16px'}}, 'Loading listings…')); continue; }
      if (source.id === 'library') { renderLibrary(head, body, data); continue; }
      const warnings = [data.error, data.stale ? 'Showing cached listings: the source could not be refreshed.' : null, ...(data.warnings || [])].filter(Boolean);
      if (warnings.length) body.append(h('div', {style: {padding: '10px 16px'}}, warnings.map(w => h('p', {class: 'note warn small'}, w))));
      if (data.guide?.generated_at) head.append(h('small', {class: 'muted'}, 'Guide ' + fmt.when(data.guide.generated_at) + (Number.isFinite(data.guide.coverage_hours) ? ' · ' + data.guide.coverage_hours.toFixed(1) + ' h ahead' : '')));
      const all = (data.channels || []).filter(c => [c.name, c.number, c.now?.title, c.game?.title, ...(c.upcoming || []).map(p => p.title)].filter(Boolean).join(' ').toLowerCase().includes(state.query));
      head.append(h('span', {class: 'chip ghost', style: {marginLeft: 'auto'}}, all.length + ' ' + (all.length === 1 ? 'channel' : 'channels')));
      // In All sources, each source shows its first channels; searching or choosing the source shows every one.
      const short = state.filter === 'all' && !state.query && !expanded.has(source.id) && all.length > PREVIEW_ROWS;
      const rows = short ? all.slice(0, PREVIEW_ROWS) : all;
      if (!rows.length && !data.error) body.append(h('p', {class: 'hint', style: {padding: '14px 16px'}}, state.query ? 'No matching listings.' : 'No channels or games listed.'));
      for (const channel of rows) {
        const live = same(state.master.on_air, {source_id: source.id, channel_id: String(channel.id), date: state.master.on_air?.date});
        const name = h('div', {class: 'ch stack tight', style: {gap: '6px'}}, h('div', live ? h('span', {class: 'chip solid pgm', style: {marginBottom: '4px'}}, 'On air') : null,
          h('strong', channel.number || channel.name), channel.number ? h('small', channel.name) : null, channel.note ? h('small', {class: 'muted'}, channel.note) : null),
          state.queue?.master_queue ? OnAir.buttons(guideItem(source, channel, data), {compact: true}) : null);
        const now = programCell(channel.now || ((channel.game && !channel.upcoming.length) ? channel.game : null), channel.game && !channel.now ? 'Game status' : 'Now', source, channel, data);
        const upcoming = programCell(channel.upcoming[0], 'Next', source, channel, data);
        if (channel.upcoming.length > 1) {
          const list = h('ul');
          for (const p of channel.upcoming.slice(1)) list.append(h('li', h('span', fmt.when(p.start) + ' · ' + p.title),
            state.queue?.master_queue && p.id && !channel.game ? OnAir.buttons(guideItem(source, channel, data, p)) : null));
          upcoming.append(h('details', h('summary', 'Later · ' + (channel.upcoming.length - 1) + ' programs'), list));
        }
        body.append(h('div', {class: 'grow-row row-channel', data: {channel: channel.id}}, name, now, upcoming));
      }
      if (short) {
        const more = h('button', {class: 'sm quiet', type: 'button'}, 'Show all ' + all.length + ' channels');
        more.onclick = () => { expanded.add(source.id); renderGuide(); };
        body.append(h('div', {style: {padding: '10px 16px', borderTop: '1px solid var(--line)'}}, more));
      }
    }
  }
  /* The Media Library (library.js): the file on master with its transport, and the browser ----------- */
  const library = Library.browser({
    reload: data => { state.programs.set('library', data); renderGuide(); transport.update(state.master, data); },
    rerender: () => renderGuide(),
  });
  const transport = Library.transport(id('transport-host'));
  // What the library marks (On air, Cued) as it was last drawn: master's changes redraw it.
  const libraryMark = master => [master?.on_air?.source_id === 'library' ? master.on_air.id : null, master?.prepared?.source_id === 'library' ? master.prepared.id : null].join();
  let lastLibrary = '';
  function renderLibrary(head, body, data) {
    lastLibrary = libraryMark(state.master);
    library.render(head, body, data, {query: state.query, master: state.master, queue: state.queue});
    transport.update(state.master, data);   // names and next episodes, now that the listing is here
  }

  /* Loading ----------------------------------------------------------------------------------------------- */
  async function refresh() {
    if (state.busy) return; state.busy = true; id('refresh').disabled = true; id('status').textContent = 'Refreshing listings…';
    try {
      const catalog = await api('v1/sources');
      state.sources = catalog.sources.filter(s => s.id !== 'tv-thing-analog'); VV.known.sources = state.sources;
      state.master = catalog.master || state.master;
      renderNav(); renderGuide(); renderCards();
      const results = await Promise.allSettled(state.sources.filter(s => s.configured).map(async source => {
        try { state.programs.set(source.id, await api('v1/sources/' + encodeURIComponent(source.id) + '/programs')); }
        catch (e) { const previous = state.programs.get(source.id); state.programs.set(source.id, {...previous, stale: !!previous, error: e.message}); throw e; }
        finally { renderGuide(); renderCards(); }
      }));
      const failed = results.filter(r => r.status === 'rejected').length;
      id('status').textContent = failed ? failed + ' source(s) could not be refreshed; the rest are current.' : catalog.warnings?.length ? catalog.warnings.join(' · ') : 'Listings updated ' + fmt.clock(new Date()) + ' · times in your time zone';
    } catch (e) { id('status').textContent = 'Could not refresh sources: ' + e.message; }
    finally { state.busy = false; id('refresh').disabled = false; }
  }
  id('search').oninput = e => { state.query = e.target.value.toLowerCase().trim(); renderGuide(); };
  id('refresh').onclick = refresh;
  // Master every 2 s: the transport, the previews, and the library's On air and Cued marks when they change.
  VV.watch('v1/master', 2000, (data, w) => {
    if (w.error) return;
    state.master = data; renderCards();
    transport.update(data, state.programs.get('library'));
    if (libraryMark(data) !== lastLibrary && ['all', 'library'].includes(state.filter) && state.programs.get('library')) renderGuide();
  });
  let lastQueue = '';
  VV.watch('v1/queue', 2000, (data, w) => {
    if (w.error) return;
    const first = !state.queue; state.queue = data;
    const signature = String(data.master_queue);
    if (first || signature !== lastQueue) { lastQueue = signature; renderGuide(); renderCards(); }
  });
  VV.watch('v1/production', 30000, data => TestCard.set(data.cards));
  // Recording progress and new files: the library listing every 15 s while it is shown.
  setInterval(async () => {
    if (document.hidden || state.busy || !['all', 'library'].includes(state.filter) || !state.sources.some(s => s.id === 'library' && s.configured)) return;
    try { const data = await api('v1/sources/library/programs'); state.programs.set('library', data); renderGuide(); transport.update(state.master, data); } catch {}
  }, 15000);
  setInterval(() => { if (!document.hidden) refresh(); }, 120000);
  document.addEventListener('vv:auth', refresh);
  VV.commands.add({id: 'sources:refresh', title: 'Refresh listings', group: 'Sources', keys: 'r', run: refresh},
    ...['all', 'library', 'roku', 'sports'].map(f => ({id: 'sources:filter:' + f, title: 'Show ' + ({all: 'all sources', library: 'the Media Library', roku: 'Roku sources', sports: 'Sports'}[f]), group: 'Sources',
      run: () => { state.filter = f; VV.store.set('sourcesFilter', f); renderNav(); renderGuide(); renderCards(); }})));
  refresh();
})();
