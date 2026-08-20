// Small SVG glyphs mirroring the Cytoscape node `shape` keywords used in
// stylesheet.ts, so the legend and detail panel show the SAME silhouette
// the canvas actually draws — a mismatch there would undermine the whole
// "spot a wrong mapping by eye" premise (KG-VIZ-SPEC §3).
import type { ReactNode } from 'react';

interface ShapeIconProps {
  shape: string;
  color: string;
  size?: number;
  dashed?: boolean;
}

export function ShapeIcon({ shape, color, size = 16, dashed = false }: ShapeIconProps) {
  const s = size;
  const stroke = dashed ? color : 'none';
  const common = { fill: color, stroke, strokeWidth: dashed ? 1.5 : 0, strokeDasharray: dashed ? '2,2' : undefined };

  let shapeEl: ReactNode;
  switch (shape) {
    case 'ellipse':
      shapeEl = <ellipse cx={s / 2} cy={s / 2} rx={s / 2 - 1} ry={s / 2 - 1} {...common} />;
      break;
    case 'round-rectangle':
      shapeEl = <rect x={1} y={2} width={s - 2} height={s - 4} rx={3} {...common} />;
      break;
    case 'hexagon':
      shapeEl = <polygon points={hexPoints(s)} {...common} />;
      break;
    case 'pentagon':
      shapeEl = <polygon points={polyPoints(s, 5, -90)} {...common} />;
      break;
    case 'diamond':
      shapeEl = <polygon points={`${s / 2},1 ${s - 1},${s / 2} ${s / 2},${s - 1} 1,${s / 2}`} {...common} />;
      break;
    case 'triangle':
      shapeEl = <polygon points={`${s / 2},1 ${s - 1},${s - 1} 1,${s - 1}`} {...common} />;
      break;
    case 'star':
      shapeEl = <polygon points={starPoints(s)} {...common} />;
      break;
    case 'barrel':
      shapeEl = <rect x={1} y={2} width={s - 2} height={s - 4} rx={s / 2 - 2} ry={4} {...common} />;
      break;
    case 'rhomboid':
      shapeEl = <polygon points={`${s * 0.35},1 ${s - 1},1 ${s * 0.65},${s - 1} 1,${s - 1}`} {...common} />;
      break;
    case 'octagon':
      shapeEl = <polygon points={polyPoints(s, 8, -90 - 22.5)} {...common} />;
      break;
    default:
      shapeEl = <circle cx={s / 2} cy={s / 2} r={s / 2 - 1} {...common} />;
  }

  return (
    <svg width={s} height={s} viewBox={`0 0 ${s} ${s}`} aria-hidden="true" className="flex-none">
      {shapeEl}
    </svg>
  );
}

function polyPoints(size: number, sides: number, startDeg: number): string {
  const r = size / 2 - 1;
  const cx = size / 2;
  const cy = size / 2;
  const pts: string[] = [];
  for (let i = 0; i < sides; i++) {
    const deg = startDeg + (360 / sides) * i;
    const rad = (deg * Math.PI) / 180;
    pts.push(`${cx + r * Math.cos(rad)},${cy + r * Math.sin(rad)}`);
  }
  return pts.join(' ');
}

function hexPoints(size: number): string {
  return polyPoints(size, 6, -90);
}

function starPoints(size: number): string {
  const outer = size / 2 - 1;
  const inner = outer * 0.45;
  const cx = size / 2;
  const cy = size / 2;
  const pts: string[] = [];
  for (let i = 0; i < 10; i++) {
    const r = i % 2 === 0 ? outer : inner;
    const deg = -90 + i * 36;
    const rad = (deg * Math.PI) / 180;
    pts.push(`${cx + r * Math.cos(rad)},${cy + r * Math.sin(rad)}`);
  }
  return pts.join(' ');
}
