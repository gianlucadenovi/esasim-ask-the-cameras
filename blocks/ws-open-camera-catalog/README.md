# Open camera catalog

Lists open public cameras (YouTube live channels, HLS/RTSP streams, still-image cams), opens each once, counts people and vehicles, and saves cameras.json with head-blurred thumbnails for the studio.

Keep its Catalog output in the project's assets (folder "cameras"): Ask the Cameras reads cameras/cameras.json. Busiest cameras come first and the first few are preselected. Frames are only analysed in memory; check each camera owner's terms.

An [EsaSim](https://esacode.com/) blueprint block: it runs on a worker, in Python (`backend.py`, `def run(ctx)`).

| | |
|---|---|
| Block | `ws-open-camera-catalog` · version 3 |
| Workspace | Gianluca De Novi's workspace |
| Author | Gianluca De Novi |
| Runs on | Any worker |

## Outputs

| Port | Type | Description |
|---|---|---|
| `catalog` Catalog | Files (json, jpg) | cameras.json and thumbs/*.jpg |
| `table` Cameras | Table (csv) |  |

## Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `sources` Sources (Name \| URL \| Place, one per line) | textarea | `"Jackson Town Square \| https://www.youtube.com/watch?v=1EiC9bvVGnk \| Jackson, Wyoming\nSee Jackson Hole \| https://www.youtube.com/@SeeJH/streams \| Jackson Hole, Wyoming\nEarthCam \| https://www.youtube.com/@EarthCam/streams \| EarthCam network\nShibuya \| https://www.youtube.com/@ShibuyaCrossing/streams \| Tokyo, Japan\nLive Japan \| https://www.youtube.com/channel/UCb2v7ZYxgqGq0ViMooELQvw/streams \| Japan"` | A channel's /streams tab lists every stream live now; a single URL is one camera |
| `keywords` Keep channel streams whose title has | text | `"square, street, crossing, traffic, town, avenue, plaza, times, harbor, port, beach, boardwalk, downtown, intersection, shibuya, main"` | Comma-separated; empty keeps all |
| `max_per_channel` Most cameras per channel | number | `6` |  |
| `preselect` Preselected cameras | number | `3` |  |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
