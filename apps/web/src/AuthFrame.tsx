import type { ReactNode } from 'react';
import './auth.css';

export function AuthFrame({ children }: { children: ReactNode }) {
  return (
    <main className="auth-page">
      <div className="auth-background" aria-hidden="true" />
      <div className="auth-edge-mark"><span aria-hidden="true">VIP</span><span>唯品会运营平台</span><i aria-hidden="true" /></div>
      <section className="auth-card">
        <span className="auth-vip-mark" aria-hidden="true">VIP</span>
        <div className="auth-content">{children}</div>
      </section>
      <WorkspaceSummary />
    </main>
  );
}

function WorkspaceSummary() {
  return (
    <ul className="auth-small-labels" aria-label="工作台内容">
      <li><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d="M4 20h16M7 16v-4m5 4V8m5 8V4" /><path d="m5 7 6-4" /></svg>销售表现</li>
      <li><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Zm-8 4.5 8 4.5 8-4.5M12 12v9M8 5.3l8 4.5" /></svg>商品经营</li>
      <li><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d="M4 4v16M20 4v16M4 10h16M4 18h16" /><rect x="7" y="4" width="5" height="6" rx="1" /><rect x="12" y="12" width="5" height="6" rx="1" /></svg>库存协同</li>
    </ul>
  );
}
