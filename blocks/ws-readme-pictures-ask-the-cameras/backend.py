# ── EsaSim block ──────────────────────────────────────────────────────
# README pictures (Ask the Cameras) (ws-readme-pictures-ask-the-cameras) · version 5 · worker block, Python: def run(ctx)
# Composes the README's example pictures from the project's own results on this worker: camera contact sheet, alert frames, a live detection frame, the head-blur example and a screenshot of the studio r
# Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
# Saved: 2026-12-04
#
# Inputs   ctx.inputs["id"] is a list of files: .path .name .size .read_text() .read_json()
#   catalog     Files (json, jpg)         Camera catalog · several · optional
#   studio      Files (html, js)          Studio code · several · optional · readme/src/harness.html and readme/src/studio.js from the assets
# Outputs  ctx.output("id", "name.ext") is the path to write; ctx.write_json / ctx.write_text
#   pictures    Files (jpg, png)          Pictures
#   telemetry   Live telemetry            ctx.telemetry("channel", data) while it runs
# Settings ctx.params["key"]
#   alert_run   number    Live session run = 1448
#   live_run    number    Setup run with a live frame = 1442
#   privacy_run number    Setup run with the sample frame = 1441
#   stack       textarea  The session's prompts (one per line) = "more than 2 people\ntrucks\nsomeone standing in the bike lane"
#   typed       text      Text shown in the prompt box = "a delivery truck stopping"
#   metrics_json text      Session numbers not saved to disk (JSON) = "{\"det_ms\": 59.3, \"cost_per_stream_hour\": 0.0508}"
#   jobs_dir    text      Run folders = ""
# Runs on  Any worker. Return a dict to fill the "result" output.
# Packages numpy, opencv-python-headless, playwright (installed by the worker with pip when missing)
# EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
# ── end of EsaSim block header ────────────────────────────────────────

"""README pictures for Ask the Cameras: composes the example images from the project's own results on this worker.

  cameras_grid.jpg   the open cameras of the catalog (thumbnails, names, counts)
  alerts_strip.jpg   real alert frames of a live session, with what fired, where and when
  alert_example.jpg  one alert frame, large
  live_detection.jpg a live camera frame from the setup's stream test (boxes, heads blurred)
  privacy_blur.jpg   the head-blur on the sample frame of the setup
Reads the run folders of this worker (data/jobs/<run>/...): run it on the worker that ran those runs.
Every picture comes from frames whose heads were already blurred by the blocks that made them.
"""
import glob
import importlib
import json
import os


def find(jobs, run, pattern):
    hits = sorted(glob.glob(os.path.join(jobs, str(run), "*", "outputs", pattern)))
    return hits


