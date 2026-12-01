import { Fragment, useState, type FormEvent } from 'react';
import { MetricCard, MetricStrip, Panel, TableScroll } from './ui/DashboardCards';
import { PageHeader } from './ui/DashboardShell';
import { SourceStatus, usePageData } from './ui/OperationsUI';
import { sourceLocations } from './ui/source-locations';
import './inventory-page.css';

type Source = {
  status: 'ready' | 'empty' | 'awaiting_source' | 'unavailable';
  business_date: string | null;
  batch_at: string | null;
};

type Quantities = {
  total_stock: number | null;
  vip_stock: number | null;
  on_sale_units: number | null;
  replenishable_units: number | null;
  recent_7d_sales: number | null;
  suggested_quantity: number | null;
  safety_stock: string | null;
  transfer_check: boolean | null;
};

type InventoryStyle = Quantities & { style_no: string; product_name: string | null; sku_count: number };
type InventorySku = Quantities & { barcode: string };
type InventoryContext = {
  safety_days: number;
  sources: Record<'stock' | 'product_status' | 'replenishment', Source>;
  total: number;
  page: number;
  page_size: number;
};
type InventoryData = InventoryContext & {
  coverage: { style_count: number; sku_count: number } | null;
  on_sale_total: number | null;
  top_recent_sales: InventoryStyle | null;
  rows: InventoryStyle[];
};
type InventoryDetail = InventoryContext & { style_no: string; rows: InventorySku[] };
type InventoryFilter = { asOf: string; safetyDays: number; search: string; page: number };

const initialFilter: InventoryFilter = { asOf: '', safetyDays: 5, search: '', page: 1 };
const stockColumns = [
  ['total_stock', '总库存'],
  ['vip_stock', '唯品仓实物'],
  ['on_sale_units', '前台可售'],
  ['replenishable_units', '补货可用数'],
  ['recent_7d_sales', '近 7 天销量'],
  ['safety_stock', '安全线'],
  ['suggested_quantity', '建议补货量'],
] as const;

const businessPreview = import.meta.env.MODE === 'business-preview';

const sourceLinks = [
  ['stock', '实物库存', '聚水潭库存快照', sourceLocations.stock?.href ?? null],
  ['product_status', '前台可售', '数仓 · 商品常态 BWD', sourceLocations.product_status?.href ?? null],
  ['replenishment', '补货建议', '影刀商品总表', businessPreview ? null : 'https://applink.feishu.cn/client/chat/open?openChatId=oc_0bfad851982c9c169b13c0618c54c1b4&position=6'],
] as const;

const quantity = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 });
const batchTime = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', dateStyle: 'medium', timeStyle: 'short',
});

function numberText(value: number | string | null) {
  return value === null ? '—' : quantity.format(Number(value));
}

function SourceStrip({ sources, onRetry }: { sources: InventoryContext['sources']; onRetry: () => void }) {
  return (
    <div className="inventory-sources">
      {sourceLinks.map(([id, title, name, link]) => {
        const source = sources[id];
        const timestamp = source.batch_at ? batchTime.format(new Date(source.batch_at)) : source.business_date;
        const status = id === 'replenishment' && source.status === 'awaiting_source' ? 'awaiting_sync' : source.status;
        return (
          <section key={id} className="surface inventory-source" aria-label={title}>
            <h2>{title}</h2>
            <SourceStatus status={status} label="同步状态" onRetry={onRetry} />
            {timestamp && (
              <span className="inventory-source-time">
                {source.batch_at ? '补货批次' : '库存快照'} {timestamp}
              </span>
            )}
            {link ? <a href={link} target="_blank" rel="noreferrer">{name}</a> : <span>{name}</span>}
          </section>
        );
      })}
    </div>
  );
}

function StockCells({ row }: { row: Quantities }) {
  return (
    <>
      {stockColumns.map(([key]) => <td key={key}>{numberText(row[key])}</td>)}
      <td>
        {row.transfer_check === true ? <span className="inventory-action">核查调拨</span>
          : row.transfer_check === false ? '暂未触发' : '—'}
      </td>
    </>
  );
}

