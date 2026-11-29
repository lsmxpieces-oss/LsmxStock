// Plan 3D « caméra qui suit la fléchette » : la caméra rejoint la fléchette, la suit de côté,
// puis tourne pour finir derrière elle face à la cible (raccord avec la vue fléchette filmée).
// window.renderFrame(n) → dataURL PNG (flou de mouvement par sous-images).
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const W = 1080, H = 1920, FPS = 30, DUR = 1.0, SUB = 10, SHUTTER = 0.8;
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);
const acc = document.createElement("canvas"); acc.width = W; acc.height = H;
const actx = acc.getContext("2d");

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xe9e7e3);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
const camera = new THREE.PerspectiveCamera(50, W / H, 0.01, 50);

// ------------------------------------------------------------ textures procédurales
function canvasTex(w, h, draw, repeat) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); }
  return t;
}
const tiles = canvasTex(512, 512, (g, w) => {
  g.fillStyle = "#d9c7a6"; g.fillRect(0, 0, w, w);
  for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) {
    g.fillStyle = (i + j) % 2 ? "#d3bf9c" : "#dccbab"; g.fillRect(i * 256 + 3, j * 256 + 3, 250, 250);
  }
  g.strokeStyle = "#b9a888"; g.lineWidth = 6; g.strokeRect(0, 0, w, w); g.beginPath(); g.moveTo(256, 0); g.lineTo(256, 512); g.moveTo(0, 256); g.lineTo(512, 256); g.stroke();
}, [8, 8]);
const ceilTex = canvasTex(512, 512, (g, w) => {
  g.fillStyle = "#efefec"; g.fillRect(0, 0, w, w);
  g.strokeStyle = "#cfcfcb"; g.lineWidth = 5; g.strokeRect(0, 0, w, w);
}, [10, 10]);
const checker = canvasTex(256, 256, (g, w) => {
  const n = 6, s = w / n;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { g.fillStyle = (i + j) % 2 ? "#ffffff" : "#1f8a4c"; g.fillRect(i * s, j * s, s, s); }
});
const cible = new THREE.TextureLoader().load("tex/cible.jpg"); cible.colorSpace = THREE.SRGBColorSpace; cible.anisotropy = 8;

// ------------------------------------------------------------ pièce (proportions de la vraie salle)
const room = new THREE.Group(); scene.add(room);
const wallMat = new THREE.MeshStandardMaterial({ color: 0xf2f1ee, roughness: 0.95 });
const mk = (geo, mat, x, y, z, rx = 0, ry = 0) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.rotation.set(rx, ry, 0); m.receiveShadow = true; room.add(m); return m; };
mk(new THREE.PlaneGeometry(12, 12), new THREE.MeshStandardMaterial({ map: tiles, roughness: 0.6 }), 0, 0, -1, -Math.PI / 2);
mk(new THREE.PlaneGeometry(12, 12), new THREE.MeshBasicMaterial({ map: ceilTex }), 0, 2.75, -1, Math.PI / 2);
mk(new THREE.PlaneGeometry(12, 3), wallMat, 0, 1.5, -2.4);                 // mur de la cible
mk(new THREE.PlaneGeometry(12, 3), wallMat, -1.45, 1.5, -1, 0, Math.PI / 2);  // mur gauche
mk(new THREE.PlaneGeometry(12, 3), wallMat, 2.6, 1.5, -1, 0, -Math.PI / 2);   // mur droit
mk(new THREE.PlaneGeometry(12, 3), wallMat, 0, 1.5, 3.5, 0, Math.PI);         // mur arrière
// dalles lumineuses au plafond
const panel = new THREE.MeshBasicMaterial({ color: 0xffffff });
for (const [x, z] of [[-1.2, 0.6], [1.2, 0.6], [-1.2, -1.6], [1.2, -1.6], [0, 2.4]]) mk(new THREE.PlaneGeometry(0.6, 1.2), panel, x, 2.74, z, Math.PI / 2);
// étagères de stock (pièces, cartons) le long du mur gauche : donnent la vitesse en arrière-plan
{
  const rnd = (() => { let a = 7; return () => ((a = (a * 16807) % 2147483647) / 2147483647); })();
  const metal = new THREE.MeshStandardMaterial({ color: 0x2c4a8a, metalness: 0.5, roughness: 0.4 });
  const cols = [0xc49a6c, 0xb5895a, 0xff6a00, 0xd9d9d9, 0xc0392b, 0x222222, 0xe6b04a];
  for (let x = 0; x < 12; x++) {
    const z = 1.6 - x * 0.42;
    mk(new THREE.BoxGeometry(0.06, 2.2, 0.04), metal, -1.15, 1.1, z);
    for (const y of [0.35, 0.85, 1.35, 1.85]) {
      mk(new THREE.BoxGeometry(0.5, 0.03, 0.42), metal, -1.15, y, z - 0.21);
      if (rnd() < 0.85) {
        const h = 0.18 + rnd() * 0.22, w = 0.18 + rnd() * 0.2;
        mk(new THREE.BoxGeometry(0.4, h, w), new THREE.MeshStandardMaterial({ color: cols[Math.floor(rnd() * cols.length)], roughness: 0.8 }), -1.15, y + h / 2 + 0.015, z - 0.21 + (rnd() - 0.5) * 0.1);
      }
    }
  }
}
// radiateur + tabouret (comme sur le plan réel)
const rad = mk(new THREE.BoxGeometry(0.8, 0.55, 0.08), new THREE.MeshStandardMaterial({ color: 0xf4f4f4, roughness: 0.5 }), -2.0, 0.5, -2.35);
const dark = new THREE.MeshStandardMaterial({ color: 0x3a3029, roughness: 0.6 });
mk(new THREE.CylinderGeometry(0.17, 0.17, 0.04, 24), dark, -1.3, 0.72, -1.9);
for (let k = 0; k < 4; k++) { const a = k * Math.PI / 2 + 0.6; const l = mk(new THREE.CylinderGeometry(0.012, 0.012, 0.72, 8), new THREE.MeshStandardMaterial({ color: 0x111111 }), -1.3 + Math.cos(a) * 0.13, 0.36, -1.9 + Math.sin(a) * 0.13); l.rotation.set(Math.sin(a) * 0.12, 0, -Math.cos(a) * 0.12); }

