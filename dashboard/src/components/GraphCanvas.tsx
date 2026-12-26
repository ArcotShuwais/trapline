// Graph hero. A small force layout, drawn as SVG. No external chart library.

import { useMemo } from "react";
import type { GraphData, GraphEdge } from "../api";

type Point = { x: number; y: number };

const WIDTH = 1000;
const HEIGHT = 620;
const PAD = 70;

function layout(data: GraphData): Map<string, Point> {
  const points = new Map<string, Point>();
  const velocity = new Map<string, Point>();
  const nodes = data.nodes;
  nodes.forEach((node, index) => {
    const angle = (index / Math.max(nodes.length, 1)) * Math.PI * 2;
    const radius = node.kind === "account" ? Math.min(WIDTH, HEIGHT) * 0.28 : Math.min(WIDTH, HEIGHT) * 0.4;
    points.set(node.id, {
      x: WIDTH / 2 + Math.cos(angle) * radius,
      y: HEIGHT / 2 + Math.sin(angle) * radius,
    });
    velocity.set(node.id, { x: 0, y: 0 });
  });

  const pairs: [string, string][] = [];
  data.edges.forEach((edge) => pairs.push([edge.source, edge.target]));
  data.indicator_links.forEach((link) => pairs.push([link.source, link.target]));

  const ideal = 190;
  for (let step = 0; step < 300; step += 1) {
    const cooling = 1 - step / 300;

    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = points.get(nodes[i].id) as Point;
        const b = points.get(nodes[j].id) as Point;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let distance = Math.hypot(dx, dy);
        if (distance < 0.01) {
          dx = (i + 1) * 0.7;
          dy = (j + 1) * 0.9;
          distance = Math.hypot(dx, dy);
        }
        const push = Math.min(26000 / (distance * distance), 34) * cooling;
        const ux = (dx / distance) * push;
        const uy = (dy / distance) * push;
        const va = velocity.get(nodes[i].id) as Point;
        const vb = velocity.get(nodes[j].id) as Point;
        va.x += ux;
        va.y += uy;
        vb.x -= ux;
        vb.y -= uy;
      }
    }

    pairs.forEach(([source, target]) => {
      const a = points.get(source);
      const b = points.get(target);
      if (!a || !b) return;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const distance = Math.max(Math.hypot(dx, dy), 0.01);
      const pull = (distance - ideal) * 0.012 * cooling;
      const ux = (dx / distance) * pull;
      const uy = (dy / distance) * pull;
      const va = velocity.get(source) as Point;
      const vb = velocity.get(target) as Point;
      va.x += ux;
      va.y += uy;
      vb.x -= ux;
      vb.y -= uy;
    });

    nodes.forEach((node) => {
      const point = points.get(node.id) as Point;
      const vel = velocity.get(node.id) as Point;
      vel.x += (WIDTH / 2 - point.x) * 0.0025;
      vel.y += (HEIGHT / 2 - point.y) * 0.0025;
      point.x += Math.max(-24, Math.min(24, vel.x));
      point.y += Math.max(-24, Math.min(24, vel.y));
      vel.x *= 0.72;
      vel.y *= 0.72;
      point.x = Math.max(PAD, Math.min(WIDTH - PAD, point.x));
      point.y = Math.max(PAD, Math.min(HEIGHT - PAD, point.y));
    });
  }

  // Spread the finished layout over the whole canvas so the map fills the panel.
  const xs = [...points.values()].map((point) => point.x);
  const ys = [...points.values()].map((point) => point.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const spanX = Math.max(maxX - minX, 1);
  const spanY = Math.max(maxY - minY, 1);
  const scale = Math.min((WIDTH - PAD * 2) / spanX, (HEIGHT - PAD * 2) / spanY, 2.2);
  points.forEach((point) => {
    point.x = WIDTH / 2 + (point.x - (minX + maxX) / 2) * scale;
    point.y = HEIGHT / 2 + (point.y - (minY + maxY) / 2) * scale;
  });
  return points;
}

function truncate(value: string, size: number): string {
  return value.length > size ? `${value.slice(0, size - 1)}…` : value;
}

