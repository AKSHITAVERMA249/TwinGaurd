# Credits & Attribution

This work is based on "Power Transformer"
(https://sketchfab.com/3d-models/power-transformer-74fcc717921c47f786f1847108ba11a2)
by YodhaGameStudio (https://sketchfab.com/YodhaGameStudio) licensed
under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/).

## Mapping & Geometry Notes
- **Bushing assumption**: Taller bushings (`bushing_05`, `bushing_06`, height `0.1347`, `948` tris) are mapped as HV (`bushing_hv_1`, `bushing_hv_2`); the three medium bushings (`bushing_01..03`, height `0.1118`, `924` tris) are mapped as LV (`bushing_lv_1..3`).
- **Procedural HV clone**: `bushing_hv_3` is a procedural instance (`cloneOf: "bushing_06"`) offset along the HV row axis inside the tank footprint.
- **Decorative neutral**: `bushing_04` is mapped as `bushing_lv_neutral` with `decorative: true` and `monitored: false` (visual-only, no backend sensors).
