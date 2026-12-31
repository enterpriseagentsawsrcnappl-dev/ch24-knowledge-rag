import { useMemo, useState } from 'react';
import { GLOSSARY } from '../content/glossary';
import { Card, StatusCard } from '../components/ui';

export function GlossaryPage() {
  const [filter, setFilter] = useState('');
  const shown = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return GLOSSARY;
    return GLOSSARY.filter((t) => `${t.term} ${t.definition} ${t.location}`.toLowerCase().includes(q));
  }, [filter]);

  return (
    <>
      <div className="grid grid-2" style={{ marginBottom: 16 }}>
        <StatusCard label="Terms" value={GLOSSARY.length} hint="Each one names its place in the code" tone="info" />
        <Card title="Filter">
          <label htmlFor="glossary-filter" className="small muted">Search the glossary</label>
          <input id="glossary-filter" type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="for example: RRF, clearance, tombstone" />
          <p className="small muted" aria-live="polite">{shown.length} shown</p>
        </Card>
      </div>
      <Card>
        <dl>
          {shown.map((t) => (
            <div className="term" key={t.term}>
              <dt>{t.term}</dt>
              <dd>{t.definition}</dd>
              <dd className="where">Where: <code>{t.location}</code></dd>
            </div>
          ))}
        </dl>
      </Card>
    </>
  );
}
