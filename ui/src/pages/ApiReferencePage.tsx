import { useEffect, useMemo, useState } from 'react';
import { describeError } from '../api/client';
import { listOperations, type ApiOperation, type OpenApiDoc } from '../api/openapi';
import { Banner, Card, PageHeader, Pill, StatusCard } from '../components/ui';

/** Renders every operation in /openapi.json: method, path, summary, tags and the request and response models. */
export function ApiReferencePage() {
  const [ops, setOps] = useState<ApiOperation[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch('/openapi.json', { headers: { Accept: 'application/json' } })
      .then(async (res) => {
        if (!res.ok) throw new Error(`The OpenAPI document returned HTTP ${res.status}`);
        return (await res.json()) as OpenApiDoc;
      })
      .then((doc) => {
        if (!cancelled) setOps(listOperations(doc));
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const byMethod = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const op of ops ?? []) counts[op.method] = (counts[op.method] ?? 0) + 1;
    return counts;
  }, [ops]);

  return (
    <>
      <PageHeader
        eyebrow="API reference"
        title="Every operation in the API"
        subtitle="Read from the OpenAPI document that FastAPI serves at /openapi.json. Swagger UI, with try-it-out, is at /docs."
        actions={<a className="btn btn-primary" href="/docs" target="_blank" rel="noreferrer">Open Swagger UI</a>}
      />

      {error && <Banner tone="bad">{error}</Banner>}

      {ops && (
        <div className="grid grid-4" style={{ marginBottom: 16 }}>
          <StatusCard label="Operations" value={ops.length} hint="Every route in app/main.py" tone="info" />
          <StatusCard label="GET" value={byMethod.GET ?? 0} hint="Reads" tone="good" delay={60} />
          <StatusCard label="POST" value={byMethod.POST ?? 0} hint="Creates, searches, answers" tone="info" delay={120} />
          <StatusCard label="DELETE" value={byMethod.DELETE ?? 0} hint="Tombstones a document" tone="bad" delay={180} />
        </div>
      )}

      {!ops && !error && <Card title="Loading"><p className="muted">Reading /openapi.json</p></Card>}

      {ops && (
        <ul className="list" aria-label="API operations">
          {ops.map((op, i) => (
            <li key={`${op.method} ${op.path}`} className="enter" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}>
              <div className="spread" style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                <span className={`method method-${op.method.toLowerCase()}`}>{op.method}</span>
                <code className="wrap-text">{op.path}</code>
                {op.tags.map((t) => (
                  <Pill key={t} tone="neutral">{t}</Pill>
                ))}
              </div>
              <p style={{ margin: '6px 0 4px' }}>{op.summary}</p>
              <div className="small muted">
                Request: <code>{op.requestModel ?? 'none'}</code> · Response: <code>{op.responseModel ?? 'none'}</code> · Statuses: {op.statuses.join(', ')}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
