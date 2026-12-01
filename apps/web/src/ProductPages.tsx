import { lazy, Suspense, useEffect, useMemo, useRef, type FormEvent, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { changeTone, format, type MetricValue } from './cockpit-metrics';
import { MetricCard, MetricStrip, Panel, TableScroll } from './ui/DashboardCards';
import { PageHeader } from './ui/DashboardShell';
import { DateRangeFilter, type DateRange } from './ui/DateRangeFilter';
import { SourceStatus, useDashboardBusinessPeriod, usePageData } from './ui/OperationsUI';
import { chartPalette } from './ui/chart-palette';
import type { ChartOption } from './ui/EChart';
import './product-pages.css';

const EChart = lazy(() => import('./ui/EChart'));

type SourceMap = Record<string, string>;
type CategoryTop = { style_no: string; product_name: string | null; sales_amount: MetricValue; share: MetricValue };
type CategoryLevel = {
  name: string; style_count: number; sales_amount: MetricValue; sales_units: MetricValue;
  share: MetricValue; top_products: CategoryTop[];
};
type Category = CategoryLevel & { children: CategoryLevel[] };
type CategoryReference = { name: string; style_count: number; children: { name: string; style_count: number }[] };
type CategoryResponse = {
  sources: SourceMap; latest_business_date: string | null; categories: Category[]; mapping: CategoryReference[];
  unmatched_sales_rows: number;
  summary: { style_count: MetricValue; sales_amount: MetricValue; sales_units: MetricValue; category_count: MetricValue };
};
type Product = {
  style_no: string; product_name: string | null; category_l1: string | null; category_l2: string | null;
  owner: string | null; support_owner: string | null; target_sales: MetricValue;
  age: number | null; top20: boolean | null; new: boolean | null;
  sales_amount: MetricValue; sales_units: MetricValue; rejection_units: MetricValue;
  rejection_amount: MetricValue; rejection_rate: MetricValue;
};
type ProductsResponse = {
  sources: SourceMap; latest_business_date: string | null; products: Product[]; owners: string[];
  unmatched_sales_rows: number;
  metadata_only: boolean; total: number; page_size: number; page: number;
};
type ProductDetail = {
  sources: SourceMap; product: Product & { product_url: string | null; image_url: string | null; sales_yoy: MetricValue };
  traffic: { page_uv: MetricValue; uv_value: MetricValue; conversion_rate: MetricValue };
  inventory: {
    snapshot_date: string | null; vip_warehouse_units: MetricValue; company_stock_units: MetricValue;
    on_sale_date: string | null; on_sale_units: MetricValue; replenishment_batch_at: string | null;
    suggested_quantity: MetricValue;
  };
  trend: { business_date: string; sales_amount: MetricValue }[];
};

const sourceNames: Record<string, string> = {
  sales: '商品经营数仓', categories: '类目映射表', products: '商品资料与售龄',
  owners: '负责人映射表', product_traffic: '款级流量', stock: '聚水潭库存', product_status: '前台可售',
  replenishment: '影刀补货结果',
};

function SourceNotes({ sources, names, onRetry }: { sources: SourceMap; names: string[]; onRetry: () => void }) {
  const pending = names.filter((name) => sources[name] && sources[name] !== 'ready');
  return pending.length > 0 && (
    <div className="product-source-notes">
      {pending.map((name) => <SourceStatus key={name} status={sources[name]} label={sourceNames[name]} onRetry={onRetry} />)}
    </div>
  );
}

function MappingNote({ count }: { count: number }) {
  return count > 0 && <p className="surface page-status" role="status">
    当前仅统计已匹配款号的经营数据，{format(count, 'count')} 条商品日记录待匹配。
  </p>;
}

function formatRange(range: DateRange) {
  return { start_date: range.startDate, end_date: range.endDate };
}

function loadingStatus(loading: boolean, error: boolean, reload: () => void) {
  if (error) return <SourceStatus status="unavailable" label="页面数据" onRetry={reload} />;
  if (loading) return <p className="surface page-status" role="status">正在读取数据</p>;
  return null;
}

function categoryLink(params: { category?: string; subcategory?: string; style_no: string }) {
  const values = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => { if (value) values.set(key, value); });
  return '/products?' + values;
}

