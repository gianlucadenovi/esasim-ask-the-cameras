# ── EsaSim block ──────────────────────────────────────────────────────
# Open camera catalog (ws-open-camera-catalog) · version 3 · worker block, Python: def run(ctx)
# Lists open public cameras (YouTube live channels, HLS/RTSP streams, still-image cams), opens each once, counts people and vehicles, and saves cameras.json with head-blurred thumbnails for the studio.
# Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
# Saved: 2026-12-04
#
# Inputs   ctx.inputs["id"] is a list of files: .path .name .size .read_text() .read_json()
#   (none)
# Outputs  ctx.output("id", "name.ext") is the path to write; ctx.write_json / ctx.write_text
#   catalog     Files (json, jpg)         Catalog · cameras.json and thumbs/*.jpg
#   table       Table (csv)               Cameras
#   telemetry   Live telemetry            ctx.telemetry("channel", data) while it runs
# Settings ctx.params["key"]
#   sources     textarea  Sources (Name | URL | Place, one per line) = "Jackson Town Square | https://www.youtube.com/watch?v=1EiC9bvVG…
#   keywords    text      Keep channel streams whose title has = "square, street, crossing, traffic, town, avenue, plaza, times, harbor…
#   max_per_channel number    Most cameras per channel = 6
#   preselect   number    Preselected cameras = 3
# Runs on  Any worker. Return a dict to fill the "result" output.
# Packages numpy, opencv-python-headless, yt-dlp[default], deno (installed by the worker with pip when missing)
# EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
# ── end of EsaSim block header ────────────────────────────────────────

"""Open camera catalog: the list of open public cameras the studio offers.

Sources, one per line:  Name | URL | Place   (Name and Place optional)
  - a YouTube channel's live tab (https://www.youtube.com/@channel/streams): every stream live now is listed,
    filtered by the keywords (street, square, crossing ...);
  - a single YouTube live video, an HLS (.m3u8) / RTSP / MJPEG stream, or a still-image camera URL.
Each camera is opened once: one frame, people and vehicles counted, heads blurred, saved as a small thumbnail.
cameras.json + thumbs/ are the output; keep them in the project's assets (folder "cameras") so the studio finds them.
Only frames in memory: nothing is recorded or redistributed. Check each owner's terms before using a camera.
"""
import importlib
import json
import os
import re
import sys
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (EsaSim worker; Ask the Cameras catalog)"}


def setup_json():
    paths = []
    if os.environ.get("LOCALAPPDATA"):
        paths.append(os.path.join(os.environ["LOCALAPPDATA"], "EsaSim", "ask-cameras", "setup.json"))
    paths.append(os.path.join(os.path.expanduser("~"), ".cache", "esasim", "ask-cameras", "setup.json"))
    for p in paths:
        if os.path.exists(p):
            return json.load(open(p))
    return {}


def ytdl_opts():
    opts = {"quiet": True, "no_warnings": True, "noplaylist": False, "skip_download": True}
    try:
        deno = importlib.import_module("deno")
        opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
    except Exception:
        pass
    return opts


def channel_lives(url, max_n):
    ytdlp = importlib.import_module("yt_dlp")
    opts = dict(ytdl_opts(), extract_flat="in_playlist", playlistend=max(10, max_n * 4))
    with ytdlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=False)
    out = []
    for e in info.get("entries") or []:
        if e.get("entries"):
            out += [x for x in e["entries"] if x]
        else:
            out.append(e)
    lives = [e for e in out if (e.get("live_status") == "is_live" or e.get("is_live"))]
    if not lives:
        lives = out[:max_n * 2]
    return [{"name": e.get("title") or e.get("id"), "url": "https://www.youtube.com/watch?v=" + e["id"],
             "channel": info.get("channel") or info.get("uploader") or info.get("title")} for e in lives if e.get("id")]


