# ── EsaSim block ──────────────────────────────────────────────────────
# Open camera catalog (ws-open-camera-catalog) · version 4 · worker block, Python: def run(ctx)
# Finds open public cameras (YouTube live search, live channels, city open-data camera lists, single streams), checks them in parallel, counts people and vehicles, and saves cameras.json with head-blurr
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
#   sources     textarea  Sources (Name | Source | Place, one per line) = "Jackson Town Square | https://www.youtube.com/watch?v=1EiC9b…
#   keywords    text      Keep channel streams whose title has = "square, street, crossing, traffic, town, avenue, plaza, times, harbor…
#   open_data_keywords text      Keep open-data cameras whose name has = "broadway, 5 ave, 6 ave, 7 ave, 8 ave, 42 st, 34 st, 14 st, canal st,…
#   max_per_channel number    Most cameras per source = 6
#   parallel    number    Cameras checked at once = 8
#   preselect   number    Preselected cameras = 4
# Runs on  Any worker. Return a dict to fill the "result" output.
# Packages numpy, opencv-python-headless, yt-dlp[default], deno (installed by the worker with pip when missing)
# EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
# ── end of EsaSim block header ────────────────────────────────────────

"""Open camera catalog: the list of open public cameras the studio offers.

Sources, one per line:  Name | Source | Place   (Name and Place optional)
  search: <words>                       YouTube's live-now search (e.g. "search: shibuya crossing live cam"): the live
                                        streams it finds (the query chooses; no title filter)
  https://www.youtube.com/@x/streams    a channel's live tab: every stream live now, filtered by the keywords
  https://…/cameras(.json)              an open-data list of cameras (JSON with image URLs, such as NYC DOT's): the
                                        online ones whose name has an open-data keyword
  any other URL                         one camera: YouTube live, HLS (.m3u8), RTSP, MJPEG or a still image
Every camera is opened once (in parallel): one frame, people and vehicles counted, heads blurred, a small thumbnail.
cameras.json + thumbs/ are the output; keep them in the project's assets (folder "cameras") so the studio finds them.
Frames are analysed in memory only: nothing is recorded or redistributed. Check each owner's terms.
"""
import importlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0 (EsaSim worker; Ask the Cameras catalog)"}
LIVE_FILTER = "EgJAAQ%3D%3D"                    # YouTube search filter "Live"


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


def flat_list(url, n):
    """Entries of a YouTube tab or search page, without opening each video."""
    ytdlp = importlib.import_module("yt_dlp")
    with ytdlp.YoutubeDL(dict(ytdl_opts(), extract_flat="in_playlist", playlistend=n)) as y:
        info = y.extract_info(url, download=False)
    out = []
    for e in info.get("entries") or []:
        if e and e.get("entries"):
            out += [x for x in e["entries"] if x]
        elif e:
            out.append(e)
    return info, out


def youtube_live(url, n, live_only):
    info, out = flat_list(url, n)
    lives = [e for e in out if e.get("live_status") == "is_live" or e.get("is_live")]
    if not lives and not live_only:
        lives = out
    return [{"name": e.get("title") or e.get("id"), "url": "https://www.youtube.com/watch?v=" + e["id"],
             "channel": e.get("channel") or e.get("uploader") or info.get("channel") or info.get("title") or ""}
            for e in lives if e.get("id") and len(str(e["id"])) == 11]


