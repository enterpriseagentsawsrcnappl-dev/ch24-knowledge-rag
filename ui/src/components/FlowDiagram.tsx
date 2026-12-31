import type { CSSProperties } from 'react';

export type NodeLayer = 'client' | 'api' | 'runtime' | 'platform' | 'data';

export interface FlowNode {
  id: string;
  label: string;
  sub: string;
  x: number;
  y: number;
  layer: NodeLayer;
}

export interface FlowEdge {
  from: string;
  to: string;
  delay: number;
}

const NODE_W = 150;
const NODE_H = 62;

const LAYER_CLASS: Record<NodeLayer, string> = {
  client: 'node-client',
  api: 'node-api',
  runtime: 'node-runtime',
  platform: 'node-platform',
  data: 'node-data',
};

/** Points on the node borders: left and right ports for mostly-horizontal links, top and bottom otherwise. */
export function edgePoints(a: FlowNode, b: FlowNode): { x1: number; y1: number; x2: number; y2: number } {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  if (Math.abs(dx) >= Math.abs(dy)) {
    const dir = dx >= 0 ? 1 : -1;
    return { x1: a.x + (dir * NODE_W) / 2, y1: a.y, x2: b.x - (dir * NODE_W) / 2, y2: b.y };
  }
  const dir = dy >= 0 ? 1 : -1;
  return { x1: a.x, y1: a.y + (dir * NODE_H) / 2, x2: b.x, y2: b.y - (dir * NODE_H) / 2 };
}

/**
 * Animated SVG flow. Each link has a dash that marches along it, and a dot that travels from
 * its start to its end. Both use CSS keyframes, and index.css turns them off for reduced motion.
 */
export function FlowDiagram({ label, nodes, edges, viewBox = '0 0 1000 320' }: {
  label: string;
  nodes: FlowNode[];
  edges: FlowEdge[];
  viewBox?: string;
}) {
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  return (
    <figure className="arch">
      <svg viewBox={viewBox} role="img" aria-label={label} className="arch-svg">
        {edges.map((e) => {
          const a = byId[e.from];
          const b = byId[e.to];
          if (!a || !b) return null;
          const p = edgePoints(a, b);
          return (
            <g key={`${e.from}-${e.to}`}>
              <line x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} className="flow-line" style={{ stroke: 'var(--accent)' }} />
              <g transform={`translate(${p.x1} ${p.y1})`}>
                <circle
                  r={5}
                  className="flow-dot"
                  style={{ '--dx': `${p.x2 - p.x1}px`, '--dy': `${p.y2 - p.y1}px`, animationDelay: `${e.delay}s` } as CSSProperties}
                />
              </g>
            </g>
          );
        })}
        {nodes.map((n) => (
          <g key={n.id} className={`arch-node ${LAYER_CLASS[n.layer]}`} transform={`translate(${n.x - NODE_W / 2} ${n.y - NODE_H / 2})`}>
            <rect width={NODE_W} height={NODE_H} rx={12} />
            <text x={NODE_W / 2} y={26} textAnchor="middle" className="node-label">{n.label}</text>
            <text x={NODE_W / 2} y={46} textAnchor="middle" className="node-sub">{n.sub}</text>
          </g>
        ))}
      </svg>
    </figure>
  );
}

export const INGESTION_NODES: FlowNode[] = [
  { id: 'scan', label: 'Scan', sub: 'local folder or S3', x: 110, y: 90, layer: 'client' },
  { id: 'parse', label: 'Parse', sub: 'PDF, DOCX, Markdown', x: 330, y: 90, layer: 'platform' },
  { id: 'normalize', label: 'Normalize', sub: 'whitespace, controls', x: 550, y: 90, layer: 'platform' },
  { id: 'classify', label: 'Classify', sub: 'raw text, before masking', x: 770, y: 90, layer: 'api' },
  { id: 'chunk', label: 'Chunk', sub: '800 chars, 120 overlap', x: 770, y: 230, layer: 'platform' },
  { id: 'mask', label: 'Mask', sub: 'cards, ids, email, phone', x: 550, y: 230, layer: 'api' },
  { id: 'embed', label: 'Embed', sub: 'local hash or Titan V2', x: 330, y: 230, layer: 'runtime' },
  { id: 'index', label: 'Index and publish', sub: 'pgvector and full text', x: 110, y: 230, layer: 'data' },
];

export const INGESTION_EDGES: FlowEdge[] = [
  { from: 'scan', to: 'parse', delay: 0 },
  { from: 'parse', to: 'normalize', delay: 0.5 },
  { from: 'normalize', to: 'classify', delay: 1.0 },
  { from: 'classify', to: 'chunk', delay: 1.5 },
  { from: 'chunk', to: 'mask', delay: 2.0 },
  { from: 'mask', to: 'embed', delay: 2.5 },
  { from: 'embed', to: 'index', delay: 3.0 },
];

export const RETRIEVAL_NODES: FlowNode[] = [
  { id: 'query', label: 'Question', sub: 'identity from headers', x: 100, y: 160, layer: 'client' },
  { id: 'clearance', label: 'Clearance filter', sub: 'before ranking', x: 300, y: 160, layer: 'api' },
  { id: 'vector', label: 'Vector search', sub: 'pgvector cosine, HNSW', x: 520, y: 90, layer: 'data' },
  { id: 'lexical', label: 'Full-text search', sub: 'to_tsquery, GIN index', x: 520, y: 230, layer: 'data' },
  { id: 'rrf', label: 'Rank fusion (RRF)', sub: 'sum of 1 / (60 + rank)', x: 730, y: 160, layer: 'runtime' },
  { id: 'answer', label: 'Grounded answer', sub: 'with citations', x: 900, y: 160, layer: 'platform' },
];

export const RETRIEVAL_EDGES: FlowEdge[] = [
  { from: 'query', to: 'clearance', delay: 0 },
  { from: 'clearance', to: 'vector', delay: 0.6 },
  { from: 'clearance', to: 'lexical', delay: 0.6 },
  { from: 'vector', to: 'rrf', delay: 1.2 },
  { from: 'lexical', to: 'rrf', delay: 1.2 },
  { from: 'rrf', to: 'answer', delay: 1.8 },
];
