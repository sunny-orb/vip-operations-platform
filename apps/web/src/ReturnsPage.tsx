import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { format } from './cockpit-metrics';
import { MetricCard, MetricStrip, Panel, TableScroll } from './ui/DashboardCards';
import { PageHeader } from './ui/DashboardShell';
import { currentMonth, type DateRange } from './ui/DateRangeFilter';
import { SourceStatus, usePageData } from './ui/OperationsUI';
import './returns-page.css';

type Value = number | string | null;
type SourceState = 'ready' | 'empty' | 'awaiting_source' | 'unavailable';
type StyleMetrics = {
  sales_units: Value;
  rejection_units: Value;
  rejection_amount: Value;
  rejection_rate: Value;
  rejection_amount_rate: Value;
};
type Summary = {
  over_threshold_products: number | null;
  highest_rejection_rate: Value;
  rejection_units: number | null;
  styles_with_rate: number;
  style_count: number;
};
type Period = {
  status: SourceState;
  start_date: string;
  end_date: string;
  data_through: string | null;
  unmatched_sales_rows: number;
  summary: Summary | null;
};
type Risk = 'above_threshold' | 'within_threshold' | 'unknown';
type ReturnRow = {
  style_no: string;
  product_name: string | null;
  current: StyleMetrics | null;
  comparison: StyleMetrics | null;
  risk: Risk;
  action: string;
};
type ReturnsData = {
  current: Period;
  comparison: Period;
  threshold: Value;
  coverage_start: string | null;
  latest_business_date: string | null;
  page: number;
  page_size: number;
  matching_styles: number;
  rows: ReturnRow[];
};
type ReasonMetric = { label: string; units: Value; amount: Value; share: Value; rejection_rate: Value };
type ReasonsData = {
  status: SourceState | 'awaiting_rules';
  coverage: 'complete' | 'partial' | 'unknown';
  reported_units: Value;
  rejection_units: Value;
  groups: (ReasonMetric & { children: ReasonMetric[] })[];
};
type Filters = { range: DateRange; comparison: DateRange | null; threshold: string; search: string };

const columns = [
  ['sales_units', '销量', 'count'],
  ['rejection_units', '拒退件数', 'count'],
  ['rejection_amount', '拒退金额', 'money'],
  ['rejection_rate', '数量拒退率', 'percent'],
  ['rejection_amount_rate', '金额拒退率', 'percent'],
] as const;
const riskLabels: Record<Risk, string> = {
  above_threshold: '超红线',
  within_threshold: '未超红线',
  unknown: '待核对',
};

function shiftDate(day: string, offset: number) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

function rollingRange(end: string, days: number): DateRange {
  return { startDate: shiftDate(end, 1 - days), endDate: end };
}

function priorRange({ startDate, endDate }: DateRange): DateRange {
  const days = (Date.parse(endDate) - Date.parse(startDate)) / 86_400_000 + 1;
  return { startDate: shiftDate(startDate, -days), endDate: shiftDate(startDate, -1) };
}

function isBusinessDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const day = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
}

function dateParams(range: DateRange) {
  return new URLSearchParams({ start_date: range.startDate, end_date: range.endDate });
}

function dateCaption(period: Period) {
  return `${period.start_date} 至 ${period.end_date}`;
}

function DateInputs({ title, range, onChange }: {
  title: string;
  range: DateRange;
  onChange: (range: DateRange) => void;
}) {
  return <div className="returns-inputs">
    <label>{title}开始日期<input required type="date" min="0001-01-01" max="9999-12-31" value={range.startDate}
      onChange={(event) => onChange({ ...range, startDate: event.target.value })} /></label>
    <label>{title}结束日期<input required type="date" min="0001-01-01" max="9999-12-31" value={range.endDate}
      onChange={(event) => onChange({ ...range, endDate: event.target.value })} /></label>
  </div>;
}

