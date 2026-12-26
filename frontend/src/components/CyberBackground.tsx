import { useEffect, useMemo, useRef } from "react";

interface BinaryNode {
  id: number;
  value: "0" | "1";
  x: number;
  y: number;
  size: number;
  opacity: number;
  duration: number;
  delay: number;
  driftX: number;
  driftY: number;
  tone: "cyan" | "blue" | "ice";
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  color: string;
}

function seededUnit(seed: number): number {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
}

/**
 * Full-viewport dark cybersecurity backdrop featuring:
 * - Soft ambient electric-blue / cyan lighting
 * - Canvas particle network with proximity connecting lines
 * - Individual hover-interactive floating 0 and 1 binary digits
 */
export function CyberBackground() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const binaryNodes = useMemo<BinaryNode[]>(() => {
    const nodes: BinaryNode[] = [];
    const cols = 10;
    const rows = 7;
    let id = 0;

    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        // Keep the very center slightly sparser so form text remains razor sharp,
        // while keeping digits richly visible around the lock and softly behind the glass.
        const jitterX = (seededUnit(id * 3 + 1) - 0.5) * 6.5;
        const jitterY = (seededUnit(id * 3 + 2) - 0.5) * 8.5;
        const x = Math.min(96, Math.max(3, 5 + (c / (cols - 1)) * 90 + jitterX));
        const y = Math.min(95, Math.max(4, 6 + (r / (rows - 1)) * 88 + jitterY));

        const inCenterCore = x > 36 && x < 64 && y > 34 && y < 74;
        if (inCenterCore && seededUnit(id * 7 + 5) < 0.55) {
          id++;
          continue;
        }

        const tones: BinaryNode["tone"][] = ["cyan", "blue", "ice"];
        nodes.push({
          id,
          value: seededUnit(id * 5 + 3) > 0.48 ? "1" : "0",
          x,
          y,
          size: 13 + Math.round(seededUnit(id * 11 + 4) * 5),
          opacity: inCenterCore ? 0.14 + seededUnit(id * 13) * 0.12 : 0.22 + seededUnit(id * 13) * 0.28,
          duration: 15 + Math.round(seededUnit(id * 17 + 6) * 12),
          delay: -Math.round(seededUnit(id * 19 + 8) * 18),
          driftX: Math.round((seededUnit(id * 23 + 9) - 0.5) * 20),
          driftY: Math.round((seededUnit(id * 29 + 10) - 0.5) * 22),
          tone: tones[id % tones.length],
        });
        id++;
      }
    }
    return nodes;
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    let width = 0;
    let height = 0;
    let particles: Particle[] = [];
    let rafId = 0;

    const buildParticles = (w: number, h: number): Particle[] => {
      const isCompact = w < 768;
      const count = isCompact ? 22 : w < 1200 ? 34 : 46;
      const palette = ["rgba(56, 189, 248, 0.72)", "rgba(34, 211, 238, 0.75)", "rgba(59, 130, 246, 0.68)"];
      return Array.from({ length: count }, (_, idx) => ({
        x: seededUnit(idx * 31 + 2) * w,
        y: seededUnit(idx * 37 + 5) * h,
        vx: (seededUnit(idx * 41 + 7) - 0.5) * (isCompact ? 0.24 : 0.34),
        vy: (seededUnit(idx * 43 + 11) - 0.5) * (isCompact ? 0.24 : 0.34),
        radius: 1.3 + seededUnit(idx * 47 + 13) * 1.6,
        color: palette[idx % palette.length],
      }));
    };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      particles = buildParticles(width, height);
    };

    const drawFrame = () => {
      ctx.clearRect(0, 0, width, height);
      const maxDist = width < 768 ? 115 : 155;

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        if (!prefersReducedMotion) {
          p.x += p.vx;
          p.y += p.vy;
          if (p.x < 0 || p.x > width) p.vx *= -1;
          if (p.y < 0 || p.y > height) p.vy *= -1;
          p.x = Math.max(0, Math.min(width, p.x));
          p.y = Math.max(0, Math.min(height, p.y));
        }

        for (let j = i + 1; j < particles.length; j++) {
          const q = particles[j];
          const dx = p.x - q.x;
          const dy = p.y - q.y;
          const dist = Math.hypot(dx, dy);
          if (dist < maxDist) {
            const alpha = (1 - dist / maxDist) * 0.22;
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle = `rgba(56, 189, 248, ${alpha.toFixed(3)})`;
            ctx.lineWidth = 0.85;
            ctx.stroke();
          }
        }
      }

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.fill();
      }
    };

    const loop = () => {
      if (!document.hidden) {
        drawFrame();
      }
      if (!prefersReducedMotion) {
        rafId = window.requestAnimationFrame(loop);
      }
    };

    resize();
    drawFrame();
    if (!prefersReducedMotion) {
      rafId = window.requestAnimationFrame(loop);
    }

    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <div className="cyber-bg-root" aria-hidden="true">
      <div className="cyber-bg-ambient" />
      <div className="cyber-bg-grid" />
      <canvas ref={canvasRef} className="cyber-bg-canvas" />

      <div className="cyber-binary-layer">
        {binaryNodes.map((node) => (
          <div
            key={node.id}
            className="cyber-binary-anchor"
            style={
              {
                left: `${node.x}%`,
                top: `${node.y}%`,
                "--drift-x": `${node.driftX}px`,
                "--drift-y": `${node.driftY}px`,
                "--float-dur": `${node.duration}s`,
                "--float-delay": `${node.delay}s`,
              } as React.CSSProperties
            }
          >
            <span
              className={`cyber-binary-digit cyber-binary-digit--${node.tone}`}
              style={
                {
                  fontSize: `${node.size}px`,
                  "--base-opacity": node.opacity,
                } as React.CSSProperties
              }
            >
              {node.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
