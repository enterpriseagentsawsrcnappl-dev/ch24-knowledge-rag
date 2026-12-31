import { LAYOUT, REQUEST_FLOW } from '../content/codeExplainer';
import { Card } from '../components/ui';

export function CodeExplainerPage() {
  return (
    <>
      <h2>Code layout, file by file</h2>
      <div className="grid grid-2" style={{ marginBottom: 16 }}>
        {LAYOUT.map((section, i) => (
          <Card key={section.file} title={<code>{section.file}</code>} delay={i * 30}>
            <p className="small">{section.purpose}</p>
            <pre className="snippet" aria-label={`Excerpt from ${section.file}`}>{section.excerpt}</pre>
          </Card>
        ))}
      </div>

      <h2>Request flow</h2>
      <p className="muted small">Each step names the file where it happens. The excerpts are copied from those files.</p>
      <ol className="list">
        {REQUEST_FLOW.map((step) => (
          <li key={step.step}>
            <p style={{ margin: '0 0 6px' }}>{step.step}</p>
            <div className="small muted"><code>{step.file}</code></div>
            <pre className="snippet" style={{ marginTop: 6 }}>{step.excerpt}</pre>
          </li>
        ))}
      </ol>
    </>
  );
}
