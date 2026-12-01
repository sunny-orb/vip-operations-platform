import { useId, useRef, useState } from 'react';
import { TableScroll } from './DashboardCards';
import { usePageData } from './OperationsUI';
import { sourceLocations } from './source-locations';

const statusLabels = {
  current: '已同步', refreshing: '同步中', stale: '同步失败', unavailable: '未同步',
  configured: '已配置', awaiting_source: '待接入', awaiting_rules: '待确认口径',
};

type DataSource = {
  id: string;
  label: string;
  provider: string;
  status: keyof typeof statusLabels;
  business_date: string | null;
  fetched_at: string | null;
  next_sync_at: string | null;
};

const beijingTime = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short',
});

function formatTime(value: string | null) {
  return value ? beijingTime.format(new Date(value)) : '—';
}

function SourceName({ source }: { source: DataSource }) {
  const location = sourceLocations[source.provider === '飞书' && source.id !== 'daily' ? `${source.id}_feishu` : source.id];
  return (
    <th scope="row">
      {location?.href ? (
        <a className="data-updates-source-link" href={location.href} target="_blank" rel="noreferrer">{source.label}</a>
      ) : source.label}
      <small>{source.provider}{location?.table && <> · <code>{location.table}</code></>}</small>
    </th>
  );
}

export function DataUpdates() {
  const [open, setOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const { data, loading, error, reload } = usePageData<{ sources: DataSource[] }>(open ? '/api/v1/data-status' : null);

  return (
    <>
      <button className="toolbar-button" type="button" aria-haspopup="dialog" onClick={() => {
        dialog.current?.showModal();
        setOpen(true);
      }}>数据更新</button>
      <dialog className="data-updates" ref={dialog} aria-labelledby={titleId} onClose={() => setOpen(false)}>
        <header className="data-updates-header">
          <h2 id={titleId}>数据更新</h2>
          <button className="data-updates-close" type="button" aria-label="关闭数据更新"
            onClick={() => dialog.current?.close()}>×</button>
        </header>
        <div className="data-updates-body">
          {loading && !data && <p role="status">正在读取</p>}
          {error && <div className="data-updates-error" role="alert">
            <span>读取失败</span><button className="toolbar-button" type="button" onClick={reload}>重试</button>
          </div>}
          {data && (
            <TableScroll label="各数据源更新时间">
              <table className="dashboard-table data-updates-table">
                <thead><tr>
                  <th scope="col">数据源</th><th scope="col">业务日期</th><th scope="col">最近同步</th>
                  <th scope="col">下次执行</th><th scope="col">状态</th>
                </tr></thead>
                <tbody>{data.sources.map((source) => (
                  <tr key={source.id}>
                    <SourceName source={source} />
                    <td>{source.business_date ?? '—'}</td>
                    <td>{formatTime(source.fetched_at)}</td>
                    <td>{formatTime(source.next_sync_at)}</td>
                    <td><span className="data-updates-status" data-status={source.status}>{statusLabels[source.status]}</span></td>
                  </tr>
                ))}</tbody>
              </table>
            </TableScroll>
          )}
        </div>
      </dialog>
    </>
  );
}
