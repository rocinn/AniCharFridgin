import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { mergeVertices, toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

const FRONT_Z = 3.9;
let BASE_PEAK_RISE = 1.23;
let PARTS = [];
let MODEL_META = null;

const params = new URLSearchParams(location.search);
if (params.get('capture') || params.get('clean')) document.body.classList.add('capture-mode');

// 版本切换在顶层直接代理绑定：pointer-events 已开启，加载未完成时也能点击
document.addEventListener('click', (e) => {
  const btn = e.target.closest('#ver-old, #ver-new');
  if (!btn) return;
  e.preventDefault();
  const wantOld = btn.id === 'ver-old';
  const isOld = params.get('v') === 'old' || location.hash === '#old';
  if (wantOld === isOld) return;
  if (wantOld) location.hash = 'old';
  else location.hash = '';
  location.reload();
});

const host = document.getElementById('canvas-host');
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(host.clientWidth, host.clientHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.localClippingEnabled = true;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
host.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.72;

const camera = new THREE.PerspectiveCamera(36, host.clientWidth / host.clientHeight, 0.2, 500);
camera.up.set(0, 1, 0);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 28;
controls.maxDistance = 230;
controls.target.set(0, -0.5, 2.2);

scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa7bd, 1.4));
const keyLight = new THREE.DirectionalLight(0xffffff, 2.6);
keyLight.position.set(32, 46, 85);
keyLight.castShadow = true;
keyLight.shadow.mapSize.set(2048, 2048);
keyLight.shadow.camera.left = -32;
keyLight.shadow.camera.right = 32;
keyLight.shadow.camera.top = 32;
keyLight.shadow.camera.bottom = -32;
keyLight.shadow.camera.near = 10;
keyLight.shadow.camera.far = 180;
keyLight.shadow.bias = -0.0004;
scene.add(keyLight);
const rimLight = new THREE.DirectionalLight(0xdce8ff, 1.35);
rimLight.position.set(-45, -28, 55);
scene.add(rimLight);
const underLight = new THREE.DirectionalLight(0xf4f7ff, 1.8);
underLight.position.set(-18, -22, -70);
scene.add(underLight);

const modelRoot = new THREE.Group();
scene.add(modelRoot);

// 磁铁示意（位于原版自锁孔落座位置 z=0.25~1.65）
const magnetGeo = new THREE.CylinderGeometry(4.88, 4.88, 1.4, 96);
magnetGeo.rotateX(Math.PI / 2);
const magnetMat = new THREE.MeshStandardMaterial({ color: 0x8f98a6, metalness: 0.85, roughness: 0.22 });
const magnetMesh = new THREE.Mesh(magnetGeo, magnetMat);
magnetMesh.position.z = 0.95;
magnetMesh.visible = false;
modelRoot.add(magnetMesh);

// 背面朝上翻转仅由视角完成，模型保持 z=0 背面贴床坐标
const partMeshes = [];
const allMaterials = [];
let singleMesh = null;
let mode = 'color';
let reliefScale = 1.0;
const trackedGeometries = [];

function makePreparedGeometry(raw) {
  const geo = prepareGeometry(raw);
  geo.userData.originalPositions = Float32Array.from(geo.attributes.position.array);
  trackedGeometries.push(geo);
  return geo;
}

const loader = new STLLoader();
function loadStl(url) {
  return new Promise((resolve, reject) => loader.load(url, resolve, undefined, reject));
}

function prepareGeometry(raw) {
  if (raw.attributes.position.count === 0) return raw;
  const indexed = mergeVertices(raw, 1e-4);
  const smooth = toCreasedNormals(indexed, Math.PI * 0.27);
  smooth.computeBoundingSphere();
  return smooth;
}

function makeMaterial(spec) {
  const mat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(spec.color),
    metalness: spec.metalness ?? 0.15,
    roughness: spec.roughness ?? 0.38,
    emissive: new THREE.Color(spec.emissive || '#000000'),
    emissiveIntensity: spec.emissive ? 0.22 : 0,
    side: THREE.DoubleSide,
  });
  allMaterials.push(mat);
  return mat;
}

