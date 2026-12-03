import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { Navigate, useLocation, useSearchParams } from 'react-router-dom';
import { SESSION_EXPIRED } from './api-fetch';
import { AuthFrame } from './AuthFrame';

type User = { name: string; avatar_url: string };
type Session = { configured: boolean; user: User | null };
type AuthState = Session & { loading: boolean; error: boolean; reload: () => void; logout: () => Promise<void> };
const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({ configured: false, user: null });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const generation = useRef(0);

  const reload = useCallback(async (signal?: AbortSignal) => {
    const request = ++generation.current;
    setLoading(true);
    setError(false);
    try {
      const response = await fetch('/api/v1/auth/session', { signal, credentials: 'same-origin', cache: 'no-store' });
      if (!response.ok) throw new Error('Session unavailable');
      const result: Session = await response.json();
      if (!signal?.aborted && request === generation.current) setSession(result);
    } catch {
      if (!signal?.aborted && request === generation.current) setError(true);
    } finally {
      if (!signal?.aborted && request === generation.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void reload(controller.signal);
    const expired = () => {
      generation.current++;
      setSession({ configured: true, user: null });
      setLoading(false);
      setError(false);
    };
    window.addEventListener(SESSION_EXPIRED, expired);
    return () => {
      controller.abort();
      window.removeEventListener(SESSION_EXPIRED, expired);
    };
  }, [reload]);

  async function logout() {
    generation.current++;
    const response = await fetch('/api/v1/auth/logout', { method: 'POST', credentials: 'same-origin' });
    if (!response.ok && response.status !== 401) throw new Error('Logout failed');
    setSession({ configured: true, user: null });
  }

  return <AuthContext.Provider value={{ ...session, loading, error, reload: () => { void reload(); }, logout }}>{children}</AuthContext.Provider>;
}

function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error('Missing authentication provider');
  return auth;
}

function safeReturnPath(value: string | null) {
  if (!value || value.length > 2048 || /[\\\x00-\x1f]/.test(value)) return '/cockpit';
  return ['/cockpit', '/categories', '/products', '/returns', '/inventory'].includes(value.split(/[?#]/, 1)[0]) ? value : '/cockpit';
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const location = useLocation();
  if (auth.loading) return <AuthFrame><p className="auth-status" role="status">正在确认登录状态…</p></AuthFrame>;
  if (auth.error) return (
    <AuthFrame>
      <h1>暂时无法连接工作台</h1>
      <p className="auth-description" role="alert">请检查网络连接后重试。</p>
      <button className="auth-primary" onClick={auth.reload}>重新连接</button>
    </AuthFrame>
  );
  if (!auth.user) return <Navigate to={`/login?${new URLSearchParams({ next: safeReturnPath(location.pathname + location.search + location.hash) })}`} replace />;
  return children;
}

const errors: Record<string, string> = {
  access_denied: '你已取消飞书授权，可以重新登录。',
  invalid_callback: '本次登录已失效，请重新使用飞书登录。',
  not_allowed: '当前飞书账号没有此应用的使用权限，请联系应用管理员。',
  not_configured: '工作台暂时无法登录，请联系应用管理员。',
  upstream_unavailable: '飞书登录暂时不可用，请稍后重试。',
};

export function LoginPage() {
  const auth = useAuth();
  const [params] = useSearchParams();
  const next = safeReturnPath(params.get('next'));
  if (!auth.loading && !auth.error && auth.user) return <Navigate to={next} replace />;
  const message = auth.error ? '暂时无法确认登录状态，请检查网络后重试。'
    : (!auth.loading && !auth.configured ? errors.not_configured
      : (params.has('error') ? (Object.hasOwn(errors, params.get('error')!) ? errors[params.get('error')!] : '本次登录未能完成，请重新使用飞书登录。') : undefined));
  return (
    <AuthFrame>
      <h1>登录运营工作台</h1>
      <p className="auth-description">请使用公司账号继续</p>
      {auth.loading ? <p className="auth-status" role="status">正在确认登录状态…</p>
        : auth.configured && !auth.error ? (
          <a className="auth-primary" href={`/api/v1/auth/feishu/login?${new URLSearchParams({ next })}`}>
            使用飞书登录
            <svg width="16" height="16" viewBox="64 64 896 896" fill="currentColor" aria-hidden="true" focusable="false">
              <path d="M869 487.8L491.2 159.9c-2.9-2.5-6.6-3.9-10.5-3.9h-88.5c-7.4 0-10.8 9.2-5.2 14l350.2 304H152c-4.4 0-8 3.6-8 8v60c0 4.4 3.6 8 8 8h585.1L386.9 854c-5.6 4.9-2.2 14 5.2 14h91.5c1.9 0 3.8-.7 5.2-2L869 536.2a32.07 32.07 0 000-48.4z" />
            </svg>
          </a>
        )
          : <button className="auth-primary" onClick={auth.reload}>{auth.error ? '重新连接' : '重新检查登录服务'}</button>}
      {message && <p className="auth-message" role="alert">{message}</p>}
      <p className="auth-help">如需开通访问，请联系应用管理员。</p>
    </AuthFrame>
  );
}

export function AccountMenu() {
  const { user, logout } = useAuth();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!user) return null;
  async function leave() {
    setBusy(true);
    setFailed(false);
    try { await logout(); } catch { setFailed(true); } finally { setBusy(false); }
  }
  return (
    <div className="account-menu">
      <div className="account-identity">
        {user.avatar_url ? <img src={user.avatar_url} width="32" height="32" alt="" referrerPolicy="no-referrer" /> : <span className="account-avatar" aria-hidden="true">{user.name.slice(0, 1)}</span>}
        <span className="account-name" title={user.name}>{user.name}</span>
        <button onClick={() => { void leave(); }} disabled={busy} aria-label={busy ? '退出中' : '退出登录'} title="退出登录">
          <span className="account-logout-label">{busy ? '退出中…' : '退出登录'}</span>
          <svg className="account-logout-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M9 4H4v16h5m6-12 4 4-4 4m-6-4h10" /></svg>
        </button>
      </div>
      {failed && <p className="account-error" role="alert">退出失败，请重试。</p>}
    </div>
  );
}
