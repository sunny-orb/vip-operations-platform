import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { currentMonth, type DateRange } from './DateRangeFilter';
import './operations.css';
import { apiFetch } from '../api-fetch';

const DashboardPeriod = createContext<{
  range: DateRange;
  setRange: (range: DateRange) => void;
  latestBusinessDate: string | null;
  setLatestBusinessDate: (date: string) => void;
} | null>(null);

export function DashboardRangeProvider({ children }: { children: ReactNode }) {
  const [range, setRange] = useState(currentMonth);
  const [latestBusinessDate, setLatestBusinessDate] = useState<string | null>(null);
  return (
    <DashboardPeriod.Provider value={{ range, setRange, latestBusinessDate, setLatestBusinessDate }}>
      {children}
    </DashboardPeriod.Provider>
  );
}

export function useDashboardBusinessPeriod() {
  const period = useContext(DashboardPeriod);
  if (!period) throw new Error('Missing dashboard range provider');
  return period;
}

export function useDashboardRange(): [DateRange, (range: DateRange) => void] {
  const { range, setRange } = useDashboardBusinessPeriod();
  return [range, setRange];
}

type RequestResult<T> = { path: string; attempt: number; data: T | null; error: boolean };

export function usePageData<T>(path: string | null) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<RequestResult<T> | null>(null);

  useEffect(() => {
    if (path === null) return;
    const requestPath = path;
    const controller = new AbortController();

    async function load() {
      try {
        const response = await apiFetch(requestPath, { signal: controller.signal });
        if (!response.ok) throw new Error(`Request failed (${response.status})`);
        const data: T = await response.json();
        if (!controller.signal.aborted) setResult({ path: requestPath, attempt, data, error: false });
      } catch {
        if (controller.signal.aborted) return;
        setResult((previous) => ({
          path: requestPath, attempt, data: previous?.path === requestPath ? previous.data : null, error: true,
        }));
      }
    }

    void load();
    return () => controller.abort();
  }, [path, attempt]);

  const current = path && result?.path === path ? result : null;
  return {
    data: current?.data ?? null,
    loading: path !== null && current?.attempt !== attempt,
    error: current?.attempt === attempt && current.error,
    reload: () => setAttempt((count) => count + 1),
  };
}

const statusLabels: Record<string, string> = {
  ready: '已接入',
  current: '已接入',
  empty: '所选范围暂无记录',
  no_records: '所选范围暂无记录',
  awaiting_source: '待接入',
  awaiting_rules: '待确认口径',
  awaiting_sync: '待同步',
  pending: '待同步',
  partial: '部分可用',
  loading: '读取中',
  refreshing: '更新中',
  stale: '更新失败，显示上次结果',
  unavailable: '读取失败',
  failed: '读取失败',
};

export function SourceStatus({ status, label, onRetry }: {
  status: string; label: string; onRetry?: () => void;
}) {
  const retryable = ['unavailable', 'stale', 'failed'].includes(status);
  return (
    <div className="ops-source-status" role="status" data-status={status}>
      <span>{label}</span>
      <span className="ops-source-label">{statusLabels[status] ?? status}</span>
      {retryable && onRetry && <button className="toolbar-button" type="button" onClick={onRetry}>重试</button>}
    </div>
  );
}