function updateReliefGeometry(geometry, scale) {
  const pos = geometry.attributes.position;
  const src = geometry.userData.originalPositions;
  for (let i = 0; i < pos.count; i++) {
    const z0 = src[i * 3 + 2];
    pos.array[i * 3 + 2] = z0 > FRONT_Z + 0.0005 ? FRONT_Z + (z0 - FRONT_Z) * scale : z0;
  }
  pos.needsUpdate = true;
  geometry.computeVertexNormals();
}

function updateMetrics() {
  const rise = BASE_PEAK_RISE * reliefScale;
  const total = FRONT_Z + rise;
  document.getElementById('relief-scale').value = String(reliefScale);
  document.getElementById('scale-tag').textContent = `${reliefScale.toFixed(2)}×`;
  document.getElementById('rise-value').textContent = `${rise.toFixed(2)} mm`;
  document.getElementById('thick-value').textContent = `${total.toFixed(2)} mm`;
  document.getElementById('live-dim').textContent = `39.5 × 39.5 mm · 总厚 ${total.toFixed(2)} mm`;
  document.querySelectorAll('#scale-presets button').forEach((b) => {
    b.classList.toggle('active', Math.abs(Number(b.dataset.scale) - reliefScale) < 0.001);
  });
}

function setReliefScale(scale) {
  reliefScale = Number(scale);
  for (const geo of trackedGeometries) updateReliefGeometry(geo, reliefScale);
  updateMetrics();
}

function applyClipState() {
  const cut = document.getElementById('toggle-cutaway').checked;
  for (const mesh of partMeshes) mesh.geometry = cut ? mesh.userData.cutGeo : mesh.userData.fullGeo;
  if (singleMesh) singleMesh.geometry = cut ? singleMesh.userData.cutGeo : singleMesh.userData.fullGeo;
}

function applyMode() {
  const isColor = mode === 'color';
  partMeshes.forEach((m) => { m.visible = isColor && !m.userData.manuallyHidden; });
  if (singleMesh) singleMesh.visible = !isColor;
  document.getElementById('mode-color').classList.toggle('active', isColor);
  document.getElementById('mode-mono').classList.toggle('active', !isColor);
  document.getElementById('filament-card').style.opacity = isColor ? '1' : '.62';
}

function buildFilamentUI() {
  const list = document.getElementById('filament-list');
  list.innerHTML = '';
  PARTS.forEach((spec, idx) => {
    const row = document.createElement('div');
    row.className = 'filament-row';
    row.innerHTML = `
      <input class="filament-swatch" type="color" value="${spec.color}" aria-label="${spec.name} 颜色" />
      <div><div class="filament-name">${spec.name}</div><div class="filament-desc">${spec.desc}</div></div>
      <button class="icon-btn" title="显示/隐藏该分件">◉</button>`;
    const [swatch] = row.querySelectorAll('input');
    const btn = row.querySelector('button');
    swatch.addEventListener('input', () => {
      partMeshes[idx].material.color.set(swatch.value);
      if (partMeshes[idx].material.emissiveIntensity > 0) partMeshes[idx].material.emissive.set(swatch.value);
    });
    btn.addEventListener('click', () => {
      const mesh = partMeshes[idx];
      mesh.userData.manuallyHidden = !mesh.userData.manuallyHidden;
      btn.classList.toggle('off', mesh.userData.manuallyHidden);
      applyMode();
    });
    list.appendChild(row);
  });
}

document.getElementById('reset-colors').addEventListener('click', () => {
  const rows = document.querySelectorAll('.filament-row');
  PARTS.forEach((spec, i) => {
    partMeshes[i].material.color.set(spec.color);
    partMeshes[i].userData.manuallyHidden = false;
    rows[i].querySelector('input').value = spec.color;
    rows[i].querySelector('button').classList.remove('off');
  });
  applyMode();
});