function StockHeaders({ first }: { first: string }) {
  return (
    <thead>
      <tr>
        <th scope="col">{first}</th>
        {stockColumns.map(([key, label]) => <th key={key} scope="col">{label}</th>)}
        <th scope="col">调拨</th>
      </tr>
    </thead>
  );
}

function InventoryPagination({ label, page, size, total, onPage }: {
  label: string; page: number; size: number; total: number; onPage: (page: number) => void;
}) {
  if (total <= size) return null;
  const pages = Math.ceil(total / size);
  return (
    <nav className="inventory-pagination" aria-label={label}>
      <button className="toolbar-button" type="button" disabled={page === 1} onClick={() => onPage(page - 1)}>上一页</button>
      <span role="status">第 {page} / {pages} 页，共 {total} 条</span>
      <button className="toolbar-button" type="button" disabled={page >= pages} onClick={() => onPage(page + 1)}>下一页</button>
    </nav>
  );
}

function SkuDetails({ style, context, asOf }: { style: InventoryStyle; context: InventoryContext; asOf: string }) {
  const [page, setPage] = useState(1);
  const { sources } = context;
  const query = new URLSearchParams({ safety_days: String(context.safety_days), page: String(page) });
  if (asOf) query.set('as_of', asOf);
  if (sources.stock.business_date) query.set('stock_date', sources.stock.business_date);
  if (sources.product_status.business_date) query.set('availability_date', sources.product_status.business_date);
  if (sources.replenishment.batch_at) query.set('batch_at', sources.replenishment.batch_at);
  const { data, loading, error, reload } = usePageData<InventoryDetail>(
    `/api/v1/inventory/${encodeURIComponent(style.style_no)}?${query}`,
  );

  if (error) return <SourceStatus status="unavailable" label="条码明细" onRetry={reload} />;
  if (loading || !data) return <p className="panel-description" role="status">正在读取条码明细</p>;
  if (!data.rows.length) return <p className="panel-description" role="status">当前快照暂无条码明细</p>;

  return (
    <>
      {sourceLinks.map(([id, title]) => (
        sources[id].status === 'ready' && data.sources[id].status !== 'ready'
          ? <SourceStatus key={id} status={data.sources[id].status} label={title} onRetry={reload} />
          : null
      ))}
      <table className="dashboard-table ops-table inventory-table" aria-label={`${style.style_no} 条码库存`}>
        <StockHeaders first="条码" />
        <tbody>
          {data.rows.map((row) => (
            <tr key={row.barcode}>
              <th scope="row">{row.barcode}</th>
              <StockCells row={row} />
            </tr>
          ))}
        </tbody>
      </table>
      <InventoryPagination label="条码分页" page={data.page} size={data.page_size} total={data.total} onPage={setPage} />
    </>
  );
}

