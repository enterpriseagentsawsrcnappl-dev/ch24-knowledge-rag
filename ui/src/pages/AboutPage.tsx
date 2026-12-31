import { ACCEPTANCE, IMPLEMENTED, NOT_EXERCISED, PRD_PATH, PRD_TITLE, PURPOSE } from '../content/about';
import { Card, Pill } from '../components/ui';

/** Shows `code` spans from the quoted text as code, and leaves the rest as plain text. */
function inline(text: string) {
  return text.split('`').map((part, i) => (i % 2 === 1 ? <code key={i}>{part}</code> : part));
}

const TONE: Record<string, 'good' | 'warn' | 'info'> = {
  'Met offline': 'good',
  Placeholder: 'warn',
  'Not run': 'info',
};

export function AboutPage() {
  return (
    <div className="grid grid-2">
      <Card title="Purpose" delay={0}>
        <p>{PURPOSE}</p>
        <p className="small muted">PRD: <span className="file-path">{PRD_PATH}</span> ({PRD_TITLE}). The PRD sits in the course folder beside the chapter projects.</p>
        <p className="small muted">Synthetic data only. Passwords in docker-compose.yml are local demo values.</p>
      </Card>

      <Card title="Recall target" delay={60} aside={<Pill tone="warn">Placeholder</Pill>}>
        <p>
          The recall target is a placeholder. It is not a number in this build. PRD section 8 requires a target agreed
          with the knowledge owner before build.
        </p>
        <p className="small muted">
          Set <code>KNOWLEDGE_RETRIEVAL_RECALL_TARGET</code> to a fraction between 0 and 1 once it is agreed. It is unset
          here, so the recall endpoint reports <code>meets_target: null</code>.
        </p>
      </Card>

      <Card title="What is implemented" delay={120}>
        <ul className="list">
          {IMPLEMENTED.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </Card>

      <Card title="What is not exercised" delay={180}>
        <p className="small muted">Quoted from the README section &ldquo;Not exercised&rdquo;.</p>
        <ul className="list">
          {NOT_EXERCISED.map((item) => (
            <li key={item}>{inline(item)}</li>
          ))}
        </ul>
      </Card>

      <Card title="Acceptance criteria" delay={240}>
        <ul className="list">
          {ACCEPTANCE.map((c) => (
            <li key={c.criterion}>
              <div className="spread" style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                <strong>{c.criterion}</strong>
                <Pill tone={TONE[c.status] ?? 'info'}>{c.status}</Pill>
              </div>
              <div className="small muted">{c.evidence}</div>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