def youtube_stream(url):
    ytdlp = importlib.import_module("yt_dlp")
    with ytdlp.YoutubeDL(dict(ytdl_opts(), format="all", noplaylist=True)) as y:
        meta = y.extract_info(url, download=False)
    fmts = [f for f in (meta.get("formats") or []) if f.get("vcodec") not in (None, "none") and f.get("url")]
    if not fmts:
        raise RuntimeError("no video formats")
    good = [f for f in fmts if (f.get("height") or 0) <= 720] or fmts
    good.sort(key=lambda f: (("m3u8" in (f.get("protocol") or "")), f.get("height") or 0))
    return good[-1]["url"], meta


def grab(url, cv2, np):
    meta = {}
    if "youtube.com" in url or "youtu.be" in url:
        src, m = youtube_stream(url)
        meta = {"title": m.get("title"), "live": bool(m.get("is_live")), "channel": m.get("channel")}
        if not m.get("is_live"):
            raise RuntimeError("not live now")
        cap = cv2.VideoCapture(src, cv2.CAP_FFMPEG)
        ok, frame = cap.read()
        cap.release()
        kind = "youtube"
    elif re.search(r"\.(m3u8|mpd)(\?|$)|^rtsp://|^rtmp://|mjpg|mjpeg", url, re.I):
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        ok, frame = cap.read()
        cap.release()
        kind = "stream"
    else:
        buf = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
        frame = cv2.imdecode(np.frombuffer(buf, np.uint8), cv2.IMREAD_COLOR)
        ok = frame is not None
        kind = "image"
    if not ok or frame is None:
        raise RuntimeError("no frame")
    return frame, kind, meta


def blur_heads(cv2, img, boxes):
    h, w = img.shape[:2]
    for (x1, y1, x2, y2, c) in boxes:
        if c != 0:
            continue
        x1, x2 = max(0, int(x1)), min(w, int(x2))
        hy2 = int(y1 + 0.22 * (y2 - y1))
        y1 = max(0, int(y1))
        if x2 - x1 < 3 or hy2 - y1 < 3:
            continue
        roi = img[y1:hy2, x1:x2]
        k = max(15, (max(roi.shape[:2]) // 2) | 1)
        img[y1:hy2, x1:x2] = cv2.GaussianBlur(roi, (k, k), 0)
    return img


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "cam").lower()).strip("-")[:48] or "cam"


