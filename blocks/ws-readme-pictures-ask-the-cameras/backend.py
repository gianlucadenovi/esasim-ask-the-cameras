# ── EsaSim block ──────────────────────────────────────────────────────
# README pictures (Ask the Cameras) (ws-readme-pictures-ask-the-cameras) · version 1 · worker block, Python: def run(ctx)
# Composes the README's example pictures from the project's own results on this worker: camera contact sheet, alert frames, a live detection frame and the head-blur example.
# Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
# Saved: 2026-12-04
#
# Inputs   ctx.inputs["id"] is a list of files: .path .name .size .read_text() .read_json()
#   catalog     Files (json, jpg)         Camera catalog · several · optional
# Outputs  ctx.output("id", "name.ext") is the path to write; ctx.write_json / ctx.write_text
#   pictures    Files (jpg)               Pictures
#   telemetry   Live telemetry            ctx.telemetry("channel", data) while it runs
# Settings ctx.params["key"]
#   alert_run   number    Live session run = 1448
#   live_run    number    Setup run with a live frame = 1442
#   privacy_run number    Setup run with the sample frame = 1441
#   jobs_dir    text      Run folders = ""
# Runs on  Any worker. Return a dict to fill the "result" output.
# Packages numpy, opencv-python-headless (installed by the worker with pip when missing)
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
    ctx.log("Made: %s" % ", ".join(made))
    return {"pictures": made}
