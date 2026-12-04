# Open camera catalog

Finds open public cameras (YouTube live search, live channels, city open-data camera lists, single streams), checks them in parallel, counts people and vehicles, and saves cameras.json with head-blurr

Keep its Catalog output in the project's assets (folder "cameras"): Ask the Cameras reads cameras/cameras.json. Sources: "search: <words>" (YouTube live search), a channel's /streams tab, an open-data camera list (JSON with image URLs, such as NYC DOT's), or a single camera URL. Busiest cameras come first; the busiest video camera of each source is preselected. Frames are only analysed in memory; check each owner's terms.

An [EsaSim](https://esacode.com/) blueprint block: it runs on a worker, in Python (`backend.py`, `def run(ctx)`).

| | |
|---|---|
| Block | `ws-open-camera-catalog` · version 4 |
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
| `sources` Sources (Name \| Source \| Place, one per line) | textarea | `"Jackson Town Square \| https://www.youtube.com/watch?v=1EiC9bvVGnk \| Jackson, Wyoming\nSee Jackson Hole \| https://www.youtube.com/@SeeJH/streams \| Jackson Hole, Wyoming\nEarthCam \| https://www.youtube.com/@EarthCam/streams \| EarthCam network\nShibuya \| search: shibuya scramble crossing live camera \| Tokyo, Japan\nTokyo streets \| search: tokyo street live camera \| Tokyo, Japan\nTimes Square \| search: times square live cam \| New York\nLas Vegas \| search: las vegas strip live cam \| Las Vegas\nStreet cams \| search: live street cam intersection traffic \|\nTown squares \| search: town square live webcam \|\nNYC DOT \| https://webcams.nyctmc.org/api/cameras \| New York City"` | search: <words> = YouTube live search; a channel's /streams tab; an open-data camera list (JSON); or one camera URL |
| `keywords` Keep channel streams whose title has | text | `"square, street, crossing, traffic, town, avenue, plaza, times, harbor, port, beach, boardwalk, downtown, intersection, shibuya, main"` | For channel tabs only; comma-separated; empty keeps all |
| `open_data_keywords` Keep open-data cameras whose name has | text | `"broadway, 5 ave, 6 ave, 7 ave, 8 ave, 42 st, 34 st, 14 st, canal st, bowery, houston st, delancey, union sq, times sq, flatbush, queens blvd"` | Busy streets of the city lists; empty keeps all |
| `max_per_channel` Most cameras per source | number | `6` |  |
| `parallel` Cameras checked at once | number | `8` |  |
| `preselect` Preselected cameras | number | `4` |  |

## Use it in EsaSim

In a workspace, open **Projects > Blocks > New block**, choose this kind of block, copy the ports and settings above and paste the code; or ask an AI assistant connected to EsaSim (MCP) to create it from this folder.