function ProductSalesChart({ title, description, rows, daily = false, selected, onSelect }: {
  title: string; description: string; rows: { name: string; sales_amount: MetricValue }[];
  daily?: boolean; selected?: string; onSelect?: (name: string) => void;
}) {
  const bars = useMemo(() => rows.filter((row) => row.sales_amount !== null), [rows]);
  const option = useMemo<ChartOption>(() => ({
    animation: false,
    grid: { left: 12, right: 12, top: 12, bottom: 2, outerBoundsMode: 'same' },
    tooltip: {
      trigger: 'item', renderMode: 'richText', confine: true,
      valueFormatter: (value) => format(typeof value === 'number' ? value : null, 'money'),
    },
    xAxis: {
      type: 'category', data: bars.map((row) => row.name),
      axisLabel: { color: chartPalette.label, hideOverlap: true, formatter: daily ? (value: string) => value.slice(5).replace('-', '/') : undefined },
      axisLine: { lineStyle: { color: chartPalette.line } },
    },
    yAxis: {
      type: 'value', splitNumber: 3,
      axisLabel: { color: chartPalette.label, formatter: (value: number) => String(value / 10000) },
      splitLine: { lineStyle: { color: chartPalette.line } },
    },
    series: [{
      type: 'bar', name: '销售额', barMaxWidth: 64, cursor: onSelect ? 'pointer' : 'default',
      itemStyle: { borderRadius: [5, 5, 0, 0] },
      data: bars.map((row) => ({
        name: row.name, value: Number(row.sales_amount),
        itemStyle: { color: row.name === selected ? chartPalette.selected : chartPalette.bar },
      })),
    }],
  }), [bars, daily, onSelect, selected]);
  return bars.length > 0 && (
    <Panel title={title} description={description}>
      <Suspense fallback={<div className="product-sales-chart" />}>
        <EChart className="product-sales-chart" option={option} onCategoryClick={onSelect} />
      </Suspense>
    </Panel>
  );
}

function CategoryRow({ row, label, onClick, active }: {
  row: CategoryLevel; label: string; onClick: () => void; active: boolean;
}) {
  return (
    <tr>
      <th scope="row"><button type="button" className="product-text-button" onClick={onClick} aria-pressed={active}>{label}</button></th>
      <td>{format(row.style_count, 'count')}</td>
      <td>{format(row.sales_amount, 'money')}</td>
      <td>{format(row.sales_units, 'count')}</td>
      <td>{format(row.share, 'percent')}</td>
    </tr>
  );
}

