import { lazy, Suspense, useMemo } from 'react';
import { format, type Day } from './cockpit-metrics';
import { Panel } from './ui/DashboardCards';
import { chartPalette } from './ui/chart-palette';
import type { ChartOption } from './ui/EChart';

const EChart = lazy(() => import('./ui/EChart'));

function shortDate(date: string) {
  const [, month, day] = date.split('-');
  return `${Number(month)}/${Number(day)}`;
}

export function CockpitTrend({ days, selectedDate, onSelectDate }: {
  days: Day[];
  selectedDate: string;
  onSelectDate: (date: string) => void;
}) {
  const firstDay = days[0]?.business_date;
  const lastDay = days.at(-1)?.business_date;
  const dateLabel = firstDay === lastDay ? firstDay : `${firstDay} 至 ${lastDay}`;
  const hasSales = days.some((day) => day.sales_amount !== null);

  const option = useMemo<ChartOption>(() => ({
    animation: false,
    textStyle: { fontFamily: 'Geist Variable, PingFang SC, sans-serif' },
    grid: { left: 12, right: 12, top: 12, bottom: 2, outerBoundsMode: 'same' },
    tooltip: {
      trigger: 'item',
      renderMode: 'richText',
      confine: true,
      valueFormatter: (value) => format(typeof value === 'number' ? value : null, 'money'),
    },
    xAxis: {
      type: 'category',
      data: days.map((day) => day.business_date),
      axisLabel: { formatter: shortDate, hideOverlap: true, color: chartPalette.label, fontSize: 11 },
      axisTick: { show: false },
      axisLine: { onZero: false, lineStyle: { color: chartPalette.line } },
    },
    yAxis: {
      type: 'value',
      splitNumber: 3,
      axisLabel: { formatter: (value: number) => String(value / 10_000), color: chartPalette.label, fontSize: 11 },
      splitLine: { lineStyle: { color: chartPalette.line } },
    },
    series: [{
      type: 'bar',
      name: '销售额',
      cursor: 'pointer',
      barMaxWidth: 54,
      barMinHeight: 2,
      itemStyle: { borderRadius: [5, 5, 0, 0] },
      emphasis: { itemStyle: { color: chartPalette.hover } },
      data: days.map((day) => ({
        name: day.business_date,
        value: day.sales_amount === null ? null : Number(day.sales_amount),
        itemStyle: { color: day.business_date === selectedDate ? chartPalette.selected : chartPalette.bar },
      })),
    }],
  }), [days, selectedDate]);

  return (
    <Panel title="日销售额趋势（万元）" description={firstDay && dateLabel} className="comparison-panel">
      {hasSales ? (
        <Suspense fallback={<p className="sales-chart panel-description" role="status">正在加载趋势图</p>}>
          <EChart className="sales-chart" option={option} onCategoryClick={onSelectDate} />
        </Suspense>
      ) : <p className="panel-description">所选日期暂无销售额</p>}
      <div className="trend-controls">
        {hasSales && <span>点击柱子查看当日明细</span>}
        {days.length > 0 && (
          <label className="trend-date-picker">
            明细日期
            <select value={selectedDate} onChange={(event) => onSelectDate(event.currentTarget.value)}>
              {days.map(({ business_date }) => <option key={business_date}>{business_date}</option>)}
            </select>
          </label>
        )}
      </div>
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
