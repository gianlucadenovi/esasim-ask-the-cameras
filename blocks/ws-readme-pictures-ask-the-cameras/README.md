# README pictures (Ask the Cameras)

Composes the README's example pictures from the project's own results on this worker: camera contact sheet, alert frames, a live detection frame and the head-blur example.

Run it on the worker that ran the runs it names (it reads their folders). Keep its output in the assets folder readme.

An [EsaSim](https://esacode.com/) blueprint block: it runs on a worker, in Python (`backend.py`, `def run(ctx)`).

| | |
|---|---|
| Block | `ws-readme-pictures-ask-the-cameras` · version 1 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |
| Runs on | Any worker |

## Inputs

| Port | Type | Description |
|---|---|---|
| `catalog` Camera catalog | Files (json, jpg) | Several connections. Optional. |

## Outputs

| Port | Type | Description |
|---|---|---|
| `pictures` Pictures | Files (jpg) |  |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `alert_run` Live session run | number | `1448` |  |
| `live_run` Setup run with a live frame | number | `1442` |  |
| `privacy_run` Setup run with the sample frame | number | `1441` |  |
| `jobs_dir` Run folders | text | `""` | Empty: this worker's own |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
