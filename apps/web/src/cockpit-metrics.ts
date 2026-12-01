export const supplementaryMetrics = [
  ['net_sales_amount', '销售额（不含拒退）', 'money'],
  ['net_sales_units', '销量（不含拒退）', 'count'],
  ['rejection_units', '拒退件数', 'count'],
  ['rejection_rate', '拒退率', 'percent'],
  ['otd_spend', 'OTD 推广花费', 'money'],
  ['otd_output', 'OTD 推广产出金额', 'money'],
] as const;

export type MetricValue = string | number | null;
type Summary = Record<(typeof supplementaryMetrics)[number][0] |
  'sales_amount' | 'sales_units' | 'customers' | 'conversion_rate' | 'average_order_value', MetricValue>;

export type Day = Summary & { business_date: string };

export type CockpitResponse = {
  status: 'ready' | 'empty' | 'awaiting_source' | 'unavailable';
  summary: Summary | null;
  daily: Day[];
  comparison: {
    start_date: string;
    end_date: string;
    sales_yoy: MetricValue;
    net_sales_yoy: MetricValue;
    conversion_rate: MetricValue;
    average_order_value: MetricValue;
  } | null;
  monthly_comparison: {
    month: string;
    end_date: string;
    sales_amount: MetricValue;
    previous_sales_amount: MetricValue;
    sales_yoy: MetricValue;
  }[];
  latest_business_date: string | null;
  fetched_at: string | null;
  next_sync_at: string | null;
  refresh_status: 'current' | 'refreshing' | 'stale' | 'unavailable' | null;
  product_status: {
    business_date: string;
    on_sale_units: MetricValue;
    sku_count: number;
    listed_product_count: number;
  } | null;
};

const formats = {
  money: new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' }),
  compact: new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 }),
  count: new Intl.NumberFormat('zh-CN'),
  percent: new Intl.NumberFormat('zh-CN', {
    style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2,
  }),
  change: new Intl.NumberFormat('zh-CN', {
    style: 'percent', maximumFractionDigits: 1, signDisplay: 'exceptZero',
  }),
};

export function format(value: MetricValue | undefined, kind: keyof typeof formats) {
  if (value == null || (typeof value === 'string' && !value.trim())) return '—';
  const numeric = Number(value);
  return Number.isFinite(numeric) ? formats[kind].format(numeric) : '—';
}

export function changeTone(value: MetricValue): 'positive' | 'negative' | undefined {
  if (value === null || Number(value) === 0) return undefined;
  return Number(value) > 0 ? 'positive' : 'negative';
}