def label(cv2, img, text, sub=None):
    h, w = img.shape[:2]
    bar = 46 if sub else 30
    out = cv2.copyMakeBorder(img, 0, bar, 0, 0, cv2.BORDER_CONSTANT, value=(23, 17, 13))
    cv2.putText(out, text[:70], (10, h + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (243, 237, 230), 1, cv2.LINE_AA)
    if sub:
        cv2.putText(out, sub[:90], (10, h + 39), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (168, 152, 139), 1, cv2.LINE_AA)
    return out


def fit(cv2, img, w, h):
    s = min(w / img.shape[1], h / img.shape[0])
    r = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    top, left = (h - r.shape[0]) // 2, (w - r.shape[1]) // 2
    return cv2.copyMakeBorder(r, top, h - r.shape[0] - top, left, w - r.shape[1] - left, cv2.BORDER_CONSTANT, value=(0, 0, 0))


def grid(cv2, np, tiles, cols, gap=8):
    rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    th, tw = tiles[0].shape[:2]
    out = []
    for r in rows:
        while len(r) < cols:
            r = r + [np.full_like(tiles[0], 13)]
        line = []
        for k, t in enumerate(r):
            line.append(t)
            if k < cols - 1:
                line.append(np.full((th, gap, 3), 13, np.uint8))
        out.append(np.hstack(line))
        out.append(np.full((gap, out[-1].shape[1], 3), 13, np.uint8))
    return np.vstack(out[:-1])


def run(ctx):
    p = ctx.params
    cv2 = importlib.import_module("cv2")
    np = importlib.import_module("numpy")
    jobs = p.get("jobs_dir") or os.path.dirname(os.path.dirname(os.path.abspath(ctx.folder)))
    ctx.log("Run folders: %s" % jobs)
    made = []

    cat, thumbs = None, {}
    for f in ctx.inputs.get("catalog", []) or []:
        if f.name.endswith("cameras.json"):
            cat = f.read_json()
        elif f.name.endswith(".jpg"):
            thumbs[os.path.basename(f.name)] = f.path
    if cat:
        tiles = []
        for c in cat["cameras"][:9]:
            path = thumbs.get(os.path.basename(c["thumb"]))
            img = cv2.imread(path) if path else None
            if img is None:
                continue
            tiles.append(label(cv2, fit(cv2, img, 400, 225), c["name"].replace("EarthCam Live:", "EarthCam:").strip()[:48],
                               "%s  |  %d people, %d vehicles%s" % (c.get("place", "")[:30], c.get("people", 0), c.get("vehicles", 0),
                                                                     "  |  preselected" if c.get("default") else "")))
        if tiles:
            cv2.imwrite(ctx.output("pictures", "cameras_grid.jpg"), grid(cv2, np, tiles, 3), [cv2.IMWRITE_JPEG_QUALITY, 82])
            made.append("cameras_grid.jpg")
    else:
        ctx.log("No catalog wired in.")

    ev_files = find(jobs, p.get("alert_run") or 1448, os.path.join("events", "events.jsonl"))
    if ev_files:
        evs = [json.loads(l) for l in open(ev_files[0], encoding="utf-8") if l.strip()]
        folder = os.path.dirname(ev_files[0])
        pick, seen = [], set()
        for e in evs:
            k = (e["text"], e["cam"])
            if k not in seen:
                seen.add(k)
                pick.append(e)
        pick = (pick + [e for e in evs if e not in pick])[:4]
        tiles = []
        for e in pick:
            img = cv2.imread(os.path.join(folder, e["id"] + ".jpg"))
            if img is None:
                continue
            tiles.append(label(cv2, fit(cv2, img, 560, 315), "ALERT  \"%s\"" % e["text"],
                               "%s  |  %s  |  %s  |  %.1f s" % (e["time"], e["cam_name"][:38], e.get("why", ""), e.get("latency_s") or 0)))
        if tiles:
            cv2.imwrite(ctx.output("pictures", "alerts_strip.jpg"), grid(cv2, np, tiles, 2), [cv2.IMWRITE_JPEG_QUALITY, 82])
            made.append("alerts_strip.jpg")
        want = [e for e in evs if e["text"].startswith("more than")] or evs
        big = cv2.imread(os.path.join(folder, want[0]["id"] + ".jpg"))
        if big is not None:
            e = want[0]
            cv2.imwrite(ctx.output("pictures", "alert_example.jpg"), label(cv2, fit(cv2, big, 960, 540), "ALERT  \"%s\"  (detector layer)" % e["text"],
                        "%s  |  %s  |  %s" % (e["time"], e["cam_name"], e.get("why", ""))), [cv2.IMWRITE_JPEG_QUALITY, 85])
            made.append("alert_example.jpg")
    else:
        ctx.log("No events of run %s here." % (p.get("alert_run") or 1448))

    for run_id, name, title in ((p.get("live_run") or 1442, "live_detection.jpg", "Live YouTube camera, YOLO11s TensorRT FP16 on a Tesla V100, heads blurred"),
                                (p.get("privacy_run") or 1441, "privacy_blur.jpg", "Every person's head region is blurred before it is shown or stored")):
        fr = find(jobs, run_id, os.path.join("frames", "camera_01.jpg"))
        img = cv2.imread(fr[0]) if fr else None
        if img is None:
            ctx.log("No frame in run %s." % run_id)
            continue
        img = fit(cv2, img, 540, 720) if name == "privacy_blur.jpg" else fit(cv2, img, 1280, 720)
        cv2.imwrite(ctx.output("pictures", name), label(cv2, img, title), [cv2.IMWRITE_JPEG_QUALITY, 85])
        made.append(name)
    try:
        studio_shot(ctx, jobs, made)
    except Exception as e:
        import traceback
        ctx.log("Studio screenshot failed: %s" % traceback.format_exc()[-1500:])
    ctx.log("Made: %s" % ", ".join(made))
    return {"pictures": made}


# ------------------------------------------------------------------------------------------------ studio screenshot
def b64(path):
    import base64
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")


def studio_data(ctx, folder, catalog, thumbs, events_dir, session, run_id, stack, typed):
    """data.js for the harness: the session's real alert frames as live tiles (counted again by the detector), its
    alerts, its prompts and its numbers, in the shape the watcher streams them."""
    evs = [json.loads(l) for l in open(os.path.join(events_dir, "events.jsonl"), encoding="utf-8") if l.strip()]
    cams = []
    for e in evs:
        if e["cam"] not in cams:
            cams.append(e["cam"])
    cams = cams[:4]
    det = None
    try:
        st = {}
        for base in (os.environ.get("LOCALAPPDATA"), os.path.join(os.path.expanduser("~"), ".cache")):
            if base:
                pth = os.path.join(base, "EsaSim" if base == os.environ.get("LOCALAPPDATA") else "esasim", "ask-cameras", "setup.json")
                if os.path.exists(pth):
                    st = json.load(open(pth))
                    break
        ul = importlib.import_module("ultralytics")
        import logging
        ul.utils.LOGGER.setLevel(logging.ERROR)
        det = ul.YOLO((st.get("detector") or {}).get("weights") or "yolo11s.pt")
    except Exception as e:
        ctx.log("No detector for the tile counts (%s)" % e)
    urls = {}
    for c in catalog["cameras"]:
        bn = os.path.basename(c["thumb"])
        if bn in thumbs:
            urls[c["thumb"]] = "data:image/jpeg;base64," + b64(thumbs[bn])
    stream = []
    for cid in cams:
        e = [x for x in evs if x["cam"] == cid][-1]
        jpg = os.path.join(events_dir, e["id"] + ".jpg")
        counts = {}
        if det is not None:
            r = det.predict(jpg, imgsz=640, device="cpu", verbose=False, conf=0.3)[0]
            for b in r.boxes:
                n = r.names.get(int(b.cls[0]), str(int(b.cls[0])))
                counts[n] = counts.get(n, 0) + 1
        stream.append({"channel": "frame", "data": {"cam": cid, "name": e["cam_name"], "t": e["t"], "jpg": b64(jpg), "counts": counts}})
    hits = {}
    for e in evs:
        h = hits.setdefault(e["text"], {"hits": 0})
        h["hits"] += 1
        h["last_hit"], h["last_cam"] = e["t"], e["cam"]
    watch = []
    for k, text in enumerate(stack):
        lay = next((e["layer"] for e in evs if e["text"] == text), None) or ("detector" if text.startswith(("more than", "at least")) else "vlm")
        h = hits.get(text, {})
        watch.append({"id": "w%d" % (k + 1), "text": text, "layer": lay, "hits": h.get("hits", 0), "last_hit": h.get("last_hit"), "last_cam": h.get("last_cam")})
    lat = [e["latency_s"] for e in evs[-50:] if e.get("latency_s") is not None]
    metrics = {"streams": len(cams), "det_ms": session.get("det_ms"), "frames": session.get("frames"), "vlm_calls": session.get("vlm_calls", 0),
               "vlm_share_pct": session.get("vlm_share_pct", 0), "vlm_s": session.get("vlm_s"), "latency_s": round(sum(lat) / len(lat), 2) if lat else None,
               "cost_per_stream_hour": session.get("cost_per_stream_hour"), "savings_x": session.get("savings_x"), "minutes": session.get("minutes"),
               "vlm_status": "off (no GPU)" if not session.get("vlm_calls") else "ready", "device": "CPU" if not session.get("vlm_calls") else "GPU", "vlm_queue": 0}
    stream.append({"channel": "state", "data": {"watch": watch, "metrics": metrics, "cameras": [{"id": c, "status": "live"} for c in cams]}})
    for e in evs:
        d = dict(e)
        jpg = os.path.join(events_dir, e["id"] + ".jpg")
        if os.path.exists(jpg):
            d["thumb"] = b64(jpg)
        stream.append({"channel": "event", "data": d})
    data = {"run_id": run_id, "selected": cams, "stack": stack, "typed": typed, "catalog": catalog, "urls": urls, "stream": stream}
    with open(os.path.join(folder, "data.js"), "w", encoding="utf-8") as fh:
        fh.write("window.SHOT = " + json.dumps(data) + ";")


def browser_exe():
    import shutil
    cands = []
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            cands += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                      os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")]
    cands += [shutil.which(n) for n in ("msedge", "google-chrome", "chromium", "chromium-browser", "chrome")]
    return next((c for c in cands if c and os.path.exists(c)), None)


def screenshot(ctx, html, out_png, w, h):
    """Headless screenshot with the worker's own Edge or Chrome, from a temp folder outside OneDrive; Playwright if none."""
    import shutil
    import subprocess
    import sys
    import tempfile
    exe = browser_exe()
    if exe:
        tmp = tempfile.mkdtemp(prefix="askcams_shot_")
        for f in os.listdir(os.path.dirname(html)):
            shutil.copy(os.path.join(os.path.dirname(html), f), tmp)
        shot = os.path.join(tmp, "studio.png")
        url = "file:///" + os.path.join(tmp, os.path.basename(html)).replace("\\", "/")
        cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--force-device-scale-factor=1",
               "--user-data-dir=" + os.path.join(tmp, "profile"), "--window-size=%d,%d" % (w, h), "--virtual-time-budget=8000",
               "--screenshot=" + shot, url]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        ctx.log("Browser %s: exit %s %s" % (os.path.basename(exe), r.returncode, (r.stderr or "")[-300:]))
        if os.path.exists(shot):
            shutil.copy(shot, out_png)
            shutil.rmtree(tmp, ignore_errors=True)
            return
        shutil.rmtree(tmp, ignore_errors=True)
        ctx.log("No screenshot from %s; trying Playwright." % exe)
    try:
        importlib.import_module("playwright")
    except Exception:
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "playwright"], capture_output=True, timeout=900)
    from playwright.sync_api import sync_playwright
    url = "file:///" + os.path.abspath(html).replace("\\", "/").lstrip("/")
    with sync_playwright() as p:
        browser = None
        for kw in ({"channel": "msedge"}, {"channel": "chrome"}, {}):
            try:
                browser = p.chromium.launch(**kw)
                ctx.log("Browser: %s" % (kw.get("channel") or "Playwright Chromium"))
                break
            except Exception as e:
                ctx.log("No %s (%s)" % (kw.get("channel") or "Playwright Chromium", str(e).splitlines()[0][:120]))
                if not kw:
                    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, timeout=1800)
                    browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_function("document.title === 'READY'", timeout=30000)
        page.screenshot(path=out_png)
        browser.close()
    if errors:
        ctx.log("Page errors: %s" % errors)