export default function GraphCanvas(props: {
  data: GraphData;
  selected: GraphEdge | null;
  onSelect: (edge: GraphEdge | null) => void;
}) {
  const { data } = props;
  const points = useMemo(() => layout(data), [data]);

  const edgeKey = (edge: GraphEdge) => `${edge.source}|${edge.target}|${edge.type}`;
  const selectedKey = props.selected ? edgeKey(props.selected) : "";

  const connected = new Set<string>();
  if (props.selected) {
    connected.add(props.selected.source);
    connected.add(props.selected.target);
  }

  return (
    <div className="graph-wrap">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="xMidYMid meet">
        <defs>
          <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#151a20" strokeWidth="1" />
          </pattern>
        </defs>
        <rect x="0" y="0" width={WIDTH} height={HEIGHT} fill="url(#grid)" />

        {data.indicator_links.map((link, index) => {
          const a = points.get(link.source);
          const b = points.get(link.target);
          if (!a || !b) return null;
          return (
            <line
              key={`ioc-${index}`}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke="rgba(77, 227, 255, 0.22)"
              strokeWidth={1}
            />
          );
        })}

        {data.edges.map((edge) => {
          const a = points.get(edge.source);
          const b = points.get(edge.target);
          if (!a || !b) return null;
          const isSelected = edgeKey(edge) === selectedKey;
          const exact = edge.type === "exact_identifier";
          const width = exact ? 1.4 + edge.strength * 1.8 : 1.1;
          return (
            <g key={edgeKey(edge)}>
              {isSelected ? (
                <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="var(--cyan)" strokeOpacity={0.3} strokeWidth={9} />
              ) : null}
              <line
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke="var(--violet)"
                strokeOpacity={exact ? 0.9 : 0.55}
                strokeWidth={width}
                strokeDasharray={exact ? undefined : "6 5"}
              />
              <line
                className="edge-hit"
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke="transparent"
                strokeWidth={14}
                onClick={() => props.onSelect(isSelected ? null : edge)}
              />
              {exact ? (
                <text
                  x={(a.x + b.x) / 2}
                  y={(a.y + b.y) / 2 - 6}
                  fill="var(--violet)"
                  fontSize={9}
                  fontFamily="var(--mono)"
                  textAnchor="middle"
                  opacity={isSelected ? 1 : 0.8}
                >
                  {edge.strength.toFixed(2)}
                </text>
              ) : null}
            </g>
          );
        })}

        {data.nodes.map((node) => {
          const point = points.get(node.id);
          if (!point) return null;
          const isLinked = connected.has(node.id);
          if (node.kind === "indicator") {
            return (
              <g key={node.id} opacity={props.selected && !isLinked ? 0.45 : 1}>
                <rect
                  x={point.x - 5}
                  y={point.y - 5}
                  width={10}
                  height={10}
                  transform={`rotate(45 ${point.x} ${point.y})`}
                  fill="var(--bg)"
                  stroke="var(--cyan)"
                  strokeWidth={1.2}
                />
                <text
                  x={point.x}
                  y={point.y + 18}
                  fill="var(--ink-dim)"
                  fontSize={9.5}
                  fontFamily="var(--mono)"
                  textAnchor="middle"
                >
                  {truncate(node.label, 22)}
                </text>
              </g>
            );
          }
          return (
            <g key={node.id} opacity={props.selected && !isLinked ? 0.5 : 1}>
              <rect
                x={point.x - 100}
                y={point.y - 22}
                width={200}
                height={44}
                rx={4}
                fill="var(--panel-2)"
                stroke={isLinked ? "var(--cyan)" : "var(--line-strong)"}
                strokeWidth={1}
              />
              <text x={point.x - 90} y={point.y - 6} fill="var(--ink-dim)" fontSize={8.5} fontFamily="var(--sans)">
                {node.platform.toUpperCase()}
              </text>
              <text x={point.x - 90} y={point.y + 12} fill="var(--ink)" fontSize={11} fontFamily="var(--mono)">
                {truncate(node.label, 26)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
