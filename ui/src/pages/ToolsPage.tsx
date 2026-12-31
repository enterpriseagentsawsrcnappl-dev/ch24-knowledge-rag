import { NOT_USED, TOOL_GROUPS } from '../content/tools';
import { Card, StatusCard } from '../components/ui';

export function ToolsPage() {
  const total = TOOL_GROUPS.reduce((n, g) => n + g.tools.length, 0);
  return (
    <>
      <div className="grid grid-2" style={{ marginBottom: 16 }}>
        <StatusCard label="Tools and frameworks" value={total} hint="Versions from pyproject.toml and the UI lock file" tone="info" />
        <StatusCard label="Cloud services" value="AWS adapters" hint="Amazon Bedrock and S3, off unless configured; no Azure" tone="neutral" delay={60} />
      </div>
      {TOOL_GROUPS.map((group, gi) => (
        <section key={group.title} style={{ marginBottom: 16 }}>
          <h2>{group.title}</h2>
          <div className="grid grid-3">
            {group.tools.map((tool, i) => (
              <Card key={tool.name} className="tool-card" delay={gi * 40 + i * 30}>
                <h3>{tool.name}</h3>
                <div className="version">{tool.version}</div>
                <p className="small" style={{ margin: 0 }}>{tool.role}</p>
                <div className="small muted">{tool.where}</div>
              </Card>
            ))}
          </div>
        </section>
      ))}
      <Card title="Not used">
        <ul className="list">
          {NOT_USED.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </Card>
    </>
  );
}
