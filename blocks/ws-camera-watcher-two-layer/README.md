# Camera watcher (two-layer)

Live session over a few open cameras: YOLO (TensorRT) on every sampled frame, a vision-language model only on frames that changed, a stack of things to detect added in plain language while it runs, al

Start it from the Ask the Cameras studio (it sets Cameras and Watch for). Prompts that are counts or plain objects ("more than 5 people", "a dog") are checked by the detector alone; the rest ("someone standing in the bike lane") by the VLM, only on frames whose content changed. Run 0 · Set up the NVIDIA worker first. Faces are never identified: heads are blurred in everything streamed or saved.

An [EsaSim](https://esacode.com/) blueprint block: it runs on a worker, in Python (`backend.py`, `def run(ctx)`).

| | |
|---|---|
| Block | `ws-camera-watcher-two-layer` · version 8 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |
| Runs on | Any worker, NVIDIA GPU |

## Inputs

| Port | Type | Description |
|---|---|---|
| `catalog` Camera catalog | Files (json) | cameras/cameras.json from the project's assets: its preselected cameras are used when Cameras is empty Several connections. Optional. |

## Outputs

| Port | Type | Description |
|---|---|---|
| `events` Alerts | Items (jsonl, jpg) |  |
| `moments` Described moments | Items (jsonl, jpg) |  |
| `metrics` Session | Metrics (json) |  |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `cameras` Cameras (JSON list of {id, name, url}, or URLs) | textarea | `""` | Set by the studio; empty: the catalog's preselected cameras |
| `watch` Watch for (one per line) | textarea | `""` | Set by the studio; more can be added while it runs |
| `sample_fps` Frames analysed per second (per camera) | number | `1` |  |
| `preview_fps` Preview frames per second | number | `1` | The studio can change it while the session runs |
| `preview_width` Preview width (px) | number | `512` |  |
| `stream_height` Stream height asked of YouTube (px) | number | `480` | Lower = less decoding on the worker's CPU; the 640 px detector needs no more than 480-720 |
| `vlm` Vision-language model | select | `"Qwen/Qwen3-VL-4B-Instruct"` |  |
| `vlm_quant` VLM precision | select | `"none"` |  |
| `change_threshold` Change needed to call the VLM | number | `2` | Objects appearing, leaving or moving cells of an 8x6 grid; 0 = every frame |
| `vlm_max_gap_s` Describe at least every (s) | number | `120` |  |
| `alert_cooldown_s` Same alert again after (s) | number | `30` |  |
| `max_cameras` Most cameras | number | `4` |  |
| `minutes` Session length (minutes) | number | `60` |  |
| `gpu_cost_per_hour` GPU $ per hour (for the cost metrics) | number | `0.9` |  |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
