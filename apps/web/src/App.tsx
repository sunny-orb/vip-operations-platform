import { Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { CockpitPage } from './CockpitPage';

const pages = [
  { path: 'cockpit', title: '经营驾驶舱' },
  { path: 'categories', title: '品类分析', source: '商品经营和类目数据' },
  { path: 'products', title: '单品详情', source: '商品和负责人数据' },
  { path: 'returns', title: '退货率分析', source: '拒退汇总和原因明细' },
  { path: 'inventory', title: '库存补货', source: '库存和影刀补货结果' },
];

export function App() {
  return (
    <div className="layout">
      <header className="site-header">
        <div className="brand">唯品会商品经营看板</div>
        <nav aria-label="看板页面">
          {pages.map((page) => (
            <NavLink key={page.path} to={`/${page.path}`}>
              {page.title}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<Navigate to="/cockpit" replace />} />
          {pages.map((page) => (
            <Route
              key={page.path}
              path={`/${page.path}`}
              element={
                page.path === 'cockpit' ? (
                  <CockpitPage />
                ) : (
                  <>
                    <h1>{page.title}</h1>
                    <p className="panel status">等待接入{page.source}</p>
                  </>
                )
              }
            />
          ))}
          <Route path="*" element={<Navigate to="/cockpit" replace />} />
        </Routes>
      </main>
    </div>
  );
}
