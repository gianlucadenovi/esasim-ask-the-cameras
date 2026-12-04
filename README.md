<!-- esasim: cover -->
![Ask the Cameras](assets/cover.svg)
<!-- /esasim: cover -->

# Ask the Cameras

A live demo of an edge / on-premise / cloud video-analytics design, built in EsaSim on your own GPU workers.

## How it works
1. **Feeds** – a list of open public webcams (city traffic, harbours, town squares) plus your own webcam. Pick a few.
2. **Cheap layer, always on** – 1–2 frames per second per feed through a small detector (YOLO, exported to TensorRT FP16 on NVIDIA). People and vehicles are counted with their positions.
3. **Smart layer, only when needed** – when the detector sees a change, a small open vision-language model (Qwen3-VL 4B) writes one line describing the frame. Descriptions are stored with timestamps and searchable.
4. **Ask in plain language**
   - About the past: *"When did a delivery truck stop here?"*, *"Moments with more than 5 people"* → timestamps and clips.
   - Standing alerts: *"Alert me if someone stands in the bike lane"* → checked only on frames the detector flagged.
5. **Cost panel** – cost per stream, latency, and how often the VLM is actually called.

## Responsible use
- Only cameras whose owners publish them openly; check each one's terms. Footage is not redistributed.
- No face recognition or identification of individuals. Faces are blurred in everything displayed.

## Flows
- **0 · Set up the NVIDIA worker** – run once per GPU worker: driver check, PyTorch with CUDA, TensorRT, YOLO exported to a TensorRT engine, the VLM downloaded and benchmarked, and a test that the worker can reach public camera streams.

<!-- esasim: files of the project -->

---

An [EsaSim](https://esacode.com/) project of the workspace Gianluca De Novi's workspace (Research).

### Blueprints in this repository

None yet.

Keys pasted in blocks (secret settings) are not saved here. Datasets, results and the team stay in EsaSim.
