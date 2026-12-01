import { useState } from 'react';
import { changeTone, format, supplementaryMetrics, type CockpitResponse } from './cockpit-metrics';
import { CockpitDayDetail } from './CockpitDayDetail';
import { CockpitTrend } from './CockpitTrend';
import { MetricCard, MetricStrip, Panel, TableScroll } from './ui/DashboardCards';
import './cockpit.css';

const inventoryMetrics = [
  ['on_sale_units', '可售库存（后台售卖口径）'],
  ['sku_count', '后台 SKU'],
  ['listed_product_count', '上线 / 部分上线'],
] as const;

function MonthlyComparison({ months }: { months: CockpitResponse['monthly_comparison'] }) {
  const year = Number(months.at(-1)?.month.slice(0, 4));
  return (
    <Panel title={year ? `月度同比（${year - 1} vs ${year}）` : '月度同比'} className="comparison-panel">
      {months.length > 0 ? (
        <TableScroll label="月度同比数据表" className="monthly-table">
          <table className="dashboard-table">
            <thead>
              <tr>
                <th scope="col">月份</th><th scope="col">{year - 1} 销售额</th><th scope="col">{year} 销售额</th>
                <th scope="col">同比</th>
                <th scope="col" title="转化率仅支持单日口径">转化 {String(year - 1).slice(-2)}/{String(year).slice(-2)}</th>
              </tr>
            </thead>
            <tbody>
              {months.map((month) => (
                <tr key={month.month} title={`统计截至 ${month.end_date}`}>
                  <th scope="row">{Number(month.month.slice(5))}月</th>
                  <td title={format(month.previous_sales_amount, 'money')}>{format(month.previous_sales_amount, 'compact')}</td>
                  <td title={format(month.sales_amount, 'money')}>{format(month.sales_amount, 'compact')}</td>
                  <td><span className="change-pill" data-tone={changeTone(month.sales_yoy)}>{format(month.sales_yoy, 'change')}</span></td>
                  <td title="转化率仅支持单日口径">—</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      ) : <p className="panel-description">所选日期暂无可比月份</p>}
    </Panel>
  );
}

export function CockpitResults({ data, singleDay }: { data: CockpitResponse; singleDay: boolean }) {
  const [selectedDate, setSelectedDate] = useState('');
  const { summary, comparison, daily, monthly_comparison } = data;
  if (!summary) return null;
  const dailyOnly = singleDay ? undefined : '仅支持单日口径';
  const selectedDay = daily.find((day) => day.business_date === selectedDate) ?? daily.at(-1);

  return (
    <>
      <MetricStrip label="核心经营指标">
        <MetricCard
          featured
          label="销售额（筛选区间）"
          value={format(summary.sales_amount, 'compact')}
          exactValue={format(summary.sales_amount, 'money')}
          note={comparison?.sales_yoy != null ? `同比 ${format(comparison.sales_yoy, 'change')}` : '飞书经营日表'}
          tone={changeTone(comparison?.sales_yoy ?? null)}
        />
        <MetricCard
          label="销量"
          value={summary.sales_units === null ? '—' : `${format(summary.sales_units, 'count')} 件`}
          note={summary.customers === null ? '客户数仅支持单日口径' : `客户数 ${format(summary.customers, 'count')}`}
        />
        <MetricCard
          label="支付转化率"
          value={format(summary.conversion_rate, 'percent')}
          note={comparison?.conversion_rate != null ? `去年同期 ${format(comparison.conversion_rate, 'percent')}` : dailyOnly}
        />
        <MetricCard
          label="客单价"
          value={format(summary.average_order_value, 'money')}
          note={comparison?.average_order_value != null ? `去年同期 ${format(comparison.average_order_value, 'money')}` : dailyOnly}
        />
      </MetricStrip>
      <div className="surface comparison-grid">
        <CockpitTrend days={daily} selectedDate={selectedDay?.business_date ?? ''} onSelectDate={setSelectedDate} />
        <MonthlyComparison months={monthly_comparison ?? []} />
      </div>
      {selectedDay && <CockpitDayDetail day={selectedDay} />}
      <dl className="metrics-grid" aria-label="库存概况">
        {inventoryMetrics.map(([key, label]) => (
          <MetricCard key={key} label={label}
            value={data.product_status ? format(data.product_status[key], 'count') : <span className="metric-placeholder">待接入</span>}
            note={data.product_status?.business_date} compact />
        ))}
        <MetricCard label="商品总表" value={<span className="metric-placeholder">待接入</span>} compact />
      </dl>
      <section className="cockpit-section" aria-labelledby="licensed-sales">
        <h2 id="licensed-sales">授权方销售</h2>
        <div className="licensed-grid">
          <Panel title="童装授权方" description="待接入" />
          <Panel title="童鞋授权方" description="待接入" />
        </div>
      </section>
      <section className="cockpit-section" aria-labelledby="supplementary-metrics">
        <h2 id="supplementary-metrics">拒退与推广</h2>
        <dl className="metrics-grid metrics-grid--supplementary">
          {supplementaryMetrics.map(([key, label, kind]) => (
            <MetricCard
              key={key}
              label={label}
              value={format(summary[key], kind)}
              note={key === 'net_sales_amount' && comparison?.net_sales_yoy != null
                ? `同比 ${format(comparison.net_sales_yoy, 'change')}` : undefined}
              compact
            />
          ))}
        </dl>
      </section>
    </>
  );
}
