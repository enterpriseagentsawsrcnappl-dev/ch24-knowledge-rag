import { useEffect, useState } from 'react';
import { apiRequest, describeError } from '../api/client';
import type { BuildMeta, Collection, SearchResult } from '../api/types';
import { FlowDiagram, INGESTION_EDGES, INGESTION_NODES, RETRIEVAL_EDGES, RETRIEVAL_NODES } from '../components/FlowDiagram';
import { Banner, Card, PageHeader, Pill, StatusCard } from '../components/ui';
import { PURPOSE } from '../content/about';
import { useIdentity } from '../identity';

interface Loaded {
  build: BuildMeta | null;
  collections: Collection[];
  error: string | null;
}

export function OverviewPage() {
  const { identity } = useIdentity();
  const [loaded, setLoaded] = useState<Loaded>({ build: null, collections: [], error: null });
  const [selected, setSelected] = useState<string>('');
  const [query, setQuery] = useState('How many days of annual leave do employees get?');
  const [result, setResult] = useState<SearchResult | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      apiRequest<BuildMeta>('/health/ready', { identity }),
      apiRequest<Collection[]>('/v1/collections', { identity }),
    ])
      .then(([build, collections]) => {
        if (cancelled) return;
        setLoaded({ build, collections, error: null });
        setSelected((current) => current || collections[0]?.id || '');
      })
      .catch((err: unknown) => {
        if (!cancelled) setLoaded({ build: null, collections: [], error: describeError(err) });
      });
    return () => {
      cancelled = true;
    };
  }, [identity]);

  const totals = loaded.collections.reduce(
    (acc, c) => ({ docs: acc.docs + c.document_count, chunks: acc.chunks + c.chunk_count }),
    { docs: 0, chunks: 0 },
  );

  async function run(kind: 'search' | 'answer') {
    if (!selected) return;
    setBusy(true);
    setActionError(null);
    try {
      if (kind === 'search') {
        setAnswer(null);
        setResult(await apiRequest<SearchResult>(`/v1/collections/${selected}/search`, {
          method: 'POST', body: { query, top_k: 5 }, identity,
        }));
      } else {
        const out = await apiRequest<{ answer: string; grounded: boolean }>(`/v1/collections/${selected}/answers`, {
          method: 'POST', body: { question: query }, identity,
        });
        setResult(null);
        setAnswer(out.grounded ? out.answer : `${out.answer} (no cleared source)`);
      }
    } catch (err) {
      setActionError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Overview"
        title="Enterprise knowledge ingestion and hybrid retrieval"
        subtitle={PURPOSE}
      />

      {loaded.error && <Banner tone="bad">Could not load the platform status: {loaded.error}</Banner>}

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <StatusCard
          label="Service"
          value={loaded.build?.status ?? '...'}
          hint={loaded.build ? `${loaded.build.embedding_provider} embedder, ${loaded.build.embedding_dimensions} dimensions` : 'Waiting for /health/ready'}
          tone={loaded.build?.status === 'ok' || loaded.build?.status === 'ready' ? 'good' : 'neutral'}
        />
        <StatusCard label="Collections" value={loaded.collections.length} hint={`Readable as ${identity.roles[0]}`} tone="info" delay={60} />
        <StatusCard label="Documents" value={totals.docs} hint="Live documents across collections" tone="info" delay={120} />
        <StatusCard
          label="Recall target"
          value="Not set"
          hint="Placeholder: to be agreed with the knowledge owner"
          tone="warn"
          delay={180}
        />
      </div>

      <Card title="How a document becomes an answer" delay={120}>
        <p className="muted small">Ingestion runs once per upload. Retrieval runs for every question, and the clearance filter runs before ranking.</p>
        <FlowDiagram label="Ingestion pipeline from scan to index" nodes={INGESTION_NODES} edges={INGESTION_EDGES} />
        <FlowDiagram label="Hybrid retrieval from question to grounded answer" nodes={RETRIEVAL_NODES} edges={RETRIEVAL_EDGES} />
      </Card>

      <div className="grid grid-2" style={{ marginTop: 16 }}>
        <Card title="Collections" delay={160} aside={<Pill tone="info">{identity.roles[0]}</Pill>}>
          {loaded.collections.length === 0 ? (
            <p className="muted">No collections are readable for this role.</p>
          ) : (
            <ul className="list">
              {loaded.collections.map((c) => (
                <li key={c.id}>
                  <strong>{c.name}</strong>
                  <div className="small muted">
                    {c.document_count} documents, {c.chunk_count} chunks, {c.embedding_dimensions} dimensions
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Try a question" delay={200}>
          <form onSubmit={(e) => { e.preventDefault(); void run('search'); }} aria-label="Question form">
            <div className="field">
              <label htmlFor="collection">Collection</label>
              <select id="collection" value={selected} onChange={(e) => setSelected(e.target.value)}>
                {loaded.collections.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="question">Question</label>
              <input id="question" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <div className="page-actions">
              <button className="btn btn-primary" type="submit" disabled={busy || !selected}>Search</button>
              <button className="btn" type="button" disabled={busy || !selected} onClick={() => void run('answer')}>
                Ask (grounded answer)
              </button>
            </div>
          </form>
          {actionError && <Banner tone="bad">{actionError}</Banner>}
          {answer && <div className="answer" style={{ marginTop: 12 }}>{answer}</div>}
          {result && (
            <ol className="list" style={{ marginTop: 12 }}>
              {result.hits.length === 0 && <li className="muted">No cleared chunk matched.</li>}
              {result.hits.map((h) => (
                <li key={h.chunk_id}>
                  <strong className="wrap-text">{h.citation}</strong>{' '}
                  <Pill tone={h.classification === 'internal' ? 'info' : 'warn'}>{h.classification}</Pill>
                  <div className="hit-content">{h.content}</div>
                  <div className="score small muted">score {h.score.toFixed(4)} (vector {h.vector_score.toFixed(3)}, lexical {h.lexical_score.toFixed(3)})</div>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </>
  );
}
