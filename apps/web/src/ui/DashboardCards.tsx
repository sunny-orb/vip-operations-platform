import type { ReactNode } from 'react';

export function MetricCard({ label, value, exactValue, note, compact = false, featured = false, tone }: {
  label: string; value: ReactNode; exactValue?: string; note?: ReactNode;
  compact?: boolean; featured?: boolean; tone?: 'positive' | 'negative';
}) {
  return (
    <div className={`surface metric-card${compact ? ' metric-card--compact' : ''}${featured ? ' metric-card--featured' : ''}`}>
      <dt>{label}</dt>
      <dd title={exactValue} className={value === '—' ? 'metric-placeholder' : undefined}>{value}</dd>
      {note && <dd className="metric-note" data-tone={tone}>{note}</dd>}
    </div>
  );
}

export function MetricStrip({ label, columns = 4, children }: {
  label: string; columns?: 3 | 4; children: ReactNode;
}) {
  return (
    <dl className={`surface metrics-grid metric-strip${columns === 3 ? ' metric-strip--three' : ''}`} aria-label={label}>
      {children}
    </dl>
  );
}

export function TableScroll({ label, children, className = '' }: {
  label: string; children: ReactNode; className?: string;
}) {
  return <div className={`table-scroll ${className}`} tabIndex={0} role="region" aria-label={label}>{children}</div>;
}

export function Panel({ title, description, children, className = '' }: {
  title: string; description?: string; children?: ReactNode; className?: string;
}) {
  return (
    <section className={`surface dashboard-panel ${className}`} aria-label={title}>
      <h2>{title}</h2>
      {description && <p className="panel-description">{description}</p>}
      {children}
    </section>
  );
}
