# Ask the Cameras studio

One screen to run the demo: a prompt box (watch for / ask about the past), the open-camera list with a few selected, their live previews, the stack of things to detect, alerts with frames, and the two

Wire the Camera watcher's Live telemetry into Live. Pick cameras, type what to watch for, Start watching; prompts and camera changes reach the running session at once. Reads the camera list from the project's assets (cameras/cameras.json, made by 1 · Find open cameras).

An [EsaSim](https://esacode.com/) blueprint block: a view that draws in the browser, in JavaScript (`frontend.js`, `function render(ctx)`).

| | |
|---|---|
| Block | `ws-ask-the-cameras-studio` · version 11 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |

## Inputs

| Port | Type | Description |
|---|---|---|
| `live` Live | Stream | Camera watcher's Live telemetry: frame, state, event, answer, desc |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `watcher_node` Watcher node | text | `"watch"` | The node id of the Camera watcher in this flow |
| `catalog` Camera list (asset) | text | `"cameras/cameras.json"` |  |
| `max_cameras` Most cameras at once | number | `4` |  |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
