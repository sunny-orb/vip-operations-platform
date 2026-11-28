import { useEffect, useState, type FormEvent } from 'react';
import { CockpitResults, type CockpitResponse } from './CockpitResults';

type DateRange = { startDate: string; endDate: string };

function currentMonth(): DateRange {
  const endDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date());
  return { startDate: `${endDate.slice(0, 7)}-01`, endDate };
}

export function CockpitPage() {
  const [initialRange] = useState(currentMonth);
  const [query, setQuery] = useState(() => ({ range: initialRange, refresh: false }));
  const [data, setData] = useState<CockpitResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [filterError, setFilterError] = useState(false);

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
  }, [query]);

  function request(range: DateRange, refresh: boolean) {
    if (range.startDate !== query.range.startDate || range.endDate !== query.range.endDate) setData(null);
    setFailed(false);
    setLoading(true);
    setQuery({ range, refresh });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const startDate = String(values.get('start_date') ?? '');
    const endDate = String(values.get('end_date') ?? '');
    if (startDate > endDate) {
      setFilterError(true);
      return;
    }
    setFilterError(false);
    request({ startDate, endDate }, false);
  }

  let message: string | null = null;
  if (failed) message = data?.summary ? '查询失败，显示上次结果。可重试刷新。' : '查询失败，请重试刷新。';
  else if (loading || data?.refresh_status === 'refreshing') message = data ? '正在刷新数据' : '正在读取飞书日表';
  else if (data?.refresh_status === 'stale') message = '飞书刷新失败，显示上次成功的数据';
  else if (data?.status === 'awaiting_source') message = '等待接入飞书日表';
  else if (data?.status === 'unavailable') message = '暂时无法读取飞书日表，请重试刷新';
  else if (data?.status === 'empty') message = '所选日期没有记录';

  return (
    <>
      <h1>经营驾驶舱</h1>
      <form className="panel filters" aria-label="业务日期" onSubmit={submit}>
        <label>
          开始日期
          <input
            type="date"
            name="start_date"
            required
            defaultValue={initialRange.startDate}
          />
        </label>
        <label>
          结束日期
          <input
            type="date"
            name="end_date"
            required
            defaultValue={initialRange.endDate}
          />
        </label>
        <button type="submit">查询</button>
        <button className="secondary" type="button" disabled={loading} onClick={() => request(query.range, true)}>
          刷新数据
        </button>
      </form>
      {filterError && <p className="data-note" role="alert">开始日期不能晚于结束日期。</p>}
      {message && <p className="panel status" role="status">{message}</p>}
      {data?.latest_business_date && (
        <p className="data-note">
          最新业务日 <time>{data.latest_business_date}</time>
          {data.fetched_at && ` · 飞书取数时间 ${new Date(data.fetched_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}`}
        </p>
      )}
      {data?.summary && (
        <CockpitResults data={data} singleDay={query.range.startDate === query.range.endDate} />
      )}
    </>
  );
}
