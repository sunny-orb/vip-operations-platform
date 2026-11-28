import { format, supplementaryMetrics, type Day } from './cockpit-metrics';
import { Panel } from './ui/DashboardCards';

const dayMetrics = [
  ['sales_amount', '销售额', 'money'],
  ['sales_units', '销量', 'count'],
  ['customers', '客户数', 'count'],
  ['conversion_rate', '支付转化率', 'percent'],
  ['average_order_value', '客单价', 'money'],
  ...supplementaryMetrics,
] as const;

export function CockpitDayDetail({ day }: { day: Day }) {
  return (
    <Panel title="单日明细" className="daily-detail">
      <p className="panel-description" role="status">业务日期 <time dateTime={day.business_date}>{day.business_date}</time></p>
      <dl className="daily-detail-grid" aria-label="单日指标">
        {dayMetrics.map(([key, label, kind]) => (
          <div key={key}>
            <dt>{label}</dt>
            <dd>{format(day[key], kind)}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}
