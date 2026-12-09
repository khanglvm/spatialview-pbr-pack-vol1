/**
 * Three.js drop-in PBR material & studio HDRI loader for
 * SpatialView PBR E-Commerce Material & Lighting Pack Vol 1.
 *
 * Compatible with Three.js r170+ (ACESFilmicToneMapping + MeshPhysicalMaterial).
 */

import * as THREE from 'three';
import { RGBELoader } from 'three/examples/jsm/loaders/RGBELoader.js';

/**
 * Load a SpatialView HDRI environment dome and return a PMREM envMap texture.
 * @param {THREE.WebGLRenderer} renderer
 * @param {string} hdrUrl Relative or absolute path to .hdr file
 */
export async function loadStudioHdri(renderer, hdrUrl) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();
  const rgbeLoader = new RGBELoader();
  const hdrTex = await rgbeLoader.loadAsync(hdrUrl);
  hdrTex.mapping = THREE.EquirectangularReflectionMapping;
  const envRT = pmrem.fromEquirectangular(hdrTex);
  hdrTex.dispose();
  pmrem.dispose();
  return envRT.texture;
}

/**
 * Build a calibrated MeshPhysicalMaterial from an entry in spatialview-materials.json.
 * @param {object} entry Material object from spatialview-materials.json
 * @param {object} [options]
 * @param {string} [options.basePath='./'] Prefix for map URLs
 * @param {boolean} [options.preferWebp=true] Load WebP maps for web storefronts
 * @param {number} [options.anisotropy=8] Max anisotropic filtering level
 */
export async function loadSpatialViewMaterial(entry, options = {}) {
  const { basePath = './', preferWebp = true, anisotropy = 8 } = options;
  const loader = new THREE.TextureLoader();

  const pick = (key) => {
    const rel = preferWebp && entry.maps[`${key}Webp`] ? entry.maps[`${key}Webp`] : entry.maps[key];
    return `${basePath}${rel}`;
  };

  const [albedo, normal, roughness, metallic, ao] = await Promise.all([
    loader.loadAsync(pick('albedo')),
    loader.loadAsync(pick('normal')),
    loader.loadAsync(pick('roughness')),
    loader.loadAsync(pick('metallic')),
    loader.loadAsync(pick('ao')),
  ]);

  const [rx, ry] = entry.tileRepeat || [1, 1];
  for (const tex of [albedo, normal, roughness, metallic, ao]) {
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(rx, ry);
    tex.anisotropy = anisotropy;
  }

  // Albedo is sRGB; normal, roughness, metallic, and ao stay linear.
  albedo.colorSpace = THREE.SRGBColorSpace;
  normal.colorSpace = THREE.NoColorSpace;
  roughness.colorSpace = THREE.NoColorSpace;
  metallic.colorSpace = THREE.NoColorSpace;
  ao.colorSpace = THREE.NoColorSpace;

  const mat = new THREE.MeshPhysicalMaterial({
    name: entry.name,
    map: albedo,
    normalMap: normal,
    normalScale: new THREE.Vector2(entry.normalScale ?? 1.0, entry.normalScale ?? 1.0),
    roughnessMap: roughness,
    roughness: entry.roughnessFactor ?? 1.0,
    metalnessMap: metallic,
    metalness: entry.metalnessFactor ?? 0.0,
    aoMap: ao,
    aoMapIntensity: 0.75,
  });

  if (entry.sheen && entry.sheen > 0) {
    mat.sheen = entry.sheen;
    mat.sheenRoughness = entry.sheenRoughness ?? 0.6;
    mat.sheenColor = new THREE.Color(entry.sheenColor || '#FFFFFF');
  }

  return mat;
}
