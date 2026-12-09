import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RGBELoader } from 'three/examples/jsm/loaders/RGBELoader.js';

const MATERIALS = [
  {
    id: '01-boucle-cream',
    name: 'Boucle Cream',
    category: 'Fabric',
    tileRepeat: [4, 2],
    normalScale: 1.0,
    metalness: 0.0,
    sheen: 0.35,
    sheenColor: '#f4efe6',
    desc: 'Woven off-white upholstery boucle with looped yarn depth.',
  },
  {
    id: '02-warm-walnut',
    name: 'Warm Walnut',
    category: 'Wood',
    tileRepeat: [3, 1.5],
    normalScale: 0.85,
    metalness: 0.0,
    sheen: 0.0,
    desc: 'Straight-grain mid-century American walnut with satin oil pores.',
  },
  {
    id: '03-natural-oak',
    name: 'Natural Oak',
    category: 'Wood',
    tileRepeat: [3, 1.5],
    normalScale: 0.85,
    metalness: 0.0,
    sheen: 0.0,
    desc: 'Light Scandinavian brushed white oak with fine medullary rays.',
  },
  {
    id: '04-honed-travertine',
    name: 'Honed Travertine',
    category: 'Stone',
    tileRepeat: [3, 1.5],
    normalScale: 1.0,
    metalness: 0.0,
    sheen: 0.0,
    desc: 'Matte architectural limestone with sedimentary strata and pores.',
  },
  {
    id: '05-slate-charcoal-linen',
    name: 'Slate Charcoal Linen',
    category: 'Fabric',
    tileRepeat: [4, 2],
    normalScale: 0.95,
    metalness: 0.0,
    sheen: 0.25,
    sheenColor: '#5a6270',
    desc: 'Fine-weave dark upholstery linen with subtle yarn slub.',
  },
  {
    id: '06-brushed-champagne-brass',
    name: 'Brushed Champagne Brass',
    category: 'Metal',
    tileRepeat: [3, 1.5],
    normalScale: 0.75,
    metalness: 1.0,
    sheen: 0.0,
    desc: 'Anisotropic satin architectural brass calibrated for ACES Filmic.',
  },
  {
    id: '07-matte-ceramic-sand',
    name: 'Matte Ceramic Sand',
    category: 'Ceramic',
    tileRepeat: [3, 1.5],
    normalScale: 0.85,
    metalness: 0.0,
    sheen: 0.0,
    desc: 'Speckled stoneware glaze with subtle wheel-turned texture.',
  },
  {
    id: '08-forest-velvet',
    name: 'Forest Velvet',
    category: 'Fabric',
    tileRepeat: [3.6, 1.8],
    normalScale: 0.9,
    metalness: 0.0,
    sheen: 0.65,
    sheenColor: '#3c7d63',
    desc: 'Deep emerald upholstery velvet with directional brushed pile.',
  },
];

const HDRI_FILES = {
  'studio-softbox-neutral': './hdri/studio-softbox-neutral.hdr',
  'studio-warm-gallery': './hdri/studio-warm-gallery.hdr',
};

const stageEl = document.getElementById('orb-stage');
const posterEl = document.getElementById('stage-poster');
const canvasEl = document.getElementById('orb-canvas');
const nameEl = document.getElementById('active-material-name');
const metaEl = document.getElementById('active-material-meta');
const swatchBarEl = document.getElementById('swatch-bar');
const materialGridEl = document.getElementById('material-grid');
const hdriButtons = Array.from(document.querySelectorAll('.hdri-btn'));

let activeMatId = MATERIALS[0].id;
let activeHdriId = 'studio-softbox-neutral';

const materialCache = new Map();
const envCache = new Map();

