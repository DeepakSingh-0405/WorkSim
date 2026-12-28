"use client";

import { useEffect, useRef } from "react";

const PHI = (1 + Math.sqrt(5)) / 2;

const RAW_VERTICES = [
  [-1, PHI, 0], [1, PHI, 0], [-1, -PHI, 0], [1, -PHI, 0],
  [0, -1, PHI], [0, 1, PHI], [0, -1, -PHI], [0, 1, -PHI],
  [PHI, 0, -1], [PHI, 0, 1], [-PHI, 0, -1], [-PHI, 0, 1],
].map(([x, y, z]) => {
  const len = Math.hypot(x, y, z);
  return [x / len, y / len, z / len];
});

const EDGES = [
  [0, 1], [0, 5], [0, 7], [0, 10], [0, 11],
  [1, 5], [1, 7], [1, 8], [1, 9],
  [2, 3], [2, 4], [2, 6], [2, 10], [2, 11],
  [3, 4], [3, 6], [3, 8], [3, 9],
  [4, 5], [4, 9], [4, 11],
  [5, 9], [5, 11],
  [6, 7], [6, 8], [6, 10],
  [7, 8], [7, 10],
  [8, 9],
  [10, 11],
];

export function DarkGeoCanvas({
  accentColor = "#ffffff",
  opacity = 0.42,
  className = "",
}) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext("2d");
    if (!ctx) return undefined;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let rafId = 0;
    let angleY = 0.4;
    let angleX = 0.3;

    function resize() {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.floor(rect.width * dpr));
      canvas.height = Math.max(1, Math.floor(rect.height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function drawFrame() {
      const width = canvas.clientWidth || 320;
      const height = canvas.clientHeight || 320;
      ctx.clearRect(0, 0, width, height);

      const cx = width * 0.5;
      const cy = height * 0.5;
      const radius = Math.min(width, height) * 0.36;

      const cosY = Math.cos(angleY);
      const sinY = Math.sin(angleY);
      const cosX = Math.cos(angleX);
      const sinX = Math.sin(angleX);

      const projected = RAW_VERTICES.map(([vx, vy, vz]) => {
        const x1 = vx * cosY - vz * sinY;
        const z1 = vx * sinY + vz * cosY;
        const y2 = vy * cosX - z1 * sinX;
        const z2 = vy * sinX + z1 * cosX;
        const depth = 2.6 / (2.6 - z2 * 0.65);
        return {
          x: cx + x1 * radius * depth,
          y: cy + y2 * radius * depth,
          z: z2,
        };
      });

      // Outer faint dark obsidian ring
      ctx.beginPath();
      ctx.arc(cx, cy, radius * 1.18, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(255, 255, 255, 0.06)";
      ctx.lineWidth = 1;
      ctx.stroke();

      for (const [a, b] of EDGES) {
        const p1 = projected[a];
        const p2 = projected[b];
        const avgZ = (p1.z + p2.z) * 0.5;
        const depthAlpha = Math.max(0.08, Math.min(0.65, (avgZ + 1) * 0.28));
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.strokeStyle = avgZ > 0.25 ? accentColor : "rgba(255, 255, 255, 0.35)";
        ctx.globalAlpha = depthAlpha * opacity * 2.1;
        ctx.lineWidth = avgZ > 0.25 ? 1.1 : 0.75;
        ctx.stroke();
      }

      for (const pt of projected) {
        const nodeAlpha = Math.max(0.12, (pt.z + 1) * 0.45) * opacity * 1.8;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, pt.z > 0.2 ? 2.1 : 1.3, 0, Math.PI * 2);
        ctx.fillStyle = pt.z > 0.3 ? accentColor : "#ffffff";
        ctx.globalAlpha = Math.min(0.9, nodeAlpha);
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      if (!reducedMotion) {
        angleY += 0.0028;
        angleX += 0.0014;
        rafId = window.requestAnimationFrame(drawFrame);
      }
    }

    resize();
    drawFrame();

    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
    observer?.observe(canvas);

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      observer?.disconnect();
    };
  }, [accentColor, opacity]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={`pointer-events-none block h-full w-full ${className}`}
    />
  );
}