def open_data_list(url, keys, n):
    """A JSON list of cameras (NYC DOT style: [{name, imageUrl, isOnline, area}, ...]) to single still-image cameras."""
    raw = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8", "replace"))
    items = raw if isinstance(raw, list) else next((v for v in raw.values() if isinstance(v, list)), []) if isinstance(raw, dict) else []
    if isinstance(raw, dict) and raw.get("features"):
        items = [dict(f.get("properties", {}), **{"_geo": f.get("geometry")}) for f in raw["features"]]
    cams = []
    for it in items:
        if not isinstance(it, dict):
            continue
        low = {k.lower(): v for k, v in it.items()}
        img = next((low[k] for k in ("imageurl", "image_url", "image", "href", "url", "snapshot") if isinstance(low.get(k), str) and low[k].startswith("http")), None)
        name = next((low[k] for k in ("name", "title", "description", "location", "id") if low.get(k)), None)
        if not img or not name or low.get("isonline") is False or str(low.get("isonline")).lower() == "false":
            continue
        place = low.get("area") or low.get("region") or low.get("borough") or ""
        if keys and not any(k in (str(name) + " " + str(place)).lower() for k in keys):
            continue
        cams.append({"name": str(name)[:90], "url": img, "place": str(place)})
    step = max(1, len(cams) // max(1, n))                         # spread over the list, not the first n of one street
    return cams[::step][:n], len(items)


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
        meta = {"title": m.get("title"), "channel": m.get("channel")}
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
        buf = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read()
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
        w = (d.get("engine") if gpu else None) or d.get("weights") or "yolo11s.pt"
        model = ul.YOLO(w, task="detect")
        ctx.log("Counting with %s on %s" % (w, "the GPU" if gpu else "the CPU"))
    except Exception as e:
        ctx.log("No detector (%s): cameras are listed without counts." % e)
    keys = [k.strip().lower() for k in (p.get("keywords") or "").split(",") if k.strip()]
    data_keys = [k.strip().lower() for k in (p.get("open_data_keywords") or "").split(",") if k.strip()]
    max_n = int(p.get("max_per_channel") or 6)
    cands = []
    for line in (p.get("sources") or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [x.strip() for x in line.split("|")]
        name, src, place = (("", parts[0], "") if len(parts) == 1 else (parts[0], parts[1], parts[2] if len(parts) > 2 else ""))
        try:
            if src.lower().startswith("search:"):
                q = src.split(":", 1)[1].strip()
                url = "https://www.youtube.com/results?search_query=%s&sp=%s" % (urllib.parse.quote_plus(q), LIVE_FILTER)
                found = youtube_live(url, max_n * 3, True)            # the query chooses: no title filter
                ctx.log("search '%s': %d live streams" % (q, len(found)))
                cands += [{"name": f["name"], "url": f["url"], "place": place or f["channel"], "source": "search: " + q} for f in found[:max_n]]
            elif re.search(r"youtube\.com/.+/(streams|live)$", src):
                found = youtube_live(src if src.endswith("/streams") else src[:-5] + "/streams", max_n * 4, False)
                if keys:
                    found = [f for f in found if any(k in f["name"].lower() for k in keys)] or found[:2]
                ctx.log("%s: %d live streams" % (src, len(found)))
                cands += [{"name": f["name"], "url": f["url"], "place": place or f["channel"], "source": src} for f in found[:max_n]]
            elif re.search(r"/api/cameras/?$|cameras\.json$|/cameras$", src):
                found, total = open_data_list(src, data_keys, max_n)
                ctx.log("%s: %d of %d cameras kept" % (src, len(found), total))
                cands += [dict(f, place=place or f["place"], source=src, name=(name + " · " if name else "") + f["name"]) for f in found]
            else:
                cands.append({"name": name or src, "url": src, "place": place, "source": src})
        except Exception as e:
            ctx.log("%s: could not list (%s)" % (src, str(e)[-200:]))
    seen, uniq = set(), []
    for c in cands:
        if c["url"] not in seen:
            seen.add(c["url"])
            uniq.append(c)
    ctx.progress(10, "%d cameras to check" % len(uniq))
    ctx.log("Checking %d cameras, %d at a time" % (len(uniq), int(p.get("parallel") or 6)))

    def check(c):
        t0 = time.time()
        try:
            frame, kind, meta = grab(c["url"], cv2, np)
            return c, frame, kind, meta, time.time() - t0, None
        except Exception as e:
            return c, None, None, None, time.time() - t0, str(e)[-160:]

    cams, done = [], 0
    with ThreadPoolExecutor(max_workers=int(p.get("parallel") or 6)) as pool:
        for c, frame, kind, meta, dt, err in pool.map(check, uniq):
            done += 1
            ctx.progress(10 + 85 * done / max(1, len(uniq)), "%d of %d checked, %d live" % (done, len(uniq), len(cams)))
            if err:
                ctx.log("skip %-60s %s" % (c["name"][:60], err))
                continue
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
            nm = c["name"] if c["name"] != c["url"] else (meta.get("title") or c["name"])
            cams.append({"id": tid, "name": nm[:90], "title": meta.get("title"), "url": c["url"], "place": c["place"], "kind": kind,
                         "source": c["source"], "ok": True, "width": int(frame.shape[1]), "height": int(frame.shape[0]),
                         "people": people, "vehicles": vehicles, "counts": counts, "thumb": "cameras/thumbs/%s.jpg" % tid,
                         "open_s": round(dt, 1), "checked": time.strftime("%Y-%m-%d %H:%M")})
            ctx.log("ok   %-60s %d people, %d vehicles (%s, %.1f s)" % (nm[:60], people, vehicles, kind, dt))
    cams.sort(key=lambda c: -(c["people"] + c["vehicles"]))
    want, picked, used = int(p.get("preselect") or 3), [], set()
    for c in cams:                                   # the busiest video camera of each source first: a varied demo
        if len(picked) < want and c["source"] not in used and (c["people"] + c["vehicles"]) > 0 and c["kind"] != "image":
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
    rows = ["name,place,kind,people,vehicles,source,url"] + ['"%s","%s",%s,%d,%d,"%s",%s' % (
        c["name"].replace('"', "'"), c["place"].replace('"', "'"), c["kind"], c["people"], c["vehicles"], c["source"].replace('"', "'"), c["url"]) for c in cams]
    ctx.write_text("table", "cameras.csv", "\n".join(rows))
    ctx.log("%d live cameras of %d checked" % (len(cams), len(uniq)))
    return {"cameras": len(cams), "checked": len(uniq)}
