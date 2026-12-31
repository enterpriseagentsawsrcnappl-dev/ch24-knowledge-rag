import type { CSSProperties, ReactNode } from 'react';

export function PageHeader({ eyebrow, title, subtitle, actions }: {
  eyebrow?: string;
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {subtitle && <p className="subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Card({ title, aside, children, delay = 0, className = '' }: {
  title?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  return (
    <section className={`card enter ${className}`} style={{ animationDelay: `${delay}ms` } as CSSProperties}>
      {(title || aside) && (
        <div className="card-head">
          {title && <h2>{title}</h2>}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

/** Infographic status tile: a value with a coloured bar and a short hint. */
export function StatusCard({ label, value, hint, tone = 'info', delay = 0 }: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: 'good' | 'warn' | 'bad' | 'info' | 'neutral';
  delay?: number;
}) {
  return (
    <Card className={`kpi kpi-${tone}`} delay={delay}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      {hint && <div className="kpi-hint">{hint}</div>}
    </Card>
  );
}

export function Pill({ tone, children }: { tone: 'good' | 'warn' | 'bad' | 'info' | 'neutral'; children: ReactNode }) {
  const cls = tone === 'neutral' ? 'pill-neutral' : `pill-${tone}`;
  return (
    <span className={`pill ${cls}`}>
      <span className="pill-dot" aria-hidden="true" />
      {children}
    </span>
  );
}

export function Banner({ tone, children }: { tone: 'good' | 'bad' | 'info'; children: ReactNode }) {
  return <div className={`banner banner-${tone}`} role="status">{children}</div>;
}
