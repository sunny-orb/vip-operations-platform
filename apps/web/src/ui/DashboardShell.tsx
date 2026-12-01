import { useState, type ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import { DataUpdates } from './DataUpdates';
import { AccountMenu } from '../auth';

const navigationIcons = {
  cockpit: <path d="M3 17v-4m5 4V9m5 8V6m5 11V3M2 20h18" />,
  categories: <><rect x="3" y="3" width="6" height="6" rx="1" /><rect x="13" y="3" width="6" height="6" rx="1" /><rect x="3" y="13" width="6" height="6" rx="1" /><rect x="13" y="13" width="6" height="6" rx="1" /></>,
  products: <><rect x="5" y="3" width="12" height="16" rx="2" /><path d="M8 8h6m-6 4h6m-6 4h3" /></>,
  returns: <path d="m8 5-5 5 5 5m-5-5h11a5 5 0 0 1 0 10h-3" />,
  inventory: <><path d="M3 7l8-4 8 4v9l-8 4-8-4Z" /><path d="m3 7 8 4 8-4m-8 4v9" /></>,
};

type NavigationPage = {
  path: keyof typeof navigationIcons;
  label: string;
  section: 'management' | 'operations';
};

const navigationSections = [
  { id: 'management', title: '管理视角' },
  { id: 'operations', title: '运营视角' },
] as const;

export function DashboardShell({ pages, children }: { pages: NavigationPage[]; children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const toggleLabel = collapsed ? '展开侧栏' : '收起侧栏';
  return (
    <div className="dashboard-layout" data-sidebar-collapsed={collapsed}>
      <a className="skip-link" href="#dashboard-main">跳到看板内容</a>
      <aside className="sidebar">
        <header className="sidebar-brand">
          <strong>商品经营看板</strong>
          <span>唯品会</span>
        </header>
        <nav className="sidebar-nav" id="dashboard-navigation" aria-label="看板页面">
          {navigationSections.map(({ id, title }) => (
            <section className="sidebar-group" key={id} aria-labelledby={`nav-${id}`}>
              <h2 id={`nav-${id}`}>{title}</h2>
              {pages.filter((page) => page.section === id).map((page) => (
                <NavLink key={page.path} to={`/${page.path}`} aria-label={page.label} title={collapsed ? page.label : undefined}>
                  <svg className="sidebar-icon sidebar-link-icon" viewBox="0 0 22 22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    {navigationIcons[page.path]}
                  </svg>
                  <span className="sidebar-link-label">{page.label}</span>
                </NavLink>
              ))}
            </section>
          ))}
        </nav>
        <AccountMenu />
        <footer className="sidebar-footer">
          <button
            className="sidebar-toggle"
            type="button"
            aria-label={toggleLabel}
            aria-expanded={!collapsed}
            aria-controls="dashboard-navigation"
            title={toggleLabel}
            onClick={() => setCollapsed((current) => !current)}
          >
            <svg className="sidebar-toggle-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M2 3.5h20M9 9.2h12.5M9 14.8h12.5M2 20.5h20" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
              <path d={collapsed ? 'M3 8.5 7.5 12 3 15.5Z' : 'M6.5 8.5 2 12l4.5 3.5Z'} fill="currentColor" />
            </svg>
            <span className="sidebar-toggle-label">{toggleLabel}</span>
          </button>
          <p className="sidebar-note">销售与库存按各自业务日期展示</p>
        </footer>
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
        <div className="page-header-actions">
          {actions}
          <DataUpdates />
        </div>
      </div>
    </header>
  );
}
