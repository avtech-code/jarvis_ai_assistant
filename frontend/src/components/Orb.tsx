import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';

export type OrbState =
  | 'idle'
  | 'listening'
  | 'thinking'
  | 'working'
  | 'speaking'
  | 'approval'
  | 'error'
  | 'disconnected';

export interface AudioFreq {
  level: number; // 0..100
  bass: number;  // 0..1
  mid: number;   // 0..1
  high: number;  // 0..1
}

interface OrbProps {
  state?: OrbState;
  audioLevel?: number;
  freq?: AudioFreq;
}

const STATE_CONFIG: Record<
  OrbState,
  { primary: number; secondary: number; core: number; speed: number; pulse: number; spread: number }
> = {
  idle: { primary: 0xffaa22, secondary: 0xb85500, core: 0xffe6a3, speed: 0.55, pulse: 0.04, spread: 1.0 },
  listening: { primary: 0xffcc55, secondary: 0xff8800, core: 0xfff5d6, speed: 1.55, pulse: 0.09, spread: 1.12 },
  thinking: { primary: 0xffb732, secondary: 0xcc6600, core: 0xffebb3, speed: 2.4, pulse: 0.065, spread: 0.94 },
  working: { primary: 0xffa500, secondary: 0xffd275, core: 0xfff2cc, speed: 2.9, pulse: 0.075, spread: 1.06 },
  speaking: { primary: 0xffd97d, secondary: 0xff7700, core: 0xffffff, speed: 3.3, pulse: 0.13, spread: 1.18 },
  approval: { primary: 0xff6b00, secondary: 0xffb703, core: 0xffdd99, speed: 1.4, pulse: 0.09, spread: 1.04 },
  error: { primary: 0xff3322, secondary: 0x990000, core: 0xffb3aa, speed: 4.1, pulse: 0.12, spread: 1.08 },
  disconnected: { primary: 0xffaa22, secondary: 0x774000, core: 0xffdfa0, speed: 0.35, pulse: 0.03, spread: 0.96 },
};

