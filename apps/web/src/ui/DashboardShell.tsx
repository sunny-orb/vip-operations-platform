import type { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';

type NavigationPage = { path: string; label: string; section: 'management' | 'operations' };

const navigationSections = [
  { id: 'management', title: '管理视角' },
  { id: 'operations', title: '运营视角' },
] as const;

export function DashboardShell({ pages, children }: { pages: NavigationPage[]; children: ReactNode }) {
  return (
    <div className="dashboard-layout">
      <a className="skip-link" href="#dashboard-main">跳到看板内容</a>
      <aside className="sidebar">
        <header className="sidebar-brand">
          <strong>商品经营看板</strong>
          <span>唯品会</span>
        </header>
        <nav className="sidebar-nav" aria-label="看板页面">
          {navigationSections.map(({ id, title }) => (
            <section className="sidebar-group" key={id} aria-labelledby={`nav-${id}`}>
              <h2 id={`nav-${id}`}>{title}</h2>
              {pages.filter((page) => page.section === id).map((page) => (
                <NavLink key={page.path} to={`/${page.path}`}>{page.label}</NavLink>
              ))}
            </section>
          ))}
        </nav>
        <footer className="sidebar-footer">销售与库存按各自业务日期展示</footer>
      </aside>
      <main className="dashboard-main" id="dashboard-main" tabIndex={-1}>{children}</main>
    </div>
  );
}

export function PageHeader({ title, description, actions }: {
  title: string; description?: string; actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div className="page-header-inner">
        <div className="page-heading">
          <h1>{title}</h1>
          {description && <p>{description}</p>}
        </div>
        {actions}
      </div>
    </header>
  );
}
