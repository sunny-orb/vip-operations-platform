import { useState, type FormEvent } from 'react';

export type DateRange = { startDate: string; endDate: string };

const presets = [
  { id: 'week', label: '近7天' },
  { id: 'rolling', label: '近30天' },
  { id: 'month', label: '本月' },
  { id: 'custom', label: '自定义' },
] as const;
type Preset = (typeof presets)[number]['id'];

export function currentMonth(): DateRange {
  const endDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date());
  return { startDate: `${endDate.slice(0, 7)}-01`, endDate };
}

function rollingRange(preset: 'week' | 'rolling', endDate: string): DateRange {
  const start = new Date(`${endDate}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() - (preset === 'week' ? 6 : 29));
  return { startDate: start.toISOString().slice(0, 10), endDate };
}

function sameRange(first: DateRange, second: DateRange) {
  return first.startDate === second.startDate && first.endDate === second.endDate;
}

function initialPreset(range: DateRange, latestBusinessDate?: string | null): Preset {
  const month = currentMonth();
  if (sameRange(range, month)) return 'month';
  const anchor = latestBusinessDate ?? month.endDate;
  if (sameRange(range, rollingRange('week', anchor))) return 'week';
  if (sameRange(range, rollingRange('rolling', anchor))) return 'rolling';
  return 'custom';
}

export function DateRangeFilter({ range, latestBusinessDate, presetAnchorDate, fetchedAt, onQuery, onRefresh, loading }: {
  range: DateRange; latestBusinessDate?: string | null; presetAnchorDate?: string | null; fetchedAt?: string | null;
  onQuery: (range: DateRange) => void; onRefresh: () => void; loading: boolean;
}) {
  const anchor = latestBusinessDate ?? presetAnchorDate;
  const [active, setActive] = useState(() => initialPreset(range, anchor));
  const [error, setError] = useState(false);

  function select(preset: Preset) {
    setActive(preset);
    setError(false);
    if (preset === 'month') onQuery(currentMonth());
    if (preset === 'week' || preset === 'rolling') {
      onQuery(rollingRange(preset, anchor ?? currentMonth().endDate));
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const startDate = String(values.get('start_date') ?? '');
    const endDate = String(values.get('end_date') ?? '');
    setError(startDate > endDate);
    if (startDate <= endDate) onQuery({ startDate, endDate });
  }

  return (
    <div className="date-filter">
      <div className="date-filter-controls">
        {active === 'custom' && (
          <form className="date-inputs" aria-label="自定义业务日期" onSubmit={submit}>
            <input type="date" aria-label="开始日期" name="start_date" defaultValue={range.startDate} required />
            <span aria-hidden="true">–</span>
            <input type="date" aria-label="结束日期" name="end_date" defaultValue={range.endDate} required />
            <button type="submit" className="toolbar-button">查询</button>
          </form>
        )}
        <div className="date-presets" role="group" aria-label="统计周期">
          {presets.map(({ id, label }) => (
            <button type="button" key={id} aria-pressed={active === id} onClick={() => select(id)}>{label}</button>
          ))}
        </div>
        <button
          type="button" className="toolbar-button" onClick={onRefresh} disabled={loading}
          title={fetchedAt ? `飞书取数时间 ${new Date(fetchedAt).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}` : undefined}
        >刷新</button>
      </div>
      {error && <p className="date-error" role="alert">开始日期不能晚于结束日期。</p>}
      <p className="date-caption">
        {range.startDate} – {range.endDate}
        {latestBusinessDate && <> · 数据截至 <time dateTime={latestBusinessDate}>{latestBusinessDate}</time></>}
      </p>
    </div>
  );
}
