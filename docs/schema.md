# Trellis Server — JSON Schema Reference

Full parameter schema for the Trellis Gradio API endpoints.

---

## FileData object

Used as input/output for all image and file parameters.

```json
{
  "path": "string",         // required — server file path
  "url": "string | null",   // normalized URL
  "size": "integer | null", // file size in bytes
  "orig_name": "string | null",
  "mime_type": "string | null",
  "is_stream": false,
  "meta": { "_type": "gradio.FileData" }
}
```

---

## GalleryImage object

Used in multi-image endpoints.

```json
{
  "image": { /* FileData */ },
  "caption": "string | null"
}
```

---

## Endpoint schemas

### `/preprocess_image_1`

**Input**

| Field | Type | Required |
|---|---|---|
| `image` | FileData | yes |

**Output**

| Field | Type |
|---|---|
| `image` | FileData |

---

### `/preprocess_images`

**Input**

| Field | Type | Default |
|---|---|---|
| `images` | `GalleryImage[]` | `[]` |

**Output**

| Field | Type |
|---|---|
| `images` | `GalleryImage[]` |

---

### `/get_seed`

**Input**

| Field | Type | Default | Constraints |
|---|---|---|---|
| `randomize_seed` | bool | `true` | — |
| `seed` | float | `0` | 0 – 2147483647 |

**Output**

| Field | Type | Constraints |
|---|---|---|
| `seed` | float | 0 – 2147483647 |

---

### `/image_to_3d`

**Input**

| Field | Type | Default | Constraints |
|---|---|---|---|
| `image` | FileData | required | — |
| `multiimages` | `GalleryImage[]` | `[]` | — |
| `seed` | float | `0` | 0 – 2147483647 |
| `ss_guidance_strength` | float | `7.5` | 0.0 – 10.0 |
| `ss_sampling_steps` | float | `12` | 1 – 50 |
| `slat_guidance_strength` | float | `3.0` | 0.0 – 10.0 |
| `slat_sampling_steps` | float | `12` | 1 – 50 |
| `multiimage_algo` | string | `"stochastic"` | `stochastic` \| `multidiffusion` |

**Output**

```json
{
  "video": { /* FileData */ },
  "subtitles": "FileData | null"
}
```

---

### `/extract_glb`

**Input**

| Field | Type | Default | Constraints |
|---|---|---|---|
| `mesh_simplify` | float | `0.95` | 0.9 – 0.98 |
| `texture_size` | float | `1024` | 512 – 2048 |

**Output** — tuple of 2 elements

| Index | Component | Type |
|---|---|---|
| `[0]` | Litmodel3d viewer | FileData |
| `[1]` | Download GLB button | FileData |

---

### `/extract_gaussian`

**Input:** none

**Output** — tuple of 2 elements

| Index | Component | Type |
|---|---|---|
| `[0]` | Litmodel3d viewer | FileData |
| `[1]` | Download Gaussian button | FileData |
