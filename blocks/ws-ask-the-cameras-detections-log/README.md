# Ask the Cameras · detections log

Every alert of the running Camera watcher session (and every answer to a question), newest first, filterable by prompt and layer; a click opens the frame with its timestamps, detections and metadata.

Wire the Camera watcher's Live telemetry into Live. Place it under the Ask the Cameras studio on the View page.

An [EsaSim](https://esacode.com/) blueprint block: a view that draws in the browser, in JavaScript (`frontend.js`, `function render(ctx)`).

| | |
|---|---|
| Block | `ws-ask-the-cameras-detections-log` · version 1 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |

## Inputs

| Port | Type | Description |
|---|---|---|
| `live` Live | Stream | Camera watcher's Live telemetry: event, event_image, answer, state |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `height` Height (px) | number | `560` |  |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