function ReturnsFilters({ draft, setDraft, end, coverage, loading, onApply, onPreset }: {
  draft: Filters;
  setDraft: (filters: Filters) => void;
  end: string;
  coverage: DateRange | null;
  loading: boolean;
  onApply: (event: FormEvent<HTMLFormElement>) => void;
  onPreset: (range: DateRange) => void;
}) {
  return (
    <Panel title="统计范围">
      <form className="ops-toolbar returns-filter" aria-label="筛选退货率" onSubmit={onApply}>
        <fieldset>
          <legend>统计期</legend>
          <div className="returns-presets" role="group" aria-label="快速选择统计期">
            {[7, 30].map((days) => {
              const range = rollingRange(end, days);
              return <button key={days} type="button" className="toolbar-button"
                aria-pressed={draft.range.startDate === range.startDate && draft.range.endDate === range.endDate}
                onClick={() => onPreset(range)}>近{days}天</button>;
            })}
            {coverage && <button type="button" className="toolbar-button" onClick={() => onPreset(coverage)}>
              全部可用历史
            </button>}
          </div>
          <DateInputs title="统计期" range={draft.range} onChange={(range) => setDraft({ ...draft, range })} />
        </fieldset>
        <fieldset>
          <legend>对比期</legend>
          <label>对比方式
            <select value={draft.comparison ? 'custom' : 'previous'} onChange={(event) => {
              const proposedRange = draft.range.startDate && draft.range.endDate && draft.range.startDate <= draft.range.endDate
                ? draft.range : rollingRange(end, 30);
              setDraft({ ...draft, comparison: event.target.value === 'custom' ? priorRange(proposedRange) : null });
            }}>
              <option value="previous">紧邻前段（相同天数）</option>
              <option value="custom">自定义对比期</option>
            </select>
          </label>
          {draft.comparison && <DateInputs title="对比期" range={draft.comparison}
            onChange={(comparison) => setDraft({ ...draft, comparison })} />}
        </fieldset>
        <div className="returns-inputs">
          <label>商品款号或名称<input type="search" value={draft.search} maxLength={120} placeholder="输入款号或名称"
            onChange={(event) => setDraft({ ...draft, search: event.target.value })} /></label>
          <label>数量拒退率红线（%）<input required type="number" min="0" max="100" step="0.01" value={draft.threshold}
            onChange={(event) => setDraft({ ...draft, threshold: event.target.value })} /></label>
          <button className="toolbar-button" type="submit" disabled={loading}>查询</button>
        </div>
      </form>
    </Panel>
  );
}

function PeriodStatus({ title, period, reload }: { title: string; period: Period; reload: () => void }) {
  return <div>
    <h3>{title} <span>{dateCaption(period)}</span></h3>
    {period.status === 'ready' ? <p>最新记录 {period.data_through}</p>
      : <SourceStatus label={`${title}拒退汇总`} status={period.status} onRetry={reload} />}
    {period.unmatched_sales_rows > 0 && <p>仅统计已匹配款号的记录，{format(period.unmatched_sales_rows, 'count')} 条待匹配。</p>}
  </div>;
}

function SummaryCards({ current, comparison, threshold }: Pick<ReturnsData, 'current' | 'comparison' | 'threshold'>) {
  const now = current.summary;
  const prior = comparison.summary;
  const countNote = now && now.styles_with_rate < now.style_count
    ? `已核 ${now.styles_with_rate} / ${now.style_count} 款` : `红线 ${format(threshold, 'percent')}`;
  return <MetricStrip label="统计期退货率指标" columns={3}>
    <MetricCard label="超红线款数" value={format(now?.over_threshold_products ?? null, 'count')} note={countNote} />
    <MetricCard label="最高数量拒退率" value={format(now?.highest_rejection_rate ?? null, 'percent')}
      note={prior ? `对比期 ${format(prior.highest_rejection_rate, 'percent')}` : undefined} />
    <MetricCard label="拒退件数合计" value={format(now?.rejection_units ?? null, 'count')}
      note={prior ? `对比期 ${format(prior.rejection_units, 'count')}` : undefined} />
  </MetricStrip>;
}

function ReturnTable({ data, onOpen, selected, detailsId }: {
  data: ReturnsData;
  onOpen: (style: string, trigger: HTMLButtonElement) => void;
  selected: string | null;
  detailsId: string;
}) {
  return <TableScroll label="按款比较两期退货指标" className="returns-table-scroll">
    <table className="dashboard-table ops-table returns-table">
      <thead>
        <tr>
          <th scope="col" rowSpan={2}>商品</th>
          <th scope="colgroup" colSpan={columns.length}>统计期 · {dateCaption(data.current)}</th>
          <th scope="colgroup" colSpan={columns.length}>对比期 · {dateCaption(data.comparison)}</th>
          <th scope="col" rowSpan={2}>风险与调整提示</th>
        </tr>
        <tr>{['current', 'comparison'].flatMap((period) => columns.map(([key, title]) => (
          <th key={`${period}-${key}`} scope="col">{title}</th>
        )))}</tr>
      </thead>
      <tbody>
        {data.rows.map((row) => <tr key={row.style_no}>
          <th scope="row">
            <strong>{row.style_no}</strong>
            {row.product_name && <span className="returns-name">{row.product_name}</span>}
            <button type="button" className="toolbar-button" aria-expanded={selected === row.style_no}
              aria-controls={selected === row.style_no ? detailsId : undefined}
              onClick={(event) => onOpen(row.style_no, event.currentTarget)}>查看原因</button>
          </th>
          {(['current', 'comparison'] as const).flatMap((period) => columns.map(([key, , kind]) => (
            <td key={`${period}-${key}`}>{format(row[period]?.[key] ?? null, kind)}</td>
          )))}
          <td className="returns-action"><span data-risk={row.risk}>{riskLabels[row.risk]}</span>{row.action}</td>
        </tr>)}
      </tbody>
    </table>
  </TableScroll>;
}