def studio_shot(ctx, jobs, made):
    p = ctx.params
    import shutil
    src = {os.path.basename(f.name): f.path for f in (ctx.inputs.get("studio", []) or [])}
    if "harness.html" not in src or "studio.js" not in src:
        ctx.log("No harness.html / studio.js wired in (assets readme/src): no studio screenshot.")
        return
    cat, thumbs = None, {}
    for f in ctx.inputs.get("catalog", []) or []:
        if f.name.endswith("cameras.json"):
            cat = f.read_json()
        elif f.name.endswith(".jpg"):
            thumbs[os.path.basename(f.name)] = f.path
    run_id = int(p.get("alert_run") or 1448)
    ev = find(jobs, run_id, os.path.join("events", "events.jsonl"))
    se = find(jobs, run_id, os.path.join("metrics", "session.json"))
    if not (cat and ev):
        ctx.log("Missing the catalog or the session's events: no studio screenshot.")
        return
    folder = os.path.join(ctx.folder, "studio_shot")
    os.makedirs(folder, exist_ok=True)
    shutil.copy(src["harness.html"], os.path.join(folder, "harness.html"))
    shutil.copy(src["studio.js"], os.path.join(folder, "studio.js"))
    session = json.load(open(se[0])) if se else {}
    try:
        session.update(json.loads(p.get("metrics_json") or "{}"))
    except Exception as e:
        ctx.log("metrics_json ignored: %s" % e)
    stack = [s.strip() for s in (p.get("stack") or "").splitlines() if s.strip()]
    studio_data(ctx, folder, cat, thumbs, os.path.dirname(ev[0]), session, run_id, stack, p.get("typed") or "")
    out = ctx.output("pictures", "studio.png")
    screenshot(ctx, os.path.join(folder, "harness.html"), out, 1600, 900)
    made.append("studio.png")
