// ── EsaSim block ──────────────────────────────────────────────────────
// Ask the Cameras studio (ws-ask-the-cameras-studio) · version 12 · view, JavaScript: function render(ctx)
// One screen to run the demo: a prompt box (watch for / ask about the past), the open-camera list with a few selected, their live previews, the stack of things to detect, alerts with frames, and the two
// Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
// Saved: 2026-12-04
//
// Inputs   ctx.input("id") gives { files, stream }; ctx.rows("id"), ctx.json("id"), ctx.text("id")
//   live        Stream                    Live · Camera watcher's Live telemetry: frame, state, event, answer, desc
// Settings ctx.params.key
//   watcher_node text      Watcher node = "watch"
//   catalog     text      Camera list (asset) = "cameras/cameras.json"
//   max_cameras number    Most cameras at once = 4
// EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
// ── end of EsaSim block header ────────────────────────────────────────

/* Ask the Cameras · studio. One screen: the prompt box, the list of open cameras (a few selected), their live previews,
 * the stack of things to detect, the alerts and the metrics of the two-layer design.
 * Before a run: pick cameras, add prompts, Start watching (ctx.run starts the Camera watcher with them).
 * During the run: every prompt, removal and camera change is sent to the running watcher (ctx.send 'control'). */
function render(ctx) {
  try { studio(ctx); } catch (e) {
    ctx.el.innerHTML = '<pre style="color:#ff6b6b;background:#0d1117;padding:14px;white-space:pre-wrap;font:12px monospace">Ask the Cameras studio failed to start:\n' +
      String(e && e.stack || e).replace(/</g, '&lt;') + '</pre>';
  }
}
function studio(ctx) {
  var NODE = ctx.params.watcher_node || 'watch';
  var CATALOG = ctx.params.catalog || 'cameras/cameras.json';
  var MAXCAM = +ctx.params.max_cameras || 4;
  var S = ctx.state || {};
  var st = { sel: S.sel || null, stack: S.stack || [], mode: S.mode || 'watch', pf: S.pf || 1 };
  var catalog = [], frames = {}, state = null, events = [], seenEv = {}, answers = [], seenAns = {}, descs = {}, busy = false, msg = '';

  function persist(sync) { try { ctx.saveState && ctx.saveState({ sel: st.sel, stack: st.stack, mode: st.mode, pf: st.pf }, !!sync); } catch (e) {} }
  function running() { return !!(ctx.run && ctx.run.active); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  /* the same routing as the watcher, to show the layer before the run starts */
  var COCO = 'person people persons pedestrian pedestrians bicycle bicycles bike bikes cyclist cyclists car cars motorcycle motorcycles bus buses truck trucks dog dogs horse horses boat boats umbrella umbrellas vehicle vehicles'.split(' ');
  function layerOf(t) {
    t = String(t).toLowerCase().replace(/[?.!]+$/, '');
    var m = t.match(/(more than|over|above|at least|fewer than|less than|under|below|>=|<=|>|<)\s*(\d+)\s+([a-z]+)/);
    if (m && COCO.indexOf(m[3]) >= 0) {
      var rest = (t.slice(0, m.index) + t.slice(m.index + m[0].length)).replace(/\b(alert|me|if|when|there|are|is|show|moments|with|in|the|frame|any|camera|on)\b/g, '');
      if (!/[a-z]{3,}/.test(rest)) return 'detector';
    }
    var w = t.replace(/\b(alert|me|if|when|there|is|are|a|an|any|the|show|tell|notify|see|you|appears?|in|on|frame|camera|someone|some)\b/g, ' ').trim().split(/\s+/);
    return (w.length === 1 && COCO.indexOf(w[0]) >= 0) ? 'detector' : 'vlm';
  }

  /* ---------------------------------------------------------------- layout */
  ctx.el.innerHTML = '' +
    '<style>' +
    '.ac{--bg:#0d1117;--pn:#151b23;--pn2:#1c2430;--ln:#2a3441;--tx:#e6edf3;--mu:#8b98a8;--ac:#3fb6ff;--ok:#3ddc97;--vl:#b48cff;--wa:#ffb547;--bad:#ff6b6b;' +
    'font:13px/1.4 Inter,system-ui,Segoe UI,sans-serif;color:var(--tx);background:var(--bg);min-height:820px;height:100vh;display:flex;border-radius:12px;flex-direction:column;gap:10px;padding:12px;box-sizing:border-box;overflow:hidden}' +
    '.ac.light{--bg:#f5f7fa;--pn:#fff;--pn2:#eef2f6;--ln:#d9e0e8;--tx:#16202b;--mu:#5c6b7c}' +
    '.ac *{box-sizing:border-box}.ac h3{margin:0 0 8px;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--mu);font-weight:600;display:flex;justify-content:space-between;align-items:center}' +
    '.hd{display:flex;align-items:center;gap:12px}.hd .t{font-size:18px;font-weight:700}.hd .s{color:var(--mu);font-size:12px}.hd .sp{flex:1}' +
    '.pill{padding:3px 10px;border-radius:99px;background:var(--pn2);color:var(--mu);font-size:12px;white-space:nowrap}.pill.on{background:rgba(61,220,151,.15);color:var(--ok)}' +
    '.btn{border:0;border-radius:8px;padding:8px 14px;font-weight:600;cursor:pointer;background:var(--ac);color:#04121d}.btn:disabled{opacity:.45;cursor:default}.btn.stop{background:var(--bad);color:#fff}.btn.gh{background:var(--pn2);color:var(--tx)}' +
    '.pr{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:10px;display:flex;flex-direction:column;gap:8px}' +
    '.prow{display:flex;gap:8px;align-items:center}.seg{display:flex;background:var(--pn2);border-radius:8px;padding:2px}.seg b{padding:6px 10px;border-radius:6px;cursor:pointer;color:var(--mu);font-weight:600;white-space:nowrap}.seg b.on{background:var(--pn);color:var(--tx);box-shadow:0 1px 2px rgba(0,0,0,.3)}' +
    '.pr input{flex:1;background:var(--bg);border:1px solid var(--ln);border-radius:8px;color:var(--tx);padding:9px 12px;font-size:14px;outline:none}.pr input:focus{border-color:var(--ac)}' +
    '.chips{display:flex;gap:6px;flex-wrap:wrap}.chip{padding:3px 9px;border-radius:99px;border:1px dashed var(--ln);color:var(--mu);cursor:pointer;font-size:12px}.chip:hover{color:var(--tx);border-color:var(--ac)}' +
    '.mn{flex:1;min-height:0;display:grid;grid-template-rows:minmax(0,1fr);grid-template-columns:270px 1fr 310px;gap:10px}.col{background:var(--pn);border:1px solid var(--ln);border-radius:12px;padding:10px;overflow:auto;min-height:0}' +
    '.cam{display:flex;gap:8px;padding:6px;border-radius:8px;cursor:pointer;border:1px solid transparent;margin-bottom:6px;align-items:center}.cam:hover{background:var(--pn2)}.cam.on{border-color:var(--ac);background:rgba(63,182,255,.08)}' +
    '.cam img{width:72px;height:42px;object-fit:cover;border-radius:5px;background:var(--pn2);flex:none}.cam .n{font-weight:600;font-size:12px;line-height:1.25;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}.cam>div{min-width:0}.cam .m{color:var(--mu);font-size:11px}.cam .ck{width:16px;height:16px;border-radius:4px;border:2px solid var(--ln);flex:none}.cam.on .ck{background:var(--ac);border-color:var(--ac)}' +
    '.lv{display:grid;gap:8px;height:calc(100% - 22px);min-height:0}.tile{position:relative;background:#000;border-radius:10px;overflow:hidden;min-height:0;display:flex;align-items:center;justify-content:center}' +
    '.tile img{width:100%;height:100%;object-fit:contain}.tile .cap{position:absolute;left:0;right:0;top:0;padding:6px 8px;background:linear-gradient(rgba(0,0,0,.7),transparent);color:#fff;font-size:12px;font-weight:600;display:flex;gap:6px;align-items:center}' +
    '.tile .cap i{width:7px;height:7px;border-radius:50%;background:var(--bad);display:inline-block}.tile .cap .nm{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;min-width:0}.tile .cap .c{margin-left:auto;font-weight:500;opacity:.9;white-space:nowrap;padding-left:8px}' +
    '.tile .ds{position:absolute;left:0;right:0;bottom:0;padding:16px 8px 6px;background:linear-gradient(transparent,rgba(0,0,0,.8));color:#dfe7ef;font-size:11.5px}.tile .ds b{color:var(--vl)}.tile .wait{color:#8b98a8;font-size:12px;padding:20px;text-align:center}' +
    '.it{display:flex;gap:8px;align-items:flex-start;padding:7px 8px;border-radius:8px;background:var(--pn2);margin-bottom:6px}.it .tx{flex:1}.it .tx div:first-child{font-weight:600}.it .sub{color:var(--mu);font-size:11px}.it .x{cursor:pointer;color:var(--mu);padding:0 2px}.it .x:hover{color:var(--bad)}' +
    '.lay{font-size:10px;font-weight:700;padding:2px 6px;border-radius:5px;white-space:nowrap}.lay.detector{background:rgba(61,220,151,.15);color:var(--ok)}.lay.vlm{background:rgba(180,140,255,.15);color:var(--vl)}.lay.keywords{background:var(--pn);color:var(--mu)}' +
    '.hit{background:var(--ok);color:#04121d;font-weight:700;border-radius:99px;padding:0 7px;font-size:11px}' +
    '.ev{display:flex;gap:8px;padding:6px;border-radius:8px;margin-bottom:6px;border-left:3px solid var(--wa);background:var(--pn2)}.ev img{width:84px;height:50px;object-fit:cover;border-radius:5px;flex:none}.ev .w{color:var(--mu);font-size:11px}' +
    '.an{padding:8px;border-radius:8px;margin-bottom:6px;border-left:3px solid var(--ac);background:var(--pn2)}.an .q{font-weight:600}.an ul{margin:4px 0 0 16px;padding:0;color:var(--mu);font-size:11.5px}' +
    '.mt{display:grid;grid-template-columns:repeat(9,1fr);gap:8px}.k{background:var(--pn);border:1px solid var(--ln);border-radius:10px;padding:8px 10px}.k .v{font-size:18px;font-weight:700}.k .l{color:var(--mu);font-size:11px}.k.hl{border-color:var(--ok)}.k.hl .v{color:var(--ok)}' +
    '.empty{color:var(--mu);font-size:12px;padding:6px}.msg{color:var(--wa);font-size:12px}' +
    '.pf{background:var(--pn2);color:var(--tx);border:1px solid var(--ln);border-radius:6px;font-size:11px;padding:1px 4px;margin-left:4px}' +
    '.ev{cursor:pointer}.ev:hover{background:var(--ln)}' +
    '.md{position:fixed;inset:0;background:rgba(5,8,12,.78);display:flex;align-items:center;justify-content:center;z-index:20;padding:18px}' +
    '.mdb{background:var(--pn);border:1px solid var(--ln);border-radius:14px;width:100%;max-width:1400px;max-height:100%;display:grid;grid-template-columns:minmax(0,1.6fr) minmax(320px,1fr);overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.5)}' +
    '.mdi{background:#000;display:flex;align-items:center;justify-content:center;min-height:300px;position:relative}.mdi img{max-width:100%;max-height:78vh;display:block}' +
    '.mdi .nav{position:absolute;top:50%;transform:translateY(-50%);background:rgba(0,0,0,.55);color:#fff;border:0;border-radius:50%;width:36px;height:36px;font-size:18px;cursor:pointer}.mdi .nav.l{left:10px}.mdi .nav.r{right:10px}' +
    '.mdm{padding:14px 16px;overflow:auto;max-height:86vh;font-size:12.5px}.mdm h4{margin:0 0 2px;font-size:16px}.mdm .sub{color:var(--mu);margin-bottom:10px}' +
    '.kv{display:grid;grid-template-columns:120px 1fr;gap:4px 10px;margin:8px 0}.kv b{color:var(--mu);font-weight:600}.kv span{word-break:break-word}' +
    '.mdm table{width:100%;border-collapse:collapse;font-size:11.5px;margin:6px 0}.mdm td,.mdm th{padding:3px 6px;border-bottom:1px solid var(--ln);text-align:left}.mdm th{color:var(--mu);font-weight:600}' +
    '.mdm pre{background:var(--bg);border:1px solid var(--ln);border-radius:8px;padding:8px;max-height:220px;overflow:auto;font-size:11px;white-space:pre-wrap;user-select:text}' +
    '.mdm .row{display:flex;gap:8px;align-items:center;margin-top:10px}.mdx{position:absolute;top:10px;right:12px;font-size:20px;color:#fff;cursor:pointer;z-index:2}' +
    '.chipc{display:inline-block;background:var(--pn2);border-radius:99px;padding:1px 8px;margin:0 4px 4px 0}' +
    '.cf{width:100%;margin:0 0 8px;background:var(--bg);border:1px solid var(--ln);border-radius:8px;color:var(--tx);padding:6px 9px;font-size:12px;outline:none}.cf:focus{border-color:var(--ac)}' +
    '</style>' +
    '<div class="ac" id="ac">' +
    ' <div class="hd"><div><div class="t">Ask the Cameras</div><div class="s">Edge detector on every frame · vision-language model only when the scene changes</div></div><div class="sp"></div>' +
    '  <span class="pill" id="pill">Not running</span><button class="btn" id="go">Start watching</button></div>' +
    ' <div class="mn"><div class="col"><h3><span>Cameras</span><span id="ncam"></span></h3><input id="cf" class="cf" placeholder="Filter: name or place"><div id="cams"></div></div>' +
    '  <div class="col"><h3><span>Live · heads blurred</span><span><span id="vst"></span> · preview <select id="pf" class="pf"><option value="1">1 fps</option><option value="2">2 fps</option><option value="5">5 fps</option><option value="10">10 fps</option></select></span></h3><div class="lv" id="lv"></div></div>' +
    '  <div class="col"><h3><span>Things to detect</span><span id="nst"></span></h3><div id="stk"></div><h3 style="margin-top:14px"><span>Alerts &amp; answers</span><span id="nev"></span></h3><div id="feed"></div></div></div>' +
    ' <div class="mt" id="mt"></div>' +
    ' <div class="pr"><div class="msg" id="msg"></div><div class="chips" id="chips"></div>' +
    '  <div class="prow"><div class="seg" id="seg"><b data-m="watch">Watch for</b><b data-m="ask">Ask about the past</b></div>' +
    '  <input id="q" placeholder="e.g. someone standing in the bike lane"><button class="btn" id="add">Add</button></div></div>' +
    ' <div class="md" id="md" style="display:none"><span class="mdx" id="mdx" title="Close (Esc)">✕</span><div class="mdb"><div class="mdi"><img id="mdimg" alt=""><button class="nav l" id="mdp" title="Newer (←)">‹</button><button class="nav r" id="mdn" title="Older (→)">›</button></div><div class="mdm" id="mdm"></div></div></div>' +
    '</div>';
  ctx.el.style.position = ctx.el.style.position || 'relative';
  var $ = function (id) { return ctx.el.querySelector('#' + id); };
  var CHIPS = { watch: ['more than 5 people', 'a delivery truck stopping', 'someone standing in the bike lane', 'a dog', 'a bus at the stop', 'more than 8 vehicles'],
    ask: ['When did a delivery truck stop here?', 'Show me moments with more than 5 people', 'Was anyone cycling?', 'When was the street empty?'] };

  function theme() { $('ac').classList.toggle('light', ctx.theme === 'light'); }
  theme();

  /* ---------------------------------------------------------------- catalog */
  function loadCatalog() {
    if (!ctx.assets) { $('cams').innerHTML = '<div class="empty">No project assets.</div>'; return; }
    Promise.resolve(ctx.assets.find(CATALOG)).then(function (a) {
      if (!a) throw new Error('missing');
      return ctx.assets.json(a);
    }).then(function (j) {
      catalog = (j && j.cameras) || [];
      if (!st.sel) st.sel = catalog.filter(function (c) { return c.default; }).map(function (c) { return c.id; });
      drawCams();
      drawLive();
      update();
    }).catch(function () {
      $('cams').innerHTML = '<div class="empty">No camera list yet: run <b>1 · Find open cameras</b>.</div>';
    });
  }
  var thumbUrl = {};
  function thumb(c, img) {
    if (thumbUrl[c.id]) { img.src = thumbUrl[c.id]; return; }
    Promise.resolve(ctx.assets.find(c.thumb)).then(function (a) { return a ? ctx.assets.url(a) : null; })
      .then(function (u) { if (u) { thumbUrl[c.id] = u; img.src = u; } }).catch(function () {});
  }
  function selCams() {
    return st.sel.map(function (id) { return catalog.filter(function (c) { return c.id === id; })[0]; }).filter(Boolean)
      .map(function (c) { return { id: c.id, name: c.name, url: c.url, place: c.place }; });
  }
  function drawCams() {
    var box = $('cams'); box.innerHTML = '';
    $('ncam').textContent = (st.sel || []).length + ' / ' + MAXCAM + ' selected · ' + catalog.length;
    var f = ($('cf').value || '').toLowerCase().trim();
    catalog.forEach(function (c) {
      var on = st.sel.indexOf(c.id) >= 0;
      if (f && !on && (c.name + ' ' + (c.place || '') + ' ' + (c.source || '')).toLowerCase().indexOf(f) < 0) return;
      var d = document.createElement('div');
      d.className = 'cam' + (on ? ' on' : '');
      d.innerHTML = '<span class="ck"></span><img alt=""><div><div class="n">' + esc(c.name) + '</div><div class="m">' + esc(c.place || '') +
        ' · ' + (c.people || 0) + ' 🚶 ' + (c.vehicles || 0) + ' 🚗</div></div>';
      thumb(c, d.querySelector('img'));
      d.onclick = function () {
        var i = st.sel.indexOf(c.id);
        if (i >= 0) st.sel.splice(i, 1);
        else { if (st.sel.length >= MAXCAM) { say('At most ' + MAXCAM + ' cameras at a time: deselect one first.'); return; } st.sel.push(c.id); }
        selChangedAt = Date.now();
        persist(); drawCams(); drawLive();
        if (running() && ctx.send) ctx.send('control', { op: 'cameras', cameras: selCams() }).catch(function (e) { say('Could not reach the watcher: ' + (e && e.message || e)); });
      };
      box.appendChild(d);
    });
  }

  /* ---------------------------------------------------------------- live previews */
  var tiles = {};
  function drawLive() {
    var box = $('lv'), ids = st.sel || [];
    var n = ids.length, cols = n <= 1 ? 1 : 2, rows = Math.max(1, Math.ceil(n / cols));
    box.style.gridTemplateColumns = 'repeat(' + cols + ',1fr)';
    box.style.gridTemplateRows = 'repeat(' + rows + ',1fr)';
    Object.keys(tiles).forEach(function (id) { if (ids.indexOf(id) < 0) { tiles[id].el.remove(); delete tiles[id]; } });
    if (!n) { box.innerHTML = '<div class="empty">Select up to ' + MAXCAM + ' cameras on the left.</div>'; tiles = {}; return; }
    var em = box.querySelector('.empty'); if (em) em.remove();
    ids.forEach(function (id) {
      if (tiles[id]) return;
      var c = catalog.filter(function (x) { return x.id === id; })[0] || { name: id };
      var el = document.createElement('div'); el.className = 'tile';
      el.innerHTML = '<img alt="" style="display:none"><div class="wait">' + (running() ? 'Connecting…' : 'Preview starts with the session') + '</div>' +
        '<div class="cap"><i></i><span class="nm"></span><span class="c"></span></div><div class="ds" style="display:none"></div>';
      el.querySelector('.nm').textContent = c.name;
      if (!running()) { var im0 = el.querySelector('img'); thumb(c, im0); im0.style.display = ''; im0.style.opacity = .45; }
      box.appendChild(el);
      tiles[id] = { el: el, t: 0 };
    });
    paintFrames();
  }
  function paintFrames() {
    Object.keys(tiles).forEach(function (id) {
      var f = frames[id], tl = tiles[id];
      if (f && f.t !== tl.t) {
        tl.t = f.t;
        var im = tl.el.querySelector('img'); im.src = 'data:image/jpeg;base64,' + f.jpg; im.style.display = ''; im.style.opacity = 1;
        var w = tl.el.querySelector('.wait'); if (w) w.remove();
        var cnt = f.counts || {}, ppl = cnt.person || 0, veh = (cnt.car || 0) + (cnt.truck || 0) + (cnt.bus || 0) + (cnt.motorcycle || 0);
        var ci = state && state.cameras ? state.cameras.filter(function (x) { return x.id === id; })[0] : null;
        tl.el.querySelector('.c').textContent = ppl + ' people · ' + veh + ' vehicles' + (ci && ci.fps_in ? ' · in ' + ci.fps_in + ' fps' + (ci.height ? ' @' + ci.height + 'p' : '') : '');
      }
      var d = descs[id];
      var ds = tl.el.querySelector('.ds');
      if (d) { ds.style.display = ''; ds.innerHTML = '<b>VLM ' + esc(d.time) + '</b> · ' + esc(d.text); }
    });
  }

  /* ---------------------------------------------------------------- stack, feed, metrics */
  function drawStack() {
    var box = $('stk'), live = state && state.watch && (running() || !st.stack.length) ? state.watch : null;
    var list = live || st.stack.map(function (s, k) { return { id: 'local' + k, text: s.text, layer: layerOf(s.text), hits: 0 }; });
    if (live) st.stack.forEach(function (s) {
      if (!live.some(function (w) { return w.text.toLowerCase() === s.text.toLowerCase(); })) list = list.concat([{ id: 'pending', text: s.text, layer: layerOf(s.text), hits: 0, pending: true }]);
    });
    $('nst').textContent = list.length ? list.length : '';
    if (!list.length) { box.innerHTML = '<div class="empty">Type what to watch for above. Counts and plain objects run on the detector; descriptions go to the VLM.</div>'; return; }
    box.innerHTML = '';
    list.forEach(function (w) {
      var d = document.createElement('div'); d.className = 'it';
      var last = w.last_hit ? 'last ' + new Date(w.last_hit * 1000).toLocaleTimeString() + ' · ' + esc(camName(w.last_cam)) : (w.pending ? 'sending…' : (running() ? 'watching…' : 'starts with the session'));
      d.innerHTML = '<span class="lay ' + w.layer + '">' + (w.layer === 'detector' ? '⚡ DETECTOR' : '🧠 VLM') + '</span><div class="tx"><div>' + esc(w.text) +
        '</div><div class="sub">' + last + '</div></div>' + (w.hits ? '<span class="hit">' + w.hits + '</span>' : '') + '<span class="x" title="Remove">✕</span>';
      d.querySelector('.x').onclick = function () {
        st.stack = st.stack.filter(function (s) { return s.text.toLowerCase() !== w.text.toLowerCase(); }); persist();
        if (running() && ctx.send && w.id && w.id.charAt(0) === 'w') ctx.send('control', { op: 'remove', id: w.id }).catch(function () {});
        if (state && state.watch) state.watch = state.watch.filter(function (x) { return x.id !== w.id; });
        drawStack();
      };
      box.appendChild(d);
    });
  }
  function camName(id) { var c = catalog.filter(function (x) { return x.id === id; })[0]; return c ? c.name : (id || ''); }
  function drawFeed() {
    var box = $('feed'), items = [];
    events.forEach(function (e) { items.push({ t: e.t, kind: 'ev', e: e }); });
    answers.forEach(function (a) { items.push({ t: a.t, kind: 'an', a: a }); });
    items.sort(function (a, b) { return b.t - a.t; });
    $('nev').textContent = events.length ? events.length + ' alerts' : '';
    if (!items.length) { box.innerHTML = '<div class="empty">Alerts appear here with the frame that triggered them.</div>'; return; }
    box.innerHTML = '';
    items.slice(0, 40).forEach(function (it) {
      var d = document.createElement('div');
      if (it.kind === 'ev') {
        var e = it.e; d.className = 'ev'; d.title = 'Open the frame and its details';
        (function (id) { d.onclick = function () { openEv(id); }; })(e.id);
        d.innerHTML = (e.thumb ? '<img src="data:image/jpeg;base64,' + e.thumb + '">' : '') + '<div><div><span class="lay ' + e.layer + '">' + (e.layer === 'detector' ? '⚡' : '🧠') + '</span> <b>' + esc(e.text) + '</b></div><div class="w">' + esc(e.time) + ' · ' +
          esc(e.cam_name) + (e.latency_s != null ? ' · ' + e.latency_s + ' s' : '') + '</div><div class="w">' + esc(e.why || '') + '</div></div>';
      } else {
        var a = it.a; d.className = 'an';
        d.innerHTML = '<div class="q">❓ ' + esc(a.q) + ' <span class="lay ' + a.layer + '">' + (a.layer === 'detector' ? '⚡ counts' : a.layer === 'vlm' ? '🧠 VLM' : 'keywords') + '</span></div><div>' + esc(a.text) + '</div>' +
          (a.hits && a.hits.length ? '<ul>' + a.hits.map(function (h) { return '<li>' + esc(h.time) + ' · ' + esc(h.cam_name) + (h.description ? ' — ' + esc(h.description) : h.value != null ? ' — ' + h.value : '') + '</li>'; }).join('') + '</ul>' : '');
      }
      box.appendChild(d);
    });
  }
  /* ---------------------------------------------------------------- alert details */
  var shown = null, images = {}, selChangedAt = 0, stackSentTo = null;
  function evList() { return events.slice().sort(function (a, b) { return b.t - a.t; }); }
  function openEv(id) {
    var L = evList(), i = -1;
    for (var k = 0; k < L.length; k++) if (L[k].id === id) i = k;
    if (i < 0) return;
    shown = id;
    var e = L[i], md = $('md');
    $('mdimg').src = 'data:image/jpeg;base64,' + (images[e.id] || e.image || e.thumb || '');
    $('mdp').style.visibility = i > 0 ? 'visible' : 'hidden';
    $('mdn').style.visibility = i < L.length - 1 ? 'visible' : 'hidden';
    $('mdp').onclick = function () { openEv(L[i - 1].id); };
    $('mdn').onclick = function () { openEv(L[i + 1].id); };
    function row(k, v) { return v == null || v === '' ? '' : '<b>' + esc(k) + '</b><span>' + v + '</span>'; }
    var counts = e.counts ? Object.keys(e.counts).sort(function (a, b) { return e.counts[b] - e.counts[a]; }).map(function (k) { return '<span class="chipc">' + esc(k) + ' ' + e.counts[k] + '</span>'; }).join('') : '';
    var dets = (e.boxes || []).slice().sort(function (a, b) { return b.conf - a.conf; });
    var meta = {}; Object.keys(e).forEach(function (k) { if (k !== 'image' && k !== 'thumb') meta[k] = e[k]; });
    $('mdm').innerHTML = '<h4>' + (e.layer === 'detector' ? '⚡ ' : '🧠 ') + esc(e.text) + '</h4><div class="sub">Alert ' + esc(e.id) + ' · ' + (i + 1) + ' of ' + L.length + ' · ' + esc(e.cam_name || '') + '</div>' +
      '<div class="kv">' +
      row('Frame captured', esc(e.frame_captured || (e.t_frame ? new Date(e.t_frame * 1000).toISOString() : ''))) +
      row('Alert raised', esc(e.alert_raised || new Date(e.t * 1000).toISOString())) +
      row('Latency', e.latency_s != null ? e.latency_s + ' s from capture to alert' : '') +
      row('Layer', e.layer === 'detector' ? '⚡ Detector (' + esc(e.detector || 'YOLO') + (e.device ? ' on ' + esc(e.device) : '') + ')' : '🧠 Vision-language model' + (e.vlm_model ? ' (' + esc(e.vlm_model) + ')' : '')) +
      row('Why', esc(e.why || '')) +
      row('Rule', e.rule && e.rule.op ? esc(e.rule.op + ' ' + e.rule.n) + (e.counted != null ? ' · counted ' + e.counted : '') : '') +
      row('Description', e.description ? esc(e.description) + (e.vlm_s ? ' <span style="color:var(--mu)">(' + e.vlm_s + ' s)</span>' : '') : '') +
      row('Camera', esc(e.cam_name || e.cam || '')) +
      row('Place', esc(e.cam_place || '')) +
      row('Source', e.cam_url ? '<span style="font-family:monospace;font-size:11px">' + esc(e.cam_url) + '</span>' : '') +
      row('Frame', e.frame_size ? e.frame_size[0] + ' × ' + e.frame_size[1] + ' px' : '') +
      row('Stream', e.stream_fps_in ? e.stream_fps_in + ' fps received' + (e.stream_height ? ' @ ' + e.stream_height + 'p' : '') : '') +
      row('Scene change', e.change != null ? String(e.change) : '') +
      row('Counts', counts) +
      '</div>' +
      (dets.length ? '<b style="color:var(--mu)">Detections (' + dets.length + ')</b><table><tr><th>Class</th><th>Confidence</th><th>Box x1,y1 → x2,y2</th></tr>' +
        dets.slice(0, 40).map(function (d) { return '<tr><td>' + esc(d.cls) + '</td><td>' + Math.round(d.conf * 100) + '%</td><td style="font-family:monospace">' + d.box.join(', ') + '</td></tr>'; }).join('') + '</table>' : '') +
      '<div class="row"><b style="color:var(--mu)">Metadata (JSON)</b><button class="btn gh" id="mdc" style="padding:4px 10px;font-size:12px">Copy</button></div><pre id="mdj">' + esc(JSON.stringify(meta, null, 1)) + '</pre>' +
      '<div style="color:var(--mu);font-size:11.5px">The frame and this metadata are also saved with the run: Results › events › ' + esc(e.id) + '.jpg and ' + esc(e.id) + '.json. Heads are blurred; no one is identified.</div>';
    $('mdc').onclick = function () {
      var txt = JSON.stringify(meta, null, 1);
      function sel() { var r = document.createRange(); r.selectNodeContents($('mdj')); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); say('Metadata selected: press Ctrl+C (⌘C) to copy.'); }
      try { navigator.clipboard.writeText(txt).then(function () { say('Metadata copied.'); }, sel); } catch (x) { sel(); }
    };
    md.style.display = 'flex';
  }
  function closeEv() { shown = null; $('md').style.display = 'none'; }
  $('mdx').onclick = closeEv;
  $('md').onclick = function (ev) { if (ev.target === $('md')) closeEv(); };
  document.addEventListener('keydown', function (ev) {
    if (!shown) return;
    if (ev.key === 'Escape') closeEv();
    else if (ev.key === 'ArrowLeft' && $('mdp').style.visibility === 'visible') $('mdp').click();
    else if (ev.key === 'ArrowRight' && $('mdn').style.visibility === 'visible') $('mdn').click();
  });

  function fmt(v, d, pre, suf) { return v == null ? '–' : (pre || '') + (+v).toFixed(d == null ? 0 : d) + (suf || ''); }
  function drawMetrics() {
    var m = (state && state.metrics) || {};
    var k = [
      [fmt(m.streams), 'streams live'], [fmt(m.det_ms, 1, '', ' ms'), 'detector / frame'], [fmt(m.frames), 'frames analysed'],
      [fmt(m.vlm_calls), 'VLM calls'], [fmt(m.vlm_share_pct, 1, '', '%'), 'frames sent to VLM'], [m.vlm_calls ? fmt(m.vlm_s, 2, '', ' s') : '–', 'VLM per call'],
      [fmt(m.latency_s, 1, '', ' s'), 'alert latency'], [fmt(m.cost_per_stream_hour, 4, '$'), 'per stream-hour'],
      [m.savings_x ? fmt(m.savings_x, 0) + '×' : '–', 'cheaper than VLM on every frame', true]];
    $('mt').innerHTML = k.map(function (x) { return '<div class="k' + (x[2] ? ' hl' : '') + '"><div class="v">' + x[0] + '</div><div class="l">' + x[1] + '</div></div>'; }).join('');
    $('vst').textContent = m.vlm_status ? (m.device || '') + ' · VLM ' + m.vlm_status + (m.vlm_queue ? ' · ' + m.vlm_queue + ' queued' : '') : '';
  }
  function drawHead() {
    var on = running();
    $('pill').className = 'pill' + (on ? ' on' : '');
    $('pill').textContent = on ? '● Live · run #' + (ctx.run.id || '') + (state && state.metrics ? ' · ' + state.metrics.minutes + ' min' : '') : (ctx.run && ctx.run.status && ctx.run.id ? 'Run #' + ctx.run.id + ' ' + ctx.run.status : 'Not running');
    var go = $('go'); go.textContent = on ? 'Stop' : busy ? 'Starting…' : 'Start watching'; go.className = 'btn' + (on ? ' stop' : ''); go.disabled = busy;
    Array.prototype.forEach.call($('seg').children, function (b) { b.classList.toggle('on', b.getAttribute('data-m') === st.mode); });
    $('q').placeholder = st.mode === 'watch' ? 'What should I watch for? e.g. someone standing in the bike lane' : 'Ask about what the cameras saw, e.g. when did a delivery truck stop?';
    $('add').textContent = st.mode === 'watch' ? 'Add' : 'Ask';
    var want = CHIPS[st.mode].join('|');
    if ($('chips').getAttribute('data-k') !== want) {
      $('chips').setAttribute('data-k', want);
      $('chips').innerHTML = CHIPS[st.mode].map(function (c) { return '<span class="chip">' + esc(c) + '</span>'; }).join('');
      Array.prototype.forEach.call($('chips').children, function (ch) { ch.onclick = function () { $('q').value = ch.textContent; submit(); }; });
    }
  }
  function say(t) { msg = t || ''; $('msg').textContent = msg; if (t) setTimeout(function () { if (msg === t) { msg = ''; $('msg').textContent = ''; } }, 6000); }

  /* ---------------------------------------------------------------- actions */
  function submit() {
    var t = $('q').value.trim();
    if (!t) return;
    if (st.mode === 'watch') {
      if (st.stack.some(function (s) { return s.text.toLowerCase() === t.toLowerCase(); })) { say('Already in the stack.'); return; }
      st.stack.push({ text: t }); persist();
      if (running() && ctx.send) ctx.send('control', { op: 'add', text: t }).catch(function (e) { say('Could not reach the watcher: ' + (e && e.message || e)); });
      $('q').value = '';
      drawStack();
    } else {
      if (!running()) { say('Start watching first: questions are answered from what the cameras saw in this session.'); return; }
      ctx.send('control', { op: 'ask', text: t }).then(function () { say('Asked: the answer appears under Alerts & answers.'); }, function (e) { say('Could not reach the watcher: ' + (e && e.message || e)); });
      $('q').value = '';
    }
  }
  function startStop() {
    if (running()) {
      if (ctx.send) ctx.send('control', { op: 'stop' }).then(function () { say('Stopping the session…'); }, function () {});
      return;
    }
    if (!st.sel || !st.sel.length) { say('Select at least one camera.'); return; }
    if (!ctx.run) { say('This view cannot start runs here.'); return; }
    busy = true; persist(true); drawHead();
    var prm = {}; prm[NODE] = { cameras: JSON.stringify(selCams()), watch: st.stack.map(function (s) { return s.text; }).join('\n'),
      preview_fps: +st.pf || 1, sample_fps: Math.min(5, +st.pf || 1) };
    ctx.run({ params: prm }).then(function () { busy = false; frames = {}; events = []; seenEv = {}; answers = []; seenAns = {}; descs = {}; tiles = {}; $('lv').innerHTML = ''; drawLive(); drawHead(); },
      function (e) { busy = false; drawHead(); say(e && e.message ? e.message : 'Could not start the run.'); });
  }
  $('cf').oninput = function () { drawCams(); };
  $('pf').value = String(st.pf || 1);
  $('pf').onchange = function () {
    st.pf = +$('pf').value; persist();
    if (running() && ctx.send) ctx.send('control', { op: 'rate', preview_fps: st.pf, sample_fps: Math.min(5, st.pf) })
      .then(function () { say('Preview now ' + st.pf + ' fps per camera.'); }, function (e) { say('Could not reach the watcher: ' + (e && e.message || e)); });
  };
  $('add').onclick = submit;
  $('q').onkeydown = function (e) { if (e.key === 'Enter') submit(); };
  $('go').onclick = startStop;
  Array.prototype.forEach.call($('seg').children, function (b) { b.onclick = function () { st.mode = b.getAttribute('data-m'); persist(); drawHead(); }; });

  /* ---------------------------------------------------------------- live data */
  function update() {
    var x = (ctx.input && ctx.input('live')) || {}, items = x.stream || [];
    var gotFrame = {}, gotState = false;
    for (var i = items.length - 1; i >= 0; i--) {
      var it = items[i], d = it && it.data;
      if (!d) continue;
      if (it.channel === 'frame' && d.cam && !gotFrame[d.cam]) { gotFrame[d.cam] = 1; frames[d.cam] = d; }
      else if (it.channel === 'state' && !gotState) { gotState = true; state = d; }
      else if (it.channel === 'event' && d.id && !seenEv[d.id]) { seenEv[d.id] = 1; events.push(d); }
      else if (it.channel === 'event_image' && d.id && !images[d.id]) { images[d.id] = d.jpg; if (shown === d.id) $('mdimg').src = 'data:image/jpeg;base64,' + d.jpg; }
      else if (it.channel === 'answer') { var key = d.q + '|' + d.text; if (!seenAns[key]) { seenAns[key] = 1; answers.push(Object.assign({ t: Date.now() / 1000 }, d)); } }
      else if (it.channel === 'desc' && d.cam && (!descs[d.cam] || descs[d.cam].time < d.time)) descs[d.cam] = d;
    }
    if (state && running() && state.cameras && state.cameras.length && Date.now() - selChangedAt > 8000) {
      var runIds = state.cameras.map(function (c) { return c.id; });
      if (runIds.slice().sort().join('|') !== (st.sel || []).slice().sort().join('|')) {   // show what the session watches
        st.sel = runIds; persist(); drawCams(); drawLive();
      }
    }
    if (state && running() && state.watch && ctx.send && stackSentTo !== ctx.run.id) {
      stackSentTo = ctx.run.id;                         // prompts typed here that the session does not have yet
      st.stack.forEach(function (s) {
        if (!state.watch.some(function (w) { return w.text.toLowerCase() === s.text.toLowerCase(); }))
          ctx.send('control', { op: 'add', text: s.text }).catch(function () {});
      });
    }
    if (state && running() && state.watch) {
      state.watch.forEach(function (w) { if (!st.stack.some(function (s) { return s.text.toLowerCase() === w.text.toLowerCase(); })) st.stack.push({ text: w.text }); });
    }
    paintFrames(); drawStack(); drawFeed(); drawMetrics(); drawHead();
  }
  ctx.on('update', update);
  ctx.on('run', function () { drawLive(); update(); });
  try { ctx.on('theme', theme); } catch (e) {}
  loadCatalog();
  drawHead(); drawStack(); drawFeed(); drawMetrics();
  update();
}