export function InventoryPage() {
  const [filter, setFilter] = useState(initialFilter);
  const [expandedStyle, setExpandedStyle] = useState<string | null>(null);
  const query = new URLSearchParams({ safety_days: String(filter.safetyDays), page: String(filter.page) });
  if (filter.asOf) query.set('as_of', filter.asOf);
  if (filter.search) query.set('search', filter.search);
  const { data, loading, error, reload } = usePageData<InventoryData>(`/api/v1/inventory?${query}`);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setFilter({
      asOf: String(values.get('as_of') ?? ''),
      safetyDays: Number(values.get('safety_days')),
      search: String(values.get('search') ?? '').trim(),
      page: 1,
    });
    setExpandedStyle(null);
  }

  function changePage(page: number) {
    setFilter((current) => ({ ...current, page }));
    setExpandedStyle(null);
  }

  const coverage = data?.coverage;
  const salesLeader = data?.top_recent_sales;
  const hasDataSource = data && Object.values(data.sources).some((source) => source.status === 'ready');
  const datesDiffer = Boolean(
    data?.sources.stock.business_date && data.sources.replenishment.business_date
    && data.sources.stock.business_date !== data.sources.replenishment.business_date,
  );

  return (
    <>
      <PageHeader title="库存补货" description="按款与条码查看库存、仓库可用数和补货建议" />
      <div className="dashboard-content inventory-page">
        <form className="surface dashboard-panel ops-toolbar inventory-filters" aria-label="库存筛选" onSubmit={search}>
          <label>款号、条码或商品名<input name="search" type="search" maxLength={100} placeholder="输入款号、条码或商品名" /></label>
          <label>截至日期<input name="as_of" type="date" /></label>
          <label>安全天数<input name="safety_days" type="number" min={1} max={90} defaultValue={5} required /></label>
          <button className="toolbar-button" type="submit">查询</button>
          <button className="toolbar-button" type="button" onClick={reload} disabled={loading}>刷新</button>
        </form>
        <MetricStrip label="库存指标">
          <MetricCard label="补货表覆盖" value={coverage ? `${numberText(coverage.style_count)} 款` : '—'}
            note={coverage ? `${numberText(coverage.sku_count)} 个条码` : '影刀结果待同步'} />
          <MetricCard label="前台可售库存" value={numberText(data?.on_sale_total ?? null)} note="后台售卖口径" />
          <MetricCard label="近 7 天销量最高" value={numberText(salesLeader?.recent_7d_sales ?? null)}
            note={salesLeader?.product_name ?? salesLeader?.style_no} />
          <MetricCard label="安全天数" value={`${data?.safety_days ?? filter.safetyDays} 天`}
            note="近 7 天销量 ÷ 7 × 安全天数" />
        </MetricStrip>
        {loading && <p className="surface page-status" role="status">正在读取库存与补货结果</p>}
        {error && <SourceStatus status="unavailable" label="库存页面" onRetry={reload} />}
        {data && <SourceStrip sources={data.sources} onRetry={reload} />}
        <Panel title="补货与调拨" description="当前库存按各自快照展示，补货建议取影刀最新成功批次。">
          {datesDiffer && (
            <p className="inventory-date-note" role="status">实物库存与补货批次业务日期不同，调拨判断待对齐。</p>
          )}
          {data?.rows.length ? (
            <>
              <TableScroll label="款级库存与补货数据表" className="inventory-table-scroll">
                <table className="dashboard-table ops-table inventory-table" aria-label="款级库存与补货">
                  <StockHeaders first="款号 / 商品" />
                  <tbody>
                    {data.rows.map((row) => {
                      const expanded = expandedStyle === row.style_no;
                      const detailId = `inventory-skus-${encodeURIComponent(row.style_no)}`;
                      return (
                        <Fragment key={row.style_no}>
                          <tr>
                            <th scope="row">
                              <button className="inventory-style-button" type="button" aria-expanded={expanded}
                                aria-controls={expanded ? detailId : undefined}
                                onClick={() => setExpandedStyle(expanded ? null : row.style_no)}>
                                {row.style_no} <span>{expanded ? '收起' : `查看 ${row.sku_count} 个条码`}</span>
                              </button>
                              {row.product_name && <span className="inventory-product-name">{row.product_name}</span>}
                            </th>
                            <StockCells row={row} />
                          </tr>
                          {expanded && (
                            <tr id={detailId} className="inventory-sku-details">
                              <td colSpan={stockColumns.length + 2}>
                                <SkuDetails style={row} context={data} asOf={filter.asOf} />
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </TableScroll>
              <InventoryPagination label="库存分页" page={data.page} size={data.page_size} total={data.total} onPage={changePage} />
            </>
          ) : !loading && data && (
            <p className="panel-description" role="status">
              {hasDataSource || Object.values(data.sources).some((source) => source.status === 'empty')
                ? '当前筛选暂无库存或补货记录。'
                : '有库存快照或补货批次后，这里会展示款级和条码明细。'}
            </p>
          )}
        </Panel>
        <Panel title="调拨与低动销">
          <p className="panel-description">唯品仓实物低于安全线且有补货可用数时，按同一业务日提示核查调拨。</p>
          <p className="panel-description">低动销阈值待确认。总库存按已确认的仓库范围展示。</p>
        </Panel>
      </div>
    </>
  );
}
