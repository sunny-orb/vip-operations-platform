import type { CSSProperties } from 'react';
import { format, type Day } from './cockpit-metrics';
import { Panel } from './ui/DashboardCards';

function shortDate(date: string) {
  const [, month, day] = date.split('-');
  return `${Number(month)}/${Number(day)}`;
}

export function CockpitTrend({ days }: { days: Day[] }) {
  const values = days.flatMap((day) => day.sales_amount === null ? [] : [Number(day.sales_amount)]);
  const min = Math.min(0, ...values);
  const max = Math.max(0, ...values);
  const span = max - min || 1;
  const tickStep = Math.ceil(days.length / 13);
  const lastIndex = days.length - 1;
  const firstDay = days[0]?.business_date;
  const lastDay = days.at(-1)?.business_date;
  const dateLabel = firstDay === lastDay ? firstDay : `${firstDay} 至 ${lastDay}`;

  return (
    <Panel title="日销售额趋势（万元）" description={firstDay && dateLabel} className="comparison-panel">
      {values.length > 0 ? (
        <div className="trend-scroll" aria-hidden="true">
          <div className="trend-chart" style={{ '--bar-count': days.length } as CSSProperties}>
            {days.map((day, index) => {
              const value = day.sales_amount === null ? null : Number(day.sales_amount);
              const peak = value !== null && max > 0 && value >= max * 0.88;
              const showLabel = days.length <= 12 || peak || index % tickStep === 0;
              const showDate = index === lastIndex || (index % tickStep === 0 && lastIndex - index >= tickStep);
              return (
                <div className="trend-point" key={day.business_date} title={`${day.business_date} ${format(day.sales_amount, 'money')}`}>
                  <div className="trend-track">
                    {min < 0 && <span className="trend-zero" style={{ bottom: `${(-min / span) * 100}%` }} />}
                    {value !== null && (
                      <div className="trend-bar" data-peak={peak} style={{
                        bottom: `${((Math.min(value, 0) - min) / span) * 100}%`,
                        height: `${(Math.abs(value) / span) * 100}%`,
                      }}>
                        {showLabel && <span className="trend-value">{format(value / 10_000, 'tenThousands')}</span>}
                      </div>
                    )}
                  </div>
                  <time dateTime={day.business_date}>
                    {showDate && shortDate(day.business_date)}
                  </time>
                </div>
              );
            })}
          </div>
        </div>
      ) : <p className="panel-description">所选日期暂无销售额</p>}
      <details open={days.length === 1}>
        <summary>按日查看数据</summary>
        <div className="table-scroll">
          <table className="dashboard-table">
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
    </Panel>
  );
}