document.querySelectorAll('[data-theme]').forEach((btn) => {
  btn.addEventListener('click', () => {
    const colors = MODEL_META?.presets?.[btn.dataset.theme];
    if (!colors) return;
    const rows = document.querySelectorAll('.filament-row');
    PARTS.forEach((_, i) => {
      partMeshes[i].material.color.set(colors[i]);
      rows[i].querySelector('input').value = colors[i];
    });
  });
});

document.getElementById('mode-color').addEventListener('click', () => { mode = 'color'; applyMode(); });
document.getElementById('mode-mono').addEventListener('click', () => { mode = 'mono'; applyMode(); });
document.getElementById('relief-scale').addEventListener('input', (e) => setReliefScale(e.target.value));
document.querySelectorAll('#scale-presets button').forEach((b) => b.addEventListener('click', () => setReliefScale(b.dataset.scale)));

document.getElementById('toggle-magnet').addEventListener('change', (e) => { magnetMesh.visible = e.target.checked; });
document.getElementById('toggle-cutaway').addEventListener('change', (e) => {
  applyClipState();
  if (e.target.checked) {
    // 从负 X 侧看切口，直接看到磁铁孔内腔和浮雕截面
    camera.up.set(0, 1, 0);
    camera.position.set(-56, -28, 72);
    controls.target.set(0, -0.8, 2.0);
    controls.update();
  }
});

const VIEWS = {
  hero: { pos: [22, 20, 100], target: [0, -0.4, 2.3] },
  front: { pos: [0, 0, 105], target: [0, -0.5, 2.0] },
  side: { pos: [86, 16, 38], target: [0, 0, 2.3] },
  back: { pos: [32, -36, -92], target: [0, 0, 1.2], magnet: true },
  print: { pos: [48, -52, 86], target: [0, 0, 1.8] },
};

function setView(name) {
  const v = VIEWS[name] || VIEWS.hero;
  camera.up.set(0, 1, 0);
  camera.position.set(...v.pos);
  controls.target.set(...v.target);
  controls.update();
  document.querySelectorAll('.view-btn').forEach((b) => b.classList.toggle('active', b.dataset.view === name));
  if (v.magnet) {
    document.getElementById('toggle-magnet').checked = false;
    magnetMesh.visible = false;
  }
}

document.querySelectorAll('.view-btn').forEach((b) => b.addEventListener('click', () => {
  document.getElementById('toggle-cutaway').checked = false;
  applyClipState();
  setView(b.dataset.view);
}));

document.getElementById('copy-params').addEventListener('click', async () => {
  const rise = BASE_PEAK_RISE * reliefScale;
  const colors = PARTS.map((p) => p.color).join(' / ');
  const text = `黑暗初代光之巨人 FDM 分层参数：倍率 ${reliefScale.toFixed(2)}×，最大凸出 ${rise.toFixed(2)}mm，最大总厚 ${(FRONT_Z + rise).toFixed(2)}mm；当前预览配色 ${colors}。`;
  try {
    await navigator.clipboard.writeText(text);
    document.getElementById('copy-feedback').textContent = '已复制，可直接粘贴到对话里确认';
  } catch {
    document.getElementById('copy-feedback').textContent = text;
  }
});

function resize() {
  const w = host.clientWidth, h = host.clientHeight;
  if (!w || !h) return;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
}
window.addEventListener('resize', resize);
if ('ResizeObserver' in window) {
  new ResizeObserver(() => resize()).observe(host);
}
setTimeout(resize, 400);

