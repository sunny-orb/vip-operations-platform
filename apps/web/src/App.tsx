import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes, useSearchParams } from 'react-router-dom';
import { CockpitPage } from './CockpitPage';
import { DashboardShell } from './ui/DashboardShell';
import { DashboardRangeProvider } from './ui/OperationsUI';
import { AuthProvider, LoginPage, RequireAuth } from './auth';

const CategoriesPage = lazy(() => import('./ProductPages').then(({ CategoriesPage }) => ({ default: CategoriesPage })));
const ProductsPage = lazy(() => import('./ProductPages').then(({ ProductsPage }) => ({ default: ProductsPage })));
const ReturnsPage = lazy(() => import('./ReturnsPage').then(({ ReturnsPage }) => ({ default: ReturnsPage })));
const InventoryPage = lazy(() => import('./InventoryPage').then(({ InventoryPage }) => ({ default: InventoryPage })));
const LoginPlayground = import.meta.env.DEV ? lazy(() => import('./LoginPlayground.prototype')) : null;

const pages = [
  { path: 'cockpit', label: '经营驾驶舱', section: 'management', component: CockpitPage },
  { path: 'categories', label: '品类分析', section: 'management', component: CategoriesPage },
  { path: 'products', label: '单品详情 · 到人', section: 'operations', component: ProductsPage },
  { path: 'returns', label: '退货率分析', section: 'operations', component: ReturnsPage },
  { path: 'inventory', label: '库存补货', section: 'operations', component: InventoryPage },
] as const;

export function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginEntry />} />
        <Route path="/*" element={<RequireAuth><Dashboard /></RequireAuth>} />
      </Routes>
    </AuthProvider>
  );
}

function LoginEntry() {
  const [params] = useSearchParams();
  if (LoginPlayground && params.get('playground') === '1') {
    return <Suspense fallback={<p className="auth-status">正在打开设计预览…</p>}><LoginPlayground /></Suspense>;
  }
  return <LoginPage />;
}

function Dashboard() {
  return (
    <DashboardRangeProvider>
      <DashboardShell pages={[...pages]}>
        <Suspense fallback={<div className="dashboard-content"><p className="surface page-status" role="status">正在加载页面</p></div>}>
          <Routes>
            <Route path="/" element={<Navigate to="/cockpit" replace />} />
            {pages.map(({ path, component: Page }) => (
              <Route key={path} path={`/${path}`} element={<Page />} />
            ))}
            <Route path="*" element={<Navigate to="/cockpit" replace />} />
          </Routes>
        </Suspense>
      </DashboardShell>
    </DashboardRangeProvider>
  );
}
