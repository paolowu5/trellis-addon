# Trellis Server — API Reference

The Trellis server exposes a Gradio HTTP API at `http://127.0.0.1:7860/` (configurable).  
All endpoints are called via `gradio_client`. Install it with:

```
pip install gradio_client
```

---

## Endpoints used by this addon

### `/start_session`

Initializes a new generation session on the server. Must be called before any other endpoint.

```python
client.predict(api_name="/start_session")
```

- Parameters: none
- Returns: none

---

### `/preprocess_image_1`

Preprocesses a single image (background removal, resize).

```python
from gradio_client import Client, handle_file

result = client.predict(
    image=handle_file("/path/to/image.png"),
    api_name="/preprocess_image_1"
)
# result: filepath (preprocessed image)
```

| Parameter | Type | Required | Description |
|---|---|---|---|
| `image` | filepath | yes | Input image |

---

### `/preprocess_images`

Preprocesses a gallery of images for multi-view mode.

```python
result = client.predict(
    images=[{"image": handle_file("/path/img.png")}],
    api_name="/preprocess_images"
)
# result: List[Dict(image: filepath, caption: str | None)]
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `images` | list of dicts | `[]` | List of `{image: filepath}` objects |

---

### `/get_seed`

Returns a seed value, optionally randomized.

```python
seed = client.predict(
    randomize_seed=True,
    seed=0,
    api_name="/get_seed"
)
# result: float
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `randomize_seed` | bool | `True` | Generate a random seed |
| `seed` | float | `0` | Manual seed (ignored if randomize is True) |

---

### `/image_to_3d`

Runs the two-stage diffusion pipeline (SS + SLAT) and generates the 3D asset.

```python
client.predict(
    image=handle_file("/path/preprocessed.png"),
    multiimages=[],           # or list of extra views
    seed=42.0,
    ss_guidance_strength=7.5,
    ss_sampling_steps=12,
    slat_guidance_strength=3.0,
    slat_sampling_steps=12,
    multiimage_algo="multidiffusion",
    api_name="/image_to_3d"
)
```

| Parameter | Type | Default | Range | Description |
|---|---|---|---|---|
| `image` | filepath | required | — | Preprocessed primary image |
| `multiimages` | list | `[]` | — | Extra views for multi-image mode |
| `seed` | float | `0` | 0–2147483647 | Generation seed |
| `ss_guidance_strength` | float | `7.5` | 0.0–10.0 | Stage 1 guidance strength |
| `ss_sampling_steps` | float | `12` | 1–50 | Stage 1 diffusion steps |
| `slat_guidance_strength` | float | `3.0` | 0.0–10.0 | Stage 2 guidance strength |
| `slat_sampling_steps` | float | `12` | 1–50 | Stage 2 diffusion steps |
| `multiimage_algo` | string | `"stochastic"` | `stochastic`, `multidiffusion` | Multi-view fusion method |

Returns: `Dict(video: filepath, subtitles: filepath | None)`

---

### `/extract_glb`

Extracts the generated 3D asset as a GLB file.

```python
result = client.predict(
    mesh_simplify=0.95,
    texture_size=1024,
    api_name="/extract_glb"
)
glb_path = result[1]  # index 1 is the download path
```

| Parameter | Type | Default | Range | Description |
|---|---|---|---|---|
| `mesh_simplify` | float | `0.95` | 0.9–0.98 | Polygon retention ratio |
| `texture_size` | float | `1024` | 512–2048 | Baked texture resolution |

Returns: tuple `(Litmodel3d filepath, download filepath)`

---

## Other endpoints

| Endpoint | Description |
|---|---|
| `/extract_gaussian` | Extracts a Gaussian splat representation instead of a mesh |
| `/lambda` – `/lambda_6` | Internal Gradio event handlers, not used by this addon |