def run(ctx):
    try:                                   # FFmpeg inside OpenCV may not find the system's certificates on Linux
        certifi = importlib.import_module("certifi")
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        os.environ.setdefault("SSL_CERT_DIR", os.path.dirname(certifi.where()))
    except Exception:
        pass
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")
    p = ctx.params
    cv2 = importlib.import_module("cv2")
    np = importlib.import_module("numpy")
    st = setup_json()
    if st.get("torch_path") and st["torch_path"] not in sys.path:
        sys.path.insert(0, st["torch_path"])
    model, device = None, "cpu"
    try:
        torch = importlib.import_module("torch")
        ul = importlib.import_module("ultralytics")
        import logging
        ul.utils.LOGGER.setLevel(logging.ERROR)
        d = st.get("detector") or {}
        gpu = torch.cuda.is_available()
        device = 0 if gpu else "cpu"
        w = (d.get("engine") if gpu else None) or d.get("weights") or "yolo11n.pt"
        model = ul.YOLO(w, task="detect")
        ctx.log("Counting with %s on %s" % (w, "the GPU" if gpu else "the CPU"))
    except Exception as e:
        ctx.log("No detector (%s): cameras are listed without counts. Run 0 · Set up the NVIDIA worker first." % e)
    keys = [k.strip().lower() for k in (p.get("keywords") or "").split(",") if k.strip()]
    max_n = int(p.get("max_per_channel") or 6)
    cands = []
    for line in (p.get("sources") or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x.strip() for x in line.split("|")]
        if len(parts) == 1:
            name, url, place = "", parts[0], ""
        else:
            name, url, place = parts[0], parts[1], (parts[2] if len(parts) > 2 else "")
        if re.search(r"youtube\.com/.+/streams$", url):
            try:
                found = channel_lives(url, max_n)
                if keys:
                    found = [f for f in found if any(k in (f["name"] or "").lower() for k in keys)] or found[:2]
                ctx.log("%s: %d live streams listed" % (url, len(found)))
                for f in found[:max_n]:
                    cands.append({"name": f["name"], "url": f["url"], "place": place or f.get("channel") or "", "source": url})
            except Exception as e:
                ctx.log("%s: could not list (%s)" % (url, str(e)[-200:]))
        else:
            cands.append({"name": name or url, "url": url, "place": place, "source": url})
    seen, cams = set(), []
    ctx.progress(10, "%d cameras to check" % len(cands))
    for i, c in enumerate(cands):
        if c["url"] in seen:
            continue
        seen.add(c["url"])
        t0 = time.time()
        try:
            frame, kind, meta = grab(c["url"], cv2, np)
            counts, boxes = {}, []
            if model is not None:
                r = model.predict(frame, imgsz=640, verbose=False, device=device)[0]
                for b in r.boxes:
                    x1, y1, x2, y2 = [float(v) for v in b.xyxy[0].tolist()]
                    cl = int(b.cls[0])
                    boxes.append((x1, y1, x2, y2, cl))
                    n = r.names.get(cl, str(cl))
                    counts[n] = counts.get(n, 0) + 1
            img = blur_heads(cv2, frame.copy(), boxes)
            s = 480.0 / img.shape[1]
            thumb = cv2.resize(img, (480, int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
            tid = slug(c["name"]) + "-" + str(len(cams) + 1)
            cv2.imwrite(ctx.output("catalog", "thumbs/%s.jpg" % tid), thumb, [cv2.IMWRITE_JPEG_QUALITY, 70])
            people = counts.get("person", 0)
            vehicles = sum(counts.get(k, 0) for k in ("car", "truck", "bus", "motorcycle", "bicycle"))
            cams.append({"id": tid, "name": (c["name"] if c["name"] != c["url"] else (meta.get("title") or c["name"]))[:90], "title": meta.get("title"),
                         "url": c["url"], "place": c["place"], "kind": kind, "source": c["source"], "ok": True,
                         "width": int(frame.shape[1]), "height": int(frame.shape[0]), "people": people, "vehicles": vehicles,
                         "counts": counts, "thumb": "cameras/thumbs/%s.jpg" % tid, "open_s": round(time.time() - t0, 1),
                         "checked": time.strftime("%Y-%m-%d %H:%M")})
            ctx.log("ok   %-60s %d people, %d vehicles (%.1f s)" % (cams[-1]["name"][:60], people, vehicles, time.time() - t0))
        except Exception as e:
            ctx.log("skip %-60s %s" % (c["name"][:60], str(e)[-160:]))
        ctx.progress(10 + 85 * (i + 1) / max(1, len(cands)), "%d cameras ready" % len(cams))
    cams.sort(key=lambda c: -(c["people"] + c["vehicles"]))
    want, picked, used = int(p.get("preselect") or 3), [], set()
    for c in cams:                                   # the busiest of each source first: a varied demo
        if len(picked) < want and c["source"] not in used and (c["people"] + c["vehicles"]) > 0:
            picked.append(c["id"])
            used.add(c["source"])
    for c in cams:
        if len(picked) < want and c["id"] not in picked:
            picked.append(c["id"])
    for c in cams:
        c["default"] = c["id"] in picked
    cat = {"format": "ask-cameras.catalog/1", "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "cameras": cams,
           "note": "Open public cameras; frames are analysed in memory only. Faces are never identified; heads are blurred."}
    ctx.write_json("catalog", "cameras.json", cat)
    rows = ["name,place,kind,people,vehicles,url"] + ['"%s","%s",%s,%d,%d,%s' % (c["name"].replace('"', "'"), c["place"].replace('"', "'"), c["kind"],
                                                                              c["people"], c["vehicles"], c["url"]) for c in cams]
    ctx.write_text("table", "cameras.csv", "\n".join(rows))
    return {"cameras": len(cams), "checked": len(seen)}