function ReasonTable({ data }: { data: ReasonsData }) {
  const rows: ReactNode[] = [];
  function addRow(key: string, row: ReasonMetric, primary: boolean) {
    rows.push(<tr key={key} className={primary ? 'returns-primary-reason' : 'returns-secondary-reason'}>
      <th scope="row"><span>{primary ? '一级' : '二级'}</span>{row.label}</th>
      <td>{format(row.units, 'count')}</td><td>{format(row.share, 'percent')}</td>
      <td>{format(row.rejection_rate, 'percent')}</td><td>{format(row.amount, 'money')}</td>
    </tr>);
  }
  for (const group of data.groups) {
    addRow(JSON.stringify([group.label]), group, true);
    for (const child of group.children) addRow(JSON.stringify([group.label, child.label]), child, false);
  }
  return <TableScroll label="一级和二级拒退原因" className="returns-table-scroll">
    <table className="dashboard-table ops-table returns-reason-table">
      <thead><tr><th scope="col">原因</th><th scope="col">件数</th><th scope="col">占比</th>
        <th scope="col">拒退率</th><th scope="col">金额</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </TableScroll>;
}

function ReturnReasons({ style, periods, onClose, detailsId }: {
  style: string;
  periods: Pick<ReturnsData, 'current' | 'comparison'>;
  onClose: () => void;
  detailsId: string;
}) {
  const heading = useId();
  const region = useRef<HTMLElement>(null);
  const [period, setPeriod] = useState<'current' | 'comparison'>('current');
  const selected = periods[period];
  const params = dateParams({ startDate: selected.start_date, endDate: selected.end_date });
  const { data, loading, error, reload } = usePageData<ReasonsData>(`/api/v1/returns/${encodeURIComponent(style)}/reasons?${params}`);

  useEffect(() => {
    region.current?.focus();
  }, []);

  return <section id={detailsId} className="surface dashboard-panel returns-reasons" aria-labelledby={heading} tabIndex={-1}
    ref={region} onKeyDown={(event) => {
      if (event.key === 'Escape') onClose();
    }}>
    <div className="returns-reason-header">
      <div><h2 id={heading}>{style} · 拒退原因</h2>
        <p className="panel-description">{dateCaption(selected)}</p></div>
      <button type="button" className="toolbar-button" onClick={onClose}>关闭原因明细</button>
    </div>
    <div className="returns-presets" role="group" aria-label="拒退原因统计期">
      <button type="button" className="toolbar-button" aria-pressed={period === 'current'}
        onClick={() => setPeriod('current')}>统计期</button>
      <button type="button" className="toolbar-button" aria-pressed={period === 'comparison'}
        onClick={() => setPeriod('comparison')}>对比期</button>
    </div>
    {loading && <p role="status">正在读取原因明细…</p>}
    {error && <SourceStatus label="拒退原因明细" status="unavailable" onRetry={reload} />}
    {!loading && !error && data && data.status !== 'ready'
      && <SourceStatus label="拒退原因明细" status={data.status} onRetry={reload} />}
    {!loading && !error && data?.status === 'ready' && <>
      {data.coverage === 'partial' && <p className="returns-note" role="status">
        原因明细待核齐。已归因 {format(data.reported_units, 'count')} 件，同期拒退 {format(data.rejection_units, 'count')} 件。
      </p>}
      {data.coverage === 'unknown' && <p className="returns-note">原因明细覆盖待核，缺同窗口汇总时比率显示为 —。</p>}
      <ReasonTable data={data} />
    </>}
  </section>;
}

