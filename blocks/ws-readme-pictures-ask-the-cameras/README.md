# README pictures (Ask the Cameras)

Composes the README's example pictures from the project's own results on this worker: camera contact sheet, alert frames, a live detection frame, the head-blur example and a screenshot of the studio r

Run it on the worker that ran the runs it names (it reads their folders). Keep its output in the assets folder readme.

An [EsaSim](https://esacode.com/) blueprint block: it runs on a worker, in Python (`backend.py`, `def run(ctx)`).

| | |
|---|---|
| Block | `ws-readme-pictures-ask-the-cameras` · version 5 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |
| Runs on | Any worker |

## Inputs

| Port | Type | Description |
|---|---|---|
| `catalog` Camera catalog | Files (json, jpg) | Several connections. Optional. |
| `studio` Studio code | Files (html, js) | readme/src/harness.html and readme/src/studio.js from the assets Several connections. Optional. |

## Outputs

| Port | Type | Description |
|---|---|---|
| `pictures` Pictures | Files (jpg, png) |  |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `alert_run` Live session run | number | `1448` |  |
| `live_run` Setup run with a live frame | number | `1442` |  |
| `privacy_run` Setup run with the sample frame | number | `1441` |  |
| `stack` The session's prompts (one per line) | textarea | `"more than 2 people\ntrucks\nsomeone standing in the bike lane"` |  |
| `typed` Text shown in the prompt box | text | `"a delivery truck stopping"` |  |
| `metrics_json` Session numbers not saved to disk (JSON) | text | `"{\"det_ms\": 59.3, \"cost_per_stream_hour\": 0.0508}"` | As the studio showed them at the end of the session |
| `jobs_dir` Run folders | text | `""` | Empty: this worker's own |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
