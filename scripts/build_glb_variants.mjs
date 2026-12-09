#!/usr/bin/env node
/**
 * Build 01-material-orb-sample.glb with KHR_materials_variants across all 8 PBR materials
 * and validate it against Khronos gltf-validator (0 errors, 0 warnings).
 */

import fs from 'node:fs/promises';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { NodeIO } from '@gltf-transform/core';
import { KHRMaterialsVariants, KHRTextureTransform } from '@gltf-transform/extensions';
import validator from 'gltf-validator';

const ROOT = '/Volumes/Data/projects/personal/spatialview-pbr-pack-vol1';
const BASE_GLB = path.join(ROOT, 'proof', 'orb-base.glb');
const OUT_GLB = path.join(ROOT, '01-material-orb-sample.glb');
const MANIFEST_PATH = path.join(ROOT, 'spatialview-materials.json');
const TMP_TEX_DIR = path.join(ROOT, 'proof', 'glb-tex-512');

async function prepare512PackedTextures(manifest) {
  await fs.mkdir(TMP_TEX_DIR, { recursive: true });
  // Use Python Pillow via uv to create crisp 512x512 sRGB albedo, OpenGL normal, and ORM (R=AO, G=Roughness, B=Metallic) PNGs
  const pyScript = `
import json, pathlib
from PIL import Image

root = pathlib.Path("${ROOT}")
out_dir = pathlib.Path("${TMP_TEX_DIR}")
manifest = json.loads((root / "spatialview-materials.json").read_text())

for mat in manifest["materials"]:
    slug = mat["id"]
    mdir = root / "materials" / slug
    odir = out_dir / slug
    odir.mkdir(parents=True, exist_ok=True)

    albedo = Image.open(mdir / "albedo.png").convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
    albedo.save(odir / "albedo.jpg", quality=88, optimize=True)

    normal = Image.open(mdir / "normal.png").convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
    normal.save(odir / "normal.png", optimize=True, compress_level=9)

    ao = Image.open(mdir / "ao.png").convert("L").resize((512, 512), Image.Resampling.LANCZOS)
    rough = Image.open(mdir / "roughness.png").convert("L").resize((512, 512), Image.Resampling.LANCZOS)
    metal = Image.open(mdir / "metallic.png").convert("L").resize((512, 512), Image.Resampling.LANCZOS)
    orm = Image.merge("RGB", (ao, rough, metal))
    orm.save(odir / "orm.png", optimize=True, compress_level=9)
print("Prepared 512px GLB textures for 8 materials")
`;
  execFileSync('uv', ['run', '--with', 'pillow', 'python3', '-c', pyScript], { stdio: 'inherit' });
}