// cible (texture réelle) + meuble noir + portes ouvertes
const BOARD = new THREE.Vector3(0, 1.73, -2.37);
const px = 0.225 / 380;                                                        // mètres par pixel de la texture
const boardPlane = new THREE.Mesh(new THREE.PlaneGeometry(880 * px, 1020 * px), new THREE.MeshStandardMaterial({ map: cible, roughness: 0.8 }));
boardPlane.position.set(BOARD.x + 20 * px, BOARD.y - 90 * px + 0.0, BOARD.z + 0.002); room.add(boardPlane);
const cab = new THREE.MeshStandardMaterial({ color: 0x15161a, roughness: 0.45, metalness: 0.2 });
mk(new THREE.BoxGeometry(0.62, 0.72, 0.03), cab, BOARD.x, BOARD.y - 0.06, BOARD.z - 0.02);
for (const s of [-1, 1]) mk(new THREE.BoxGeometry(0.3, 0.72, 0.03), cab, BOARD.x + s * 0.47, BOARD.y - 0.06, BOARD.z + 0.08, 0, s * 0.5);

// ------------------------------------------------------------ fléchette (comme la vraie : fût métal, ailettes damier vert/blanc)
const dart = new THREE.Group(); scene.add(dart);
const steel = new THREE.MeshStandardMaterial({ color: 0xd8dadd, metalness: 1, roughness: 0.18 });
const tung = new THREE.MeshStandardMaterial({ color: 0x8a8c90, metalness: 1, roughness: 0.3 });
const black = new THREE.MeshStandardMaterial({ color: 0x0c0c0c, metalness: 0.4, roughness: 0.25 });
function lathe(profile, mat) { const g = new THREE.LatheGeometry(profile.map(([r, z]) => new THREE.Vector2(r, z)), 48); const m = new THREE.Mesh(g, mat); m.rotation.x = Math.PI / 2; m.castShadow = true; dart.add(m); return m; }
// axe de la fléchette = +Z (pointe vers +Z). Lathe tourne autour de Y → on bascule de 90°.
const tip = [[0.0002, 0.150], [0.0011, 0.146], [0.0012, 0.118]];
const barrel = [[0.0012, 0.118], [0.0030, 0.116], [0.0036, 0.112]];
for (let i = 0; i < 11; i++) { const z = 0.111 - i * 0.0042; barrel.push([0.0037, z], [0.0033, z - 0.0012], [0.0037, z - 0.0024]); }
barrel.push([0.0034, 0.062], [0.0022, 0.059]);
const shaft = [[0.0022, 0.059], [0.0019, 0.056], [0.0019, 0.022], [0.0024, 0.020], [0.0015, 0.016]];
const flip = (p) => p;                                                       // Lathe = axe Y, basculé sur +Z (pointe en avant)
lathe(flip(tip), steel); lathe(flip(barrel), tung); lathe(flip(shaft), black);
const fShape = new THREE.Shape(); fShape.moveTo(0, 0.024); fShape.lineTo(0.016, 0.018); fShape.lineTo(0.02, -0.012); fShape.lineTo(0, -0.006); fShape.lineTo(0, 0.024);
const fGeo = new THREE.ShapeGeometry(fShape);
const uv = fGeo.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 22, uv.getY(i) * 22 + 0.3);
const fMat = new THREE.MeshStandardMaterial({ map: checker, side: THREE.DoubleSide, roughness: 0.55 });
for (let k = 0; k < 4; k++) {
  const f = new THREE.Mesh(fGeo, fMat); f.castShadow = true;
  const holder = new THREE.Group(); holder.add(f); f.rotation.x = Math.PI / 2; holder.rotation.z = k * Math.PI / 2; holder.position.z = 0.002; dart.add(holder);
}
dart.children.forEach((c) => (c.position.z -= 0.075));                        // centre de gravité au milieu

