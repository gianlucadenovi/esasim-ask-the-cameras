# ── EsaSim block ──────────────────────────────────────────────────────
# Camera watcher (two-layer) (ws-camera-watcher-two-layer) · version 8 · worker block, Python: def run(ctx)
# Live session over a few open cameras: YOLO (TensorRT) on every sampled frame, a vision-language model only on frames that changed, a stack of things to detect added in plain language while it runs, al
# Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
# Saved: 2026-12-04
#
# Inputs   ctx.inputs["id"] is a list of files: .path .name .size .read_text() .read_json()
#   catalog     Files (json)              Camera catalog · several · optional · cameras/cameras.json from the project's assets: its preselected cameras are used when Cameras is empty
# Outputs  ctx.output("id", "name.ext") is the path to write; ctx.write_json / ctx.write_text
#   events      Items (jsonl, jpg)        Alerts
#   moments     Items (jsonl, jpg)        Described moments
#   metrics     Metrics (json)            Session
#   telemetry   Live telemetry            ctx.telemetry("channel", data) while it runs
# Settings ctx.params["key"]
#   cameras     textarea  Cameras (JSON list of {id, name, url}, or URLs) = ""
#   watch       textarea  Watch for (one per line) = ""
#   sample_fps  number    Frames analysed per second (per camera) = 1
#   preview_fps number    Preview frames per second = 1
#   preview_width number    Preview width (px) = 512
#   stream_height number    Stream height asked of YouTube (px) = 480
#   vlm         select    Vision-language model = "Qwen\/Qwen3-VL-4B-Instruct" of Qwen/Qwen3-VL-4B-Instruct | Qwen/Qwen3-VL-2B-Instruct…
#   vlm_quant   select    VLM precision = "none" of none | 8-bit | 4-bit
#   change_threshold number    Change needed to call the VLM = 2
#   vlm_max_gap_s number    Describe at least every (s) = 120
#   alert_cooldown_s number    Same alert again after (s) = 30
#   max_cameras number    Most cameras = 4
#   minutes     number    Session length (minutes) = 60
#   gpu_cost_per_hour number    GPU $ per hour (for the cost metrics) = 0.9
# Runs on  Any worker, NVIDIA GPU. Return a dict to fill the "result" output.
# Packages numpy, opencv-python-headless, pillow, yt-dlp[default], deno (installed by the worker with pip when missing)
# EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
# ── end of EsaSim block header ────────────────────────────────────────

"""Camera watcher: the live session behind Ask the Cameras.

  cameras --> reader threads (newest frame each) --> CHEAP LAYER: YOLO (TensorRT FP16) at `sample_fps`
                                                      |  counts, boxes, change score per camera
                                                      +-> detector rules  ("more than 5 people", "a dog")  -> alerts
                                                      +-> only when the scene changed -> SMART LAYER: VLM (Qwen3-VL)
                                                              one line + yes/no for every VLM item  -> alerts, history
The studio talks to it while it runs (channel "control"):
  {op: "add", text}  {op: "remove", id}  {op: "cameras", cameras: [{id, name, url}]}  {op: "ask", text}  {op: "stop"}
It streams: "frame" (per camera, heads blurred), "state" (stack, cameras, metrics), "event" (alerts), "answer", "desc".
Privacy: no face recognition; the head region of every person is blurred in everything sent or saved.
"""
import base64
import importlib
import json
import os
import queue
import re
import sys
import threading
import time

COCO = {"person": 0, "people": 0, "persons": 0, "pedestrian": 0, "pedestrians": 0, "man": 0, "woman": 0,
        "bicycle": 1, "bicycles": 1, "bike": 1, "bikes": 1, "cyclist": 1, "cyclists": 1, "car": 2, "cars": 2,
        "motorcycle": 3, "motorcycles": 3, "motorbike": 3, "bus": 5, "buses": 5, "truck": 7, "trucks": 7,
        "dog": 16, "dogs": 16, "horse": 17, "horses": 17, "boat": 8, "boats": 8, "umbrella": 25, "umbrellas": 25}
VEHICLES = {2, 3, 5, 7}
WORDS_VEHICLE = ("vehicle", "vehicles")
DESCRIBE = ("You watch a public camera for a video-analytics system. Never describe faces or try to identify anyone.\n"
            "Answer ONLY with JSON: {\"description\": \"<one line, max 25 words: people, vehicles, what they do, where>\", "
            "\"matches\": {%s}}\nFor each key in matches answer true only if the frame clearly shows it:\n%s")


# ------------------------------------------------------------------------------------------------ setup
def load_setup():
    paths = []
    if os.environ.get("LOCALAPPDATA"):
        paths.append(os.path.join(os.environ["LOCALAPPDATA"], "EsaSim", "ask-cameras", "setup.json"))
    paths.append(os.path.join(os.path.expanduser("~"), ".cache", "esasim", "ask-cameras", "setup.json"))
    for p in paths:
        if os.path.exists(p):
            return json.load(open(p))
    return {}


