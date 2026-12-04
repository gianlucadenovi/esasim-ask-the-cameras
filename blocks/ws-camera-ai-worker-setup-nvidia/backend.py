# ── EsaSim block ──────────────────────────────────────────────────────
# Camera AI worker setup (NVIDIA) (ws-camera-ai-worker-setup-nvidia) · version 4 · worker block, Python: def run(ctx)
# Makes an NVIDIA worker ready for camera analytics: CUDA PyTorch for its GPU generation, YOLO exported to TensorRT FP16, a Qwen3-VL model, a stream-reachability test, benchmarks and a two-layer cost mo
# Workspace: Gianluca De Novi's workspace · Author: Gianluca De Novi
# Saved: 2026-12-04
#
# Inputs   ctx.inputs["id"] is a list of files: .path .name .size .read_text() .read_json()
#   (none)
# Outputs  ctx.output("id", "name.ext") is the path to write; ctx.write_json / ctx.write_text
#   report      Text (md, json)           Report · setup_report.md (readable) and setup.json (everything measured)
#   metrics     Metrics (json)            Key numbers
#   frames      Files (jpg)               Test frames · One frame per reachable camera, with detections and heads blurred
#   telemetry   Live telemetry            ctx.telemetry("channel", data) while it runs
# Settings ctx.params["key"]
#   yolo        select    Detector = "yolo11s" of yolo11n | yolo11s | yolo11m | yolo26n | yolo26s
#   imgsz       number    Detector image size = 640
#   tensorrt    bool      Build a TensorRT FP16 engine = true
#   tensorrt_pip text      TensorRT package = "auto"
#   vlm         select    Vision-language model = "Qwen3-VL 4B Instruct" of Qwen3-VL 4B Instruct | Qwen3-VL 2B Instruct | Qwen3-VL 8B I…
#   vlm_quant   select    VLM precision = "none" of none | 8-bit | 4-bit
#   vlm_max_side number    VLM image size (longest side, px) = 768
#   cuda_build  select    PyTorch CUDA build = "auto" of auto | cu128 | cu126 | cu124 | cu121 | cu118
#   test_streams textarea  Test cameras (one URL per line) = "https://www.youtube.com/watch?v=1EiC9bvVGnk\nhttps://opendata.transport.ns…
#   bench_frames number    Benchmark frames = 100
#   sample_fps  number    Cost model: frames sampled per second = 2
#   vlm_calls_per_hour number    Cost model: VLM calls per stream-hour = 60
#   gpu_cost_per_hour number    Cost model: GPU $ per hour = 0.9
#   folder      text      Folder = ""
# Runs on  NVIDIA GPU. Return a dict to fill the "result" output.
# Packages numpy, opencv-python-headless, pillow (installed by the worker with pip when missing)
# EsaSim rewrites these lines from the block's definition each time it is saved: change the definition, not them.
# ── end of EsaSim block header ────────────────────────────────────────

"""Camera AI worker setup (NVIDIA): makes a GPU worker ready for Ask the Cameras, then measures it.

  1. the GPU: name, memory, driver, CUDA version, compute capability (nvidia-smi);
  2. PyTorch + torchvision with CUDA, the build chosen for this GPU generation (Volta/Pascal such as the V100 need the
     CUDA 12.6 builds: PyTorch's 12.8+ builds dropped them), into a folder of its own, checked with real GPU kernels;
  3. the cheap layer: Ultralytics YOLO, exported to a TensorRT FP16 engine for this exact GPU (PyTorch FP16 if not);
  4. the smart layer: a small open vision-language model (Qwen3-VL 4B by default) in FP16/BF16, or 8/4-bit;
  5. the feeds: can this worker open public camera streams (HLS, YouTube live, still-image cameras)?
  6. a benchmark and a cost model: ms per frame for each detector variant, seconds per VLM description, and how many
     streams one GPU carries with the two-layer design.

Everything goes to %LOCALAPPDATA%\\EsaSim\\ask-cameras (Windows) or ~/.cache/esasim/ask-cameras (Linux), with
setup.json: the other blocks of the project read it to find PyTorch, the engine and the model.
Heavy packages are imported with importlib so the worker does not pip-install a CPU PyTorch on its own.
"""
import importlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (EsaSim worker; Ask the Cameras setup)"}

VLM_IDS = {
    "Qwen3-VL 4B Instruct": "Qwen/Qwen3-VL-4B-Instruct",
    "Qwen3-VL 2B Instruct": "Qwen/Qwen3-VL-2B-Instruct",
    "Qwen3-VL 8B Instruct": "Qwen/Qwen3-VL-8B-Instruct",
    "Qwen2.5-VL 3B Instruct": "Qwen/Qwen2.5-VL-3B-Instruct",
}

