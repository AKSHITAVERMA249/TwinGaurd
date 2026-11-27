# TwinGuard Part-Map Schema (`transformer.partmap.json`)

`frontend/public/models/transformer.partmap.json` maps backend registry part IDs (`backend/assets/transformer.py`) to either:
1. **GLB mesh nodes** (`procedural: false`, `nodeName` set to an exact node name in `transformer.glb`), or
2. **Procedural / anchor / cloned parts** (`procedural: true`, `nodeName: null`) rendered in React Three Fiber relative to the main tank bounding box (or instancing an existing GLB node via `cloneOf`).

## Top-Level Fields
- `schemaVersion` (`string`): Schema version (`"1.2"`).
- `sourceCoordinates` (`string`): Coordinate basis documentation.
- `parts` (`PartEntry[]`): List of all asset parts.
- `anchorNotes` / `selectionNotes` (`string`): Integration notes.

## `PartEntry` Fields
| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | `string` | Yes | Stable part ID matching `backend/assets/transformer.py` (unless `decorative: true`) |
| `label` | `string` | Yes | Human-readable part label |
| `nodeName` | `string \| null` | Yes | Exact GLB node name, or `null` when `procedural: true` |
| `procedural` | `boolean` | Yes | `true` for procedural/anchor/cloned parts, `false` for GLB mesh parts |
| `cloneOf` | `string` | Optional | Existing GLB node name whose geometry/materials should be instanced for this procedural part |
| `decorative` | `boolean` | Optional | `true` if this GLB mesh is purely visual and intentionally absent from the backend registry |
| `monitored` | `boolean` | Optional | `false` for decorative parts that must not receive sensors or alerts (defaults to `true`) |
| `anchorSpace` | `string` | For procedural | `"tank_bbox_fraction"` for procedural parts |
| `anchor` | `[number, number, number]` | Yes | Node-local coords (mesh parts) or `[fx, fy, fz]` in `tank_bbox_fraction` |
| `sizeFraction` | `[number, number, number]` | Optional | `[sx, sy, sz]` size as fractions of tank bbox dimensions |
| `offsetFraction` | `[number, number, number]` | Optional | `[dfx, dfy, dfz]` offset relative to `cloneOf` as fractions of tank bbox dimensions |
| `worldOffset` | `[number, number, number]` | Optional | Reference world-space offset `[dx, dy, dz]` from `cloneOf` |
| `worldAnchor` | `[number, number, number]` | Optional | Reference world-space center `[x, y, z]` |
| `signalKey` | `string \| null` | Yes | Reserved for explicit signal override (`null` uses registry `part_id`) |

## `tank_bbox_fraction` Anchor Space
Given the `tank` node's world-space axis-aligned bounding box `min = (x0, y0, z0)` and `max = (x1, y1, z1)` with `size = (x1 - x0, y1 - y0, z1 - z0)`:
```ts
worldPos = [
  x0 + fx * size.x,
  y0 + fy * size.y,
  z0 + fz * size.z,
];
worldSize = [
  sx * size.x,
  sy * size.y,
  sz * size.z,
];
```

## Examples

### Procedural Clone (`cloneOf`)
```json
{
  "id": "bushing_hv_3",
  "label": "HV Bushing Phase C",
  "nodeName": null,
  "procedural": true,
  "cloneOf": "bushing_06",
  "anchorSpace": "tank_bbox_fraction",
  "anchor": [0.7054, 0.7909, 0.2601],
  "offsetFraction": [0.1583, 0.0, 0.0],
  "worldOffset": [0.1568, 0.0, 0.0],
  "worldAnchor": [0.1692, 0.9378, -0.1199],
  "signalKey": null
}
```

### Decorative Mesh (`decorative` / `monitored: false`)
```json
{
  "id": "bushing_lv_neutral",
  "label": "LV Neutral Bushing",
  "nodeName": "bushing_04",
  "procedural": false,
  "decorative": true,
  "monitored": false,
  "anchor": [18.1, 94.5, 13.55],
  "signalKey": null
}
```
