// ── EsaSim block ──────────────────────────────────────────────────────
// Ask the Cameras · detections log (ws-ask-the-cameras-detections-log) · version 1 · view, JavaScript: function render(ctx)
// Every alert of the running Camera watcher session (and every answer to a question), newest first, filterable by prompt and layer; a click opens the frame with its timestamps, detections and metadata.
// Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
// Saved: 2026-12-04
//
// Inputs   ctx.input("id") gives { files, stream }; ctx.rows("id"), ctx.json("id"), ctx.text("id")
//   live        Stream                    Live · Camera watcher's Live telemetry: event, event_image, answer, state
// Settings ctx.params.key
//   height      number    Height (px) = 560
// EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
// ── end of EsaSim block header ────────────────────────────────────────

/* Ask the Cameras · detections log. Every alert of the running session (and every answer to a question about the past),
 * newest first, from the Camera watcher's live telemetry: thumbnail, time, prompt, layer, camera, reason, latency.
 * Filters by prompt and by layer; a click opens the frame with all its details (timestamps, detections, metadata). */
function render(ctx) {
  try { logView(ctx); } catch (e) {
    ctx.el.innerHTML = '<pre style="color:#ff6b6b;background:#0d1117;padding:14px;white-space:pre-wrap;font:12px monospace">Detections log failed to start:\n' +
      String(e && e.stack || e).replace(/</g, '&lt;') + '</pre>';
  }
}
function logView(ctx) {
  var H = +ctx.params.height || 560;
  var events = [], seen = {}, images = {}, answers = [], seenAns = {}, state = null;
  var S = ctx.state || {}, f = { prompt: S.prompt || '', layer: S.layer || '', q: '' }, shown = null;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function persist() { try { ctx.saveState && ctx.saveState({ prompt: f.prompt, layer: f.layer }); } catch (e) {} }

  ctx.el.innerHTML = '<style>' +
    '.lg{--bg:#0d1117;--pn:#151b23;--pn2:#1c2430;--ln:#2a3441;--tx:#e6edf3;--mu:#8b98a8;--ac:#3fb6ff;--ok:#3ddc97;--vl:#b48cff;--wa:#ffb547;' +
    'font:13px/1.4 Inter,system-ui,Segoe UI,sans-serif;color:var(--tx);background:var(--bg);border-radius:12px;padding:12px;box-sizing:border-box;height:' + H + 'px;display:flex;flex-direction:column;gap:8px}' +
    '.lg.light{--bg:#f5f7fa;--pn:#fff;--pn2:#eef2f6;--ln:#d9e0e8;--tx:#16202b;--mu:#5c6b7c}.lg *{box-sizing:border-box}' +
    '.top{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.top .t{font-size:16px;font-weight:700}.top .n{color:var(--mu)}.sp{flex:1}' +
    '.chip{padding:3px 10px;border-radius:99px;border:1px solid var(--ln);color:var(--mu);cursor:pointer;font-size:12px;white-space:nowrap}.chip.on{background:var(--ac);border-color:var(--ac);color:#04121d;font-weight:600}' +
    '.q{background:var(--pn);border:1px solid var(--ln);border-radius:8px;color:var(--tx);padding:5px 9px;font-size:12px;outline:none;width:200px}' +
    '.list{flex:1;min-height:0;overflow:auto;background:var(--pn);border:1px solid var(--ln);border-radius:10px}' +
    '.row{display:grid;grid-template-columns:118px 78px minmax(140px,1.2fr) 90px minmax(160px,1.4fr) minmax(160px,1.6fr) 64px;gap:10px;align-items:center;padding:6px 10px;border-bottom:1px solid var(--ln);cursor:pointer}' +
    '.row:hover{background:var(--pn2)}.row.hd{position:sticky;top:0;background:var(--pn);color:var(--mu);font-size:11px;text-transform:uppercase;letter-spacing:.06em;cursor:default;z-index:1}' +
    '.row img{width:118px;height:66px;object-fit:cover;border-radius:6px;background:#000;display:block}.row .p{font-weight:600}.row .m{color:var(--mu);font-size:12px}' +
    '.row.ans{grid-template-columns:118px 78px 1fr;cursor:default;border-left:3px solid var(--ac)}.row.ans ul{margin:4px 0 0 16px;padding:0;color:var(--mu);font-size:12px}' +
    '.lay{font-size:10px;font-weight:700;padding:2px 6px;border-radius:5px;white-space:nowrap}.lay.detector{background:rgba(61,220,151,.15);color:var(--ok)}.lay.vlm{background:rgba(180,140,255,.15);color:var(--vl)}.lay.keywords{background:var(--pn2);color:var(--mu)}' +
    '.empty{color:var(--mu);padding:24px;text-align:center}' +
    '.md{position:fixed;inset:0;background:rgba(5,8,12,.8);display:flex;align-items:center;justify-content:center;z-index:20;padding:18px}' +
    '.mdb{background:var(--pn);border:1px solid var(--ln);border-radius:14px;width:100%;max-width:1400px;max-height:100%;display:grid;grid-template-columns:minmax(0,1.6fr) minmax(320px,1fr);overflow:hidden}' +
    '.mdi{background:#000;display:flex;align-items:center;justify-content:center;min-height:300px;position:relative}.mdi img{max-width:100%;max-height:86vh;display:block}' +
    '.nav{position:absolute;top:50%;transform:translateY(-50%);background:rgba(0,0,0,.55);color:#fff;border:0;border-radius:50%;width:36px;height:36px;font-size:18px;cursor:pointer}.nav.l{left:10px}.nav.r{right:10px}' +
    '.mdm{padding:14px 16px;overflow:auto;max-height:92vh;font-size:12.5px}.mdm h4{margin:0 0 2px;font-size:16px}.mdm .sub{color:var(--mu);margin-bottom:10px}' +
    '.kv{display:grid;grid-template-columns:120px 1fr;gap:4px 10px;margin:8px 0}.kv b{color:var(--mu);font-weight:600}.kv span{word-break:break-word}' +
    '.mdm table{width:100%;border-collapse:collapse;font-size:11.5px;margin:6px 0}.mdm td,.mdm th{padding:3px 6px;border-bottom:1px solid var(--ln);text-align:left}.mdm th{color:var(--mu);font-weight:600}' +
    '.mdm pre{background:var(--bg);border:1px solid var(--ln);border-radius:8px;padding:8px;max-height:220px;overflow:auto;font-size:11px;white-space:pre-wrap;user-select:text}' +
    '.btn{border:0;border-radius:8px;padding:4px 10px;font-weight:600;cursor:pointer;background:var(--pn2);color:var(--tx);font-size:12px}' +
    '.mdx{position:absolute;top:10px;right:14px;font-size:20px;color:#fff;cursor:pointer;z-index:21}.chipc{display:inline-block;background:var(--pn2);border-radius:99px;padding:1px 8px;margin:0 4px 4px 0}' +
    '.msg{color:var(--wa);font-size:12px}' +
    '</style><div class="lg" id="lg">' +
    '<div class="top"><span class="t">Detections log</span><span class="n" id="n"></span><span class="sp"></span>' +
    '<input class="q" id="q" placeholder="Search: camera, reason, description"></div>' +
    '<div class="top" id="chips"></div><div class="msg" id="msg"></div>' +
    '<div class="list" id="list"></div>' +
    '<div class="md" id="md" style="display:none"><span class="mdx" id="mdx" title="Close (Esc)">✕</span><div class="mdb"><div class="mdi"><img id="mdimg" alt=""><button class="nav l" id="mdp" title="Newer (←)">‹</button><button class="nav r" id="mdn" title="Older (→)">›</button></div><div class="mdm" id="mdm"></div></div></div>' +
    '</div>';
  var $ = function (id) { return ctx.el.querySelector('#' + id); };
  ctx.el.style.position = ctx.el.style.position || 'relative';
  function theme() { $('lg').classList.toggle('light', ctx.theme === 'light'); }
  theme();
  function say(t) { $('msg').textContent = t || ''; if (t) setTimeout(function () { if ($('msg').textContent === t) $('msg').textContent = ''; }, 5000); }

  function filtered() {
    var q = f.q.toLowerCase();
    return events.filter(function (e) {
      if (f.prompt && e.text !== f.prompt) return false;
      if (f.layer && e.layer !== f.layer) return false;
      if (q && ((e.cam_name || '') + ' ' + (e.why || '') + ' ' + (e.description || '') + ' ' + e.text).toLowerCase().indexOf(q) < 0) return false;
      return true;
    }).sort(function (a, b) { return b.t - a.t; });
  }
  function drawChips() {
    var prompts = {};
    events.forEach(function (e) { prompts[e.text] = (prompts[e.text] || 0) + 1; });
    if (state && state.watch) state.watch.forEach(function (w) { if (!(w.text in prompts)) prompts[w.text] = 0; });
    var html = '<span class="chip' + (!f.prompt ? ' on' : '') + '" data-p="">All prompts</span>' +
      Object.keys(prompts).map(function (p) { return '<span class="chip' + (f.prompt === p ? ' on' : '') + '" data-p="' + esc(p) + '">' + esc(p) + ' · ' + prompts[p] + '</span>'; }).join('') +
      '<span class="sp"></span>' +
      [['', 'Both layers'], ['detector', '⚡ Detector'], ['vlm', '🧠 VLM']].map(function (l) { return '<span class="chip' + (f.layer === l[0] ? ' on' : '') + '" data-l="' + l[0] + '">' + l[1] + '</span>'; }).join('');
    $('chips').innerHTML = html;
    Array.prototype.forEach.call($('chips').querySelectorAll('[data-p]'), function (c) { c.onclick = function () { f.prompt = c.getAttribute('data-p'); persist(); draw(); }; });
    Array.prototype.forEach.call($('chips').querySelectorAll('[data-l]'), function (c) { c.onclick = function () { f.layer = c.getAttribute('data-l'); persist(); draw(); }; });
  }
  function draw() {
    drawChips();
    var L = filtered(), box = $('list');
    $('n').textContent = events.length ? (L.length === events.length ? events.length + ' alerts' : L.length + ' of ' + events.length + ' alerts') + (answers.length ? ' · ' + answers.length + ' answers' : '') : '';
    var top = box.scrollTop;
    var html = '<div class="row hd"><span>Frame</span><span>Time</span><span>Prompt</span><span>Layer</span><span>Camera</span><span>Why</span><span>Latency</span></div>';
    var items = L.map(function (e) { return { t: e.t, e: e }; });
    if (!f.prompt && !f.layer && !f.q) answers.forEach(function (a) { items.push({ t: a.t, a: a }); });
    items.sort(function (a, b) { return b.t - a.t; });
    if (!items.length) html += '<div class="empty">' + (events.length ? 'No alert matches the filters.' : 'Alerts of the running session appear here, newest first. Click one for its frame and details.') + '</div>';
    items.slice(0, 400).forEach(function (it) {
      if (it.e) {
        var e = it.e;
        html += '<div class="row" data-id="' + esc(e.id) + '" title="Open the frame and its details">' +
          '<img src="data:image/jpeg;base64,' + (e.thumb || '') + '" alt="">' +
          '<span>' + esc(e.time) + '<div class="m">' + esc(e.id) + '</div></span>' +
          '<span class="p">' + esc(e.text) + '</span>' +
          '<span><span class="lay ' + e.layer + '">' + (e.layer === 'detector' ? '⚡ DETECTOR' : '🧠 VLM') + '</span></span>' +
          '<span>' + esc(e.cam_name || e.cam) + '<div class="m">' + esc(e.cam_place || '') + '</div></span>' +
          '<span class="m">' + esc(e.description || e.why || '') + '</span>' +
          '<span>' + (e.latency_s != null ? e.latency_s + ' s' : '') + '</span></div>';
      } else {
        var a = it.a;
        html += '<div class="row ans"><span><span class="lay ' + a.layer + '">' + (a.layer === 'detector' ? '⚡ counts' : a.layer === 'vlm' ? '🧠 VLM' : 'keywords') + '</span></span>' +
          '<span>' + esc(new Date(a.t * 1000).toLocaleTimeString()) + '</span><span><b>❓ ' + esc(a.q) + '</b><div>' + esc(a.text) + '</div>' +
          (a.hits && a.hits.length ? '<ul>' + a.hits.map(function (h) { return '<li>' + esc(h.time) + ' · ' + esc(h.cam_name) + (h.description ? ' — ' + esc(h.description) : h.value != null ? ' — ' + h.value : '') + '</li>'; }).join('') + '</ul>' : '') + '</span></div>';
      }
    });
    box.innerHTML = html;
    box.scrollTop = top;
    Array.prototype.forEach.call(box.querySelectorAll('.row[data-id]'), function (r) { r.onclick = function () { openEv(r.getAttribute('data-id')); }; });
  }

  /* ---------------------------------------------------------------- details dialog */
  function openEv(id) {
    var L = filtered(), i = -1;
    for (var k = 0; k < L.length; k++) if (L[k].id === id) i = k;
    if (i < 0) return;
    shown = id;
    var e = L[i];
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
      row('Counts', counts) + '</div>' +
      (dets.length ? '<b style="color:var(--mu)">Detections (' + dets.length + ')</b><table><tr><th>Class</th><th>Confidence</th><th>Box x1,y1 → x2,y2</th></tr>' +
        dets.slice(0, 40).map(function (d) { return '<tr><td>' + esc(d.cls) + '</td><td>' + Math.round(d.conf * 100) + '%</td><td style="font-family:monospace">' + d.box.join(', ') + '</td></tr>'; }).join('') + '</table>' : '') +
      '<div style="display:flex;gap:8px;align-items:center;margin-top:10px"><b style="color:var(--mu)">Metadata (JSON)</b><button class="btn" id="mdc">Copy</button></div><pre id="mdj">' + esc(JSON.stringify(meta, null, 1)) + '</pre>' +
      '<div style="color:var(--mu);font-size:11.5px">Also saved with the run: Results › events › ' + esc(e.id) + '.jpg and ' + esc(e.id) + '.json. Heads are blurred; no one is identified.</div>';
    $('mdc').onclick = function () {
      var txt = JSON.stringify(meta, null, 1);
      function sel() { var r = document.createRange(); r.selectNodeContents($('mdj')); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); say('Metadata selected: press Ctrl+C (⌘C) to copy.'); }
      try { navigator.clipboard.writeText(txt).then(function () { say('Metadata copied.'); }, sel); } catch (x) { sel(); }
    };
    $('md').style.display = 'flex';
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
  $('q').oninput = function () { f.q = $('q').value; draw(); };

  /* ---------------------------------------------------------------- live data */
  var lastCount = -1;
  function update() {
    var x = (ctx.input && ctx.input('live')) || {}, items = x.stream || [], gotState = false, changed = false;
    for (var i = items.length - 1; i >= 0; i--) {
      var it = items[i], d = it && it.data;
      if (!d) continue;
      if (it.channel === 'event' && d.id && !seen[d.id]) { seen[d.id] = 1; events.push(d); changed = true; }
      else if (it.channel === 'event_image' && d.id && !images[d.id]) { images[d.id] = d.jpg; if (shown === d.id) $('mdimg').src = 'data:image/jpeg;base64,' + d.jpg; }
      else if (it.channel === 'answer') { var key = d.q + '|' + d.text; if (!seenAns[key]) { seenAns[key] = 1; answers.push(Object.assign({ t: Date.now() / 1000 }, d)); changed = true; } }
      else if (it.channel === 'state' && !gotState) { gotState = true; state = d; }
    }
    if (changed || lastCount < 0) { lastCount = events.length; draw(); }
  }
  ctx.on('update', update);
  ctx.on('run', function () { events = []; seen = {}; images = {}; answers = []; seenAns = {}; closeEv(); lastCount = -1; update(); });
  try { ctx.on('theme', theme); } catch (e) {}
  update();
}
