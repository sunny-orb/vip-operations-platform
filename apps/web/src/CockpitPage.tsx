import { useEffect, useState } from 'react';
import { CockpitResults } from './CockpitResults';
import type { CockpitResponse } from './cockpit-metrics';
import { PageHeader } from './ui/DashboardShell';
import { DateRangeFilter, type DateRange } from './ui/DateRangeFilter';
import { useDashboardBusinessPeriod } from './ui/OperationsUI';

export function CockpitPage() {
  const { range, setRange, latestBusinessDate, setLatestBusinessDate } = useDashboardBusinessPeriod();
  const [query, setQuery] = useState(() => ({ range, refresh: false }));
  const [data, setData] = useState<CockpitResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const { range } = query;
    let poll: number | undefined;

    async function load(refresh: boolean) {
      const params = new URLSearchParams({ start_date: range.startDate, end_date: range.endDate });
      if (refresh) params.set('refresh', 'true');
      try {
        const response = await fetch(`/api/v1/cockpit?${params}`, { signal: controller.signal });
        if (!response.ok) throw new Error(`Cockpit request failed (${response.status})`);
        const result: CockpitResponse = await response.json();
        if (controller.signal.aborted) return;
        setData(result);
        if (result.latest_business_date) setLatestBusinessDate(result.latest_business_date);
        setFailed(false);
        if (result.refresh_status === 'refreshing') poll = window.setTimeout(() => void load(false), 1000);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void load(query.refresh);
    return () => {
      controller.abort();
      window.clearTimeout(poll);
    };
  }, [query, setLatestBusinessDate]);

  function request(range: DateRange, refresh: boolean) {
    if (range.startDate !== query.range.startDate || range.endDate !== query.range.endDate) setData(null);
    setFailed(false);
    setLoading(true);
    setRange(range);
    setQuery({ range, refresh });
  }

  let message: string | null = null;
  if (failed) message = data?.summary ? '查询失败，显示上次结果。可重试刷新。' : '查询失败，请重试刷新。';
  else if (loading || data?.refresh_status === 'refreshing') message = data ? '正在刷新数据' : '正在读取飞书日表';
  else if (data?.refresh_status === 'stale') message = '飞书刷新失败，显示上次成功的数据';
  else if (data?.status === 'awaiting_source') message = '等待接入飞书日表';
  else if (data?.status === 'unavailable') message = '暂时无法读取飞书日表，请重试刷新';
  else if (data?.status === 'empty') message = '所选日期没有记录';

  return (
    <div className="cockpit-view">
      <PageHeader
        title="经营驾驶舱"
        description="管理层视角 · 销售表现、库存概况与授权方销售"
        actions={(
          <DateRangeFilter
            range={query.range}
            latestBusinessDate={latestBusinessDate}
            fetchedAt={data?.fetched_at}
            onQuery={(range) => request(range, false)}
            onRefresh={() => request(query.range, true)}
            loading={loading || data?.refresh_status === 'refreshing'}
          />
        )}
      />
      <div className="dashboard-content">
        {message && <p className="surface page-status" role="status">{message}</p>}
        {data?.summary && (
          <CockpitResults data={data} singleDay={query.range.startDate === query.range.endDate} />
        )}
      </div>
    </div>
  );
}
