// The turning ring of photos at the top of every page.
// Decoration only: every page works the same if this file does not load.
import * as THREE from "./lib/three.module.js";

const PHOTOS = ["doctor-ali", "team", "corridor", "doctor-sara", "talk-1", "staff",
                "check-up", "doctor-tablet", "consultation", "desk", "talk-2", "writing"];
// how far along the photo to look, so faces stay in view (0 left, 1 right)
const LOOK_AT = [0.5, 0.55, 0.42, 0.45, 0.5, 0.6, 0.62, 0.22, 0.42, 0.55, 0.4, 0.85];
const RADIUS = 8, HEIGHT = 3.9, WIDTH = 3.5;
const STEP = (Math.PI * 2) / PHOTOS.length;

const hero = document.querySelector(".hero");
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
const ring = new THREE.Group();
scene.add(ring);

// picture with round corners, used to cut the panels (fade = the version for the reflection)
function cornerMask(fade) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 512;
    const pen = canvas.getContext("2d");
    pen.fillStyle = "black";
    pen.fillRect(0, 0, 512, 512);
    pen.fillStyle = "white";
    if (fade) {
        const shade = pen.createLinearGradient(0, 512, 0, 300);
        shade.addColorStop(0, "#3a3a3a");
        shade.addColorStop(1, "#000000");
        pen.fillStyle = shade;
    }
    pen.beginPath();
    pen.roundRect(3, 3, 506, 506, 20);
    pen.fill();
    return new THREE.CanvasTexture(canvas);
}
const mask = cornerMask(false), fadeMask = cornerMask(true);

// each panel is a slice of a cylinder with a photo on it
const angle = WIDTH / RADIUS;
const slice = new THREE.CylinderGeometry(RADIUS, RADIUS, HEIGHT, 24, 1, true, -angle / 2, angle);
const loader = new THREE.TextureLoader();
const panels = PHOTOS.map((name, i) => {
    const photo = loader.load("/static/photos/" + name + ".jpg", (t) => {
        // crop the photo to the panel shape without stretching it
        const part = (WIDTH / HEIGHT) / (t.image.width / t.image.height);
        if (part < 1) {
            t.repeat.set(part, 1);
            t.offset.set((1 - part) * LOOK_AT[i], 0);
        } else {
            t.repeat.set(1, 1 / part);
            t.offset.set(0, (1 - 1 / part) * 0.85);
        }
    });
    photo.colorSpace = THREE.SRGBColorSpace;
    photo.anisotropy = 8;
    const paint = (cut) => new THREE.MeshBasicMaterial({ map: photo, alphaMap: cut, transparent: true, side: THREE.DoubleSide });
    const front = new THREE.Mesh(slice, paint(mask));
    const mirror = new THREE.Mesh(slice, paint(fadeMask));   // reflection on the floor
    mirror.scale.y = -1;
    mirror.position.y = -HEIGHT - 0.12;
    const panel = new THREE.Group();
    panel.add(front, mirror);
    panel.rotation.y = i * STEP;
    ring.add(panel);
    return { panel, front, mirror, out: 0 };
});

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
hero.prepend(renderer.domElement);
function resize() {
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(hero.clientWidth, hero.clientHeight);
    camera.aspect = hero.clientWidth / hero.clientHeight;
    camera.updateProjectionMatrix();
}
addEventListener("resize", resize);
resize();

// which photo comes to the front: the page chooses one, pointing at a doctor's row changes it
let chosen = PHOTOS.indexOf(hero.dataset.photo);
document.querySelectorAll("tr[data-doctor]").forEach((row) => {
    row.addEventListener("pointerenter", () => {
        const found = PHOTOS.indexOf("doctor-" + row.dataset.doctor.replace("Dr. ", "").toLowerCase());
        if (found >= 0) chosen = found;
    });
});

const denied = hero.dataset.photo === "none";   // 403 page: lights low, ring stands still
let turn = chosen >= 0 ? -chosen * STEP + 0.9 : 0.35;
let mouse = 0, sway = 0, last = performance.now();
addEventListener("pointermove", (e) => { mouse = e.clientX / innerWidth - 0.5; });
if (calm && chosen >= 0) turn = -chosen * STEP;

function draw(now) {
    const seconds = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (chosen >= 0) {
        // turn the short way round until the chosen photo faces us
        let gap = (-chosen * STEP - turn) % (Math.PI * 2);
        if (gap > Math.PI) gap -= Math.PI * 2;
        if (gap < -Math.PI) gap += Math.PI * 2;
        turn += calm ? gap : gap * (1 - Math.exp(-seconds * 2.6));
    } else if (!calm && !denied) {
        turn -= seconds * 0.09;
    }
    ring.rotation.y = turn;

    panels.forEach((p, i) => {
        const facing = Math.cos(i * STEP + turn);   // 1 = in front, -1 = at the back
        p.out += ((i === chosen ? 1 : 0) - p.out) * (calm ? 1 : 1 - Math.exp(-seconds * 3));
        p.front.position.z = p.mirror.position.z = p.out * 1.5;
        let light = facing > 0 ? 0.25 + 0.75 * facing * facing : 0.1;
        if (chosen >= 0) light *= 0.45 + 0.55 * p.out;
        if (denied) light *= 0.25;
        p.front.material.color.setScalar(light);
        p.mirror.material.color.setScalar(light);
        p.front.renderOrder = p.mirror.renderOrder = Math.round(facing * 50) + (p.out > 0.5 ? 60 : 0);
    });

    sway += (mouse - sway) * 0.05;
    camera.position.set(sway * 1.6, 1.4, 18.8);
    camera.lookAt(0, 0.05, 0);
    renderer.render(scene, camera);
}
renderer.setAnimationLoop(draw);
// stop drawing when the ring is scrolled out of view
new IntersectionObserver(([e]) => renderer.setAnimationLoop(e.isIntersecting ? draw : null)).observe(hero);