export function CategoriesPage() {
  const { range, setRange, latestBusinessDate } = useDashboardBusinessPeriod();
  const [search, setSearch] = useSearchParams();
  const request = usePageData<CategoryResponse>('/api/v1/categories?' + new URLSearchParams(formatRange(range)));
  const { data, loading, reload, error } = request;
  const categoryParam = search.get('category');
  const childParam = search.get('subcategory');
  const selected = data?.categories.find((row) => row.name === categoryParam) ?? data?.categories[0];
  const selectedChild = selected?.children.find((row) => row.name === childParam);
  const selectedTop = selectedChild ?? selected;

  function selectCategory(name: string, sub?: string) {
    const next = new URLSearchParams({ category: name });
    if (sub) next.set('subcategory', sub);
    setSearch(next, { replace: true });
  }

  return (
    <>
      <PageHeader title="品类分析" description="一级、二级品类的销售占比与 TOP 款"
        actions={<DateRangeFilter range={range} latestBusinessDate={data?.latest_business_date}
          presetAnchorDate={latestBusinessDate}
          onQuery={setRange} onRefresh={reload} loading={loading} />} />
      <div className="dashboard-content">
        {loadingStatus(loading, error, reload)}
        {data && (
          <>
            <SourceNotes sources={data.sources} names={['sales', 'categories', 'products']} onRetry={reload} />
            <MappingNote count={data.unmatched_sales_rows} />
            <MetricStrip label="品类汇总">
              <MetricCard label="分析范围款数" value={format(data.summary.style_count, 'count')}
                note={data.sources.products === 'ready' ? 'TOP20 与新品去重' : '已匹配 TOP20 · 售龄待接入'} />
              <MetricCard featured label="销售额" value={format(data.summary.sales_amount, 'compact')} exactValue={format(data.summary.sales_amount, 'money')} />
              <MetricCard label="销量" value={format(data.summary.sales_units, 'count')} />
              <MetricCard label="一级品类数" value={format(data.summary.category_count, 'count')} />
            </MetricStrip>
            <ProductSalesChart title="一级品类销售分布（万元）" description="点柱子或下方品类查看明细"
              rows={data.categories} selected={selected?.name} onSelect={selectCategory} />
            <div className="product-split">
              <Panel title="一级与二级品类" description="选择一级品类展开二级品类">
                {data.categories.length > 0 ? (
                  <TableScroll label="一、二级品类经营数据" className="product-table">
                    <table className="dashboard-table ops-table">
                      <thead><tr><th>品类</th><th>款数</th><th>销售额</th><th>销量</th><th>销售额占比</th></tr></thead>
                      <tbody>{data.categories.map((row) => (
                        <CategoryRow key={row.name} row={row} label={row.name} onClick={() => selectCategory(row.name)}
                          active={selected?.name === row.name} />
                      ))}</tbody>
                    </table>
                    {selected && selected.children.length > 0 && (
                      <table className="dashboard-table ops-table product-subcategories" aria-label={selected.name + '的二级品类'}>
                        <thead><tr><th>二级品类</th><th>款数</th><th>销售额</th><th>销量</th><th>销售额占比</th></tr></thead>
                        <tbody>{selected.children.map((row) => (
                          <CategoryRow key={row.name} row={row} label={row.name} onClick={() => selectCategory(selected.name, row.name)}
                            active={selectedChild?.name === row.name} />
                        ))}</tbody>
                      </table>
                    )}
                  </TableScroll>
                ) : <p className="panel-description">{data.sources.sales === 'ready' ? '所选日期暂无经营记录' : '销售占比等待商品经营数据'}</p>}
              </Panel>
              <Panel title={selectedTop ? `${selectedTop.name} · TOP 款` : '品类 TOP 款'} description="按所选类别内的销售额排序">
                {selectedTop && selected && selectedTop.top_products.length > 0 ? (
                  <TableScroll label="品类 TOP 款排行" className="product-table">
                    <table className="dashboard-table ops-table">
                      <thead><tr><th>款号</th><th>销售额</th><th>类内占比</th></tr></thead>
                      <tbody>{selectedTop.top_products.map((row) => (
                        <tr key={row.style_no}>
                          <th scope="row">
                            <Link className="product-link" to={categoryLink({ category: selected.name, subcategory: selectedChild?.name, style_no: row.style_no })}>
                              {row.style_no}
                            </Link>
                            {row.product_name && <small>{row.product_name}</small>}
                          </th>
                          <td>{format(row.sales_amount, 'money')}</td><td>{format(row.share, 'percent')}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </TableScroll>
                ) : <p className="panel-description">所选品类暂无排行</p>}
              </Panel>
            </div>
            {data.mapping.length > 0 && (
              <Panel title="类目映射" description="以下款数来自类目维护表">
                <div className="product-reference">
                  {data.mapping.map((row) => (
                    <details key={row.name}>
                      <summary>{row.name} · {format(row.style_count, 'count')} 款</summary>
                      <ul>{row.children.map((child) => <li key={child.name}>{child.name} · {format(child.style_count, 'count')} 款</li>)}</ul>
                    </details>
                  ))}
                </div>
              </Panel>
            )}
          </>
        )}
      </div>
    </>
  );
}

function ProductFields({ fields }: { fields: [string, ReactNode][] }) {
  return <dl className="product-fields">{fields.map(([label, value]) => (
    <div key={label}><dt>{label}</dt><dd>{value ?? '—'}</dd></div>
  ))}</dl>;
}

function SelectedProduct({ style, range, onClose }: { style: string; range: DateRange; onClose: () => void }) {
  const request = usePageData<ProductDetail>(`/api/v1/products/${encodeURIComponent(style)}?` + new URLSearchParams(formatRange(range)));
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => { title.current?.focus(); }, [style]);
  const detail = request.data;
  const product = detail?.product;
  const salePeriod = `${range.startDate} 至 ${range.endDate}`;

  return (
    <section className="surface dashboard-panel product-detail" aria-label="单品明细">
      <header className="product-detail-header">
        <div>
          <h2 ref={title} tabIndex={-1}>{style} · 单品明细</h2>
          {product?.product_name && <p className="panel-description">{product.product_name}</p>}
        </div>
        <button className="toolbar-button" type="button" onClick={onClose}>关闭明细</button>
      </header>
      {loadingStatus(request.loading, request.error, request.reload)}
      {detail && product && (
        <div className="product-detail-body">
          <div className="product-identity">
            {product.image_url && <img src={product.image_url} alt={product.product_name ?? style}
              loading="lazy" width="84" height="84" referrerPolicy="no-referrer" />}
            <div>
              <ProductFields fields={[
                ['类目', [product.category_l1, product.category_l2].filter(Boolean).join(' / ') || '未归类'],
                ['运营负责人', product.owner], ['跟单负责人', product.support_owner],
                ['目标销售额', format(product.target_sales, 'money')],
                ['售龄', product.age === null ? '—' : `${product.age} 天`],
              ]} />
              {product.product_url && <a className="product-link" href={product.product_url}
                target="_blank" rel="noreferrer">打开唯品会商品</a>}
            </div>
          </div>
          <section aria-label="销售与流量">
            <h3>销售与流量</h3><p className="panel-description">{salePeriod}</p>
            <ProductFields fields={[
              ['销售额', format(product.sales_amount, 'money')], ['销量', format(product.sales_units, 'count')],
              ['销售额同比', <span data-tone={changeTone(product.sales_yoy)}>{format(product.sales_yoy, 'change')}</span>],
              ['商详 UV', format(detail.traffic.page_uv, 'count')], ['UV 价值', format(detail.traffic.uv_value, 'money')],
              ['款级转化率', format(detail.traffic.conversion_rate, 'percent')],
            ]} />
          </section>
          <ProductSalesChart title="日销售额趋势（万元）" description={salePeriod} daily
            rows={detail.trend.map((day) => ({ name: day.business_date, sales_amount: day.sales_amount }))} />
          <div className="product-split">
            <section aria-label="拒退表现">
              <h3>拒退表现</h3><p className="panel-description">{salePeriod}</p>
              <ProductFields fields={[
                ['拒退件数', format(product.rejection_units, 'count')],
                ['数量拒退率', format(product.rejection_rate, 'percent')],
                ['拒退金额', format(product.rejection_amount, 'money')],
              ]} />
            </section>
            <section aria-label="库存快照">
              <h3>库存快照</h3>
              <ProductFields fields={[
                ['唯品仓实物', <>{format(detail.inventory.vip_warehouse_units, 'count')} <small>{detail.inventory.snapshot_date}</small></>],
                ['总库存', <>{format(detail.inventory.company_stock_units, 'count')} <small>{detail.inventory.snapshot_date}</small></>],
                ['前台可售', <>{format(detail.inventory.on_sale_units, 'count')} <small>{detail.inventory.on_sale_date}</small></>],
                ['建议补货量', <>{format(detail.inventory.suggested_quantity, 'count')} <small>{detail.inventory.replenishment_batch_at?.replace('T', ' ').slice(0, 16)}</small></>],
              ]} />
            </section>
          </div>
          <SourceNotes sources={detail.sources} names={['sales', 'products', 'owners', 'product_traffic', 'stock', 'product_status', 'replenishment']} onRetry={request.reload} />
        </div>
      )}
    </section>
  );
}

export function ProductsPage() {
  const { range, setRange, latestBusinessDate } = useDashboardBusinessPeriod();
  const [search, setSearch] = useSearchParams();
  const currentStyle = search.get('style_no');
  const category = search.get('category') ?? '';
  const subcategory = search.get('subcategory') ?? '';
  const query = search.get('q') ?? '';
  const kind = search.get('kind') ?? '';
  const owner = search.get('owner') ?? '';
  const page = search.get('page') ?? '1';
  const listHeading = useRef<HTMLHeadingElement>(null);
  const request = usePageData<ProductsResponse>('/api/v1/products?' + new URLSearchParams({
    ...formatRange(range), q: query, kind, owner, category, subcategory, page,
  }));
  const { data, loading, reload, error } = request;

  function update(values: Record<string, string>) {
    const next = new URLSearchParams(search);
    for (const [name, value] of Object.entries(values)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    setSearch(next, { replace: true });
  }

  function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    update({ q: String(values.get('q') ?? '').trim(), page: '', style_no: '' });
  }

  function closeDetail() {
    update({ style_no: '' });
    listHeading.current?.focus();
  }

  const returnParams = new URLSearchParams({ category });
  if (subcategory) returnParams.set('subcategory', subcategory);
  const appliedCategory = [category, subcategory].filter(Boolean).join(' / ');
  const totalPages = data ? Math.ceil(data.total / data.page_size) : 0;

  return (
    <>
      <PageHeader title="单品详情 · 到人" description="TOP20 主卖款与新品的经营、库存及负责人"
        actions={<DateRangeFilter range={range} latestBusinessDate={data?.latest_business_date}
          presetAnchorDate={latestBusinessDate} onQuery={(next) => { setRange(next); update({ page: '' }); }}
          onRefresh={reload} loading={loading} />} />
      <div className="dashboard-content">
        <section className="surface dashboard-panel" aria-label="单品筛选">
          <form className="ops-toolbar product-toolbar" onSubmit={lookup}>
            <div className="product-search">
              <label>款号或商品名<input key={query} name="q" type="search" maxLength={100} placeholder="输入款号或商品名" defaultValue={query} /></label>
              <button type="submit" className="toolbar-button">查询</button>
            </div>
            <label>负责人
              <select value={owner} onChange={(event) => update({ owner: event.currentTarget.value, page: '', style_no: '' })}>
                <option value="">全部负责人</option>
                {owner && !data?.owners.includes(owner) && <option>{owner}</option>}
                {data?.owners.map((name) => <option key={name}>{name}</option>)}
              </select>
            </label>
            <label>分析范围
              <select value={kind} onChange={(event) => update({ kind: event.currentTarget.value, page: '', style_no: '' })}>
                <option value="">全部</option><option value="top">TOP20</option><option value="new">新品（售龄 ≤ 30 天）</option>
              </select>
            </label>
            {appliedCategory && (
              <div className="product-category-filter">
                <Link className="product-link" to={'/categories?' + returnParams}>返回 {appliedCategory}</Link>
                <button className="toolbar-button" type="button" onClick={() => update({ category: '', subcategory: '', page: '' })}>清除品类</button>
              </div>
            )}
          </form>
        </section>
        {loadingStatus(loading, error, reload)}
        {data && <div className="product-list-notes">
          <SourceNotes sources={data.sources} names={['sales', 'categories', 'products', 'owners']} onRetry={reload} />
          <MappingNote count={data.unmatched_sales_rows} />
        </div>}
        {currentStyle && <SelectedProduct style={currentStyle} range={range} onClose={closeDetail} />}
        <section className="surface dashboard-panel" aria-label="单品列表">
          <h2 ref={listHeading} tabIndex={-1}>{data?.metadata_only ? '商品与负责人资料' : '单品经营列表'}</h2>
          {data?.metadata_only && <p className="panel-description">销售排名等待商品经营数据，当前展示已维护的类目及负责人记录。</p>}
          {data && data.products.length > 0 ? (
            <TableScroll label="单品经营数据表" className="product-table">
              <table className="dashboard-table ops-table product-list-table">
                <thead><tr><th>款号</th><th>类目</th><th>负责人</th><th>范围</th><th>销售额</th><th>销量</th><th>拒退率</th></tr></thead>
                <tbody>{data.products.map((row) => (
                  <tr key={row.style_no} data-selected={currentStyle === row.style_no}>
                    <th scope="row">
                      <button className="product-text-button" type="button" aria-label={`查看 ${row.style_no} 单品明细`}
                        aria-pressed={currentStyle === row.style_no}
                        onClick={() => update({ style_no: row.style_no })}>{row.style_no}</button>
                      {row.product_name && <small>{row.product_name}</small>}
                    </th>
                    <td>{[row.category_l1, row.category_l2].filter(Boolean).join(' / ') || '未归类'}</td>
                    <td>{row.owner ?? '—'}</td>
                    <td>
                      {row.top20 && <span className="product-kind" data-kind="top">TOP20</span>}
                      {row.new && <span className="product-kind" data-kind="new">新品 · {row.age} 天</span>}
                      {!row.top20 && !row.new && '—'}
                    </td>
                    <td>{format(row.sales_amount, 'money')}</td><td>{format(row.sales_units, 'count')}</td>
                    <td>{format(row.rejection_rate, 'percent')}</td>
                  </tr>
                ))}</tbody>
              </table>
            </TableScroll>
          ) : data && !loading && <p className="panel-description">当前筛选暂无记录</p>}
          {data && totalPages > 1 && (
            <div className="product-pagination">
              <button type="button" className="toolbar-button" disabled={data.page <= 1}
                onClick={() => update({ page: String(data.page - 1), style_no: '' })}>上一页</button>
              <span>第 {data.page} / {totalPages} 页 · 共 {data.total} 款</span>
              <button type="button" className="toolbar-button" disabled={data.page >= totalPages}
                onClick={() => update({ page: String(data.page + 1), style_no: '' })}>下一页</button>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