function createGlowTexture(innerAlpha = 1.0, midStop = 'rgba(255, 145, 20, 0.42)'): THREE.CanvasTexture {
  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  const grad = ctx.createRadialGradient(size / 2, size / 2, 2, size / 2, size / 2, size / 2);
  grad.addColorStop(0, `rgba(255, 255, 255, ${innerAlpha})`);
  grad.addColorStop(0.18, 'rgba(255, 224, 140, 0.92)');
  grad.addColorStop(0.42, midStop);
  grad.addColorStop(0.72, 'rgba(200, 80, 0, 0.14)');
  grad.addColorStop(1, 'rgba(0, 0, 0, 0.0)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

function createDotTexture(): THREE.CanvasTexture {
  const size = 64;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, 'rgba(255, 255, 255, 1)');
  grad.addColorStop(0.38, 'rgba(255, 215, 120, 0.9)');
  grad.addColorStop(1, 'rgba(255, 130, 0, 0)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  return new THREE.CanvasTexture(canvas);
}

const Orb: React.FC<OrbProps> = ({ state = 'idle', audioLevel = 0, freq }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef<OrbState>(state);
  const audioRef = useRef<number>(audioLevel);
  const freqRef = useRef<AudioFreq>(freq || { level: audioLevel, bass: 0, mid: 0, high: 0 });
  const mouseRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });

  stateRef.current = state;
  audioRef.current = audioLevel;
  freqRef.current = freq || { level: audioLevel, bass: 0, mid: 0, high: 0 };

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const size = 368;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    camera.position.z = 4.45;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(size, size);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);
    container.appendChild(renderer.domElement);

    const rootGroup = new THREE.Group();
    scene.add(rootGroup);

    // Dual-layer volumetric bloom glow sprites
    const innerGlowTex = createGlowTexture(1.0, 'rgba(255, 165, 35, 0.52)');
    const outerGlowTex = createGlowTexture(0.55, 'rgba(255, 120, 10, 0.22)');
    const dotTex = createDotTexture();

    const outerSpriteMat = new THREE.SpriteMaterial({
      map: outerGlowTex,
      color: 0xff8800,
      transparent: true,
      opacity: 0.44,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const outerGlowSprite = new THREE.Sprite(outerSpriteMat);
    outerGlowSprite.scale.set(2.85, 2.85, 1);
    rootGroup.add(outerGlowSprite);

    const spriteMat = new THREE.SpriteMaterial({
      map: innerGlowTex,
      color: 0xffcc55,
      transparent: true,
      opacity: 0.76,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const coreSprite = new THREE.Sprite(spriteMat);
    coreSprite.scale.set(2.25, 2.25, 1);
    rootGroup.add(coreSprite);

    // Bright inner plasma nucleus
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0xfff0c2,
      transparent: true,
      opacity: 0.98,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const core = new THREE.Mesh(new THREE.SphereGeometry(0.3, 36, 36), coreMat);
    rootGroup.add(core);

    // Dual neural wireframe geodesic shells
    const innerLatticeMat = new THREE.MeshBasicMaterial({
      color: 0xffbb33,
      wireframe: true,
      transparent: true,
      opacity: 0.62,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const innerLattice = new THREE.Mesh(new THREE.IcosahedronGeometry(0.65, 2), innerLatticeMat);
    rootGroup.add(innerLattice);

    const outerLatticeMat = new THREE.MeshBasicMaterial({
      color: 0xff8800,
      wireframe: true,
      transparent: true,
      opacity: 0.28,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const outerLattice = new THREE.Mesh(new THREE.IcosahedronGeometry(0.94, 1), outerLatticeMat);
    rootGroup.add(outerLattice);

    // 3D Equatorial compass tick ring (60 radial ticks)
    const tickGroup = new THREE.Group();
    const tickMat = new THREE.LineBasicMaterial({
      color: 0xffe099,
      transparent: true,
      opacity: 0.68,
      blending: THREE.AdditiveBlending,
    });
    const tickVerts: number[] = [];
    const tickCount = 60;
    for (let i = 0; i < tickCount; i++) {
      const a = (i / tickCount) * Math.PI * 2;
      const major = i % 5 === 0;
      const r0 = major ? 1.18 : 1.24;
      const r1 = major ? 1.34 : 1.29;
      tickVerts.push(Math.cos(a) * r0, 0, Math.sin(a) * r0);
      tickVerts.push(Math.cos(a) * r1, 0, Math.sin(a) * r1);
    }
    const tickGeo = new THREE.BufferGeometry();
    tickGeo.setAttribute('position', new THREE.Float32BufferAttribute(tickVerts, 3));
    const tickLines = new THREE.LineSegments(tickGeo, tickMat);
    tickGroup.add(tickLines);
    tickGroup.rotation.x = 0.28;
    rootGroup.add(tickGroup);

    // Glowing segmented gyroscopic Arc rings
    const ringMat1 = new THREE.MeshBasicMaterial({ color: 0xffe08a, transparent: true, opacity: 0.96, blending: THREE.AdditiveBlending });
    const ringMat2 = new THREE.MeshBasicMaterial({ color: 0xff9900, transparent: true, opacity: 0.78, blending: THREE.AdditiveBlending });
    const ringMat3 = new THREE.MeshBasicMaterial({ color: 0xffebaa, transparent: true, opacity: 0.62, blending: THREE.AdditiveBlending });
    const ringMat4 = new THREE.MeshBasicMaterial({ color: 0xff7700, transparent: true, opacity: 0.54, blending: THREE.AdditiveBlending });

    const ring1 = new THREE.Mesh(new THREE.TorusGeometry(1.0, 0.016, 12, 96, Math.PI * 1.5), ringMat1);
    ring1.rotation.x = Math.PI / 2.25;
    rootGroup.add(ring1);

    const ring2 = new THREE.Mesh(new THREE.TorusGeometry(1.16, 0.012, 10, 96, Math.PI * 1.3), ringMat2);
    ring2.rotation.y = Math.PI / 3;
    ring2.rotation.x = Math.PI / 5;
    rootGroup.add(ring2);

    const ring3 = new THREE.Mesh(new THREE.TorusGeometry(1.36, 0.009, 10, 96, Math.PI * 1.72), ringMat3);
    ring3.rotation.z = Math.PI / 4;
    ring3.rotation.y = -Math.PI / 6;
    rootGroup.add(ring3);

    const ring4 = new THREE.Mesh(new THREE.TorusGeometry(1.52, 0.007, 8, 96, Math.PI * 1.15), ringMat4);
    ring4.rotation.x = -Math.PI / 3;
    ring4.rotation.z = Math.PI / 2.5;
    rootGroup.add(ring4);

    // 3D Orbiting satellite nodes
    const nodeMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      blending: THREE.AdditiveBlending,
    });
    const nodeGeo = new THREE.SphereGeometry(0.036, 12, 12);
    const sat1 = new THREE.Mesh(nodeGeo, nodeMat);
    const sat2 = new THREE.Mesh(nodeGeo, nodeMat);
    const sat3 = new THREE.Mesh(nodeGeo, nodeMat);
    ring1.add(sat1);
    sat1.position.set(1.0, 0, 0);
    ring2.add(sat2);
    sat2.position.set(-1.16, 0, 0);
    ring3.add(sat3);
    sat3.position.set(0, 1.36, 0);

    // 600 Orbital glowing dust particles
    const count = 600;
    const positions = new Float32Array(count * 3);
    const angles = new Float32Array(count);
    const radii = new Float32Array(count);
    const speeds = new Float32Array(count);
    const yOffsets = new Float32Array(count);

    for (let i = 0; i < count; i++) {
      const r = 0.78 + Math.random() * 0.86;
      const a = Math.random() * Math.PI * 2;
      const y = (Math.random() - 0.5) * 1.32;
      radii[i] = r;
      angles[i] = a;
      speeds[i] = (0.0014 + Math.random() * 0.0052) * (Math.random() > 0.5 ? 1 : -1);
      yOffsets[i] = y;
      positions[i * 3] = Math.cos(a) * r;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = Math.sin(a) * r;
    }

    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const pMat = new THREE.PointsMaterial({
      color: 0xffd97d,
      map: dotTex,
      size: 0.062,
      transparent: true,
      opacity: 0.9,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const particles = new THREE.Points(pGeo, pMat);
    rootGroup.add(particles);

    const onMouseMove = (e: MouseEvent) => {
      mouseRef.current.x = (e.clientX / window.innerWidth) * 2 - 1;
      mouseRef.current.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener('mousemove', onMouseMove);

    const tmpPrimary = new THREE.Color();
    const tmpSecondary = new THREE.Color();
    const tmpCore = new THREE.Color();
    let rafId = 0;
    let time = 0;
    let smoothSpread = 1.0;
    let smoothBass = 0;
    let smoothMid = 0;
    let smoothHigh = 0;

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const cfg = STATE_CONFIG[stateRef.current];
      const f = freqRef.current;

      // Smooth audio frequency bands for fluid organic motion
      smoothBass += (f.bass - smoothBass) * 0.22;
      smoothMid += (f.mid - smoothMid) * 0.22;
      smoothHigh += (f.high - smoothHigh) * 0.22;
      const energy = Math.min(1, audioRef.current / 100);
      const freqSpeedBoost = 1 + smoothMid * 2.8 + smoothHigh * 2.2;
      time += 0.016;

      rootGroup.rotation.y += (mouseRef.current.x * 0.38 - rootGroup.rotation.y) * 0.05;
      rootGroup.rotation.x += (mouseRef.current.y * 0.28 - rootGroup.rotation.x) * 0.05;

      tmpPrimary.setHex(cfg.primary);
      tmpSecondary.setHex(cfg.secondary);
      tmpCore.setHex(cfg.core);

      coreMat.color.lerp(tmpCore, 0.08);
      nodeMat.color.lerp(tmpCore, 0.08);
      spriteMat.color.lerp(tmpPrimary, 0.08);
      outerSpriteMat.color.lerp(tmpSecondary, 0.08);
      innerLatticeMat.color.lerp(tmpPrimary, 0.08);
      outerLatticeMat.color.lerp(tmpSecondary, 0.08);
      tickMat.color.lerp(tmpPrimary, 0.08);
      ringMat1.color.lerp(tmpPrimary, 0.08);
      ringMat2.color.lerp(tmpSecondary, 0.08);
      ringMat3.color.lerp(tmpPrimary, 0.08);
      ringMat4.color.lerp(tmpSecondary, 0.08);
      pMat.color.lerp(tmpPrimary, 0.08);

      // Core & glow react strongly to voice bass/energy
      const coreScale = 1 + Math.sin(time * cfg.speed * 2.2) * cfg.pulse + smoothBass * 0.55 + energy * 0.22;
      core.scale.set(coreScale, coreScale, coreScale);

      const innerGlowScale = 2.2 * (1 + Math.sin(time * cfg.speed * 1.4) * (cfg.pulse * 0.85) + smoothBass * 0.45 + energy * 0.28);
      coreSprite.scale.set(innerGlowScale, innerGlowScale, 1);

      const outerGlowScale = 3.15 * (1 + smoothBass * 0.5 + smoothMid * 0.25);
      outerGlowSprite.scale.set(outerGlowScale, outerGlowScale, 1);
      outerSpriteMat.opacity = Math.min(0.72, 0.38 + smoothBass * 0.28 + energy * 0.16);

      // Wireframe lattice expands with mid frequencies
      const latScale = 1 + smoothMid * 0.22 + smoothBass * 0.1;
      innerLattice.scale.set(latScale, latScale, latScale);
      innerLattice.rotation.y += 0.0045 * cfg.speed * freqSpeedBoost;
      innerLattice.rotation.x += 0.0022 * cfg.speed * freqSpeedBoost;

      const outLatScale = 1 + smoothHigh * 0.16;
      outerLattice.scale.set(outLatScale, outLatScale, outLatScale);
      outerLattice.rotation.y -= 0.0025 * cfg.speed * freqSpeedBoost;
      outerLattice.rotation.z += 0.0018 * cfg.speed * freqSpeedBoost;

      tickGroup.rotation.y -= 0.003 * cfg.speed * (1 + smoothMid * 1.8);

      // Rings speed up and subtly scale with voice frequency
      ring1.rotation.z += 0.012 * cfg.speed * freqSpeedBoost;
      ring1.scale.setScalar(1 + smoothBass * 0.12);
      ring2.rotation.x -= 0.0085 * cfg.speed * freqSpeedBoost;
      ring2.rotation.y += 0.005 * cfg.speed * freqSpeedBoost;
      ring2.scale.setScalar(1 + smoothMid * 0.14);
      ring3.rotation.z -= 0.007 * cfg.speed * freqSpeedBoost;
      ring3.rotation.y -= 0.005 * cfg.speed * freqSpeedBoost;
      ring3.scale.setScalar(1 + smoothHigh * 0.16);
      ring4.rotation.y -= 0.009 * cfg.speed * freqSpeedBoost;

      smoothSpread += (cfg.spread + energy * 0.2 + smoothBass * 0.14 - smoothSpread) * 0.08;
      pMat.size = 0.062 + smoothHigh * 0.045;

      for (let i = 0; i < count; i++) {
        angles[i] += speeds[i] * cfg.speed * (1 + smoothMid * 2.2);
        const wave = Math.sin(time * (1.2 + smoothHigh * 6) + i * 0.4) * (0.03 + smoothHigh * 0.12);
        const r = radii[i] * smoothSpread;
        positions[i * 3] = Math.cos(angles[i]) * r;
        positions[i * 3 + 1] = yOffsets[i] + wave;
        positions[i * 3 + 2] = Math.sin(angles[i]) * r;
      }
      pGeo.attributes.position.needsUpdate = true;

      renderer.render(scene, camera);
    };

    animate();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('mousemove', onMouseMove);
      innerGlowTex.dispose();
      outerGlowTex.dispose();
      dotTex.dispose();
      tickGeo.dispose();
      pGeo.dispose();
      nodeGeo.dispose();
      renderer.dispose();
      if (container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      style={{
        width: 368,
        height: 368,
        position: 'relative',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    />
  );
};

export default React.memo(Orb);