export function ReturnsPage() {
  const [urlParams] = useSearchParams();
  const [query, setQuery] = useState<Filters>(() => {
    const startDate = urlParams.get('start_date');
    const endDate = urlParams.get('end_date');
    const validRange = startDate && endDate && isBusinessDate(startDate) && isBusinessDate(endDate) && startDate <= endDate;
    return {
      range: validRange ? { startDate, endDate } : rollingRange(currentMonth().endDate, 30),
      comparison: null, threshold: '30', search: (urlParams.get('style_no') ?? '').slice(0, 120),
    };
  });
  const [draft, setDraft] = useState(query);
  const [page, setPage] = useState(1);
  const [validation, setValidation] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const [lookupStyle, setLookupStyle] = useState<string | null>(null);
  const trigger = useRef<HTMLElement>(null);
  const lookupInput = useRef<HTMLInputElement>(null);
  const detailsId = useId();
  const params = dateParams(query.range);
  params.set('search', query.search);
  params.set('threshold', (Number(query.threshold) / 100).toFixed(4));
  params.set('page', String(page));
  if (query.comparison) {
    params.set('comparison_start_date', query.comparison.startDate);
    params.set('comparison_end_date', query.comparison.endDate);
  }
  const { data, loading, error, reload } = usePageData<ReturnsData>(`/api/v1/returns?${params}`);
  const end = data?.latest_business_date ?? currentMonth().endDate;
  const coverage = data?.coverage_start && data.latest_business_date
    ? { startDate: data.coverage_start, endDate: data.latest_business_date } : null;

  function apply(filters: Filters) {
    if (page === 1 && JSON.stringify(query) === JSON.stringify(filters)) reload();
    setQuery(filters);
    setPage(1);
    setSelected(null);
    setValidation('');
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft.range.startDate > draft.range.endDate || (draft.comparison && draft.comparison.startDate > draft.comparison.endDate)) {
      setValidation('开始日期不能晚于结束日期。');
      return;
    }
    apply(draft);
  }

  function changePage(next: number) {
    setPage(next);
    setSelected(null);
  }

  function closeReason() {
    setSelected(null);
    trigger.current?.focus();
  }

  function lookupReasons(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const style = (lookupStyle ?? query.search).trim();
    if (!style || !lookupInput.current) return;
    trigger.current = lookupInput.current;
    if (selected === style) document.getElementById(detailsId)?.focus();
    else setSelected(style);
  }

  return <>
    <PageHeader title="退货率分析" description="按款对比两期拒退表现，查看拒退原因和调整提示" />
    <div className="dashboard-content">
      <ReturnsFilters draft={draft} setDraft={setDraft} end={end} coverage={coverage} loading={loading} onApply={submit}
        onPreset={(range) => {
          setDraft({ ...draft, range });
          apply({ ...query, range });
        }} />
      {validation && <p className="surface page-status" role="alert">{validation}</p>}
      {loading && <p className="surface page-status" role="status">正在读取拒退汇总…</p>}
      {error && <Panel title="拒退汇总"><SourceStatus label="拒退汇总" status="unavailable" onRetry={reload} /></Panel>}
      {data && <>
        <Panel title="数据期间">
          <div className="returns-period-status">
            <PeriodStatus title="统计期" period={data.current} reload={reload} />
            <PeriodStatus title="对比期" period={data.comparison} reload={reload} />
          </div>
        </Panel>
        <SummaryCards current={data.current} comparison={data.comparison} threshold={data.threshold} />
        {selected && <ReturnReasons key={selected} style={selected} periods={data} onClose={closeReason} detailsId={detailsId} />}
        <Panel title="按款拒退表现" description="金额拒退率按魔方同口径分母计算。">
          {data.rows.length ? <>
            <ReturnTable data={data} selected={selected} detailsId={detailsId} onOpen={(style, button) => {
              trigger.current = button;
              if (selected === style) closeReason();
              else setSelected(style);
            }} />
            {data.matching_styles > data.page_size && <div className="returns-pagination" role="group" aria-label="商品分页">
              <button type="button" className="toolbar-button" disabled={loading || page === 1}
                onClick={() => changePage(page - 1)}>上一页</button>
              <span>第 {data.page} / {Math.ceil(data.matching_styles / data.page_size)} 页 · {data.matching_styles} 款</span>
              <button type="button" className="toolbar-button" disabled={loading || page >= Math.ceil(data.matching_styles / data.page_size)}
                onClick={() => changePage(page + 1)}>下一页</button>
            </div>}
          </> : <>
            <p className="returns-note">
              {data.current.status !== 'ready' && data.comparison.status !== 'ready' ? '当前没有可展示的拒退汇总。'
                : '没有符合筛选条件的款式。'}
            </p>
            <form className="ops-toolbar returns-reason-lookup" aria-label="按款号查原因" onSubmit={lookupReasons}>
              <label>要查询原因的款号
                <input type="search" required maxLength={120} value={lookupStyle ?? query.search} ref={lookupInput}
                  onChange={(event) => setLookupStyle(event.target.value)} />
              </label>
              <button className="toolbar-button" type="submit" disabled={!(lookupStyle ?? query.search).trim()}
                aria-controls={selected ? detailsId : undefined}>按款号查原因</button>
            </form>
          </>}
        </Panel>
      </>}
    </div>
  </>;
}