def ytdl_opts():
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True, "format": "all"}
    try:
        deno = importlib.import_module("deno")
        opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
    except Exception:
        pass
    return opts


MAX_H = [480]                                   # stream height asked of YouTube: less to decode on the worker's CPU


def resolve(url):
    if "youtube.com" not in url and "youtu.be" not in url:
        return url
    ytdlp = importlib.import_module("yt_dlp")
    with ytdlp.YoutubeDL(ytdl_opts()) as y:
        meta = y.extract_info(url, download=False)
    fmts = [f for f in (meta.get("formats") or []) if f.get("vcodec") not in (None, "none") and f.get("url")]
    good = [f for f in fmts if (f.get("height") or 0) <= MAX_H[0]] or sorted(fmts, key=lambda f: f.get("height") or 9999)[:1]
    if not good:
        raise RuntimeError("no video format")
    good.sort(key=lambda f: (("m3u8" in (f.get("protocol") or "")), f.get("height") or 0))
    return good[-1]["url"]


# ------------------------------------------------------------------------------------------------ cameras
class Reader(threading.Thread):
    """Keeps the newest frame of one camera; reconnects (and re-resolves YouTube) when the stream drops."""

    def __init__(self, cam, cv2, np):
        super().__init__(daemon=True)
        self.cam, self.cv2, self.np = cam, cv2, np
        self.frame, self.t, self.status, self.n = None, 0.0, "connecting", 0
        self.fps_in, self.height, self._t0, self._n0 = 0.0, 0, time.time(), 0
        self.stop_flag = False
        self.lock = threading.Lock()

    def latest(self):
        with self.lock:
            return self.frame, self.t

    def run(self):
        cv2 = self.cv2
        still = not re.search(r"youtube|youtu\.be|\.m3u8|\.mpd|rtsp://|rtmp://|mjpe?g", self.cam["url"], re.I)
        while not self.stop_flag:
            try:
                if still:
                    import urllib.request
                    buf = urllib.request.urlopen(urllib.request.Request(self.cam["url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read()
                    fr = cv2.imdecode(self.np.frombuffer(buf, self.np.uint8), cv2.IMREAD_COLOR)
                    if fr is not None:
                        with self.lock:
                            self.frame, self.t, self.status = fr, time.time(), "live"
                            self.n += 1
                    time.sleep(2.0)
                    continue
                src = resolve(self.cam["url"])
                cap = cv2.VideoCapture(src, cv2.CAP_FFMPEG)
                if not cap.isOpened():
                    cap.release()
                    self.fails = getattr(self, "fails", 0) + 1
                    self.status = "cannot open the stream (try %d)" % self.fails
                    if self.fails in (1, 5) or self.fails % 20 == 0:
                        print("Camera %s: the stream does not open (try %d)" % (self.cam.get("name"), self.fails), flush=True)
                    time.sleep(min(60, 3 * self.fails))
                    continue
                self.fails = 0
                bad = 0
                while not self.stop_flag:
                    ok, fr = cap.read()
                    if not ok:
                        bad += 1
                        if bad > 50:
                            break
                        time.sleep(0.05)
                        continue
                    bad = 0
                    with self.lock:
                        self.frame, self.t, self.status = fr, time.time(), "live"
                        self.n += 1
                    now = time.time()
                    if now - self._t0 >= 2.0:                      # frames the worker really decodes per second
                        self.fps_in = round((self.n - self._n0) / (now - self._t0), 1)
                        self._t0, self._n0, self.height = now, self.n, int(fr.shape[0])
                cap.release()
                self.status = "reconnecting"
            except Exception as e:
                self.status = "error: %s" % str(e)[-120:]
                time.sleep(5)


# ------------------------------------------------------------------------------------------------ watch items
def route(text):
    """A prompt to a rule. Counts and plain object classes go to the detector; the rest to the VLM."""
    t = text.strip().lower().rstrip("?.!")
    m = re.search(r"(more than|over|above|at least|fewer than|less than|under|below|>=|<=|>|<)\s*(\d+)\s+([a-z]+)", t)
    if m:
        word = m.group(3)
        cls = None
        if word in COCO:
            cls = {COCO[word]}
        elif word in WORDS_VEHICLE:
            cls = set(VEHICLES)
        if cls is not None:
            op = {"more than": ">", "over": ">", "above": ">", "at least": ">=", "fewer than": "<", "less than": "<",
                  "under": "<", "below": "<"}.get(m.group(1), m.group(1))
            rest = (t[:m.start()] + t[m.end():]).strip(" ,")
            if not re.search(r"[a-z]{3,}", re.sub(r"\b(alert|me|if|when|there|are|is|show|moments|with|in|the|frame|any|camera|on)\b", "", rest)):
                return {"layer": "detector", "cls": sorted(cls), "op": op, "n": int(m.group(2))}
    words = re.sub(r"\b(alert|me|if|when|there|is|are|a|an|any|the|show|tell|notify|see|you|appears?|in|on|frame|camera|someone|some)\b", " ", t).split()
    if len(words) == 1 and (words[0] in COCO or words[0] in WORDS_VEHICLE):
        cls = {COCO[words[0]]} if words[0] in COCO else set(VEHICLES)
        return {"layer": "detector", "cls": sorted(cls), "op": ">=", "n": 1}
    return {"layer": "vlm"}


def check_rule(rule, counts_by_cls):
    v = sum(counts_by_cls.get(c, 0) for c in rule["cls"])
    n, op = rule["n"], rule["op"]
    return {">": v > n, ">=": v >= n, "<": v < n, "<=": v <= n}.get(op, False), v


# ------------------------------------------------------------------------------------------------ privacy, drawing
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


def draw(cv2, img, boxes, names):
    for (x1, y1, x2, y2, c) in boxes:
        col = (60, 200, 255) if c == 0 else (90, 230, 120) if c in VEHICLES else (255, 170, 80)
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), col, 2)
        cv2.putText(img, names.get(c, str(c)), (int(x1), max(12, int(y1) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def jpeg_b64(cv2, img, width, q=65):
    s = width / float(img.shape[1])
    if s < 1:
        img = cv2.resize(img, (width, int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return base64.b64encode(buf.tobytes()).decode("ascii")


def jpeg_fit(cv2, img, width, max_chars):
    """JPEG as base64, shrunk in quality then size until it fits a live message."""
    w = width
    while True:
        for q in (80, 70, 60, 50, 40):
            b = jpeg_b64(cv2, img, w, q)
            if len(b) <= max_chars:
                return b
        w = int(w * 0.8)
        if w < 160:
            return b


def signature(boxes, w, h):
    """Counts per class and a coarse 8x6 occupancy grid: what the change score compares."""
    counts, grid = {}, {}
    for (x1, y1, x2, y2, c) in boxes:
        counts[c] = counts.get(c, 0) + 1
        gx, gy = int(8 * ((x1 + x2) / 2) / max(1, w)), int(6 * ((y1 + y2) / 2) / max(1, h))
        grid[(c, gx, gy)] = grid.get((c, gx, gy), 0) + 1
    return counts, grid


def change_score(a, b):
    if a is None or b is None:
        return 99.0
    ca, ga = a
    cb, gb = b
    s = sum(abs(ca.get(k, 0) - cb.get(k, 0)) for k in set(ca) | set(cb))
    s += 0.5 * sum(abs(ga.get(k, 0) - gb.get(k, 0)) for k in set(ga) | set(gb))
    return s


# ------------------------------------------------------------------------------------------------ VLM
def load_vlm(ctx, repo, quant, cc):
    os.environ["USE_HUB_KERNELS"] = "0"
    if "transformers" not in sys.modules:
        sys.modules["kernels"] = None
    torch = importlib.import_module("torch")
    tf = importlib.import_module("transformers")
    hub = importlib.import_module("huggingface_hub")
    local = hub.snapshot_download(repo, allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.jinja", "*.py"])
    dtype = torch.bfloat16 if (cc or 0) >= 8.0 else torch.float16
    kw = {"dtype": dtype, "device_map": "cuda:0", "attn_implementation": "sdpa"}
    if quant in ("8-bit", "4-bit"):
        kw["quantization_config"] = tf.BitsAndBytesConfig(load_in_8bit=quant == "8-bit", load_in_4bit=quant == "4-bit",
                                                          bnb_4bit_compute_dtype=dtype, bnb_4bit_quant_type="nf4")
    model = tf.AutoModelForImageTextToText.from_pretrained(local, **kw).eval()
    proc = tf.AutoProcessor.from_pretrained(local)
    return model, proc, torch


def vlm_chat(model, proc, torch, image, text, max_new=120):
    content = ([{"type": "image", "image": image}] if image is not None else []) + [{"type": "text", "text": text}]
    inputs = proc.apply_chat_template([{"role": "user", "content": content}], tokenize=True, add_generation_prompt=True,
                                      return_dict=True, return_tensors="pt").to(model.device)
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=max_new, do_sample=False)
    return proc.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()


def parse_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {"description": text.strip()[:200], "matches": {}}
    try:
        return json.loads(m.group(0))
    except Exception:
        d = {"description": "", "matches": {}}
        dm = re.search(r'"description"\s*:\s*"([^"]*)"', text)
        if dm:
            d["description"] = dm.group(1)
        for k, v in re.findall(r'"(w\d+)"\s*:\s*(true|false)', text):
            d["matches"][k] = v == "true"
        return d


# ------------------------------------------------------------------------------------------------ run
def stream_env():
    """FFmpeg inside OpenCV brings its own OpenSSL, which on some Linux workers does not find the system's certificates
    ("certificate verify failed" on every HTTPS/HLS stream): give it Python's CA bundle. And keep OpenCV quiet."""
    try:
        certifi = importlib.import_module("certifi")
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        os.environ.setdefault("SSL_CERT_DIR", os.path.dirname(certifi.where()))
    except Exception:
        pass
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")
    os.environ.setdefault("OPENCV_VIDEOIO_PRIORITY_LIST", "FFMPEG")


def run(ctx):
    stream_env()
    p = ctx.params
    st = load_setup()
    if st.get("torch_path") and st["torch_path"] not in sys.path:
        sys.path.insert(0, st["torch_path"])
    cv2 = importlib.import_module("cv2")
    np = importlib.import_module("numpy")
    torch = importlib.import_module("torch")
    ul = importlib.import_module("ultralytics")
    import logging
    ul.utils.LOGGER.setLevel(logging.ERROR)
    PIL = importlib.import_module("PIL.Image")
    gpu = torch.cuda.is_available()
    dev = 0 if gpu else "cpu"
    d = st.get("detector") or {}
    wts = (d.get("engine") if gpu else None) or d.get("weights") or "yolo11s.pt"
    det = ul.YOLO(wts, task="detect")
    imgsz = int(d.get("imgsz") or 640)
    names = det.names if isinstance(det.names, dict) else dict(enumerate(det.names))
    ctx.log("Detector: %s on %s" % (wts, "GPU" if gpu else "CPU"))
    DETR = {"m": det, "kind": "TensorRT" if str(wts).endswith(".engine") else "PyTorch"}

    def build_engine():
        """First start on a GPU: TensorRT for its generation, a FP16 engine for this exact GPU, then the switch."""
        import shutil
        import subprocess
        try:
            cc = torch.cuda.get_device_capability(0)
            try:
                importlib.import_module("tensorrt")
            except Exception:
                spec = "tensorrt-cu12>=10.0,<10.5" if cc[0] + cc[1] / 10.0 < 7.5 else "tensorrt-cu12"
                ctx.log("Installing %s for the TensorRT detector (once per worker)" % spec)
                subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", spec, "onnx>=1.15", "onnxslim"],
                               capture_output=True, timeout=3600)
                importlib.invalidate_caches()
                importlib.import_module("tensorrt")
            local = os.environ.get("LOCALAPPDATA")
            root = os.path.join(local, "EsaSim", "ask-cameras") if local else os.path.join(os.path.expanduser("~"), ".cache", "esasim", "ask-cameras")
            os.makedirs(os.path.join(root, "detector"), exist_ok=True)
            tag = re.sub(r"[^A-Za-z0-9]+", "-", torch.cuda.get_device_name(0)).strip("-")
            engine = os.path.join(root, "detector", "yolo11s_%d_fp16_%s.engine" % (imgsz, tag))
            if not os.path.exists(engine):
                ctx.log("Building the TensorRT FP16 engine for %s (a few minutes, once)" % torch.cuda.get_device_name(0))
                cwd = os.getcwd()
                os.chdir(os.path.join(root, "detector"))
                try:
                    src = ul.YOLO("yolo11s.pt")
                    out = src.export(format="engine", half=True, imgsz=imgsz, device=0, batch=1, workspace=4, simplify=True, verbose=False)
                finally:
                    os.chdir(cwd)
                shutil.move(str(out), engine)
            DETR["m"] = ul.YOLO(engine, task="detect")
            DETR["kind"] = "TensorRT"
            M["det_s"], M["frames"] = 0.0, 0                     # the detector timing restarts with the engine
            s = load_setup()
            s.setdefault("detector", {}).update({"engine": engine, "imgsz": imgsz, "best": "tensorrt_fp16"})
            s["gpu"] = torch.cuda.get_device_name(0)
            s["compute_capability"] = cc[0] + cc[1] / 10.0
            with open(os.path.join(root, "setup.json"), "w") as fh:
                json.dump(s, fh, indent=1)
            ctx.log("Detector now on the TensorRT FP16 engine: %s" % engine)
        except Exception as e:
            ctx.log("No TensorRT engine (%s): the detector stays on PyTorch." % str(e)[-300:])

    cams = []
    try:
        cams = json.loads(p.get("cameras") or "[]")
    except Exception:
        cams = [{"id": "cam%d" % i, "name": u, "url": u} for i, u in enumerate((p.get("cameras") or "").split()) if u.startswith("http")]
    if not cams:
        for f in ctx.inputs.get("catalog", []) or []:
            if f.name.endswith("cameras.json"):
                cams = [c for c in f.read_json().get("cameras", []) if c.get("default")]
    cams = cams[:int(p.get("max_cameras") or 4)]
    readers = {}

    def set_cameras(lst):
        want = {c["id"]: c for c in lst[:int(p.get("max_cameras") or 4)]}
        for cid in list(readers):
            if cid not in want:
                readers[cid].stop_flag = True
                del readers[cid]
        for cid, c in want.items():
            if cid not in readers:
                r = Reader(c, cv2, np)
                r.start()
                readers[cid] = r
    set_cameras(cams)
    ctx.log("Cameras: %s" % ", ".join(c["name"] for c in cams))

    stack, seq = [], [0]

    def add_item(text):
        text = (text or "").strip()
        if not text or any(i["text"].lower() == text.lower() for i in stack):
            return None
        seq[0] += 1
        it = dict(route(text), id="w%d" % seq[0], text=text, hits=0, last_hit=None, last_cam=None, added=time.time())
        stack.append(it)
        ctx.log("Watching for [%s] %s" % (it["layer"], text))
        return it
    for line in (p.get("watch") or "").splitlines():
        add_item(line)

    vlm = {"model": None, "status": "off"}
    jobs = queue.Queue()
    results = queue.Queue()
    vlm_label = p.get("vlm") or "Qwen/Qwen3-VL-4B-Instruct"
    if vlm_label != "none" and gpu:
        vlm["status"] = "loading"

        def vlm_worker():
            try:
                t0 = time.time()
                vlm["model"], vlm["proc"], _ = load_vlm(ctx, vlm_label, p.get("vlm_quant") or "none", st.get("compute_capability"))
                vlm["status"] = "ready"
                ctx.log("VLM %s ready in %.0f s" % (vlm_label, time.time() - t0))
            except Exception as e:
                vlm["status"] = "failed: %s" % str(e)[-200:]
                ctx.log("VLM failed: %s" % e)
                return
            while True:
                job = jobs.get()
                if job is None:
                    return
                t1 = time.time()
                try:
                    if job["kind"] == "frame":
                        items = job["items"]
                        keys = ", ".join('"%s": true|false' % i["id"] for i in items)
                        lines = "\n".join("%s: %s" % (i["id"], i["text"]) for i in items) or "(nothing; matches is {})"
                        text = vlm_chat(vlm["model"], vlm["proc"], torch, job["image"], DESCRIBE % (keys, lines))
                        results.put({"kind": "frame", "job": job, "out": parse_json(text), "s": time.time() - t1})
                    else:
                        text = vlm_chat(vlm["model"], vlm["proc"], torch, None, job["prompt"], 300)
                        results.put({"kind": "ask", "job": job, "text": text, "s": time.time() - t1})
                except Exception as e:
                    results.put({"kind": "error", "job": job, "error": str(e)[-300:], "s": time.time() - t1})
        threading.Thread(target=vlm_worker, daemon=True).start()
    elif not gpu:
        vlm["status"] = "off (no GPU)"

    fps = float(p.get("sample_fps") or 1.0)
    prev_every = 1.0 / float(p.get("preview_fps") or 1.0)
    MAX_H[0] = int(p.get("stream_height") or 480)
    prev_w = int(p.get("preview_width") or 512)
    thr = float(p.get("change_threshold") if p.get("change_threshold") is not None else 2.0)
    max_gap = float(p.get("vlm_max_gap_s") or 120)
    cooldown = float(p.get("alert_cooldown_s") if p.get("alert_cooldown_s") is not None else 30)
    cost_h = float(p.get("gpu_cost_per_hour") or 0.9)
    minutes = float(p.get("minutes") or 60)
    pending = {}
    last_sig, last_vlm_t, last_prev, last_alert = {}, {}, {}, {}
    history, moments, events = [], [], []
    M = {"frames": 0, "det_s": 0.0, "vlm_calls": 0, "vlm_s": 0.0, "skipped_unchanged": 0, "lat": [], "asks": 0}
    t_start = time.time()
    next_state = 0.0
    if gpu and DETR["kind"] != "TensorRT":
        threading.Thread(target=build_engine, daemon=True).start()
    ev_f = open(ctx.output("events", "events.jsonl"), "a", encoding="utf-8")
    mo_f = open(ctx.output("moments", "descriptions.jsonl"), "a", encoding="utf-8")

    tel_skipped = [0]

    def tel(channel, data):
        try:
            ctx.telemetry(channel, data)
        except ValueError as e:
            tel_skipped[0] += 1
            if tel_skipped[0] in (1, 10, 100):
                ctx.log("Live message on '%s' skipped (%s); %d so far" % (channel, e, tel_skipped[0]))

    def emit_event(item, cid, why, img_small, t_frame, extra=None):
        key = (item["id"], cid)
        now = time.time()
        if now - last_alert.get(key, 0) < cooldown:
            return
        last_alert[key] = now
        item["hits"] += 1
        item["last_hit"], item["last_cam"] = now, cid
        cam = readers[cid].cam if cid in readers else {"name": cid}
        rd = readers.get(cid)

        def stamp(t):
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + (".%03d " % int((t % 1) * 1000)) + time.strftime("%z", time.localtime(t))
        ev = {"id": "e%d" % (len(events) + 1), "item": item["id"], "text": item["text"], "layer": item["layer"], "cam": cid,
              "cam_name": cam.get("name"), "cam_place": cam.get("place"), "cam_url": cam.get("url"),
              "t": now, "time": time.strftime("%H:%M:%S", time.localtime(now)), "why": why,
              "latency_s": round(now - t_frame, 2), "t_frame": t_frame, "frame_captured": stamp(t_frame), "alert_raised": stamp(now),
              "rule": {k: item.get(k) for k in ("op", "n", "cls") if item.get(k) is not None} or None,
              "detector": DETR["kind"], "device": "GPU" if gpu else "CPU",
              "stream_fps_in": rd.fps_in if rd else None, "stream_height": rd.height if rd else None}
        if extra:
            ev.update(extra)
        M["lat"].append(now - t_frame)
        events.append(ev)
        ev_f.write(json.dumps(ev) + "\n")
        ev_f.flush()
        cv2.imwrite(ctx.output("events", "%s.jpg" % ev["id"]), img_small, [cv2.IMWRITE_JPEG_QUALITY, 85])
        ctx.write_json("events", "%s.json" % ev["id"], ev)
        small_ev = dict(ev, thumb=jpeg_fit(cv2, img_small, 320, 9000))
        if len(json.dumps(small_ev)) > 55000:
            small_ev["boxes"] = sorted(ev.get("boxes") or [], key=lambda d: -d["conf"])[:40]
        tel("event", small_ev)
        tel("event_image", {"id": ev["id"], "jpg": jpeg_fit(cv2, img_small, 960, 56000)})
        ctx.log("ALERT %s . %s . %s" % (ev["time"], cam.get("name"), item["text"]))

    def answer_question(q):
        M["asks"] += 1
        rule = route(q)
        if rule["layer"] == "detector":
            hits = []
            for (t, cid, cnt) in history:
                ok, v = check_rule(rule, cnt)
                if ok and (not hits or hits[-1]["cam"] != cid or t - hits[-1]["t"] > 30):
                    hits.append({"t": t, "time": time.strftime("%H:%M:%S", time.localtime(t)), "cam": cid,
                                 "cam_name": readers[cid].cam.get("name") if cid in readers else cid, "value": v})
            txt = ("%d moments matched (from the detector's counts, no VLM needed)." % len(hits)) if hits else "No moment matched so far."
            ctx.telemetry("answer", {"q": q, "layer": "detector", "text": txt, "hits": hits[-12:]})
            return
        if vlm["model"] is None:
            ws = [w for w in re.findall(r"[a-z]{4,}", q.lower()) if w not in ("when", "show", "moments", "where", "there", "with", "that", "this")]
            hits = [m for m in moments if any(w in m["description"].lower() for w in ws)]
            ctx.telemetry("answer", {"q": q, "layer": "keywords", "text": "%d moments mention it." % len(hits), "hits": hits[-12:]})
            return
        log = "\n".join("[%d] %s %s: %s" % (k, m["time"], m["cam_name"], m["description"]) for k, m in enumerate(moments[-150:]))
        base = max(0, len(moments) - 150)
        prompt = ("Camera log, one line per moment:\n%s\n\nQuestion: %s\nAnswer in one or two sentences, then on the last line "
                  "write MOMENTS: followed by the [numbers] of the matching lines (or MOMENTS: none)." % (log or "(empty)", q))
        jobs.put({"kind": "ask", "q": q, "prompt": prompt, "base": base})

    try:
        while time.time() - t_start < minutes * 60:
            loop_t = time.time()
            for m in ctx.messages("control") or []:
                dd = m.get("data", m) if isinstance(m, dict) else m
                if not isinstance(dd, dict):
                    continue
                op = dd.get("op")
                if op == "add":
                    add_item(dd.get("text"))
                elif op == "remove":
                    stack[:] = [i for i in stack if i["id"] != dd.get("id")]
                elif op == "cameras":
                    set_cameras(dd.get("cameras") or [])
                    ctx.log("Cameras now: %s" % ", ".join(r.cam["name"] for r in readers.values()))
                elif op == "ask":
                    answer_question(dd.get("text") or "")
                elif op == "rate":
                    pf = min(10.0, max(0.2, float(dd.get("preview_fps") or 1.0)))
                    prev_every = 1.0 / pf
                    fps = min(5.0, max(float(dd.get("sample_fps") or 0) or pf, 0.2))
                    ctx.log("Rates now: preview %.1f fps, analysis %.1f fps per camera" % (pf, fps))
                elif op == "stop":
                    raise StopIteration
            for cid, r in list(readers.items()):
                fr, t_fr = r.latest()
                if fr is None:
                    continue
                t0 = time.time()
                res = DETR["m"].predict(fr, imgsz=imgsz, device=dev, verbose=False, conf=0.3)[0]
                M["det_s"] += time.time() - t0
                M["frames"] += 1
                boxes = [tuple(float(v) for v in b.xyxy[0].tolist()) + (int(b.cls[0]),) for b in res.boxes]
                dets = [{"cls": names.get(int(b.cls[0]), str(int(b.cls[0]))), "conf": round(float(b.conf[0]), 3),
                         "box": [int(round(float(v))) for v in b.xyxy[0].tolist()]} for b in res.boxes]
                fsize = [int(fr.shape[1]), int(fr.shape[0])]
                sig = signature(boxes, fr.shape[1], fr.shape[0])
                counts = sig[0]
                history.append((time.time(), cid, counts))
                if len(history) > 200000:
                    del history[:50000]
                vis = blur_heads(cv2, fr.copy(), boxes)
                small = None
                for it in stack:
                    if it["layer"] == "detector":
                        ok, v = check_rule(it, counts)
                        if ok:
                            if small is None:
                                k = 640.0 / vis.shape[1]
                                small = draw(cv2, cv2.resize(vis, (640, int(vis.shape[0] * k))),
                                             [(b[0] * k, b[1] * k, b[2] * k, b[3] * k, b[4]) for b in boxes], names)
                            emit_event(it, cid, "detector: %d counted" % v, small, t_fr, {
                                "boxes": dets, "counts": {names.get(k2, str(k2)): n2 for k2, n2 in sig[0].items()}, "frame_size": fsize,
                                "change": round(min(change_score(sig, last_sig.get(cid)), 99), 1), "counted": v})
                vitems = [i for i in stack if i["layer"] == "vlm"]
                sc = change_score(sig, last_sig.get(cid))
                due = sc >= thr or (time.time() - last_vlm_t.get(cid, 0) > max_gap)
                if vlm["model"] is not None and due and cid not in pending:
                    s = 768.0 / max(vis.shape[:2])
                    im = vis if s >= 1 else cv2.resize(vis, (int(vis.shape[1] * s), int(vis.shape[0] * s)), interpolation=cv2.INTER_AREA)
                    job = {"kind": "frame", "cam": cid, "t_frame": t_fr, "items": [dict(id=i["id"], text=i["text"]) for i in vitems],
                           "image": PIL.fromarray(im[:, :, ::-1].copy()), "vis": im, "counts": {names.get(k, k): v for k, v in counts.items()},
                           "dets": dets, "boxes_raw": boxes, "frame_size": fsize, "change": round(min(sc, 99), 1)}
                    pending[cid] = job
                    jobs.put(job)
                    last_sig[cid] = sig
                    last_vlm_t[cid] = time.time()
                elif not due:
                    M["skipped_unchanged"] += 1
                if time.time() - last_prev.get(cid, 0) >= prev_every:
                    last_prev[cid] = time.time()
                    pv = draw(cv2, vis, boxes, names)
                    tel("frame", {"cam": cid, "name": r.cam.get("name"), "t": t_fr, "jpg": jpeg_fit(cv2, pv, prev_w, 56000),
                                            "counts": {names.get(k, str(k)): v for k, v in counts.items()}, "change": round(min(sc, 99), 1)})
            while not results.empty():
                rr = results.get()
                M["vlm_calls"] += 1
                M["vlm_s"] += rr["s"]
                job = rr["job"]
                if rr["kind"] == "frame":
                    pending.pop(job["cam"], None)
                    out = rr["out"]
                    cid = job["cam"]
                    cam = readers[cid].cam if cid in readers else {"name": cid}
                    mo = {"t": job["t_frame"], "time": time.strftime("%H:%M:%S", time.localtime(job["t_frame"])), "cam": cid,
                          "cam_name": cam.get("name"), "description": str(out.get("description", ""))[:300], "counts": job["counts"],
                          "vlm_s": round(rr["s"], 2), "id": "m%d" % (len(moments) + 1)}
                    moments.append(mo)
                    mo_f.write(json.dumps(mo) + "\n")
                    mo_f.flush()
                    cv2.imwrite(ctx.output("moments", "%s.jpg" % mo["id"]), job["vis"], [cv2.IMWRITE_JPEG_QUALITY, 70])
                    ctx.telemetry("desc", {"cam": cid, "time": mo["time"], "text": mo["description"], "s": mo["vlm_s"]})
                    matches = out.get("matches") or {}
                    for it in stack:
                        if it["layer"] == "vlm" and matches.get(it["id"]) is True:
                            kk = job["vis"].shape[1] / float(job["frame_size"][0])
                            drawn = draw(cv2, job["vis"].copy(), [(b[0] * kk, b[1] * kk, b[2] * kk, b[3] * kk, b[4]) for b in job["boxes_raw"]], names)
                            emit_event(it, cid, "VLM: " + mo["description"], drawn, job["t_frame"], {
                                "description": mo["description"], "boxes": job["dets"], "counts": job["counts"], "frame_size": job["frame_size"],
                                "change": job["change"], "vlm_s": mo["vlm_s"], "moment": mo["id"], "vlm_model": vlm_label})
                elif rr["kind"] == "ask":
                    text = rr["text"]
                    mm = re.search(r"MOMENTS:\s*(.*)$", text, re.S)
                    idx = [int(x) for x in re.findall(r"\d+", mm.group(1))] if mm else []
                    hits = [moments[job["base"] + i] for i in idx if 0 <= job["base"] + i < len(moments)]
                    ans = text[:mm.start()].strip() if mm else text
                    ctx.telemetry("answer", {"q": job["q"], "layer": "vlm", "text": ans, "hits": hits[-12:], "s": round(rr["s"], 2)})
                else:
                    if job.get("kind") == "frame":
                        pending.pop(job.get("cam"), None)
                    ctx.log("VLM error: %s" % rr["error"])
            if time.time() >= next_state:
                next_state = time.time() + 2.0
                el = max(1e-6, time.time() - t_start)
                n_live = max(1, sum(1 for r in readers.values() if r.status == "live"))
                det_ms = 1000 * M["det_s"] / max(1, M["frames"])
                vlm_s = M["vlm_s"] / max(1, M["vlm_calls"])
                gpu_s_h = (M["det_s"] + M["vlm_s"]) / el * 3600 / n_live
                naive_s_h = (M["frames"] / el * 3600 / n_live) * (vlm_s if M["vlm_calls"] else 0)
                mem = round(torch.cuda.memory_allocated() / 1e9, 1) if gpu else 0
                metrics = {"streams": n_live, "det_ms": round(det_ms, 1), "frames": M["frames"], "vlm_calls": M["vlm_calls"],
                           "vlm_share_pct": round(100.0 * M["vlm_calls"] / max(1, M["frames"]), 1), "vlm_s": round(vlm_s, 2),
                           "latency_s": round(sum(M["lat"][-50:]) / max(1, len(M["lat"][-50:])), 2) if M["lat"] else None,
                           "gpu_busy_pct": round(100 * (M["det_s"] + M["vlm_s"]) / el, 1),
                           "cost_per_stream_hour": round(cost_h * gpu_s_h / 3600, 4),
                           "vlm_every_frame_cost_per_stream_hour": round(cost_h * naive_s_h / 3600, 3) if naive_s_h else None,
                           "savings_x": round(naive_s_h / gpu_s_h, 1) if naive_s_h and gpu_s_h else None,
                           "skipped_unchanged": M["skipped_unchanged"], "gpu_mem_gb": mem, "minutes": round(el / 60, 1),
                           "vlm_status": vlm["status"], "vlm_queue": jobs.qsize(), "device": ("GPU " + DETR["kind"]) if gpu else "CPU",
                           "alerts": len(events), "moments": len(moments)}
                ctx.telemetry("state", {"watch": [{k: i.get(k) for k in ("id", "text", "layer", "hits", "last_hit", "last_cam")} for i in stack],
                                        "cameras": [{"id": cid, "name": r.cam.get("name"), "status": r.status, "fps_in": r.fps_in, "height": r.height} for cid, r in readers.items()],
                                        "rates": {"preview_fps": round(1.0 / prev_every, 1), "sample_fps": fps},
                                        "metrics": metrics, "t": time.time()})
                ctx.progress(min(99, 100 * el / (minutes * 60)), "%d cameras . %d alerts . VLM %s" % (len(readers), len(events), vlm["status"]))
            time.sleep(max(0.01, 1.0 / fps - (time.time() - loop_t)))
    except StopIteration:
        ctx.log("Stopped from the studio.")
    finally:
        for r in readers.values():
            r.stop_flag = True
        jobs.put(None)
        ev_f.close()
        mo_f.close()
    el = time.time() - t_start
    summary = {"minutes": round(el / 60, 1), "frames": M["frames"], "vlm_calls": M["vlm_calls"], "alerts": len(events),
               "moments": len(moments), "vlm_share_pct": round(100.0 * M["vlm_calls"] / max(1, M["frames"]), 2)}
    ctx.write_json("metrics", "session.json", summary)
    busy_bg = vlm.get("status") == "loading" or (gpu and DETR["kind"] != "TensorRT")
    if busy_bg:
        # a model download or an engine build may still be running in a background thread: Python would wait for it
        # at exit. The results are written; once EsaSim has them, the process ends by itself.
        ctx.log("Session over; background work (model download or TensorRT build) is left to finish next time.")

        def _end():
            time.sleep(45)
            os._exit(0)
        threading.Thread(target=_end, daemon=True).start()
    return summary
