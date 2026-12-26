import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';

type OrbState =
  | 'idle'
  | 'listening'
  | 'thinking'
  | 'working'
  | 'speaking'
  | 'approval'
  | 'error'
  | 'disconnected';

interface OrbProps {
  state?: OrbState;
}

const STATE_CONFIG: Record<OrbState, { color: number; glow: number; speed: number }> = {
  idle: { color: 0x00ffff, glow: 0x00ffff, speed: 1.0 },
  listening: { color: 0x00ffff, glow: 0x00ffff, speed: 3.0 },
  thinking: { color: 0x0088ff, glow: 0x0088ff, speed: 6.0 },
  working: { color: 0x00ff88, glow: 0x00ff88, speed: 8.0 },
  speaking: { color: 0xff00ff, glow: 0xff00ff, speed: 10.0 },
  approval: { color: 0xffaa00, glow: 0xffaa00, speed: 4.0 },
  error: { color: 0xff0000, glow: 0xff0000, speed: 12.0 },
  disconnected: { color: 0x666666, glow: 0x666666, speed: 1.0 },
};

const Orb: React.FC<OrbProps> = ({ state = 'idle' }) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    const container = containerRef.current;
    const width = 220;
    const height = 220;

    // Create scene
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x000000);

    // Create camera
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    camera.position.z = 4;

    // Create renderer
    const renderer = new THREE.WebGLRenderer({ canvas: document.createElement('canvas'), antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);

    // Append renderer canvas to container
    container.appendChild(renderer.domElement);

    // Core glow
    const coreGeometry = new THREE.SphereGeometry(0.8, 64, 64);
    const coreMaterial = new THREE.MeshBasicMaterial({
      color: 0x00ffff,
      transparent: true,
      opacity: 0.8,
    });
    const core = new THREE.Mesh(coreGeometry, coreMaterial);
    scene.add(core);

    // Outer glow
    const glowGeometry = new THREE.SphereGeometry(1.2, 32, 32);
    const glowMaterial = new THREE.MeshBasicMaterial({
      color: 0x00ffff,
      transparent: true,
      opacity: 0.3,
    });
    const glow = new THREE.Mesh(glowGeometry, glowMaterial);
    scene.add(glow);

    // Ring 1
    const ring1Geometry = new THREE.TorusGeometry(1.1, 0.02, 16, 100);
    const ring1Material = new THREE.MeshBasicMaterial({
      color: 0x00ffff,
      transparent: true,
      opacity: 0.4,
    });
    const ring1 = new THREE.Mesh(ring1Geometry, ring1Material);
    ring1.rotation.x = Math.PI / 2;
    scene.add(ring1);

    // Ring 2
    const ring2Geometry = new THREE.TorusGeometry(1.4, 0.015, 12, 80);
    const ring2Material = new THREE.MeshBasicMaterial({
      color: 0x0088ff,
      transparent: true,
      opacity: 0.25,
    });
    const ring2 = new THREE.Mesh(ring2Geometry, ring2Material);
    ring2.rotation.z = Math.PI / 4;
    scene.add(ring2);

    // Particle system
    const particleCount = 400;
    const particlesGeometry = new THREE.BufferGeometry();
    const particlesPos = new Float32Array(particleCount * 3);
    const particlesVel = new Float32Array(particleCount * 3);
    for (let i = 0; i < particleCount; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const r = 1.0 + Math.random() * 0.3;
      particlesPos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      particlesPos[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      particlesPos[i * 3 + 2] = r * Math.cos(phi);
      particlesVel[i * 3] = (Math.random() - 0.5) * 0.01;
      particlesVel[i * 3 + 1] = (Math.random() - 0.5) * 0.01;
      particlesVel[i * 3 + 2] = (Math.random() - 0.5) * 0.01;
    }
    particlesGeometry.setAttribute('position', new THREE.BufferAttribute(particlesPos, 3));
    const particlesMaterial = new THREE.PointsMaterial({
      color: 0x00ffff,
      size: 0.02,
      transparent: true,
      opacity: 0.6,
    });
    const particles = new THREE.Points(particlesGeometry, particlesMaterial);
    scene.add(particles);

    let time = 0;

    const animate = () => {
      requestAnimationFrame(animate);
      time += 0.01;

      const stateConfig = STATE_CONFIG[state];

      const pulse = 1 + Math.sin(time * stateConfig.speed) * 0.05;
      core.scale.set(pulse, pulse, pulse);
      core.material.opacity = 0.6 + Math.sin(time * stateConfig.speed) * 0.2;
      core.material.color.setHex(stateConfig.color);

      glow.scale.set(1 + Math.sin(time * stateConfig.speed) * 0.1, 1 + Math.sin(time * stateConfig.speed) * 0.1, 1 + Math.sin(time * stateConfig.speed) * 0.1);
      glow.material.color.setHex(stateConfig.color);
      glow.material.opacity = 0.3 + Math.sin(time * stateConfig.speed) * 0.15;

      ring1.rotation.z += 0.01 * stateConfig.speed;
      ring2.rotation.x += 0.008 * stateConfig.speed;
      ring2.rotation.y += 0.006 * stateConfig.speed;

      for (let i = 0; i < particleCount; i++) {
        particlesPos[i * 3] += particlesVel[i * 3];
        particlesPos[i * 3 + 1] += particlesVel[i * 3 + 1];
        particlesPos[i * 3 + 2] += particlesVel[i * 3 + 2];
        const d = Math.sqrt(particlesPos[i * 3] ** 2 + particlesPos[i * 3 + 1] ** 2 + particlesPos[i * 3 + 2] ** 2);
        if (d > 1.4) {
          const angle = Math.random() * Math.PI * 2;
          const phi = Math.acos(2 * Math.random() - 1);
          particlesPos[i * 3] = 1.0 * Math.sin(phi) * Math.cos(angle);
          particlesPos[i * 3 + 1] = 1.0 * Math.sin(phi) * Math.sin(angle);
          particlesPos[i * 3 + 2] = 1.0 * Math.cos(phi);
          particlesVel[i * 3] = (Math.random() - 0.5) * 0.01;
          particlesVel[i * 3 + 1] = (Math.random() - 0.5) * 0.01;
          particlesVel[i * 3 + 2] = (Math.random() - 0.5) * 0.01;
        }
      }
      particlesGeometry.attributes.position.needsUpdate = true;

      core.material.color.setHex(stateConfig.color);
      glow.material.color.setHex(stateConfig.color);
      particles.material.color.setHex(stateConfig.color);
      ring1.material.color.setHex(stateConfig.color);
      ring2.material.color.setHex(stateConfig.color);

      renderer.render(scene, camera);
    };

    animate();

    return () => {
      renderer.dispose();
      containerRef.current!.removeChild(renderer.domElement);
    };
  }, [state]);

  return (
    <div
      ref={containerRef}
      style={{
        width: 220,
        height: 220,
        position: 'relative',
      }}
    />
  );
};

export default React.memo(Orb);
