const metrics = [
  ['sales_amount', '销售额', 'money'],
  ['sales_units', '销量', 'count'],
  ['net_sales_amount', '销售额（不含拒退）', 'money'],
  ['net_sales_units', '销量（不含拒退）', 'count'],
  ['rejection_units', '拒退件数', 'count'],
  ['rejection_rate', '拒退率', 'percent'],
  ['customers', '客户数', 'count'],
  ['conversion_rate', '支付转化率', 'percent'],
  ['average_order_value', '客单价', 'money'],
  ['otd_spend', 'OTD 推广花费', 'money'],
  ['otd_output', 'OTD 推广产出金额', 'money'],
] as const;

type MetricValue = string | number | null;
type Summary = Record<(typeof metrics)[number][0], MetricValue>;
type Day = Summary & { business_date: string };

export type CockpitResponse = {
  status: 'ready' | 'empty' | 'awaiting_source' | 'unavailable';
  summary: Summary | null;
  daily: Day[];
  comparison: {
    start_date: string;
    end_date: string;
    sales_yoy: MetricValue;
    net_sales_yoy: MetricValue;
  } | null;
  latest_business_date: string | null;
  fetched_at: string | null;
  refresh_status: 'current' | 'refreshing' | 'stale' | 'unavailable' | null;
};

const formats = {
  money: new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' }),
  count: new Intl.NumberFormat('zh-CN'),
  percent: new Intl.NumberFormat('zh-CN', {
    style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2,
  }),
};

function format(value: MetricValue, kind: keyof typeof formats) {
  return value === null ? '—' : formats[kind].format(Number(value));
}

function SalesTrend({ days }: { days: Day[] }) {
  const values = days.flatMap((day) => day.sales_amount === null ? [] : [Number(day.sales_amount)]);
  const min = Math.min(0, ...values);
  const max = Math.max(0, ...values);
  const span = max - min || 1;

  return (
    <section className="panel trend" aria-labelledby="sales-trend">
      <h2 id="sales-trend">日销售额趋势</h2>
      {values.length > 0 && (
        <div className="trend-chart" aria-hidden="true">
          {days.map((day) => {
            const value = day.sales_amount === null ? null : Number(day.sales_amount);
            return (
              <div className="trend-point" key={day.business_date} title={`${day.business_date} ${format(day.sales_amount, 'money')}`}>
                <div className="trend-track">
                  <span className="trend-zero" style={{ bottom: `${(-min / span) * 100}%` }} />
                  {value !== null && (
                    <span className="trend-bar" style={{
                      bottom: `${((Math.min(value, 0) - min) / span) * 100}%`,
                      height: `${(Math.abs(value) / span) * 100}%`,
                    }} />
                  )}
                </div>
                <time dateTime={day.business_date}>{day.business_date.slice(5)}</time>
              </div>
            );
          })}
        </div>
      )}
      <details open={days.length === 1}>
        <summary>按日查看数据</summary>
        <div className="trend-table-wrap">
          <table className="trend-table">
            <thead><tr><th scope="col">业务日期</th><th scope="col">销售额</th><th scope="col">不含拒退销售额</th><th scope="col">销量</th></tr></thead>
            <tbody>
              {days.map((day) => (
                <tr key={day.business_date}>
                  <th scope="row">{day.business_date}</th>
                  <td>{format(day.sales_amount, 'money')}</td>
                  <td>{format(day.net_sales_amount, 'money')}</td>
                  <td>{format(day.sales_units, 'count')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}

export function CockpitResults({ data, singleDay }: { data: CockpitResponse; singleDay: boolean }) {
  const { summary, comparison, daily } = data;
  if (!summary) return null;

  return (
    <>
      <dl className="metrics-grid" aria-label="经营指标">
        {metrics.map(([key, label, kind]) => (
          <div key={key} className="panel metric">
            <dt>{label}</dt>
            <dd>{format(summary[key], kind)}</dd>
          </div>
        ))}
      </dl>
      {!singleDay && <p className="data-note">区间客户数、转化率和客单价口径待确认。选择一天可查看日表原值。</p>}
      {comparison && (
        <section className="panel comparison" aria-label="销售额同比">
          <h2>销售额同比</h2>
          <p>去年同期 {comparison.start_date} 至 {comparison.end_date}</p>
          <p>销售额 {format(comparison.sales_yoy, 'percent')} · 不含拒退 {format(comparison.net_sales_yoy, 'percent')}</p>
        </section>
      )}
      <SalesTrend days={daily} />
    </>
  );
}
