<!-- esasim: cover -->
![Ask the Cameras](assets/cover.jpg)
<!-- /esasim: cover -->

# Ask the Cameras

**Ask open public cameras questions in plain language and get live alerts, on your own GPU workers, with a two-layer design that keeps the cost per stream low.**

You pick a few live public cameras, type what to watch for ("someone standing in the bike lane", "more than 5 people", "a delivery truck stopping"), and the system watches them live. Each alert arrives with the frame that triggered it. You can also ask about the past ("When did a delivery truck stop here?") and get timestamps back. A live metrics strip shows what each stream costs and how often the expensive model is actually used.

![A real alert from a live session: "more than 2 people" fired by the detector layer on the Jackson Town Square camera](assets/readme/alert_example.jpg)
*A real alert from a live session on 4 Dec 2026: the prompt "more than 2 people" was answered by the detector layer alone, 0.8 s after the frame was captured.*

> **Status (4 Dec 2026):** flows 0 and 1 have run successfully, and flow 2 runs live with the detector layer on Server2 PC (CPU) and on GPU Server 1 (GPU). The vision-language layer is still waiting for a stable GPU worker (see [Known issues](#known-issues)).

---

## Contents
1. [Why two layers](#why-two-layers)
2. [Architecture](#architecture)
3. [Quick start](#quick-start)
4. [The studio screen](#the-studio-screen)
5. [Writing prompts](#writing-prompts)
6. [Flows](#flows)
7. [Blocks](#blocks)
8. [Settings reference](#settings-reference)
9. [Metrics and the cost model](#metrics-and-the-cost-model)
10. [Measured results](#measured-results)
11. [Hardware and installation](#hardware-and-installation)
12. [Responsible use](#responsible-use)
13. [Known issues and limits](#known-issues)
14. [Troubleshooting](#troubleshooting)
15. [Roadmap](#roadmap)
16. [Files and outputs](#files-and-outputs)

---

## Why two layers

A vision-language model (VLM) can answer almost any question about a picture, but it takes on the order of a second per frame and a lot of GPU memory. Running it on every frame of every camera does not scale. A small object detector takes a few milliseconds per frame but only knows a fixed set of object classes.

The system therefore splits the work:

| Layer | Model | Runs on | Cost per frame | Answers |
|---|---|---|---|---|
| **Cheap, always on** | YOLO11s, TensorRT FP16 engine | every sampled frame (1 fps per camera by default) | ~4.5 ms | counts, positions, "is there a dog / truck / bus" |
| **Smart, only when needed** | Qwen3-VL 4B Instruct (FP16) | only frames where the detector saw the scene change | ~1 s (to be measured) | descriptions, relations, behaviour: "standing in the bike lane", "stopping to deliver" |

The detector also acts as the **gatekeeper**. It computes a change score per camera (objects appearing or leaving, or moving across cells of an 8×6 grid) and calls the VLM only when the score passes a threshold, or at the latest every two minutes. On a quiet street that means the VLM sees a few percent of frames.

This maps onto an edge / on-premise / cloud split: the detector can run at the edge next to the camera, the VLM on a shared on-premise GPU, and only events and descriptions need to travel further.

---

## Architecture

![Two-layer architecture: open cameras feed a YOLO11s TensorRT detector on every frame; a change gate passes only changed frames to Qwen3-VL; alerts and history go to the studio in the browser, which sends prompts and camera changes back](assets/readme/architecture.svg)

- **One run is one session.** The studio starts the watcher with the selected cameras and the current stack. From then on, everything you do (new prompts, removing a prompt, changing cameras, asking a question) is sent to the running session as a message, so nothing restarts and the models stay loaded.
- **The router** decides per prompt which layer checks it (see [Writing prompts](#writing-prompts)). The same rules run in the browser, so each prompt shows its layer as soon as you type it.
- **One VLM call per changed frame** answers every VLM item in the stack at once. The model returns JSON with a description and a true/false for each item, so ten prompts cost the same as one.

<details><summary>Text version of the diagram</summary>

```
 open cameras ──► reader thread per camera ──► CHEAP LAYER: YOLO11s TensorRT FP16 (every sampled frame)
 (YouTube, HLS,   (newest frame kept,              │  counts, boxes, change score
  RTSP, images)    auto-reconnect)                 ├──► detector rules ("more than 5 people") ──► alerts
                                                   └──► change gate ──► SMART LAYER: Qwen3-VL 4B
                                                                         description + yes/no per VLM prompt ──► alerts
 history (counts every second + described moments) ──► questions about the past
 studio (browser) ◄── telemetry: frame, state, event, desc, answer
 studio (browser) ──► control: add, remove, cameras, ask, stop
```
</details>

---

## Quick start

1. **Set up each GPU worker once.** Open **0 · Set up the NVIDIA worker** and run it, choosing the GPU worker in the run panel. The first run downloads about 3 GB of PyTorch (if the worker has none that works), TensorRT, YOLO and about 9 GB for Qwen3-VL 4B. It builds a TensorRT engine for that exact GPU and writes `setup.json`. Later runs only re-check and re-measure. The report shows the GPU, the speed of every detector variant, whether the worker can open camera streams, sample VLM descriptions and the cost model.
2. **Build the camera list.** Run **1 · Find open cameras**. It lists the live streams of the configured channels, opens each one, counts people and vehicles, and saves `cameras/cameras.json` with thumbnails into the project's assets. The busiest camera of each source is preselected. Re-run it whenever you want a fresh list (live streams come and go).
3. **Open the studio.** Open **2 · Ask the cameras (live)**, switch the editor to **View**, and use the ⛶ button of **START HERE · Ask the Cameras** for full screen.
4. **Pick cameras** on the left (up to 4).
5. **Type what to watch for** and press *Add* (or click an example). Add as many as you like.
6. **Press *Start watching*.** Previews appear within a few seconds. The detector items are checked at once; the VLM items start once the model has loaded (shown in the header of the live panel).
7. Keep adding prompts, switch cameras, or switch the prompt box to **Ask about the past** and ask questions. Press **Stop** to end the session (it also ends by itself after the session length, 60 minutes by default).

---

## The studio screen

![The Ask the Cameras studio during a live session: the prompt box, the camera list with three cameras selected, live previews with detections, the stack of things to detect with hit counts, the alert feed with frames, and the cost metrics](assets/readme/studio.png)
*The studio at the end of the 4 Dec test session (run #1448, three Jackson Hole cameras, detector layer on the CPU): the prompts "more than 2 people" and "trucks" fired 5 and 15 times; the VLM prompt waits for a GPU. Rendered from the studio's own code with the session's real frames, alerts and numbers.*

| Area | What it does |
|---|---|
| **Prompt box** | *Watch for* adds a prompt to the stack (before or during a session). *Ask about the past* asks a question about this session; answers appear in the feed. Example chips fill the box with one click. |
| **Cameras** | The camera list from the project's assets, with thumbnail, place, and the people and vehicles counted when the list was made. Click to select or deselect (up to 4). During a session the watcher opens or closes the camera at once. |
| **Live** | One tile per selected camera, refreshed about once a second: detections drawn, people's heads blurred, counts in the top bar, and the VLM's latest description at the bottom. The panel header shows the device and the VLM status (loading / ready / queue). |
| **Things to detect** | The stack. Each item shows its layer (⚡ DETECTOR or 🧠 VLM), how many times it fired, and when and where it last fired. ✕ removes it. |
| **Alerts & answers** | Newest first. Alerts show the frame (heads blurred), the camera, the time, the layer that caught it, the latency and the reason (the count, or the VLM's description). Answers show the question, the layer used and the matching moments. |
| **Metrics** | See [Metrics and the cost model](#metrics-and-the-cost-model). |

The view remembers your selected cameras, the stack and the prompt mode between visits.

### What a live tile shows
![A live YouTube camera at Jackson Town Square with every car, person and traffic light detected by YOLO11s TensorRT FP16](assets/readme/live_detection.jpg)
*A frame from a live YouTube camera, opened through yt-dlp on the worker and analysed by the TensorRT engine: 8 cars, 6 traffic lights, 2 people and a truck.*

### What the alert feed shows
![Four real alerts from a 3-minute session on three Jackson Hole cameras: "trucks" and "more than 2 people", each with time, camera, reason and latency](assets/readme/alerts_strip.jpg)
*Four of the 20 alerts raised in a 3-minute test session on three live cameras. Each caption shows the prompt, the time, the camera, which layer fired and why, and the latency from frame capture to alert.*

---

## Writing prompts

### Watch for
| You type | Layer | How it is checked |
|---|---|---|
| `more than 5 people`, `at least 2 buses`, `fewer than 3 cars`, `more than 8 vehicles` | ⚡ detector | count of that class in the frame compared with the number |
| `a dog`, `trucks`, `bicycle`, `vehicles` | ⚡ detector | at least one of that class |
| `someone standing in the bike lane`, `a delivery truck stopping`, `a bus at the stop`, `people waiting to cross`, `more than 2 people near the arch` | 🧠 VLM | asked of the VLM on changed frames, together with every other VLM item |

Classes the detector understands: person, bicycle, car, motorcycle, bus, truck, boat, dog, horse, umbrella, and *vehicle(s)* (car + motorcycle + bus + truck). Any prompt with a place, an action or a relation goes to the VLM.

**Tips**
- Keep VLM prompts concrete and visible in a single frame ("a person sitting on the bench", not "someone who looks lost").
- Counts are cheaper on the detector: write "more than 5 people" rather than "a crowd" if a number is what you mean.
- The same alert on the same camera repeats at most every 30 s (setting *Same alert again after*).

### Ask about the past
- **Count questions** (`Show me moments with more than 5 people`) are answered from the detector's per-second count history, without the VLM. You get the matching times per camera.
- **Other questions** (`When did a delivery truck stop here?`, `Was anyone cycling?`) are answered by the VLM reading the log of described moments (the last 150). You get a short answer and the matching moments with time and camera. Without a VLM, a keyword search over the descriptions is used instead.
- Questions cover the current session only.

---

## Flows

### 0 · Set up the NVIDIA worker
One block, **Camera AI worker setup (NVIDIA)**, with three views: Key numbers, Setup report and Test frames. Run it once per GPU worker. In order, it:
1. reads the GPU with `nvidia-smi` (name, memory, driver, CUDA version, compute capability);
2. makes sure PyTorch + torchvision run **real kernels** on this GPU. It uses the worker's own PyTorch if that works; otherwise it installs the right CUDA build into its own folder. Volta and Pascal (V100, CMP 100-210, P100) get the CUDA 12.6 build, because PyTorch's CUDA 12.8+ builds no longer include them;
3. installs Ultralytics, transformers, TensorRT, OpenCV, yt-dlp and Deno without letting pip replace PyTorch with a CPU build (torch-dependent packages go in with `--no-deps`);
4. benchmarks YOLO in PyTorch FP32, PyTorch FP16 and a **TensorRT FP16 engine** built for this GPU, and keeps the fastest;
5. checks whether FFmpeg has hardware decoding (NVDEC);
6. opens the **test cameras** (YouTube live, HLS, RTSP or images), detects on one frame of each and saves it with heads blurred;
7. loads the **VLM** (FP16 before Ampere, BF16 from Ampere on, optional 8/4-bit) and describes the test frames, measuring seconds per description, tokens/s and peak memory;
8. writes the **cost model** and `setup.json`, which the other blocks read.

![Benchmark: YOLO11s at 640 px on a Tesla V100 takes 8.6 ms per frame in PyTorch FP32, 8.5 ms in FP16 and 4.5 ms as a TensorRT FP16 engine](assets/readme/detector_benchmark.svg)

### 1 · Find open cameras
**Open camera catalog** → *Cameras found* (table) and *Thumbnails*. Its output is kept in the project's assets under `cameras/`, so every worker and the studio can read it. Sources are listed one per line as `Name | URL | Place`:
- a channel's live tab, e.g. `https://www.youtube.com/@EarthCam/streams`: every stream live now, filtered by the keywords (street, square, crossing, traffic …);
- a single camera: a YouTube live URL, an `.m3u8`/RTSP/MJPEG stream, or a still-image URL.

![The camera list made on 4 Dec 2026: Times Square, Herald Square, New Orleans, the Port of Los Angeles and five Jackson Hole town-square views, each with its counts](assets/readme/cameras_grid.jpg)
*The camera list from one run of this flow: 11 live cameras checked in under a minute (9 shown), busiest first, with the counts of people and vehicles at that moment. The busiest camera of each source is preselected.*

### 2 · Ask the cameras (live)
**Camera list** (Project assets: `cameras/cameras.json`) → **Camera watcher (two-layer)** → its live telemetry → **START HERE · Ask the Cameras** (the studio). The studio starts and controls the watcher; you do not need to touch the watcher's settings. If the watcher is run on its own, it uses the catalog's preselected cameras and the *Watch for* setting.

### Maintenance · README pictures
Rebuilds the pictures of this README (`assets/readme/`) from the project's own runs: the camera list, alert frames of a live session, a live detection frame, the head-blur example, and the **studio screenshot**, made by running the studio's real code (`assets/readme/src/studio.js`, a copy of the view block) with the session's frames, alerts and numbers in the worker's headless Edge or Chrome. Run it on the worker that ran those runs (it reads their folders) and set the run numbers in its settings. After changing the studio block, refresh `assets/readme/src/studio.js` too.

---

## Blocks

| Block | Id | Side | What it does |
|---|---|---|---|
| Camera AI worker setup (NVIDIA) | `ws-camera-ai-worker-setup-nvidia` | worker, NVIDIA | installs, benchmarks and writes `setup.json` |
| Open camera catalog | `ws-open-camera-catalog` | worker, any | finds and checks open cameras, writes `cameras.json` + thumbnails |
| Camera watcher (two-layer) | `ws-camera-watcher-two-layer` | worker, NVIDIA or CPU | the live session: readers, detector, router, VLM, alerts, questions, metrics |
| Ask the Cameras studio | `ws-ask-the-cameras-studio` | view | the screen; starts the session (`ctx.run`) and talks to it (`ctx.send`) |
| README pictures (Ask the Cameras) | `ws-readme-pictures-ask-the-cameras` | worker, any | composes this README's example pictures and the studio screenshot |

### Watcher protocol
Messages the studio sends on channel `control`:
```json
{"op": "add",     "text": "someone standing in the bike lane"}
{"op": "remove",  "id": "w3"}
{"op": "cameras", "cameras": [{"id": "…", "name": "…", "url": "https://…"}]}
{"op": "ask",     "text": "When did a delivery truck stop here?"}
{"op": "stop"}
```
Telemetry the watcher sends:
| Channel | Content |
|---|---|
| `frame` | `{cam, name, t, jpg (base64, boxes drawn, heads blurred), counts, change}`, per camera about 1/s |
| `state` | `{watch: [{id, text, layer, hits, last_hit, last_cam}], cameras: [{id, name, status}], metrics: {…}}`, every 2 s |
| `event` | `{id, item, text, layer, cam, cam_name, time, why, latency_s, thumb}`, on each alert |
| `desc` | `{cam, time, text, s}`, each VLM description |
| `answer` | `{q, layer, text, hits: [...]}`, each answered question |

---

## Settings reference

### Camera watcher (two-layer)
| Setting | Default | Meaning |
|---|---|---|
| Cameras | *(set by the studio)* | JSON list of `{id, name, url}`, or URLs; empty = catalog's preselected |
| Watch for | *(set by the studio)* | one prompt per line |
| Frames analysed per second | 1 | per camera, by the detector |
| Preview frames per second / width | 1 / 512 px | what is streamed to the studio |
| Vision-language model | Qwen3-VL 4B Instruct | also 2B, 8B, Qwen2.5-VL 3B, or none |
| VLM precision | none (FP16/BF16) | 8-bit or 4-bit (bitsandbytes) for small GPUs |
| Change needed to call the VLM | 2 | change score threshold; 0 = every frame (the expensive baseline) |
| Describe at least every | 120 s | a VLM look even when nothing changed |
| Same alert again after | 30 s | per prompt and camera |
| Most cameras | 4 | |
| Session length | 60 min | |
| GPU $ per hour | 0.90 | only for the cost metrics |

### Camera AI worker setup (NVIDIA)
Detector (`yolo11n/s/m`, `yolo26n/s`), image size, TensorRT on/off and its pip requirement, VLM and precision, VLM image size, PyTorch CUDA build (`auto` recommended), test cameras, benchmark frames, and the cost-model assumptions (frames per second, VLM calls per stream-hour, GPU $/hour).

### Open camera catalog
Sources, title keywords, most cameras per channel (6), preselected cameras (3).

---

## Metrics and the cost model

| Tile | Meaning |
|---|---|
| streams live | cameras currently delivering frames |
| detector / frame | mean YOLO time per frame |
| frames analysed | detector frames this session |
| VLM calls | frames described plus questions answered |
| frames sent to VLM | VLM calls ÷ frames analysed: **the gate's effect** |
| VLM per call | mean seconds per VLM call |
| alert latency | from frame capture to alert on screen (mean of the last 50) |
| per stream-hour | GPU busy seconds per stream per hour × GPU $/hour |
| **N× cheaper** | cost if the VLM ran on every analysed frame ÷ actual cost |

GPU-seconds per stream-hour = `(detector seconds + VLM seconds) / elapsed × 3600 / live streams`. The baseline replaces the detector with a VLM call on every analysed frame at the measured seconds per call. The setup report computes the same model ahead of time from benchmarks: for example, at 2 fps, 60 VLM calls per hour and 4.6 ms per detector frame, the detector uses 33 GPU-seconds per stream-hour, about 1% of one GPU.

---

## Measured results

| What | Where | Result |
|---|---|---|
| YOLO11s 640 px, PyTorch FP32 | Tesla V100 16 GB | 8.6 ms/frame (116 fps) |
| YOLO11s 640 px, PyTorch FP16 | Tesla V100 16 GB | 8.5 ms/frame |
| **YOLO11s 640 px, TensorRT 10.4 FP16** | Tesla V100 16 GB | **4.5–4.8 ms/frame (≈211 fps), ~1.9× FP32** |
| Detector cost, 2 fps per stream | Tesla V100 | ≈33 GPU-s per stream-hour → ~100 streams per GPU for the detector alone |
| YouTube live (720p) via yt-dlp + Deno | Windows worker | first frame in ~2.5–6 s |
| Camera catalog | 2 channels + 1 camera | 11 live cameras checked in ~50 s |
| Live session, detector only (CPU) | Server2 PC, 3 cameras, 3 min | 513 frames, 20 alerts with frames, 59.3 ms/frame, alert latency 1.6 s mean (0.06–5 s) |
| Live session, detector on the GPU (PyTorch, no engine yet) | GPU Server 1 (CMP 100-210), 3 cameras | 68 ms/frame including decode overhead; 275 frames in under 2 min |
| NVDEC hardware decoding | FFmpeg on the V100 worker | available |
| Qwen3-VL 4B seconds per description | – | *to be measured on a stable GPU* |

---

## Hardware and installation

- **NVIDIA GPU, 8 GB+** for the full system: Qwen3-VL 4B in FP16 needs ≈8.5 GB plus working memory, so 16 GB is comfortable. With 8 GB use the 2B model or 4-bit. The detector alone runs on any NVIDIA GPU or, slowly, on the CPU.
- **Older GPUs (Volta, Pascal: V100, CMP 100-210, P100)** work: FP16, the CUDA 12.6 PyTorch build, and TensorRT < 10.5 are chosen automatically.
- **Windows and Linux** workers. Everything is installed for the worker's own account, with no administrator rights, into:
  - Windows: `%LOCALAPPDATA%\EsaSim\ask-cameras\` (for the service account: `C:\WINDOWS\ServiceProfiles\LocalService\AppData\Local\EsaSim\ask-cameras\`)
  - Linux: `~/.cache/esasim/ask-cameras/`
  - containing `setup.json`, `detector/` (the `.pt` weights and the `.engine` per GPU model) and, if installed, `torch/`. Models from Hugging Face go to the usual Hugging Face cache.
- **Network:** the worker must reach YouTube (or the camera hosts), Hugging Face, PyPI, `download.pytorch.org` and GitHub (YOLO weights).
- **Disk:** ≈15 GB for PyTorch, TensorRT and the 4B model.

---

## Responsible use

- **Open cameras only.** Use cameras whose owners publish them openly (city traffic cams, tourism webcams, EarthCam, See Jackson Hole …) and check each owner's terms. The default list contains public YouTube live streams of such publishers.
- **No recording or redistribution.** Frames are analysed in memory. Only the frames of alerts and of described moments are kept, as small JPEGs on your own worker, for the session's evidence; nothing is published.
- **No face recognition and no identification of individuals.** The detector only finds the *class* "person". The head region of every person box is blurred heavily before anything is streamed, saved or given to the VLM, and the VLM's instructions forbid describing faces or identifying anyone.
- **Alerts are signals, not judgements.** A VLM can be wrong; every alert carries the frame and the reason so a person can check it.

![The head-blur on a street frame: every detected person's head region is blurred, the bus and the people's positions stay visible](assets/readme/privacy_blur.jpg)
*The head blur on Ultralytics' public sample frame: positions, clothing colours and the scene stay usable for analytics; faces do not.*

---

## Known issues and limits <a id="known-issues"></a>

- **Server2's Tesla V100 crashed while loading the VLM** (4 Dec). The worker froze for 3 minutes and `nvidia-smi` then reported missing permissions, which is the Windows symptom of a crashed driver. The card idles at 71–74 °C, and passive datacenter cards need strong case airflow. Reboot Server2 and improve its cooling before using it for the VLM.
- **Hugging Face `kernels` package:** if another project installed it, transformers tries to load Triton kernels, which do not exist on Windows or Volta. The blocks hide it from transformers.
- **Live streams change.** YouTube live IDs change when a stream restarts; re-run *1 · Find open cameras* before a demo. Some channel handles have no live tab (the two Japanese sources in the default list need correct handles).
- **The change gate counts objects and coarse positions.** A change that does not move any detected object (e.g. lighting, an unknown object class) does not trigger the VLM until the next periodic look (120 s).
- **Questions about the past** cover the current session and, for VLM questions, the last 150 described moments.
- **Detector classes** are the 80 COCO classes; everything else needs the VLM.
- **Head blur at a distance:** on wide shots people are a few pixels tall, so the blur covers little; nothing in those frames identifies anyone either.
- **Small people on wide 4K shots** (e.g. Times Square) are often missed at 640 px; raise the detector image size for such cameras.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Setup: *No NVIDIA GPU visible* / nvidia-smi *insufficient permissions* | Driver crashed or the worker's account cannot use the GPU: reboot, or run the EsaSim worker as your user / administrator. |
| Setup: *`No module named 'triton'`* | Old block version; current versions hide Hugging Face kernels. |
| Setup: VLM *CUDA out of memory* | Choose 2B, 8-bit or 4-bit, or a GPU with more memory. |
| TensorRT export fails | Older GPU with a too-new TensorRT: set *TensorRT package* to e.g. `tensorrt-cu12==10.3.0`; the detector falls back to PyTorch FP16 anyway. |
| Camera: *Requested format is not available* | Old yt-dlp without a JavaScript runtime; the blocks install `yt-dlp[default]` and `deno`. |
| Camera: *not live now* | The stream ended: re-run *1 · Find open cameras*. |
| Watcher log full of `certificate verify failed` and `OpenCV … CAP_IMAGES … expected '0?[1-9][du]' pattern` (Linux workers) | FFmpeg inside OpenCV did not find the system's certificates, so no stream opened. Current blocks give it Python's CA bundle (`certifi`) and use the FFmpeg reader only: stop the session and start it again. |
| Studio panel is empty / white in the editor | Old view version without a minimum height. Current versions draw at 820 px or more and print any start-up error inside the panel. Use the panel's ⛶ button for full screen. |
| Studio: *No camera list yet* | Run *1 · Find open cameras* (it writes `cameras/cameras.json` to the assets). |
| Studio: previews stay on *Connecting…* | The camera is not part of the running session (selected after it started on another screen), the worker cannot reach the stream, or YouTube throttles: check the watcher's log; pick another camera. |
| Studio shows an old run | Pick the run in the *Data* selector of the View tab (it lists runs of every published version). |
| VLM status stays *loading* | First load downloads ≈9 GB; on narrow-PCIe GPUs loading takes longer. Detector items work meanwhile. |

---

## Roadmap
- Put the VLM on its own card on multi-GPU workers (the detector on one card, one or more VLM instances on the others).
- Clips around alerts (a few seconds before and after) instead of single frames.
- Detector-side zones ("in the bike lane" drawn once as a polygon) so some spatial prompts no longer need the VLM.
- Persist the moment log across sessions and search it with text embeddings.
- Webcam / phone camera as a live source in the studio.
- A new studio screenshot once the VLM layer runs live (descriptions on the tiles, VLM metrics filled in).

---

## Files and outputs

| Path | From | Content |
|---|---|---|
| `cameras/cameras.json` (assets) | Find open cameras | camera list: id, name, url, place, kind, counts, thumbnail, preselected |
| `cameras/thumbs/*.jpg` (assets) | Find open cameras | 480 px thumbnails, heads blurred |
| `readme/*.jpg`, `readme/*.png`, `readme/*.svg` (assets) | README pictures, hand-made diagrams | the pictures of this README |
| `readme/src/harness.html`, `readme/src/studio.js` (assets) | – | the page and the studio code used for the studio screenshot |
| `report/setup_report.md`, `setup.json` | Setup | readable report and every measurement |
| `metrics/metrics.json` | Setup | key numbers |
| `frames/camera_NN.jpg` | Setup | test frames with detections |
| `events/events.jsonl`, `events/eN.jpg` | Watcher | alerts and their frames |
| `moments/descriptions.jsonl`, `moments/mN.jpg` | Watcher | VLM descriptions and their frames |
| `metrics/session.json` | Watcher | session summary |

<!-- esasim: files of the project -->

---

An [EsaSim](https://esacode.com/) project of the workspace Gianluca De Novi's workspace (Research).

### Blueprints in this repository

- [0 · Set up the NVIDIA worker](blueprints/0-set-up-the-nvidia-worker.json) · 4 blocks · version 2
- [1 · Find open cameras](blueprints/1-find-open-cameras.json) · 3 blocks · version 1
- [2 · Ask the cameras (live)](blueprints/2-ask-the-cameras-live.json) · 3 blocks · version 3
- [Maintenance · README pictures](blueprints/maintenance-readme-pictures.json) · 4 blocks · version 2

### Workspace blocks it uses

- [Camera AI worker setup (NVIDIA)](blocks/ws-camera-ai-worker-setup-nvidia) · version 4
- [Open camera catalog](blocks/ws-open-camera-catalog) · version 3
- [Ask the Cameras studio](blocks/ws-ask-the-cameras-studio) · version 5
- [Camera watcher (two-layer)](blocks/ws-camera-watcher-two-layer) · version 2
- [README pictures (Ask the Cameras)](blocks/ws-readme-pictures-ask-the-cameras) · version 5

### Assets

The files the project's views draw with (3D models, textures, sounds), in [assets/](assets/):

- [cameras/cameras.json](assets/cameras/cameras.json) · 8.4 KB
- [cameras/thumbs/earthcam-live-herald-square-new-york-city-7.jpg](assets/cameras/thumbs/earthcam-live-herald-square-new-york-city-7.jpg) · 33 KB
- [cameras/thumbs/earthcam-live-lincoln-harbor-new-york-city-8.jpg](assets/cameras/thumbs/earthcam-live-lincoln-harbor-new-york-city-8.jpg) · 10.0 KB
- [cameras/thumbs/earthcam-live-new-orleans-street-view-11.jpg](assets/cameras/thumbs/earthcam-live-new-orleans-street-view-11.jpg) · 20 KB
- [cameras/thumbs/earthcam-live-port-of-los-angeles-san-pedro-los--6.jpg](assets/cameras/thumbs/earthcam-live-port-of-los-angeles-san-pedro-los--6.jpg) · 14 KB
- [cameras/thumbs/earthcam-live-times-square-north-4k-10.jpg](assets/cameras/thumbs/earthcam-live-times-square-north-4k-10.jpg) · 36 KB
- [cameras/thumbs/earthcam-live-world-s-largest-buffalo-monument-j-9.jpg](assets/cameras/thumbs/earthcam-live-world-s-largest-buffalo-monument-j-9.jpg) · 13 KB
- [cameras/thumbs/jackson-town-square-1.jpg](assets/cameras/thumbs/jackson-town-square-1.jpg) · 25 KB
- [cameras/thumbs/jackson-town-square-live-ptz-webcam-seejh-ai-4.jpg](assets/cameras/thumbs/jackson-town-square-live-ptz-webcam-seejh-ai-4.jpg) · 40 KB
- [cameras/thumbs/jackson-wy-town-square-north-cache-seejh-ai-3.jpg](assets/cameras/thumbs/jackson-wy-town-square-north-cache-seejh-ai-3.jpg) · 26 KB
- [cameras/thumbs/live-from-jackson-s-famous-town-square-don-t-mis-2.jpg](assets/cameras/thumbs/live-from-jackson-s-famous-town-square-don-t-mis-2.jpg) · 29 KB
- [cameras/thumbs/town-square-webcam-northeast-seejh-ai-5.jpg](assets/cameras/thumbs/town-square-webcam-northeast-seejh-ai-5.jpg) · 29 KB
- [covers/gemini_generated_image_tdvo38tdvo38tdvo.jpg](assets/covers/gemini_generated_image_tdvo38tdvo38tdvo.jpg) · 2.5 MB
- [readme/alert_example.jpg](assets/readme/alert_example.jpg) · 120 KB
- [readme/alerts_strip.jpg](assets/readme/alerts_strip.jpg) · 197 KB
- [readme/architecture.svg](assets/readme/architecture.svg) · 5.3 KB
- [readme/cameras_grid.jpg](assets/readme/cameras_grid.jpg) · 260 KB
- [readme/detector_benchmark.svg](assets/readme/detector_benchmark.svg) · 2.0 KB
- [readme/live_detection.jpg](assets/readme/live_detection.jpg) · 212 KB
- [readme/privacy_blur.jpg](assets/readme/privacy_blur.jpg) · 123 KB
- [readme/src/harness.html](assets/readme/src/harness.html) · 1.4 KB
- [readme/src/studio.js](assets/readme/src/studio.js) · 24 KB
- [readme/studio.png](assets/readme/studio.png) · 836 KB

Keys pasted in blocks (secret settings) are not saved here, nor are the team and the results of runs.