async function init() {
  try {
    const isOld = params.get('v') === 'old' || location.hash === '#old';
    const modelBase = '/models';
    document.getElementById('ver-old').classList.toggle('active', isOld);
    document.getElementById('ver-new').classList.toggle('active', !isOld);
    document.title = `黑暗初代光之巨人 · ${isOld ? '机械分层版' : '曲面还原版'} · 本地预览`;
    if (isOld) {
      document.getElementById('hero-title').textContent = '黑暗初代光之巨人 · 机械分层';
      document.getElementById('hero-subtitle').textContent = '纯头部层片机械风：已去除脸颊 4 块凸阶并填平中间 V 形嘴槽；保留原白坯与自锁磁铁孔';
      document.getElementById('filament-note').textContent = '共 4 个料槽：灰色底板 + 银白嵌件（脊条/眼框/亮块）+ 黑色主盔 + 暖黄双眼；底板与其他部件完全分开，方便独立换色。';
      document.getElementById('confirm-title').textContent = '黑暗初代光之巨人 · 灰底板 3MF';
      document.getElementById('confirm-note').textContent = '基于你在 Bambu Studio 修改后的工程重做：保留 3 个摆盘位置与白/黑/黄料色，底板拆为独立灰色料槽（共 4 料，Bambu 真切片验证通过）。';
      const a = document.getElementById('download-3mf');
      a.href = '/models/_old_preview/model.3mf';
      a.textContent = '下载 灰底板版 3MF';

    }
    MODEL_META = await (await fetch(isOld ? './model_meta_old.json' : './model_meta.json', { cache: 'no-store' })).json();
    PARTS = MODEL_META.parts;
    BASE_PEAK_RISE = MODEL_META.basePeakRise;
    document.getElementById('filament-title').textContent = `${PARTS.length} 色耗材分件`;

    const n = PARTS.length;
    const fullFiles = [...PARTS.map((p) => p.file), MODEL_META.singleFile];
    const cutFiles = [...PARTS.map((p) => p.cutFile), MODEL_META.singleCutFile];
    const geometries = await Promise.all([...fullFiles, ...cutFiles].map((f) => loadStl(`${modelBase}/${f}`)));
    const prepared = geometries.map(makePreparedGeometry);
    PARTS.forEach((spec, i) => {
      const mesh = new THREE.Mesh(prepared[i], makeMaterial(spec));
      mesh.userData.fullGeo = prepared[i];
      mesh.userData.cutGeo = prepared[n + 1 + i];
      mesh.userData.manuallyHidden = false;
      modelRoot.add(mesh);
      partMeshes.push(mesh);
    });
    const singleGeo = prepared[n];
    singleMesh = new THREE.Mesh(singleGeo, makeMaterial({ color: '#9aa6b6', metalness: 0.22, roughness: 0.42 }));
    singleMesh.userData.fullGeo = singleGeo;
    singleMesh.userData.cutGeo = prepared[2 * n + 1];
    singleMesh.visible = false;
    modelRoot.add(singleMesh);

    buildFilamentUI();
    const dl = document.getElementById('stl-downloads');
    dl.innerHTML = PARTS.map((p) => `<a href="${modelBase}/${p.file}" download>下载 ${p.name.split(' · ')[0]} STL</a>`).join('') +
      `<a href="${modelBase}/${MODEL_META.singleFile}" download>下载单色一体 STL</a>`;
    updateMetrics();
    setView(params.get('view') || 'hero');

    const shot = params.get('shot');
    if (shot === 'mono') { mode = 'mono'; applyMode(); }
    if (shot === 'cutaway') {
      document.getElementById('toggle-cutaway').checked = true;
      applyClipState();
      camera.position.set(58, -30, 68);
      controls.target.set(0, -1, 2.2);
      controls.update();
    }
    if (shot === 'back') setView('back');

    document.getElementById('loading').classList.add('done');
    window.__PREVIEW_READY = true;
    window.__previewDebug = () => ({
      ready: window.__PREVIEW_READY,
      mode,
      reliefScale,
      partCount: partMeshes.length,
      partVisible: partMeshes.map((m) => m.visible),
      singleVisible: singleMesh?.visible ?? false,
      canvasSize: [renderer.domElement.width, renderer.domElement.height],
    });
  } catch (err) {
    document.getElementById('loading').innerHTML = `<strong>STL 加载失败</strong><span>${err.message}</span>`;
    console.error(err);
  }
}

renderer.setAnimationLoop(() => {
  controls.update();
  renderer.render(scene, camera);
});

init();
