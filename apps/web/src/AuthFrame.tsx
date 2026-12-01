import type { ReactNode } from 'react';
import './auth.css';

export function AuthFrame({ children }: { children: ReactNode }) {
  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="auth-brand"><span aria-hidden="true">VIP</span><strong>唯品会经营工作台</strong></div>
        <div className="auth-content">{children}</div>
      </section>
    </main>
  );
}

export function FeishuMark() {
  return <svg width="24" height="24" viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M2 5h10l10 12-8 4L2 5Z" fill="#00D6B9" /><path d="M2 12v12c5 6 14 6 20 0l8-11H19l-6 8L2 12Z" fill="#3370FF" /><path d="M12 5h10l8 8H19L12 5Z" fill="#00A6FF" /></svg>;
}
