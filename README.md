# SpatialView PBR E-Commerce Material & Lighting Pack Vol 1

Eight tileable 2K (2048x2048 px) PBR material sets, two lightweight studio HDRI domes, a Khronos-validated sample GLB shader orb with `KHR_materials_variants`, and drop-in configuration files for Three.js, `@google/model-viewer`, SpatialView 3D & AR for WooCommerce, Blender 5.2 LTS, Unity, Unreal Engine, and Apple AR Quick Look (`UsdPreviewSurface`).

Live interactive WebGL material viewer and free MIT 1K sample:
https://khanglvm.github.io/spatialview-pbr-pack-vol1/

Watch 50s launch film (YouTube):
https://youtu.be/iVsPyiZrG4s

Commercial pack direct checkout ($39 one-time commercial license):
https://whop.com/checkout/plan_gZV6lM8LSAUQT

Studio catalog:
https://store.khangle.dev

## Included deliverables

| Deliverable | Details | Verified count / size |
| --- | --- | --- |
| 2K PBR material sets | 8 folders under `materials/`, each with 2048x2048 px PNG + WebP maps (`albedo`, `normal`, `roughness`, `metallic`, `ao`) and a 1024x1024 px Cycles `preview.webp` | 88 files (75 MB uncompressed) |
| Studio HDRI lighting domes | 1024x512 px RLE-compressed equirectangular Radiance `.hdr` domes under `hdri/` | `studio-softbox-neutral.hdr` (72.1 KB), `studio-warm-gallery.hdr` (80.6 KB) |
| Sample shader orb GLB | `01-material-orb-sample.glb` with `KHR_materials_variants` across all 8 materials | 4.76 MB (`gltf-validator`: 0 errors, 0 warnings) |
| Drop-in manifest & loader | `spatialview-materials.json` and `examples/threejs-loader.js` | 2 files |
| License & documentation | `LICENSE-COMMERCIAL.txt` and `README.md` | 2 files |

## Material catalog

1. `01-boucle-cream` (Fabric): Woven off-white upholstery boucle with looped yarn depth.
2. `02-warm-walnut` (Wood): Straight-grain mid-century American walnut with satin oil pores.
3. `03-natural-oak` (Wood): Light Scandinavian brushed white oak with fine medullary rays.
4. `04-honed-travertine` (Stone): Matte architectural limestone with horizontal strata and natural pores.
5. `05-slate-charcoal-linen` (Fabric): Fine-weave dark upholstery linen with subtle yarn slub.
6. `06-brushed-champagne-brass` (Metal): Anisotropic satin architectural brass calibrated for ACES Filmic.
7. `07-matte-ceramic-sand` (Ceramic): Speckled stoneware glaze with subtle wheel-turned texture.
8. `08-forest-velvet` (Fabric): Deep emerald upholstery velvet with directional brushed pile.

## Calibration and texture conventions

- Workflow: Metallic-Roughness PBR calibrated for Three.js `ACESFilmicToneMapping` and Apple AR Quick Look `UsdPreviewSurface`.
- Normal maps: OpenGL tangent-space (`+Y` up). If importing into DirectX engines that expect `-Y`, invert the green channel in your material importer.
- Color spaces: load `albedo` as `sRGB`; load `normal`, `roughness`, `metallic`, and `ao` as `Linear` (`Non-Color`).
- Tileability: all 8 texture sets are generated on a periodic toroidal domain and verified on 2x2 tiled wraps with zero seam discontinuities.

## Quick start in Three.js

1. Copy `materials/`, `hdri/`, `spatialview-materials.json`, and `examples/threejs-loader.js` into your public assets directory.
2. Enable `ACESFilmicToneMapping` on your `THREE.WebGLRenderer`.
3. Load one studio HDRI dome and any material entry from the manifest:

```js
import * as THREE from 'three';
import manifest from './spatialview-materials.json';
import { loadStudioHdri, loadSpatialViewMaterial } from './examples/threejs-loader.js';

renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

scene.environment = await loadStudioHdri(renderer, './hdri/studio-softbox-neutral.hdr');
const material = await loadSpatialViewMaterial(manifest.materials[0], {
  basePath: './',
  preferWebp: true,
});
mesh.material = material;
```

## Quick start in Blender 5.2 LTS

1. Add an `Environment Texture` node in the World shader and open `hdri/studio-softbox-neutral.hdr` or `hdri/studio-warm-gallery.hdr`.
2. In your `Principled BSDF` material, connect `albedo.png` (`sRGB`) to `Base Color`, `roughness.png` (`Non-Color`) to `Roughness`, `metallic.png` (`Non-Color`) to `Metallic`, and `normal.png` (`Non-Color`) through a `Normal Map` node to `Normal`.
3. Optional: multiply `ao.png` (`Non-Color`) with `albedo.png` at factor `0.4` to deepen fabric and travertine cavities.

## License

- Commercial pack (`dist/spatialview-pbr-materials-vol1.zip`): governed by `LICENSE-COMMERCIAL.txt`. Covers unlimited personal and client commercial projects (storefronts, configurators, mobile AR, games, renders, and videos). Raw redistribution or resale as a standalone texture library is prohibited.
- Public 1K sample (`01-boucle-cream` on the showcase page): licensed under the MIT License (`LICENSE-MIT.txt`).