async function main() {
  const manifest = JSON.parse(await fs.readFile(MANIFEST_PATH, 'utf8'));
  await prepare512PackedTextures(manifest);

  const io = new NodeIO().registerExtensions([KHRMaterialsVariants, KHRTextureTransform]);
  const doc = await io.read(BASE_GLB);

  const variantsExt = doc.createExtension(KHRMaterialsVariants);
  const transformExt = doc.createExtension(KHRTextureTransform);

  // Locate the MaterialOrb mesh and OrbStand mesh
  const meshes = doc.getRoot().listMeshes();
  const orbMesh = meshes.find((m) => m.getName().toLowerCase().includes('orb') && !m.getName().toLowerCase().includes('stand')) || meshes[0];
  const standMesh = meshes.find((m) => m.getName().toLowerCase().includes('stand'));

  // Remove placeholder materials from Blender export cleanly
  const oldMaterials = [...doc.getRoot().listMaterials()];

  // Clean anodized stand material
  const standMat = doc.createMaterial('AnodizedStudioStand')
    .setBaseColorFactor([0.055, 0.062, 0.078, 1.0])
    .setMetallicFactor(0.85)
    .setRoughnessFactor(0.38);

  if (standMesh) {
    for (const prim of standMesh.listPrimitives()) {
      prim.setMaterial(standMat);
    }
  }

  // Create mapping list for MaterialOrb primitive(s)
  const mappingList = variantsExt.createMappingList();

  let defaultMat = null;

  for (const entry of manifest.materials) {
    const tdir = path.join(TMP_TEX_DIR, entry.id);
    const [albedoBuf, normalBuf, ormBuf] = await Promise.all([
      fs.readFile(path.join(tdir, 'albedo.jpg')),
      fs.readFile(path.join(tdir, 'normal.png')),
      fs.readFile(path.join(tdir, 'orm.png')),
    ]);

    const albedoTex = doc.createTexture(`${entry.id}_albedo`)
      .setImage(new Uint8Array(albedoBuf))
      .setMimeType('image/jpeg');

    const normalTex = doc.createTexture(`${entry.id}_normal`)
      .setImage(new Uint8Array(normalBuf))
      .setMimeType('image/png');

    const ormTex = doc.createTexture(`${entry.id}_orm`)
      .setImage(new Uint8Array(ormBuf))
      .setMimeType('image/png');

    const [rx, ry] = entry.tileRepeat || [1.5, 1.5];

    const mat = doc.createMaterial(entry.name)
      .setBaseColorTexture(albedoTex)
      .setNormalTexture(normalTex)
      .setNormalScale(entry.normalScale ?? 1.0)
      .setMetallicRoughnessTexture(ormTex)
      .setOcclusionTexture(ormTex)
      .setOcclusionStrength(0.65)
      .setMetallicFactor(entry.metalnessFactor ?? 0.0)
      .setRoughnessFactor(entry.roughnessFactor ?? 1.0);

    // Apply uniform UV repeat via KHR_texture_transform on all 4 slots
    for (const info of [
      mat.getBaseColorTextureInfo(),
      mat.getNormalTextureInfo(),
      mat.getMetallicRoughnessTextureInfo(),
      mat.getOcclusionTextureInfo(),
    ]) {
      if (info) {
        info.setExtension(
          'KHR_texture_transform',
          transformExt.createTransform().setScale([rx * 2.0, ry])
        );
      }
    }

    const variant = variantsExt.createVariant(entry.name);
    const mapping = variantsExt.createMapping().addVariant(variant).setMaterial(mat);
    mappingList.addMapping(mapping);

    if (!defaultMat) defaultMat = mat;
  }

  for (const prim of orbMesh.listPrimitives()) {
    prim.setMaterial(defaultMat);
    prim.setExtension('KHR_materials_variants', mappingList);
  }

  // Clean up unused placeholder materials
  for (const m of oldMaterials) {
    if (m.listParents().length <= 1) {
      m.dispose();
    }
  }

  // Set clean glTF asset metadata
  doc.getRoot().getAsset().copyright = 'Copyright (c) 2026 Khangle Studio (store.khangle.dev)';
  doc.getRoot().getAsset().generator = 'SpatialView PBR Pipeline v1.0 (@gltf-transform/core 4.5.1)';

  await io.write(OUT_GLB, doc);
  const stat = await fs.stat(OUT_GLB);
  console.log(`Wrote ${OUT_GLB} (${(stat.size / (1024 * 1024)).toFixed(2)} MB)`);

  // Validate with official Khronos gltf-validator
  const glbBytes = await fs.readFile(OUT_GLB);
  const report = await validator.validateBytes(new Uint8Array(glbBytes), {
    maxIssues: 100,
    ignoredIssues: [],
  });

  const { numErrors, numWarnings, numInfos, numHints } = report.issues;
  console.log(`Khronos gltf-validator: errors=${numErrors}, warnings=${numWarnings}, infos=${numInfos}, hints=${numHints}`);
  await fs.writeFile(
    path.join(ROOT, 'proof', 'gltf-validator-report.json'),
    JSON.stringify(report, null, 2)
  );

  if (numErrors > 0 || numWarnings > 0) {
    console.error('Validation issues:', JSON.stringify(report.issues.messages, null, 2));
    process.exit(1);
  }

  // Also copy validated GLB into showcase/public for web demo inspection if desired
  await fs.mkdir(path.join(ROOT, 'showcase', 'public', 'models'), { recursive: true });
  await fs.copyFile(OUT_GLB, path.join(ROOT, 'showcase', 'public', 'models', '01-material-orb-sample.glb'));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
