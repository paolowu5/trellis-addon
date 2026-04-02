# Trellis 3D Generator — Blender Addon

A Blender addon that integrates with a local [Trellis](https://github.com/microsoft/TRELLIS) server to generate textured 3D GLB models from 2D images.

## Features

- **Single-image generation** — convert one photo into a textured 3D mesh
- **Multi-image generation** — use up to 3 views of the same object for improved accuracy
- **Two-stage diffusion pipeline** — Sparse Structure (SS) + Structured Latent (SLAT)
- **Real-time hardware monitor** — CPU, GPU, RAM, VRAM during generation
- **Automatic GLB import** — generated assets are imported directly into the active scene
- **Server management** — launch and monitor the local Trellis server from within Blender

## Requirements

| Requirement | Version |
|---|---|
| Blender | 3.6.0 or newer |
| Trellis server | running locally (default: `http://127.0.0.1:7860`) |
| NVIDIA GPU | recommended (VRAM ≥ 8 GB) |
| Python packages | auto-installed on first use: `gradio_client`, `psutil`, `pynvml` |

> The addon installs its Python dependencies automatically via `pip` on first run. An internet connection is required the first time.

## Installation

1. Download or clone this repository.
2. In Blender, go to **Edit → Preferences → Add-ons → Install**.
3. Select `trellis-addon.py` and click **Install Add-on**.
4. Enable the addon by ticking the checkbox next to **Trellis 3D Generator**.

## Configuration

1. Open the **Trellis** tab in the **View3D sidebar** (press `N`).
2. Expand the **Configuration** section.
3. Set the **Script** field to the `.bat` or `.py` file that launches your Trellis server.
4. Optionally adjust the **URL** (default: `http://127.0.0.1:7860/`).
5. Click **Start in Terminal** to launch the server. The status indicator turns **Online** when ready.

## Usage

### Single image

1. Click **Load Image** and select a PNG, JPG, or WEBP file.
2. Adjust generation settings (steps, guidance, texture size).
3. Click **Generate 3D**.

### Multi-image

1. Enable the **Multi-image** toggle.
2. Load a primary image, then add up to 3 extra views with **Add View**.
3. Choose the fusion algorithm: **Multidiffusion** (recommended) or **Stochastic**.
4. Click **Generate 3D**.

### Generation settings

| Setting | Default | Description |
|---|---|---|
| SS Steps | 12 | Diffusion steps for sparse structure (Stage 1) |
| SLAT Steps | 12 | Diffusion steps for fine detail (Stage 2) |
| SS Guidance | 7.5 | How faithfully Stage 1 follows the image |
| SLAT Guidance | 3.0 | How faithfully Stage 2 follows the image |
| Texture Size | 1024 | Baked texture resolution in pixels |
| Mesh Simplify | 0.95 | Polygon retention ratio (0.95 = keep 95%) |

## Project structure

```
trellis-addon.py      # Blender addon (single file)
docs/
  api-reference.md    # Trellis Gradio API endpoints
  schema.md           # Full JSON schema for API parameters
```

## License

This project is licensed under the **GNU General Public License v3.0**.  
See [LICENSE](LICENSE) for the full text.
