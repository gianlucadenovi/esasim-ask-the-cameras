<!-- esasim: cover -->
![Ask the Cameras](assets/cover.jpg)
<!-- /esasim: cover -->

<div align="center">

<!-- Banner: the project's cover shows above; to use another picture, upload banner.png under Data › Readme pictures. -->

# Ask the Cameras

**Ask open public cameras questions in plain language and get live alerts on your own GPU workers: a cheap always-on detector (YOLO11, TensorRT) watches every frame, and a small vision-language model (Qwen3-VL) looks only at the frames that changed, so the cost per stream stays low.**

![type](https://img.shields.io/badge/type-Research-blue) ![language](https://img.shields.io/badge/language-Python-3776AB) ![runs on](https://img.shields.io/badge/runs%20on-NVIDIA%20%7C%20CPU-6f42c1) ![models](https://img.shields.io/badge/models-YOLO11%20%C2%B7%20Qwen3--VL-yellow) ![cameras](https://img.shields.io/badge/cameras-36%20live-2ea44f) [![made with](https://img.shields.io/badge/made%20with-EsaSim-0b7285)](https://esacode.com/)

</div>

## Overview

You pick a few live public cameras (Times Square, Shibuya, Kabukicho, New Orleans, Jackson Hole, NYC street cameras …), type what to watch for — *"someone standing in the bike lane"*, *"more than 5 people"*, *"a delivery truck stopping"* — and the system watches them live. Every alert arrives with the frame that triggered it, and a click opens the frame with its timestamps and all its details. You can also ask about the past (*"When did a delivery truck stop here?"*) and get the moments back. A live metrics strip shows what each stream costs and how often the expensive model is actually used.

![The Ask the Cameras studio during a live session: the prompt box, the camera list, live previews with detections, the stack of things to detect with hit counts, the alert feed with frames, and the cost metrics](assets/readme/studio.png)
*The studio at the end of a test session (three Jackson Hole cameras, detector layer): the prompts "more than 2 people" and "trucks" fired 5 and 15 times; the VLM prompt waits for its model. Rendered from the studio's own code with the session's real frames, alerts and numbers.*

**Why two layers.** A vision-language model can answer almost any question about a picture, but it takes about a second per frame and gigabytes of GPU memory; a detector takes milliseconds but knows only fixed classes. So the work is split:

| Layer | Model | Runs on | Cost per frame | Answers |
|---|---|---|---|---|
| ⚡ **Cheap, always on** | YOLO11s, TensorRT FP16 engine | every sampled frame (1 fps per camera by default) | ~4.5 ms | counts, positions, "is there a dog / truck / bus" |
| 🧠 **Smart, only when needed** | Qwen3-VL 4B Instruct | only frames where the detector saw the scene change | ~1 s (to be measured) | places, actions, relations: "standing in the bike lane", "stopping to deliver" |

The detector is also the **gatekeeper**: a change score per camera (objects appearing, leaving or moving across an 8×6 grid) decides when the VLM looks, at least every two minutes. One VLM call answers every VLM prompt at once (JSON: a one-line description and a yes/no per prompt), so ten prompts cost the same as one. This maps onto an edge / on-premise / cloud split: detector next to the camera, VLM on a shared GPU, only events travelling further.

![Two-layer architecture: open cameras feed a YOLO11s TensorRT detector on every frame; a change gate passes only changed frames to Qwen3-VL; alerts and history go to the studio in the browser, which sends prompts and camera changes back](assets/readme/architecture.svg)

> **Status (4 Dec 2026):** the camera catalog and the live studio run on Server2 PC (Windows, CPU) and GPU Server 1 (Linux, NVIDIA CMP 100-210). The vision-language layer is loading on GPU Server 1; its speed is still to be measured.

## Flows

- **1 · Find open cameras** — builds the camera list. Sources, one per line: `search: <words>` (YouTube's live-now search, e.g. `search: shibuya scramble crossing live camera`), a channel's live tab (`https://www.youtube.com/@EarthCam/streams`), an open-data camera list (JSON with image URLs, such as NYC DOT's 980 street cameras, filtered to busy streets), or one camera URL (YouTube live, HLS, RTSP, MJPEG, still image). Every camera is opened once, in parallel; people and vehicles are counted, heads blurred, and `cameras/cameras.json` with thumbnails is kept in the project's assets. The busiest video camera of each source is preselected. Re-run it before a demo: live streams come and go.
- **2 · Ask the cameras (live)** — **START HERE · Ask the Cameras** (the studio) starts and controls the **Camera watcher (two-layer)**, the live session on a GPU worker. Prompts, camera changes, preview rate and questions reach the running session at once; nothing restarts. On its first start on a new GPU, the watcher installs TensorRT and builds a TensorRT engine for that GPU in the background, then switches to it.
- **Maintenance · README pictures** — rebuilds the pictures of this README from the project's own runs: camera list, alert frames, a live detection frame, the head-blur example, and the studio screenshot (the studio's real code run in the worker's headless Edge or Chrome with a session's frames and numbers). Run it on the worker that ran those runs.

![The camera list: Times Square, Herald Square, New Orleans, the Port of Los Angeles and Jackson Hole town-square views, each with its counts](assets/readme/cameras_grid.jpg)
*Part of the camera list, busiest first, with the people and vehicles counted when it was made. The current list has 36 live cameras: Times Square (6 views), Shibuya and Shinjuku/Kabukicho, New Orleans, Herald Square, six NYC DOT street cameras, traffic cameras in Halifax and Fresno, Jackson Hole and more.*

## What you need

- A computer with the EsaSim worker (Project › Compute). For the full system an **NVIDIA GPU with 8 GB or more** (16 GB is comfortable for Qwen3-VL 4B in FP16; with 8 GB choose the 2B model or 4-bit). The detector alone also runs on the CPU. Older GPUs (Volta, Pascal: V100, CMP 100-210, P100) work: FP16, PyTorch's CUDA 12.6 build and TensorRT < 10.5 are chosen by themselves.
- Windows or Linux. Nothing is installed in the system: the blocks keep their files in `%LOCALAPPDATA%\EsaSim\ask-cameras\` (Windows) or `~/.cache/esasim/ask-cameras/` (Linux), models in the Hugging Face cache.
- Network access from the worker to YouTube and the camera hosts, Hugging Face, PyPI and GitHub (YOLO weights).
- Python packages, installed by the worker the first time: `ultralytics`, `torch` (CUDA build), `transformers`, `accelerate`, `tensorrt-cu12`, `opencv-python-headless`, `yt-dlp[default]`, `deno`, `numpy`, `pillow`, `onnx`, `onnxslim`; `bitsandbytes` for 8/4-bit.
- About 15 GB of disk for PyTorch, TensorRT and the 4B model.
- No accounts or keys. A Hugging Face token (`HF_TOKEN` on the worker) only speeds up the first model download.

## How to run it

1. Under **Compute**, check that a GPU worker is available for this project.
2. Run **1 · Find open cameras** once (any worker; a minute or two for about 40 cameras).
3. Open **2 · Ask the cameras (live)**, switch to **View**, and open **START HERE · Ask the Cameras** full screen (⛶).
4. Tick up to **4 cameras** on the left (the filter box finds them by name or place).
5. Type what to watch for and press **Add**, or click an example. Counts and plain objects are tagged ⚡ (detector), everything else 🧠 (VLM).
6. Press **Start watching** and choose the GPU worker. Previews appear within seconds; VLM prompts start once the model has loaded (shown above the previews).
7. Keep adding prompts, switch cameras, change the **preview** rate (1, 2, 5 or 10 fps), or switch the prompt box to **Ask about the past**. Click any alert for its details. **Stop** ends the session (it also ends after 60 minutes).

### Writing prompts

| You type | Layer | How it is checked |
|---|---|---|
| `more than 5 people`, `at least 2 buses`, `fewer than 3 cars`, `more than 8 vehicles` | ⚡ detector | that class counted in the frame, compared with the number |
| `a dog`, `trucks`, `bicycle`, `vehicles` | ⚡ detector | at least one of that class |
| `someone standing in the bike lane`, `a delivery truck stopping`, `a bus at the stop`, `people waiting to cross` | 🧠 VLM | asked of the VLM on changed frames, with every other VLM prompt |

The detector knows person, bicycle, car, motorcycle, bus, truck, boat, dog, horse, umbrella and *vehicle(s)*; any place, action or relation goes to the VLM. Keep VLM prompts visible in a single frame. The same alert on the same camera repeats at most every 30 s. **Ask about the past:** count questions are answered from the per-second detector history without the VLM; other questions by the VLM reading the described moments of the session.

## What you get

On the flow's **View** page, the studio:

| Area | What it shows |
|---|---|
| **Prompt box** | *Watch for* adds to the stack; *Ask about the past* asks about this session. Example chips. |
| **Cameras** | The camera list with thumbnails, places and counts, a filter box, up to 4 selected. During a session the screen follows the session's cameras. |
| **Live** | A tile per camera: detections drawn, heads blurred, counts, the frames per second the worker really receives and the stream height, the VLM's latest description. Above: device, detector (PyTorch or TensorRT), VLM status, and the preview rate. |
| **Things to detect** | The stack, each prompt tagged ⚡ or 🧠, with its hits and when and where it last fired. |
| **Alerts & answers** | Newest first, with frame, camera, time, layer, latency and reason. **Click an alert** for its details (below). |
| **Metrics** | Streams, detector ms per frame, frames analysed, VLM calls, share of frames sent to the VLM, VLM seconds per call, alert latency, $ per stream-hour, and how many times cheaper than running the VLM on every frame. |

**Alert details.** Clicking an alert opens its frame large, with the detections drawn, and everything known about it: when the frame was captured and when the alert was raised (to the millisecond, with time zone) and the latency between them; the prompt, the layer that caught it and why (the rule and the count, or the VLM's description); the camera, its place and source; per-class counts and every detection with its confidence and box; the frame size, the stream's received fps and height, the scene-change score; and the whole record as JSON (Copy). ← and → step through the alerts. The same frame and record are saved with the run (Results › events › `eN.jpg`, `eN.json`).

![Four real alerts from a 3-minute session on three Jackson Hole cameras: "trucks" and "more than 2 people", each with time, camera, reason and latency](assets/readme/alerts_strip.jpg)
*Four of the 20 alerts of a 3-minute test session, each with prompt, time, camera, the layer that fired and why, and the latency from frame capture to alert.*

![A real alert: "more than 2 people" fired by the detector layer on the Jackson Town Square camera](assets/readme/alert_example.jpg)
*One alert frame: "more than 2 people", answered by the detector alone, 0.8 s after the frame was captured.*

![A live YouTube camera at Jackson Town Square with every car, person and traffic light detected by YOLO11s TensorRT FP16](assets/readme/live_detection.jpg)
*A live frame analysed by the TensorRT engine: 8 cars, 6 traffic lights, 2 people and a truck.*

**Measured so far**

![Benchmark: YOLO11s at 640 px on a Tesla V100 takes 8.6 ms per frame in PyTorch FP32, 8.5 ms in FP16 and 4.5 ms as a TensorRT FP16 engine](assets/readme/detector_benchmark.svg)

| What | Where | Result |
|---|---|---|
| YOLO11s 640 px: PyTorch FP32 / FP16 / **TensorRT FP16** | Tesla V100 16 GB | 8.6 / 8.5 / **4.5 ms per frame** (≈220 fps, 1.9× faster) |
| Detector cost at 2 fps per stream | Tesla V100 | ≈33 GPU-seconds per stream-hour: ~100 streams per GPU for the detector |
| Live session, detector on the CPU | Server2 PC, 3 cameras, 3 min | 513 frames, 20 alerts, 59.3 ms per frame, alert latency 1.6 s mean |
| Live session, detector on the GPU (PyTorch, before its engine) | GPU Server 1, 4 cameras | 8 alerts in the first minute; streams received at up to 48 fps at 480p |
| Camera catalog | GPU Server 1 | 37 cameras checked in about 3 minutes, 36 live |
| Qwen3-VL 4B, seconds per description | — | *to be measured* |

Files of each session (under **Results**): `events/events.jsonl`, `events/eN.jpg` + `eN.json` (alerts), `moments/descriptions.jsonl` + `mN.jpg` (VLM descriptions), `metrics/session.json`.

## Data and licences

- **Cameras.** Public live streams published by their owners on YouTube (EarthCam, See Jackson Hole, Tokyo and other live-camera channels found by search) and NYC DOT's public traffic cameras, which give frequently updated still images and are live only, not recorded. Check each owner's terms before a public showing; nothing here is redistributed.
- **Recording.** Frames are analysed in memory. Only alert frames and described moments are kept, as small JPEGs on your own worker.
- **Privacy.** No face recognition and no identification of anyone: the detector only knows the class "person"; the head region of every person is blurred before anything is shown, saved or given to the VLM, and the VLM is told never to describe faces. Alerts are signals for a person to check, with the frame and the reason attached.
- **Models.** YOLO11 by Ultralytics (AGPL-3.0, or an Ultralytics licence for closed use); Qwen3-VL by the Qwen team, Alibaba (see its model card on Hugging Face for the licence); NVIDIA TensorRT (NVIDIA licence). The head-blur example uses Ultralytics' public sample image.

![The head blur on a street frame: every detected person's head region is blurred, the bus and the people's positions stay visible](assets/readme/privacy_blur.jpg)

## Notes

**Known issues**
- Server2's Tesla V100 crashed while loading the VLM (4 Dec): the card idles at 71–74 °C and passive datacenter cards need strong case airflow. Reboot Server2 and improve its cooling before using it for the VLM.
- GPU Server 1 has a small CPU and 4 GB of RAM: streams are asked at 480p (setting *Stream height*), and opening a camera takes longer there.
- EsaSim's live messages are limited to 60 KB: alert frames travel separately and are compressed to fit; oversized messages are skipped and logged, never fatal.
- YouTube live IDs change when a stream restarts; re-run *1 · Find open cameras* before a demo. The Las Vegas search found no live stream today.
- The change gate sees objects and coarse positions; a change no detected object makes (lighting, an unknown class) waits for the next periodic look (120 s). Small people on wide 4K shots are often missed at 640 px.

**Troubleshooting**

| Symptom | Fix |
|---|---|
| Watcher log full of `certificate verify failed` and `OpenCV … CAP_IMAGES` (Linux) | Fixed in the current blocks (Python's CA bundle for FFmpeg, FFmpeg reader only): stop and start the session. |
| Studio panel empty or white | Fixed in the current studio (minimum height, start-up errors shown in the panel). Open it full screen (⛶). |
| Previews slow or stuck | Lower *Stream height*; check the tile's "in N fps": below the preview rate means the worker cannot decode faster. |
| A tile stays on *Connecting…* | The stream does not open from the worker, or YouTube throttles; pick another camera. |
| `No module named 'triton'`, or VLM out of memory | Current blocks hide Hugging Face's Triton kernels; for memory choose the 2B model, 8-bit or 4-bit. |
| Requested format not available (YouTube) | The blocks install `yt-dlp[default]` with the Deno JavaScript runtime. |

**Settings of the watcher** (the studio sets cameras, prompts and rates): frames analysed per second (1), preview fps (1, up to 10), preview width (512 px), stream height (480 px), VLM model (Qwen3-VL 4B; 2B, 8B, Qwen2.5-VL 3B, none) and precision, change needed to call the VLM (2), describe at least every (120 s), same alert again after (30 s), most cameras (4), session length (60 min), GPU $ per hour for the cost metrics (0.90).

<details><summary>Watcher protocol (for other front ends)</summary>

Messages to the running watcher, channel `control`: `{"op":"add","text":…}`, `{"op":"remove","id":"w3"}`, `{"op":"cameras","cameras":[{id,name,url}]}`, `{"op":"rate","preview_fps":5,"sample_fps":5}`, `{"op":"ask","text":…}`, `{"op":"stop"}`.
Live channels from it: `frame` (per camera: JPEG, counts, change), `state` (prompts with hits, cameras with received fps and height, rates, metrics; every 2 s), `event` (an alert and its metadata, with a thumbnail), `event_image` (the alert's full frame), `desc` (a VLM description), `answer` (a question answered).
</details>

**Next:** the VLM on its own card on multi-GPU workers; clips around alerts instead of single frames; zones drawn once ("the bike lane") so spatial prompts need no VLM; the moment log kept across sessions; a webcam as a live source; a studio screenshot with the VLM layer running.

<!-- esasim: files of the project -->

---

An [EsaSim](https://esacode.com/) project of the workspace Gianluca De Novi's workspace (Research).

### Blueprints in this repository

- [1 · Find open cameras](blueprints/1-find-open-cameras.json) · 3 blocks · version 1
- [2 · Ask the cameras (live)](blueprints/2-ask-the-cameras-live.json) · 4 blocks · version 8

### Workspace blocks it uses

- [Open camera catalog](blocks/ws-open-camera-catalog) · version 4
- [Ask the Cameras studio](blocks/ws-ask-the-cameras-studio) · version 13
- [Ask the Cameras · detections log](blocks/ws-ask-the-cameras-detections-log) · version 1
- [Camera watcher (two-layer)](blocks/ws-camera-watcher-two-layer) · version 8

### Assets

The files the project's views draw with (3D models, textures, sounds), in [assets/](assets/):

- [cameras/cameras.json](assets/cameras/cameras.json) · 28 KB
- [cameras/thumbs/24-7-nyc-live-cam-times-square-skyline-streets-m-22.jpg](assets/cameras/thumbs/24-7-nyc-live-cam-times-square-skyline-streets-m-22.jpg) · 28 KB
- [cameras/thumbs/4-corners-camera-downtown-25.jpg](assets/cameras/thumbs/4-corners-camera-downtown-25.jpg) · 29 KB
- [cameras/thumbs/earthcam-live-herald-square-new-york-city-7.jpg](assets/cameras/thumbs/earthcam-live-herald-square-new-york-city-7.jpg) · 33 KB
- [cameras/thumbs/earthcam-live-lincoln-harbor-new-york-city-8.jpg](assets/cameras/thumbs/earthcam-live-lincoln-harbor-new-york-city-8.jpg) · 11 KB
- [cameras/thumbs/earthcam-live-new-orleans-street-view-11.jpg](assets/cameras/thumbs/earthcam-live-new-orleans-street-view-11.jpg) · 21 KB
- [cameras/thumbs/earthcam-live-port-of-los-angeles-san-pedro-los--6.jpg](assets/cameras/thumbs/earthcam-live-port-of-los-angeles-san-pedro-los--6.jpg) · 14 KB
- [cameras/thumbs/earthcam-live-times-square-crossroads-new-york-c-20.jpg](assets/cameras/thumbs/earthcam-live-times-square-crossroads-new-york-c-20.jpg) · 25 KB
- [cameras/thumbs/earthcam-live-times-square-north-4k-10.jpg](assets/cameras/thumbs/earthcam-live-times-square-north-4k-10.jpg) · 33 KB
- [cameras/thumbs/earthcam-live-world-s-largest-buffalo-monument-j-9.jpg](assets/cameras/thumbs/earthcam-live-world-s-largest-buffalo-monument-j-9.jpg) · 14 KB
- [cameras/thumbs/fresno-california-traffic-camera-police-scanner--26.jpg](assets/cameras/thumbs/fresno-california-traffic-camera-police-scanner--26.jpg) · 27 KB
- [cameras/thumbs/halifax-armdale-roundabout-live-28.jpg](assets/cameras/thumbs/halifax-armdale-roundabout-live-28.jpg) · 32 KB
- [cameras/thumbs/jackson-town-square-1.jpg](assets/cameras/thumbs/jackson-town-square-1.jpg) · 26 KB
- [cameras/thumbs/jackson-town-square-live-ptz-webcam-seejh-ai-4.jpg](assets/cameras/thumbs/jackson-town-square-live-ptz-webcam-seejh-ai-4.jpg) · 38 KB
- [cameras/thumbs/jackson-wy-town-square-north-cache-seejh-ai-3.jpg](assets/cameras/thumbs/jackson-wy-town-square-north-cache-seejh-ai-3.jpg) · 27 KB
- [cameras/thumbs/junction-cam-traffic-jams-and-queues-at-town-qua-30.jpg](assets/cameras/thumbs/junction-cam-traffic-jams-and-queues-at-town-qua-30.jpg) · 22 KB
- [cameras/thumbs/live-2024-tokyo-shinjuku-live-ch-19.jpg](assets/cameras/thumbs/live-2024-tokyo-shinjuku-live-ch-19.jpg) · 25 KB
- [cameras/thumbs/live-24-tokyo-shinjuku-kabukicho-live-15.jpg](assets/cameras/thumbs/live-24-tokyo-shinjuku-kabukicho-live-15.jpg) · 27 KB
- [cameras/thumbs/live-from-jackson-s-famous-town-square-don-t-mis-2.jpg](assets/cameras/thumbs/live-from-jackson-s-famous-town-square-don-t-mis-2.jpg) · 30 KB
- [cameras/thumbs/live-kabukicho-live-channel-ii-16.jpg](assets/cameras/thumbs/live-kabukicho-live-channel-ii-16.jpg) · 32 KB
- [cameras/thumbs/live-tokyo-shinjuku-jr-live-cam-omoideyokocho-20-17.jpg](assets/cameras/thumbs/live-tokyo-shinjuku-jr-live-cam-omoideyokocho-20-17.jpg) · 21 KB
- [cameras/thumbs/live-traffic-741-73-29.jpg](assets/cameras/thumbs/live-traffic-741-73-29.jpg) · 26 KB
- [cameras/thumbs/market-square-west-live-cam-31.jpg](assets/cameras/thumbs/market-square-west-live-cam-31.jpg) · 33 KB
- [cameras/thumbs/nyc-dot-5-ave-59-st-33.jpg](assets/cameras/thumbs/nyc-dot-5-ave-59-st-33.jpg) · 28 KB
- [cameras/thumbs/nyc-dot-7-ave-23st-34.jpg](assets/cameras/thumbs/nyc-dot-7-ave-23st-34.jpg) · 26 KB
- [cameras/thumbs/nyc-dot-dyer-ave-w-34-st-32.jpg](assets/cameras/thumbs/nyc-dot-dyer-ave-w-34-st-32.jpg) · 29 KB
- [cameras/thumbs/nyc-dot-flatbush-ave-utica-ave-36.jpg](assets/cameras/thumbs/nyc-dot-flatbush-ave-utica-ave-36.jpg) · 25 KB
- [cameras/thumbs/nyc-dot-grand-st-broadway-35.jpg](assets/cameras/thumbs/nyc-dot-grand-st-broadway-35.jpg) · 26 KB
- [cameras/thumbs/nyc-dot-queens-blvd-yellowstone-blvd-37.jpg](assets/cameras/thumbs/nyc-dot-queens-blvd-yellowstone-blvd-37.jpg) · 26 KB
- [cameras/thumbs/sharx-security-demo-live-cam-rotary-traffic-circ-27.jpg](assets/cameras/thumbs/sharx-security-demo-live-cam-rotary-traffic-circ-27.jpg) · 26 KB
- [cameras/thumbs/shibuya-scramble-crossing-live-camera-live-ann-13.jpg](assets/cameras/thumbs/shibuya-scramble-crossing-live-camera-live-ann-13.jpg) · 28 KB
- [cameras/thumbs/shibuya-scramble-crossing-tokyo-japan-live-cam-12.jpg](assets/cameras/thumbs/shibuya-scramble-crossing-tokyo-japan-live-cam-12.jpg) · 21 KB
- [cameras/thumbs/times-square-1560-broadway-view-live-21.jpg](assets/cameras/thumbs/times-square-1560-broadway-view-live-21.jpg) · 14 KB
- [cameras/thumbs/times-square-duffy-square-4k-view-live-24.jpg](assets/cameras/thumbs/times-square-duffy-square-4k-view-live-24.jpg) · 25 KB
- [cameras/thumbs/times-square-live-cam-new-york-city-lofi-hip-hop-23.jpg](assets/cameras/thumbs/times-square-live-cam-new-york-city-lofi-hip-hop-23.jpg) · 31 KB
- [cameras/thumbs/tokyo-live-camera-tokyo-bay-4k-with-lofi-and-sof-18.jpg](assets/cameras/thumbs/tokyo-live-camera-tokyo-bay-4k-with-lofi-and-sof-18.jpg) · 20 KB
- [cameras/thumbs/tokyo-streets-24-7-shinjuku-shibuya-ikebukuro-et-14.jpg](assets/cameras/thumbs/tokyo-streets-24-7-shinjuku-shibuya-ikebukuro-et-14.jpg) · 21 KB
- [cameras/thumbs/town-square-webcam-northeast-seejh-ai-5.jpg](assets/cameras/thumbs/town-square-webcam-northeast-seejh-ai-5.jpg) · 30 KB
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
