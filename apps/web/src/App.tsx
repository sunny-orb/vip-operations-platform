import { Navigate, Route, Routes } from 'react-router-dom';
import { CockpitPage } from './CockpitPage';
import { DashboardShell, PageHeader } from './ui/DashboardShell';

const pages = [
  { path: 'cockpit', label: '经营驾驶舱', section: 'management' },
  { path: 'categories', label: '品类分析', section: 'management', source: '商品经营和类目数据' },
  { path: 'products', label: '单品详情 · 到人', section: 'operations', source: '商品和负责人数据' },
  { path: 'returns', label: '退货率分析', section: 'operations', source: '拒退汇总和原因明细' },
  { path: 'inventory', label: '库存补货', section: 'operations', source: '库存和影刀补货结果' },
] satisfies { path: string; label: string; section: 'management' | 'operations'; source?: string }[];

export function App() {
  return (
    <DashboardShell pages={pages}>
      <Routes>
        <Route path="/" element={<Navigate to="/cockpit" replace />} />
        {pages.map((page) => (
          <Route key={page.path} path={`/${page.path}`} element={page.path === 'cockpit' ? <CockpitPage /> : (
            <>
              <PageHeader title={page.label} />
              <div className="dashboard-content"><p className="surface page-status">等待接入{page.source}</p></div>
            </>
          )} />
        ))}
        <Route path="*" element={<Navigate to="/cockpit" replace />} />
      </Routes>
    </DashboardShell>
  );
}
