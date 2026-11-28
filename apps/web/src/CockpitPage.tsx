import { useEffect, useState, type FormEvent } from 'react';

type DateRange = { startDate: string; endDate: string };
type Status = 'loading' | 'awaiting_source' | 'error';

const statusText: Record<Status, string> = {
  loading: '正在查询',
  awaiting_source: '等待接入飞书日表',
  error: '数据服务暂时不可用，请重试',
};

function currentMonth(): DateRange {
  const endDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date());
  return { startDate: `${endDate.slice(0, 7)}-01`, endDate };
}

export function CockpitPage() {
  const [range, setRange] = useState(currentMonth);
  const [draft, setDraft] = useState(range);
  const [status, setStatus] = useState<Status>('loading');

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ start_date: range.startDate, end_date: range.endDate });

    async function load() {
      try {
        const response = await fetch(`/api/v1/cockpit?${params}`, { signal: controller.signal });
        if (!response.ok) throw new Error(`Cockpit request failed (${response.status})`);
        const data: { status: unknown } = await response.json();
        if (!controller.signal.aborted) {
          setStatus(data.status === 'awaiting_source' ? 'awaiting_source' : 'error');
        }
      } catch {
        if (!controller.signal.aborted) setStatus('error');
      }
    }

    void load();
    return () => controller.abort();
  }, [range]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus('loading');
    setRange({ ...draft });
  }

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
            max={draft.endDate || undefined}
            value={draft.startDate}
            onChange={(event) => setDraft({ ...draft, startDate: event.target.value })}
          />
        </label>
        <label>
          结束日期
          <input
            type="date"
            name="end_date"
            required
            min={draft.startDate || undefined}
            value={draft.endDate}
            onChange={(event) => setDraft({ ...draft, endDate: event.target.value })}
          />
        </label>
        <button type="submit">查询</button>
      </form>
      <p className="panel status" role="status">{statusText[status]}</p>
    </>
  );
}