function bindStaticControls() {
  for (const sw of swatchBarEl.querySelectorAll('.swatch-btn')) {
    sw.addEventListener('click', () => selectMaterial(sw.dataset.matId));
  }
  for (const card of materialGridEl.querySelectorAll('.material-card')) {
    card.addEventListener('click', () => {
      selectMaterial(card.dataset.matId);
      stageEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  }
}

function syncUiSelection(mat) {
  nameEl.textContent = mat.name;
  metaEl.textContent = `${mat.category} | 2048px | Tileable`;
  posterEl.src = `./previews/${mat.id}.webp`;
  posterEl.alt = `${mat.name} material rendered on studio shader orb`;

  for (const el of swatchBarEl.querySelectorAll('.swatch-btn')) {
    const isAct = el.dataset.matId === mat.id;
    el.classList.toggle('is-active', isAct);
    el.setAttribute('aria-checked', String(isAct));
  }
  for (const el of materialGridEl.querySelectorAll('.material-card')) {
    el.classList.toggle('is-active', el.dataset.matId === mat.id);
  }
}

// WebGL Three.js Material-Orb Engine
let renderer;
let scene;
let camera;
let controls;
let orbMesh;
let texLoader;
let pmrem;

function initWebGL() {
  try {
    renderer = new THREE.WebGLRenderer({
      canvas: canvasEl,
      antialias: true,
      alpha: false,
      powerPreference: 'high-performance',
    });
  } catch {
    return false;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  scene = new THREE.Scene();
  scene.background = new THREE.Color('#10141d');

  camera = new THREE.PerspectiveCamera(32, 4 / 3, 0.1, 30);
  camera.position.set(0, 0.56, 3.85);

  controls = new OrbitControls(camera, canvasEl);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.enablePan = false;
  controls.minDistance = 2.1;
  controls.maxDistance = 4.6;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.9;
  controls.target.set(0, 0.06, 0);

  const orbGeo = new THREE.SphereGeometry(0.92, 96, 64);
  orbGeo.setAttribute('uv2', new THREE.BufferAttribute(orbGeo.attributes.uv.array, 2));
  orbMesh = new THREE.Mesh(
    orbGeo,
    new THREE.MeshPhysicalMaterial({ color: '#e6ddd0', roughness: 0.85, metalness: 0.0 })
  );
  orbMesh.position.y = 0.08;
  scene.add(orbMesh);

  // Machined dark anodized base ring matching Cycles renders
  const standGeo = new THREE.CylinderGeometry(0.52, 0.56, 0.1, 72);
  const standMat = new THREE.MeshStandardMaterial({
    color: '#171c26',
    metalness: 0.82,
    roughness: 0.36,
  });
  const stand = new THREE.Mesh(standGeo, standMat);
  stand.position.y = -0.84;
  scene.add(stand);

  // Subtle fill light to guarantee clear reading even before HDRI resolves
  const key = new THREE.DirectionalLight('#fff8ef', 0.45);
  key.position.set(-2.5, 3.2, 2.4);
  scene.add(key);

  texLoader = new THREE.TextureLoader();
  pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();

  const resize = () => {
    const rect = stageEl.getBoundingClientRect();
    const w = Math.max(1, Math.round(rect.width));
    const h = Math.max(1, Math.round(rect.height));
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
  };

  resize();
  new ResizeObserver(resize).observe(stageEl);

  const animate = () => {
    requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
  };
  animate();
  return true;
}

async function applyHdri(hdriId) {
  activeHdriId = hdriId;
  for (const btn of hdriButtons) {
    const isAct = btn.dataset.hdri === hdriId;
    btn.classList.toggle('is-active', isAct);
    btn.setAttribute('aria-pressed', String(isAct));
  }
  if (!scene || !pmrem) return;

  if (envCache.has(hdriId)) {
    scene.environment = envCache.get(hdriId);
    return;
  }

  const loader = new RGBELoader();
  const hdrTex = await loader.loadAsync(HDRI_FILES[hdriId]);
  hdrTex.mapping = THREE.EquirectangularReflectionMapping;
  const envTex = pmrem.fromEquirectangular(hdrTex).texture;
  hdrTex.dispose();
  envCache.set(hdriId, envTex);

  if (activeHdriId === hdriId) {
    scene.environment = envTex;
  }
}

async function loadMaterialThree(entry) {
  if (materialCache.has(entry.id)) {
    return materialCache.get(entry.id);
  }
  const base = `./textures/${entry.id}`;
  const [albedo, normal, roughness, metallic, ao] = await Promise.all([
    texLoader.loadAsync(`${base}/albedo.webp`),
    texLoader.loadAsync(`${base}/normal.webp`),
    texLoader.loadAsync(`${base}/roughness.webp`),
    texLoader.loadAsync(`${base}/metallic.webp`),
    texLoader.loadAsync(`${base}/ao.webp`),
  ]);

  const maxAniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  for (const tex of [albedo, normal, roughness, metallic, ao]) {
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(entry.tileRepeat[0], entry.tileRepeat[1]);
    tex.anisotropy = maxAniso;
  }

  albedo.colorSpace = THREE.SRGBColorSpace;
  normal.colorSpace = THREE.NoColorSpace;
  roughness.colorSpace = THREE.NoColorSpace;
  metallic.colorSpace = THREE.NoColorSpace;
  ao.colorSpace = THREE.NoColorSpace;

  const mat = new THREE.MeshPhysicalMaterial({
    map: albedo,
    normalMap: normal,
    normalScale: new THREE.Vector2(entry.normalScale, entry.normalScale),
    roughnessMap: roughness,
    roughness: 1.0,
    metalnessMap: metallic,
    metalness: entry.metalness,
    aoMap: ao,
    aoMapIntensity: 0.72,
  });

  if (entry.sheen > 0) {
    mat.sheen = entry.sheen;
    mat.sheenRoughness = 0.58;
    mat.sheenColor = new THREE.Color(entry.sheenColor || '#ffffff');
  }

  materialCache.set(entry.id, mat);
  return mat;
}

async function selectMaterial(id) {
  const entry = MATERIALS.find((m) => m.id === id);
  if (!entry) return;
  activeMatId = entry.id;
  syncUiSelection(entry);

  if (!orbMesh) return;
  const mat = await loadMaterialThree(entry);
  if (activeMatId === entry.id) {
    orbMesh.material = mat;
    stageEl.classList.add('is-live');
  }
}

for (const btn of hdriButtons) {
  btn.addEventListener('click', () => {
    applyHdri(btn.dataset.hdri).catch(() => {});
  });
}

bindStaticControls();
const ok = initWebGL();
if (ok) {
  Promise.all([applyHdri(activeHdriId), selectMaterial(activeMatId)]).catch(() => {});
}
