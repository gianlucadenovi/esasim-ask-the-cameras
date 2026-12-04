# Camera AI worker setup (NVIDIA)

Makes an NVIDIA worker ready for camera analytics: CUDA PyTorch for its GPU generation, YOLO exported to TensorRT FP16, a Qwen3-VL model, a stream-reachability test, benchmarks and a two-layer cost mo

Run once per GPU worker (choose the worker in the run panel); later runs reuse what is installed and only re-measure. First run downloads about 3 GB of PyTorch and 5–17 GB for the vision-language model. Everything goes to %LOCALAPPDATA%\EsaSim\ask-cameras (Windows) or ~/.cache/esasim/ask-cameras (Linux) with setup.json, which the project's other blocks read. Volta/Pascal GPUs (V100, P100) get PyTorch's CUDA 12.6 build, FP16 and an older TensorRT. Faces are never recognised; the head region of every person is blurred in the sample frames.

An [EsaSim](https://esacode.com/) blueprint block: it runs on a worker, in Python (`backend.py`, `def run(ctx)`).

| | |
|---|---|
| Block | `ws-camera-ai-worker-setup-nvidia` · version 4 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |
| Runs on | NVIDIA GPU |

## Outputs

| Port | Type | Description |
|---|---|---|
| `report` Report | Text (md, json) | setup_report.md (readable) and setup.json (everything measured) |
| `metrics` Key numbers | Metrics (json) |  |
| `frames` Test frames | Files (jpg) | One frame per reachable camera, with detections and heads blurred |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `yolo` Detector | select | `"yolo11s"` | Ultralytics model; n is fastest, m most accurate |
| `imgsz` Detector image size | number | `640` |  |
| `tensorrt` Build a TensorRT FP16 engine | bool | `true` |  |
| `tensorrt_pip` TensorRT package | text | `"auto"` | auto: chosen for the GPU generation; or a pip requirement such as tensorrt-cu12==10.3.0 |
| `vlm` Vision-language model | select | `"Qwen3-VL 4B Instruct"` |  |
| `vlm_quant` VLM precision | select | `"none"` | none: FP16 (pre-Ampere) or BF16; 8/4-bit with bitsandbytes for small GPUs |
| `vlm_max_side` VLM image size (longest side, px) | number | `768` |  |
| `cuda_build` PyTorch CUDA build | select | `"auto"` |  |
| `test_streams` Test cameras (one URL per line) | textarea | `"https://www.youtube.com/watch?v=1EiC9bvVGnk\nhttps://opendata.transport.nsw.gov.au/data/dataset/b0212311-b0da-4363-8dc3-825fe10941b2/resource/cc776d1a-d96c-4ae4-a465-c380a53717c9/download/livetrafficcamera.json\nhttps://ultralytics.com/images/bus.jpg"` | YouTube live, HLS (.m3u8), RTSP, MJPEG or still-image URLs; lines starting with # are skipped |
| `bench_frames` Benchmark frames | number | `100` |  |
| `sample_fps` Cost model: frames sampled per second | number | `2` |  |
| `vlm_calls_per_hour` Cost model: VLM calls per stream-hour | number | `60` |  |
| `gpu_cost_per_hour` Cost model: GPU $ per hour | number | `0.9` |  |
| `folder` Folder | text | `""` | Empty: the default ask-cameras folder |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