PROMPT = ("You are a camera analytics system. Describe this camera frame in ONE line (max 30 words): how many people "
          "and vehicles, their types, and what they are doing or where they are (road, sidewalk, bike lane, crossing). "
          "Never describe faces or try to identify anyone.")


# ------------------------------------------------------------------------------------------------ helpers
def default_root():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return os.path.join(base, "EsaSim", "ask-cameras")
    return os.path.join(os.path.expanduser("~"), ".cache", "esasim", "ask-cameras")


def sh(cmd, timeout=3600, env=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return -1, str(e)


def pip(ctx, args, timeout=3600, label=None):
    t0 = time.time()
    code, out = sh([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location"] + args, timeout)
    ctx.log("pip %s: %s (%.0f s)" % (label or " ".join(a for a in args if not a.startswith("-"))[:120], "ok" if code == 0 else "FAILED", time.time() - t0))
    if code != 0:
        ctx.log(out[-2500:])
    return code == 0


def gpu_info(ctx):
    info = {"nvidia_smi": bool(shutil.which("nvidia-smi"))}
    if not info["nvidia_smi"]:
        return info
    code, out = sh(["nvidia-smi", "--query-gpu=name,memory.total,driver_version,compute_cap", "--format=csv,noheader,nounits"], 60)
    if code == 0 and out.strip():
        first = out.strip().splitlines()[0].split(",")
        info.update({"gpu": first[0].strip(), "vram_mb": int(float(first[1])), "driver": first[2].strip()})
        try:
            info["compute_capability"] = float(first[3])
        except Exception:
            pass
        info["gpus"] = len(out.strip().splitlines())
    code, smi = sh(["nvidia-smi"], 60)
    m = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", smi or "")
    if m:
        info["driver_cuda"] = "%s.%s" % (m.group(1), m.group(2))
    if "permission" in (smi or "").lower():
        ctx.log("WARNING: nvidia-smi says the worker's account may not use the GPU: run the EsaSim worker as your user or as administrator.")
    ctx.log(smi)
    return info


# ------------------------------------------------------------------------------------------------ PyTorch
PROBE = r"""
import sys
torch = __import__('torch'); torchvision = __import__('torchvision')
ok = torch.cuda.is_available()
if ok:
    a = torch.randn(256, 256, device='cuda', dtype=torch.float16); b = (a @ a).float().sum().item()
    x = torch.nn.functional.conv2d(torch.randn(1, 3, 64, 64, device='cuda'), torch.randn(8, 3, 3, 3, device='cuda')).sum().item()
    bx = torch.tensor([[0, 0, 10, 10], [1, 1, 11, 11.]], device='cuda'); k = torchvision.ops.nms(bx, torch.tensor([.9, .8], device='cuda'), .5)
sys.stdout.write('PROBE_OK=%d torch=%s tv=%s cuda=%s gpu=%s' % (ok, torch.__version__, torchvision.__version__, torch.version.cuda,
                 torch.cuda.get_device_name(0) if ok else ''))
"""


def probe(paths):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([p for p in paths if p] + [p for p in sys.path if p])
    try:
        r = subprocess.run([sys.executable, "-c", PROBE], capture_output=True, text=True, timeout=600, env=env)
        out = (r.stdout or "").strip()
        return "PROBE_OK=1" in out, (out + " " + (r.stderr or "").strip()[-600:]).strip()
    except Exception as e:
        return False, str(e)


def cuda_builds(info, choice):
    if choice and choice != "auto":
        return [choice]
    drv = tuple(int(x) for x in info.get("driver_cuda", "0.0").split("."))
    cc = info.get("compute_capability", 8.0)
    order = [("cu128", (12, 8)), ("cu126", (12, 6)), ("cu124", (12, 4)), ("cu121", (12, 1)), ("cu118", (11, 8))]
    if cc < 7.5:
        order = [o for o in order if o[0] != "cu128"]   # PyTorch's CUDA 12.8+ wheels have no Volta/Pascal kernels
    return [b for b, need in order if drv >= need]


def ensure_torch(ctx, root, info, choice):
    """A folder with a CUDA PyTorch + torchvision that really runs kernels on this GPU; first on sys.path."""
    py = "py%d%d" % sys.version_info[:2]
    builds = cuda_builds(info, choice)
    if not builds:
        raise RuntimeError("The NVIDIA driver (CUDA %s) is too old for PyTorch's CUDA builds: update the driver." % info.get("driver_cuda"))
    ok, said = probe([])
    if ok and choice in (None, "", "auto"):
        ctx.log("The worker's own PyTorch already runs on the GPU: %s" % said)
        return {"torch_path": None, "probe": said}
    for cu in builds:
        target = os.path.join(root, "torch", "%s-%s" % (py, cu))
        if os.path.isdir(os.path.join(target, "torch")):
            ok, said = probe([target])
            if ok:
                ctx.log("PyTorch for the GPU already here: %s" % said)
                sys.path.insert(0, target)
                return {"torch_path": target, "probe": said, "build": cu}
        ctx.log("Installing PyTorch + torchvision (%s) into %s, once (about 2.5-3 GB)." % (cu, target))
        ctx.progress(5, "installing PyTorch %s (once per worker)" % cu)
        os.makedirs(target, exist_ok=True)
        pip(ctx, ["--target", target, "--upgrade", "torch", "torchvision", "--index-url", "https://download.pytorch.org/whl/" + cu], 5400,
            "torch+torchvision " + cu)
        ok, said = probe([target])
        if ok:
            ctx.log("PyTorch for the GPU: %s" % said)
            sys.path.insert(0, target)
            return {"torch_path": target, "probe": said, "build": cu}
        ctx.log("%s does not run on this GPU: %s" % (cu, said))
    raise RuntimeError("No PyTorch CUDA build ran kernels on this GPU (tried %s)." % ", ".join(builds))


# ------------------------------------------------------------------------------------------------ packages
def ensure_packages(ctx, want_trt, want_quant, cc, trt_spec):
    """Everything else, in the worker's Python, without letting pip pull a CPU PyTorch: packages that depend on torch
    (ultralytics, accelerate, bitsandbytes) go in with --no-deps and their light dependencies are listed by hand;
    transformers depends on no torch, so pip resolves its own versions."""
    light = ["numpy", "pillow", "pyyaml", "requests", "scipy", "psutil", "matplotlib", "polars", "opencv-python-headless",
             "yt-dlp[default]", "deno", "imageio-ffmpeg", "onnx>=1.15", "onnxslim", "protobuf", "transformers>=4.57", "qwen-vl-utils", "safetensors"]
    pip(ctx, ["--upgrade"] + light, 1800, "transformers, OpenCV, yt-dlp, ONNX")
    pip(ctx, ["--no-deps", "--upgrade", "ultralytics", "ultralytics-thop", "accelerate"], 1800, "ultralytics, accelerate (no deps)")
    if want_quant:
        pip(ctx, ["--no-deps", "bitsandbytes>=0.45"], 1800, "bitsandbytes")
    trt = None
    if want_trt:
        if trt_spec and trt_spec != "auto":
            specs = [trt_spec]
        elif cc and cc < 7.5:
            specs = ["tensorrt-cu12>=10.0,<10.5", "tensorrt-cu12"]     # newer TensorRT drops Volta/Pascal
        else:
            specs = ["tensorrt-cu12"]
        for spec in specs + [None]:
            try:
                importlib.invalidate_caches()
                trt = importlib.import_module("tensorrt").__version__
                break
            except Exception as e:
                if spec is None:
                    ctx.log("TensorRT not importable (%s): the detector will use PyTorch FP16." % e)
                    break
                pip(ctx, [spec], 3600, spec)
    return trt


# ------------------------------------------------------------------------------------------------ detector
def bench(fn, n, torch):
    for _ in range(5):
        fn()
    torch.cuda.synchronize()
    t = time.time()
    for _ in range(n):
        fn()
    torch.cuda.synchronize()
    return (time.time() - t) / n * 1000.0


def setup_detector(ctx, root, info, model_name, imgsz, want_trt, n_iter):
    torch = importlib.import_module("torch")
    ul = importlib.import_module("ultralytics")
    import logging
    ul.utils.LOGGER.setLevel(logging.ERROR)          # one deprecation warning per frame otherwise
    from_assets = os.path.join(os.path.dirname(ul.__file__), "assets", "bus.jpg")
    det_dir = os.path.join(root, "detector")
    os.makedirs(det_dir, exist_ok=True)
    cwd = os.getcwd()
    os.chdir(det_dir)                               # ultralytics downloads the .pt here
    try:
        YOLO = ul.YOLO
        model = YOLO(model_name + ".pt")
        pt_path = os.path.abspath(model_name + ".pt")
        cv2 = importlib.import_module("cv2")
        img = cv2.imread(from_assets)
        res = {"model": model_name, "imgsz": imgsz, "weights": pt_path}
        cc = info.get("compute_capability", 8.0)
        res["pytorch_fp32_ms"] = round(bench(lambda: model.predict(img, imgsz=imgsz, device=0, half=False, verbose=False), n_iter, torch), 2)
        res["pytorch_fp16_ms"] = round(bench(lambda: model.predict(img, imgsz=imgsz, device=0, half=True, verbose=False), n_iter, torch), 2)
        ctx.log("YOLO %s PyTorch: FP32 %.1f ms, FP16 %.1f ms per frame" % (model_name, res["pytorch_fp32_ms"], res["pytorch_fp16_ms"]))
        best, best_ms = "pytorch_fp16", res["pytorch_fp16_ms"]
        if want_trt:
            gpu_tag = re.sub(r"[^A-Za-z0-9]+", "-", info.get("gpu", "gpu")).strip("-")
            engine = os.path.join(det_dir, "%s_%d_fp16_%s.engine" % (model_name, imgsz, gpu_tag))
            try:
                if not os.path.exists(engine):
                    ctx.progress(45, "building the TensorRT engine for this GPU (a few minutes, once)")
                    t0 = time.time()
                    out = model.export(format="engine", half=True, imgsz=imgsz, device=0, dynamic=False, batch=1, workspace=4,
                                       simplify=True, verbose=False)
                    shutil.move(str(out), engine)
                    res["engine_build_s"] = round(time.time() - t0, 1)
                trt_model = YOLO(engine, task="detect")
                res["tensorrt_fp16_ms"] = round(bench(lambda: trt_model.predict(img, imgsz=imgsz, device=0, verbose=False), n_iter, torch), 2)
                res["engine"] = engine
                ctx.log("YOLO %s TensorRT FP16: %.1f ms per frame (engine %s)" % (model_name, res["tensorrt_fp16_ms"], engine))
                if res["tensorrt_fp16_ms"] < best_ms:
                    best, best_ms = "tensorrt_fp16", res["tensorrt_fp16_ms"]
                model = trt_model
            except Exception as e:
                res["tensorrt_error"] = str(e)[-800:]
                ctx.log("TensorRT export failed on this GPU (compute %.1f): %s. Using PyTorch FP16." % (cc, str(e)[-800:]))
        res["best"] = best
        res["best_ms"] = best_ms
        res["max_fps"] = round(1000.0 / best_ms, 1)
        return res, model
    finally:
        os.chdir(cwd)


# ------------------------------------------------------------------------------------------------ privacy
def blur_heads(cv2, img, boxes):
    """No face recognition anywhere: the top fifth of every person box (where the head is) is blurred heavily."""
    h, w = img.shape[:2]
    for (x1, y1, x2, y2, cls) in boxes:
        if cls != 0:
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


def annotate(cv2, img, result, names):
    boxes = []
    for b in result.boxes:
        x1, y1, x2, y2 = [float(v) for v in b.xyxy[0].tolist()]
        boxes.append((x1, y1, x2, y2, int(b.cls[0])))
    img = blur_heads(cv2, img.copy(), boxes)
    counts = {}
    for (x1, y1, x2, y2, c) in boxes:
        n = names.get(c, str(c))
        counts[n] = counts.get(n, 0) + 1
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), (60, 200, 255) if c == 0 else (90, 255, 120), 2)
        cv2.putText(img, n, (int(x1), max(12, int(y1) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img, counts


# ------------------------------------------------------------------------------------------------ feeds
def grab_frame(ctx, url, cv2, np):
    """One frame from a camera URL: YouTube live (yt-dlp), HLS/RTSP/MJPEG (OpenCV/FFmpeg) or a still image."""
    t0 = time.time()
    kind = "image"
    src = url
    if "youtube.com" in url or "youtu.be" in url:
        kind = "youtube"
        ytdlp = importlib.import_module("yt_dlp")
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True, "format": "all"}
        try:
            deno = importlib.import_module("deno")
            opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
        except Exception:
            pass
        with ytdlp.YoutubeDL(opts) as y:
            meta_yt = y.extract_info(url, download=False)
        fmts = [f for f in (meta_yt.get("formats") or []) if f.get("vcodec") not in (None, "none") and f.get("url")]
        if not fmts:
            raise RuntimeError("no video formats (live: %s)" % meta_yt.get("is_live"))
        good = [f for f in fmts if (f.get("height") or 0) <= 720] or fmts
        good.sort(key=lambda f: (("m3u8" in (f.get("protocol") or "")), f.get("acodec") not in (None, "none"), f.get("height") or 0))
        src = good[-1]["url"]
    elif url.lower().endswith(".json") or "livetrafficcamera" in url:
        kind = "open-data list"
        req = urllib.request.Request(url, headers=UA)
        raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        imgs = re.findall(r'https?://[^"\s]+?\.(?:jpe?g|png)(?:\?[^"\s]*)?', raw, re.I)
        if not imgs:
            raise RuntimeError("no camera image URL in the list (%d bytes, starts %r)" % (len(raw), raw[:80]))
        src = imgs[0]
    elif re.search(r"\.(m3u8|mpd)(\?|$)|^rtsp://|^rtmp://|mjpg|mjpeg", url, re.I):
        kind = "stream"
    if kind in ("youtube", "stream"):
        cap = cv2.VideoCapture(src)
        ok, frame = cap.read()
        fps = cap.get(cv2.CAP_PROP_FPS)
        cap.release()
        if not ok:
            raise RuntimeError("the stream opened but no frame came")
    else:
        req = urllib.request.Request(src, headers=UA)
        buf = urllib.request.urlopen(req, timeout=30).read()
        frame = cv2.imdecode(np.frombuffer(buf, np.uint8), cv2.IMREAD_COLOR)
        fps = 0
        if frame is None:
            raise RuntimeError("not a picture (%d bytes)" % len(buf))
    return frame, {"kind": kind, "seconds": round(time.time() - t0, 2), "width": int(frame.shape[1]), "height": int(frame.shape[0]),
                   "fps": round(float(fps or 0), 1)}


# ------------------------------------------------------------------------------------------------ VLM
def setup_vlm(ctx, info, label, quant, max_side):
    # Hugging Face's `kernels` package (if another project installed it) makes transformers fetch Triton kernels from the
    # Hub: there is no Triton on Windows and none for Volta, so it is hidden from transformers; the plain PyTorch path is used.
    os.environ["USE_HUB_KERNELS"] = "0"
    import faulthandler
    faulthandler.dump_traceback_later(180, repeat=True, file=sys.stdout)   # where it is, if a load hangs
    if "transformers" not in sys.modules:
        sys.modules["kernels"] = None
    torch = importlib.import_module("torch")
    tf = importlib.import_module("transformers")
    hub = importlib.import_module("huggingface_hub")
    repo = VLM_IDS.get(label, label)
    t0 = time.time()
    ctx.progress(60, "downloading %s (once)" % repo)
    local = hub.snapshot_download(repo, allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.jinja", "*.py"])
    dl_s = time.time() - t0
    cc = info.get("compute_capability", 8.0)
    dtype = torch.bfloat16 if cc >= 8.0 else torch.float16           # Volta/Turing have no fast bf16
    kw = {"dtype": dtype, "device_map": "cuda:0", "attn_implementation": "sdpa"}
    if quant in ("8-bit", "4-bit"):
        kw["quantization_config"] = tf.BitsAndBytesConfig(
            load_in_8bit=quant == "8-bit", load_in_4bit=quant == "4-bit", bnb_4bit_compute_dtype=dtype, bnb_4bit_quant_type="nf4")
    torch.cuda.reset_peak_memory_stats()
    t1 = time.time()
    ctx.progress(70, "loading %s on the GPU" % repo)
    Model = getattr(tf, "AutoModelForImageTextToText")
    try:
        model = Model.from_pretrained(local, **kw)
    except TypeError:
        kw["torch_dtype"] = kw.pop("dtype")
        model = Model.from_pretrained(local, **kw)
    processor = tf.AutoProcessor.from_pretrained(local)
    model.eval()
    faulthandler.cancel_dump_traceback_later()
    load_s = time.time() - t1
    res = {"repo": repo, "dtype": str(dtype).replace("torch.", ""), "quant": quant or "none", "download_s": round(dl_s, 1),
           "load_s": round(load_s, 1), "weights_vram_gb": round(torch.cuda.memory_allocated() / 1e9, 2)}
    ctx.log("VLM %s loaded in %.0f s (%s, %s), %.2f GB on the GPU" % (repo, load_s, res["dtype"], res["quant"], res["weights_vram_gb"]))

    Image = importlib.import_module("PIL.Image")

    def describe(bgr):
        rgb = bgr[:, :, ::-1]
        im = Image.fromarray(rgb)
        s = max_side / float(max(im.size))
        if s < 1:
            im = im.resize((int(im.size[0] * s), int(im.size[1] * s)))
        msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": PROMPT}]}]
        inputs = processor.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt").to(model.device)
        torch.cuda.synchronize()
        t = time.time()
        with torch.inference_mode():
            out = model.generate(**inputs, max_new_tokens=60, do_sample=False)
        torch.cuda.synchronize()
        dt = time.time() - t
        new = out[0][inputs["input_ids"].shape[1]:]
        text = processor.decode(new, skip_special_tokens=True).strip()
        return text, dt, int(inputs["input_ids"].shape[1]), int(new.shape[0])

    return res, describe


# ------------------------------------------------------------------------------------------------ run
def run(ctx):
    p = ctx.params
    root = p.get("folder") or default_root()
    os.makedirs(root, exist_ok=True)
    report = {"worker": platform.node(), "os": platform.platform(), "python": platform.python_version(), "folder": root,
              "date": time.strftime("%Y-%m-%d %H:%M:%S")}
    lines = ["# Ask the Cameras · NVIDIA worker setup", "", "Worker **%s** · %s · Python %s" % (report["worker"], report["os"], report["python"]), ""]
    ctx.progress(1, "reading the GPU")
    info = gpu_info(ctx)
    report["gpu"] = info
    if not info.get("gpu"):
        raise RuntimeError("No NVIDIA GPU visible on this worker (nvidia-smi missing or failing).")
    cc = info.get("compute_capability", 0)
    lines += ["## GPU", "- %s · %.1f GB · driver %s (CUDA %s) · compute capability %.1f" % (
        info["gpu"], info.get("vram_mb", 0) / 1024.0, info.get("driver"), info.get("driver_cuda"), cc)]
    if cc and cc < 8.0:
        lines.append("- Pre-Ampere GPU: FP16 everywhere (no fast BF16), no FlashAttention 2; PyTorch CUDA 12.6 build or older.")

    # 1. PyTorch
    tinfo = ensure_torch(ctx, root, info, p.get("cuda_build") or "auto")
    report["torch"] = tinfo
    torch = importlib.import_module("torch")
    torch.backends.cudnn.benchmark = True
    torch.backends.cuda.matmul.allow_tf32 = True
    lines += ["", "## PyTorch", "- %s" % tinfo.get("probe", "")]

    # 2. other packages
    ctx.progress(20, "installing YOLO, transformers, TensorRT")
    want_trt = bool(p.get("tensorrt", True))
    quant = p.get("vlm_quant") or "none"
    trt = ensure_packages(ctx, want_trt, quant in ("8-bit", "4-bit"), cc, p.get("tensorrt_pip") or "auto")
    report["tensorrt"] = trt
    lines.append("- TensorRT: %s" % (trt or "not available"))

    # 3. hardware video decode
    try:
        ff = importlib.import_module("imageio_ffmpeg").get_ffmpeg_exe()
        code, out = sh([ff, "-hide_banner", "-hwaccels"], 60)
        hw = [h.strip() for h in out.splitlines()[1:] if h.strip()]
        report["ffmpeg_hwaccels"] = hw
        lines.append("- FFmpeg hardware decoders: %s%s" % (", ".join(hw) or "none",
                     " (NVDEC available: cuda)" if "cuda" in hw else ""))
    except Exception as e:
        report["ffmpeg_hwaccels"] = str(e)

    # 4. detector
    ctx.progress(30, "YOLO on the GPU")
    imgsz = int(p.get("imgsz") or 640)
    det, det_model = setup_detector(ctx, root, info, p.get("yolo") or "yolo11s", imgsz, want_trt and bool(trt), int(p.get("bench_frames") or 100))
    report["detector"] = det
    lines += ["", "## Cheap layer · detector (%s, %d px)" % (det["model"], imgsz),
              "| Variant | ms / frame | frames / s |", "|---|---:|---:|"]
    for k, lab in (("pytorch_fp32_ms", "PyTorch FP32"), ("pytorch_fp16_ms", "PyTorch FP16"), ("tensorrt_fp16_ms", "TensorRT FP16")):
        if k in det:
            lines.append("| %s | %.1f | %.0f |" % (lab, det[k], 1000.0 / det[k]))
    if "tensorrt_error" in det:
        lines.append("\nTensorRT export failed here: `%s`" % det["tensorrt_error"][-300:].replace("\n", " "))
    if "pytorch_fp32_ms" in det:
        lines.append("\nUsing **%s**: %.1fx faster than PyTorch FP32." % (det["best"], det["pytorch_fp32_ms"] / det["best_ms"]))

    # 5. feeds
    ctx.progress(50, "opening the test cameras")
    cv2 = importlib.import_module("cv2")
    np = importlib.import_module("numpy")
    names = det_model.names if hasattr(det_model, "names") else {}
    feeds = []
    frames = []
    urls = [u.strip() for u in (p.get("test_streams") or "").splitlines() if u.strip() and not u.strip().startswith("#")]
    lines += ["", "## Can this worker read camera streams?", "| Source | Kind | Result | Size | Open time |", "|---|---|---|---|---:|"]
    for u in urls:
        try:
            frame, meta = grab_frame(ctx, u, cv2, np)
            r = det_model.predict(frame, imgsz=imgsz, device=0, verbose=False)[0]
            img, counts = annotate(cv2, frame, r, names)
            k = len(frames)
            cv2.imwrite(ctx.output("frames", "camera_%02d.jpg" % (k + 1)), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            frames.append((u, frame, counts))
            meta.update({"url": u, "ok": True, "counts": counts})
            lines.append("| %s | %s | ok · %s | %dx%d | %.1f s |" % (u[:70], meta["kind"], ", ".join("%d %s" % (v, k2) for k2, v in counts.items()) or "nothing detected",
                                                                     meta["width"], meta["height"], meta["seconds"]))
        except Exception as e:
            meta = {"url": u, "ok": False, "error": str(e)[-300:]}
            lines.append("| %s | | **failed**: %s | | |" % (u[:70], str(e)[-120:].replace("|", "/").replace("\n", " ")))
        ctx.log("feed %s: %s" % (u, "ok" if meta.get("ok") else meta.get("error")))
        feeds.append(meta)
    report["feeds"] = feeds

    # 6. VLM
    vlm_label = p.get("vlm") or "Qwen3-VL 4B Instruct"
    vlm = None
    if vlm_label != "none":
        try:
            try:
                vlm, describe = setup_vlm(ctx, info, vlm_label, quant, int(p.get("vlm_max_side") or 768))
            except ModuleNotFoundError as e:
                import traceback
                ctx.log(traceback.format_exc()[-3000:])
                if "triton" not in str(e) or os.name != "nt":
                    raise
                ctx.log("Triton is missing: freeing the GPU and trying again without hub kernels.")
                import gc
                gc.collect()
                torch.cuda.empty_cache()
                sys.modules["kernels"] = None
                importlib.invalidate_caches()
                for m in [k for k in sys.modules if k.startswith("transformers")]:
                    del sys.modules[m]
                vlm, describe = setup_vlm(ctx, info, vlm_label, quant, int(p.get("vlm_max_side") or 768))
            ctx.progress(85, "describing frames with the VLM")
            samples = frames[:3] or [("bus.jpg (Ultralytics sample)", cv2.imread(os.path.join(
                os.path.dirname(importlib.import_module("ultralytics").__file__), "assets", "bus.jpg")), {})]
            describe(samples[0][1])                               # warm-up
            torch.cuda.reset_peak_memory_stats()
            times, toks, descs = [], [], []
            for src, fr, counts in samples:
                text, dt, n_in, n_out = describe(fr)
                times.append(dt)
                toks.append(n_out / dt if dt else 0)
                descs.append({"source": src, "description": text, "seconds": round(dt, 2), "prompt_tokens": n_in, "new_tokens": n_out})
                ctx.log("VLM %.2f s: %s" % (dt, text))
            vlm.update({"seconds_per_description": round(sum(times) / len(times), 2), "tokens_per_s": round(sum(toks) / len(toks), 1),
                        "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2), "samples": descs})
            lines += ["", "## Smart layer · vision-language model", "- %s · %s · %s · load %.0f s · %.2f GB weights, %.2f GB peak" % (
                vlm["repo"], vlm["dtype"], vlm["quant"], vlm["load_s"], vlm["weights_vram_gb"], vlm["peak_vram_gb"]),
                "- **%.2f s per description**, %.0f tokens/s" % (vlm["seconds_per_description"], vlm["tokens_per_s"]), ""]
            for d in descs:
                lines.append("> *%s* — %s (%.1f s)" % (d["source"][:60], d["description"], d["seconds"]))
        except Exception as e:
            import traceback
            ctx.log(traceback.format_exc()[-4000:])
            vlm = {"repo": VLM_IDS.get(vlm_label, vlm_label), "error": str(e)[-1000:]}
            lines += ["", "## Smart layer · vision-language model", "**Failed**: `%s`" % str(e)[-500:].replace("\n", " ")]
            ctx.log("VLM failed: %s" % e)
    report["vlm"] = vlm

    # 7. cost model: GPU-seconds per stream-hour, streams one GPU carries
    fps = float(p.get("sample_fps") or 2)
    calls_h = float(p.get("vlm_calls_per_hour") or 60)
    gpu_cost_h = float(p.get("gpu_cost_per_hour") or 0.9)
    det_s_h = fps * 3600 * det["best_ms"] / 1000.0
    vlm_s = (vlm or {}).get("seconds_per_description")
    vlm_s_h = calls_h * vlm_s if vlm_s else 0.0
    naive_s_h = fps * 3600 * vlm_s if vlm_s else 0.0
    used = det_s_h + vlm_s_h
    cost = {"sample_fps": fps, "vlm_calls_per_hour": calls_h, "gpu_cost_per_hour": gpu_cost_h,
            "detector_gpu_s_per_stream_hour": round(det_s_h, 1), "vlm_gpu_s_per_stream_hour": round(vlm_s_h, 1),
            "gpu_utilisation_per_stream_pct": round(used / 36.0, 2), "streams_per_gpu": int(3600 / used) if used else None,
            "cost_per_stream_hour": round(gpu_cost_h * used / 3600.0, 4)}
    if naive_s_h:
        cost.update({"vlm_every_frame_gpu_s_per_stream_hour": round(naive_s_h, 1), "vlm_every_frame_streams_per_gpu": round(3600 / naive_s_h, 2),
                     "vlm_every_frame_cost_per_stream_hour": round(gpu_cost_h * naive_s_h / 3600.0, 3),
                     "savings_x": round(naive_s_h / used, 1), "vlm_share_of_frames_pct": round(100.0 * calls_h / (fps * 3600), 2)})
    report["cost"] = cost
    lines += ["", "## Two-layer cost model (one stream, one hour)",
              "Assumes %.0f frames/s sampled, the VLM called %.0f times an hour (on changes), GPU at $%.2f/hour." % (fps, calls_h, gpu_cost_h),
              "", "| | GPU-seconds / stream-hour | Streams per GPU | $ / stream-hour |", "|---|---:|---:|---:|",
              "| Two-layer (detector + VLM on change) | %.0f | %s | %.4f |" % (used, cost["streams_per_gpu"], cost["cost_per_stream_hour"])]
    if naive_s_h:
        lines.append("| VLM on every sampled frame | %.0f | %.2f | %.3f |" % (naive_s_h, cost["vlm_every_frame_streams_per_gpu"],
                                                                          cost["vlm_every_frame_cost_per_stream_hour"]))
        lines.append("\nThe VLM sees **%.2f%%** of frames: the two-layer design is **%.0fx** cheaper." % (cost["vlm_share_of_frames_pct"], cost["savings_x"]))

    # 8. setup.json for the other blocks
    setup = {"format": "esasim.ask-cameras.setup/1", "written": report["date"], "torch_path": tinfo.get("torch_path"),
             "gpu": info.get("gpu"), "compute_capability": cc, "detector": {"weights": det.get("weights"), "engine": det.get("engine"),
             "best": det.get("best"), "imgsz": imgsz, "ms": det.get("best_ms")},
             "vlm": {"repo": (vlm or {}).get("repo"), "dtype": (vlm or {}).get("dtype"), "quant": quant,
                     "seconds": (vlm or {}).get("seconds_per_description")} if vlm and "error" not in vlm else None,
             "tensorrt": trt}
    with open(os.path.join(root, "setup.json"), "w") as fh:
        json.dump(setup, fh, indent=1)
    lines += ["", "Wrote `%s`: the project's other blocks read it to find PyTorch, the engine and the model." % os.path.join(root, "setup.json")]

    ctx.write_text("report", "setup_report.md", "\n".join(lines))
    ctx.write_json("report", "setup.json", report)
    metrics = {"gpu": info.get("gpu"), "detector": det.get("best"), "detector_ms": det.get("best_ms"), "detector_max_fps": det.get("max_fps"),
               "tensorrt_speedup_x": round(det["pytorch_fp32_ms"] / det["best_ms"], 2) if det.get("best_ms") else None,
               "feeds_ok": sum(1 for f in feeds if f.get("ok")), "feeds_tested": len(feeds),
               "vlm_s_per_description": (vlm or {}).get("seconds_per_description"), "vlm_peak_vram_gb": (vlm or {}).get("peak_vram_gb"),
               "streams_per_gpu": cost.get("streams_per_gpu"), "cost_per_stream_hour": cost.get("cost_per_stream_hour"),
               "two_layer_savings_x": cost.get("savings_x")}
    ctx.write_json("metrics", "metrics.json", metrics)
    ctx.progress(100, "ready")
    return metrics