// ------------------------------------------------------------ lumières
scene.add(new THREE.HemisphereLight(0xffffff, 0xcdbb9a, 0.9));
const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(1.5, 2.6, 1.5); key.castShadow = true; scene.add(key);
const rim = new THREE.DirectionalLight(0xfff1dc, 1.1); rim.position.set(-2, 2, -2); scene.add(rim);

// ------------------------------------------------------------ trajectoire + caméra
const S0 = new THREE.Vector3(0.0, 1.55, 0.0), E0 = new THREE.Vector3(0.0, 1.73 + 0.13, -2.35);
function dartPos(s) {
  const p = S0.clone().lerp(E0, s); p.y += 0.16 * Math.sin(Math.PI * s); return p;
}
const ease = (x) => 1 - Math.pow(1 - Math.min(Math.max(x, 0), 1), 3);
const smooth = (x) => { x = Math.min(Math.max(x, 0), 1); return x * x * (3 - 2 * x); };
// avancement de la fléchette : profil de vitesse (rapide → bullet time pendant la rotation → repart)
const VK = [[0, 0.7], [0.18, 1.5], [0.48, 1.5], [0.58, 0.3], [0.84, 0.3], [1.0, 1.4]];
const SPROF = (() => {
  const n = 400, out = [0]; let acc = 0;
  const v = (k) => { for (let i = 1; i < VK.length; i++) if (k <= VK[i][0]) { const [a, va] = VK[i - 1], [b, vb] = VK[i]; return va + (vb - va) * (k - a) / (b - a); } return VK[VK.length - 1][1]; };
  for (let i = 1; i <= n; i++) { acc += v((i - 0.5) / n) / n; out.push(acc); }
  return out.map((x) => x / acc);
})();
function sOf(t) {
  const k = Math.min(Math.max(t / DUR, 0), 1) * 400, i = Math.floor(k), f = k - i;
  return 0.02 + 0.60 * (SPROF[i] + (SPROF[Math.min(400, i + 1)] - SPROF[i]) * f);
}
function setScene(t) {
  const s = sOf(t), p = dartPos(s), ahead = dartPos(Math.min(1, s + 0.01));
  dart.position.copy(p); dart.lookAt(ahead); dart.rotateZ(t * 9);              // vrille légère
  const k = t / DUR;
  // positions caméra relatives à la fléchette
  const wide = new THREE.Vector3(1.25, -0.05, 1.05);                          // plan large de côté (comme le plan filmé)
  const side = new THREE.Vector3(0.43, 0.04, 0.03);                           // collée sur le côté
  const phi = (Math.PI / 2) * (1 - smooth((k - 0.5) / 0.36));                 // 90° (côté) → 0° (derrière)
  const R = 0.43 - 0.13 * smooth((k - 0.5) / 0.36);
  const orbit = new THREE.Vector3(R * Math.sin(phi) + 0.07 * (1 - Math.sin(phi)), 0.03 + 0.06 * smooth((k - 0.5) / 0.36), R * Math.cos(phi));
  let off;
  if (k < 0.2) off = wide.clone().lerp(side, ease(k / 0.2));
  else off = orbit;
  camera.position.copy(p).add(off);
  const lookDart = p.clone().add(new THREE.Vector3(0, 0, -0.01));
  const lookBoard = BOARD.clone().add(new THREE.Vector3(0, 0.05, 0));
  const look = lookDart.lerp(lookBoard, smooth((k - 0.7) / 0.22) * 0.8);
  camera.up.set(0, 1, 0); camera.lookAt(look);
  camera.fov = 50 - 6 * smooth((k - 0.8) / 0.2); camera.updateProjectionMatrix();
}

window.TOTAL = Math.round(DUR * FPS);
window.renderFrame = (n) => {
  actx.clearRect(0, 0, W, H);
  for (let i = 0; i < SUB; i++) {
    const t = (n + (i / SUB - 0.5) * SHUTTER) / FPS;
    setScene(Math.max(0, Math.min(DUR, t)));
    renderer.render(scene, camera);
    actx.globalAlpha = 1 / (i + 1); actx.drawImage(renderer.domElement, 0, 0);
  }
  actx.globalAlpha = 1;
  return acc.toDataURL("image/png");
};
window.ready = new Promise((r) => { THREE.DefaultLoadingManager.onLoad = () => r(true); setTimeout(() => r(true), 4000); });
