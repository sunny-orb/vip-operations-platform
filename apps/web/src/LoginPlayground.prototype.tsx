// Five throwaway login designs on /login?playground=1&variant=A. No real sign-in or persisted selection.
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AuthFrame, FeishuMark } from './AuthFrame';
import './login-playground.prototype.css';

const variants = [
  { id: 'A', name: '简约留白', en: 'Quiet focus', description: '轻盈、克制，打开就能进入工作。', detail: '品牌、说明和登录操作收拢在一张卡片内。', colors: ['#f5f7f4', '#3a7253', '#ffffff'], style: '绿色主题 · 统一对齐' },
  { id: 'B', name: '森林双栏', en: 'A grounded welcome', description: '深绿与白，稳重而有亲和力。', detail: '左侧表达工作台的价值，右侧专注登录。深绿延续现有看板，双栏让大屏更舒展。', colors: ['#183e31', '#e4ecde', '#ffffff'], style: '左右分栏 · 森林绿 · 品牌氛围' },
  { id: 'C', name: '品牌洋红', en: 'A brighter perspective', description: '鲜明、有记忆点，更接近唯品气质。', detail: '大字号与几何画面建立品牌印象。洋红成为唯一的视觉重点，登录直接融入页面。', colors: ['#dc176c', '#f5dce7', '#fffafc'], style: '不对称布局 · 洋红 · 几何构成' },
  { id: 'D', name: '夜航工作台', en: 'Clarity after dark', description: '暗色与荧光绿，像打开经营中枢。', detail: '以经营视图作为视觉主角，登录卡片悬于右侧。深色带来专注感，强调工作台的工具属性。', colors: ['#151c20', '#cce88e', '#293538'], style: '暗色画布 · 数据意象 · 紧凑卡片' },
  { id: 'E', name: '暖纸编辑', en: 'Work, thoughtfully', description: '纸张质感与编排感，更松弛、有人情味。', detail: '用暖白、细线和衬线标题呈现编辑感。登录像翻开工作手册，安静但有自己的性格。', colors: ['#f3eee4', '#4e5538', '#d7c8ac'], style: '杂志编排 · 暖纸色 · 文字主导' },
] as const;
type Variant = (typeof variants)[number];
type IconName = 'left' | 'right' | 'desktop' | 'phone' | 'expand' | 'check' | 'copy' | 'heart' | 'shield' | 'back';

function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  const paths: Record<IconName, ReactNode> = {
    left: <path d="m14 6-6 6 6 6" />,
    right: <path d="m10 6 6 6-6 6" />,
    desktop: <><rect x="3" y="4" width="18" height="13" rx="2" /><path d="M8 21h8m-4-4v4" /></>,
    phone: <><rect x="6" y="2" width="12" height="20" rx="2.5" /><path d="M10 18h4" /></>,
    expand: <path d="M14 3h7v7m0-7-8 8M10 21H3v-7m0 7 8-8" />,
    check: <path d="m5 12 4 4L19 6" />,
    copy: <><rect x="8" y="8" width="12" height="13" rx="2" /><path d="M16 8V3H3v13h5" /></>,
    heart: <path d="M20.5 5.5a5 5 0 0 0-7 0L12 7l-1.5-1.5a5 5 0 0 0-7 7L12 21l8.5-8.5a5 5 0 0 0 0-7Z" />,
    shield: <><path d="m12 3 8 3v6c0 4-5 8-8 9-3-1-8-5-8-9V6l8-3Z" /><path d="m8 12 3 3 5-6" /></>,
    back: <path d="M19 12H5m6-6-6 6 6 6" />,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>;
}

function Brand({ short = false }: { short?: boolean }) {
  return <div className="lp-brand"><span className="lp-brand-mark">vip<span>·</span></span><span>{short ? '唯品会' : '唯品会经营工作台'}</span></div>;
}

function LoginButton({ onDemo, children = '使用飞书登录' }: { onDemo: () => void; children?: ReactNode }) {
  return <button className="lp-signin" onClick={onDemo}><FeishuMark /><span>{children}</span><Icon name="right" size={17} /></button>;
}

function AccessNote() {
  return <p className="lp-access"><Icon name="shield" size={14} /><span>使用公司飞书账号，访问权限由应用管理员管理</span></p>;
}

function VariantA({ onDemo }: { onDemo: () => void }) {
  return <AuthFrame>
    <h1>登录经营工作台</h1>
    <p className="auth-description">使用公司飞书账号登录，<br />查看销售、商品与库存数据。</p>
    <button className="auth-primary" onClick={onDemo}><FeishuMark /><span>使用飞书登录</span></button>
    <p className="auth-help">如需开通访问，请联系应用管理员。</p>
  </AuthFrame>;
}

function VariantB({ onDemo }: { onDemo: () => void }) {
  return <section className="lp-scene lp-b">
    <div className="lp-b-story">
      <Brand />
      <div className="lp-b-headline"><p className="lp-kicker">唯品会 · 经营有据</p><h1>看清经营，<br />从容决策。</h1><p>让分散的数据，<br />成为每天清晰的工作方向。</p></div>
      <div className="lp-b-art" aria-hidden="true"><div className="lp-b-orbit" /><div className="lp-b-art-caption"><span>THE BIG PICTURE</span><span>01 — 05</span></div><div className="lp-b-bars">{[38, 57, 45, 68, 59, 80, 72, 94].map((height, i) => <i key={i} style={{ height: `${height}%` }} />)}</div></div>
      <div className="lp-b-topics"><span>01 销售趋势</span><span>02 商品表现</span><span>03 库存节奏</span></div>
    </div>
    <main className="lp-b-login"><div className="lp-b-form"><span className="lp-small-tag"><span />企业工作空间</span><h2>登录经营工作台</h2><p className="lp-intro">欢迎回来。<br />使用公司飞书账号，继续今天的工作。</p><LoginButton onDemo={onDemo} /><p className="lp-session-note">登录状态将保持 3 天</p><div className="lp-b-help"><Icon name="shield" /><p>由飞书统一管理访问权限<br /><span>如需开通，请联系应用管理员</span></p></div></div><span className="lp-b-footer">唯品会经营工作台</span></main>
  </section>;
}

function VariantC({ onDemo }: { onDemo: () => void }) {
  return <section className="lp-scene lp-c">
    <header className="lp-scene-header"><Brand /><span className="lp-header-aside">A NEW PERSPECTIVE.</span></header>
    <main className="lp-c-main"><div className="lp-c-copy"><span className="lp-c-index">唯品会 / 经营工作台</span><h1>好的经营，<br />从<span>看见</span>开始。</h1><p className="lp-intro">把销售、商品与库存连在一起。<br />每一次打开，都离业务更近一步。</p><LoginButton onDemo={onDemo} /><span className="lp-c-signin-note">公司飞书账号 · 登录保持三天</span></div><div className="lp-c-poster" aria-hidden="true"><div className="lp-c-poster-label">EVERY DETAIL.<br />A BIGGER PICTURE.</div><div className="lp-c-shape"><i /><i /><i /></div><div className="lp-c-poster-bottom"><span>唯品 · 看见价值</span><span>↗</span></div></div></main>
    <footer className="lp-scene-footer"><span>SALES / PRODUCTS / INVENTORY</span><AccessNote /></footer>
  </section>;
}

function MiniChart() {
  return <div className="lp-mini-chart" aria-hidden="true"><div className="lp-mini-chart-lines"><i /><i /><i /></div><svg viewBox="0 0 400 120" preserveAspectRatio="none"><path d="M0 100 36 82 72 89 108 61 144 69 180 39 216 48 252 29 288 35 324 13 360 23 400 5" fill="none" stroke="currentColor" strokeWidth="2.5" vectorEffect="non-scaling-stroke" /></svg></div>;
}

function VariantD({ onDemo }: { onDemo: () => void }) {
  return <section className="lp-scene lp-d">
    <header className="lp-scene-header"><Brand /><span className="lp-d-header-note"><i />专注每一个经营时刻</span></header>
    <main className="lp-d-main"><div className="lp-d-story"><p className="lp-kicker">BRING IT ALL INTO VIEW</p><h1>一屏掌握，<br /><span>经营全局。</span></h1><p className="lp-intro">从趋势到细节，让每一份数据都有方向。</p><div className="lp-d-dashboard" aria-hidden="true"><div className="lp-d-dashboard-top"><span><i />经营视图</span><span>OVERVIEW</span></div><div className="lp-d-chart-title">连接业务的每一面<span>销售 · 商品 · 库存</span></div><MiniChart /><div className="lp-d-dashboard-bottom"><span>销售趋势</span><span>商品表现</span><span>库存结构</span></div></div></div><div className="lp-d-login"><span className="lp-d-icon"><Icon name="shield" size={24} /></span><p className="lp-kicker">你的统一工作入口</p><h2>进入经营工作台</h2><p className="lp-intro">用熟悉的飞书账号，<br />连接你的日常经营工作。</p><LoginButton onDemo={onDemo} children="通过飞书进入" /><div className="lp-d-login-note"><Icon name="check" size={14} />企业统一登录<span>·</span>保持在线 3 天</div><p className="lp-d-help">如需开通访问，请联系应用管理员</p></div></main>
    <footer className="lp-scene-footer"><span>唯品会 · 公司内部经营工作空间</span><span>ONE WORKSPACE. A CLEARER VIEW.</span></footer>
  </section>;
}

function VariantE({ onDemo }: { onDemo: () => void }) {
  return <section className="lp-scene lp-e">
    <header className="lp-scene-header"><Brand /><span className="lp-header-aside">THE OPERATIONS NOTEBOOK</span></header>
    <main className="lp-e-main"><div className="lp-e-copy"><p className="lp-kicker">让工作，回归井然</p><h1>一切井然，<br /><em>即刻开始。</em></h1><p className="lp-intro">你的经营日常，值得一个清晰的开始。<br />这里连接销售、商品与库存的每一面。</p><div className="lp-e-entry"><span className="lp-e-entry-label">工作台入口<small>YOUR WORKSPACE</small></span><LoginButton onDemo={onDemo} /></div><p className="lp-session-note">使用公司飞书账号 · 登录状态保持三天</p></div><aside className="lp-e-index"><p className="lp-e-index-title">一份经营工作的目录<span>CONTENTS</span></p>{[['01', '看趋势', '销售表现，心中有数。'], ['02', '看商品', '每一款，都有新机会。'], ['03', '看库存', '进与退，都有好节奏。']].map(([n, title, description]) => <div key={n} className="lp-e-index-row"><span>{n}</span><div><h2>{title}</h2><p>{description}</p></div><span>↗</span></div>)}<div className="lp-e-seal" aria-hidden="true">唯品<br />经营</div></aside></main>
    <footer className="lp-scene-footer"><span>每天，向清晰更近一步。</span><AccessNote /></footer>
  </section>;
}

const scenes = { A: VariantA, B: VariantB, C: VariantC, D: VariantD, E: VariantE };

export default function LoginPlayground() {
  const [params, setParams] = useSearchParams();
  const variant = variants.find(({ id }) => id === params.get('variant')) ?? variants[0];
  const mobile = params.get('viewport') === 'mobile';
  const canvas = params.get('canvas') === '1';
  const embedded = params.get('embedded') === '1';
  const clean = params.get('clean') === '1';
  const [favorites, setFavorites] = useState<string[]>([]);
  const [copied, setCopied] = useState(false);
  const [demo, setDemo] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const [stageSize, setStageSize] = useState({ width: 1000, height: 600 });
  const Scene = scenes[variant.id];

  const update = useCallback((values: Record<string, string>) => {
    setParams(current => {
      const next = new URLSearchParams(current);
      Object.entries(values).forEach(([key, value]) => next.set(key, value));
      return next;
    }, { replace: true });
  }, [setParams]);

  const cycle = useCallback((direction: number) => {
    const index = variants.findIndex(({ id }) => id === variant.id);
    update({ variant: variants[(index + direction + variants.length) % variants.length].id });
  }, [update, variant.id]);

  useEffect(() => {
    const keydown = (event: KeyboardEvent) => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || (event.target instanceof HTMLElement && event.target.closest('input, textarea, select, [contenteditable="true"]'))) return;
      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault();
        const direction = event.key === 'ArrowLeft' ? -1 : 1;
        if (embedded) window.parent.postMessage({ type: 'vip-login-preview:cycle', direction }, window.location.origin);
        else cycle(direction);
      }
    };
    window.addEventListener('keydown', keydown);
    return () => window.removeEventListener('keydown', keydown);
  }, [cycle, embedded]);

  useEffect(() => {
    if (!stage.current || canvas) return;
    const observer = new ResizeObserver(([entry]) => setStageSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(stage.current);
    return () => observer.disconnect();
  }, [canvas]);

  useEffect(() => {
    if (canvas) return;
    const receive = (event: MessageEvent) => {
      if (event.origin === window.location.origin && event.source === frame.current?.contentWindow && event.data?.type === 'vip-login-preview:cycle' && [-1, 1].includes(event.data.direction)) cycle(event.data.direction);
    };
    window.addEventListener('message', receive);
    return () => window.removeEventListener('message', receive);
  }, [canvas, cycle]);

  useEffect(() => {
    if (!demo) return;
    const timeout = window.setTimeout(() => setDemo(false), 3600);
    return () => window.clearTimeout(timeout);
  }, [demo]);

  const canvasUrl = `/login?${new URLSearchParams({ playground: '1', variant: variant.id, canvas: '1' })}`;
  const favorite = favorites.includes(variant.id);
  const previewWidth = mobile ? 390 : 1120;
  const previewHeight = mobile ? 760 : 680;
  const previewScale = Math.max(.1, Math.min(stageSize.width / previewWidth, stageSize.height / previewHeight, 1));
  function toggleFavorite() {
    setFavorites(current => current.includes(variant.id) ? current.filter(id => id !== variant.id) : [...current, variant.id]);
  }
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch { setCopied(false); }
  }

  const switcher = <div className="lp-switcher" aria-label="方案切换">
    <button className="lp-icon-button" onClick={() => cycle(-1)} aria-label="上一方案"><Icon name="left" /></button>
    <span><b>{variant.id}</b>{variant.name}<small>{variants.findIndex(({ id }) => id === variant.id) + 1} / 5</small></span>
    <button className="lp-icon-button" onClick={() => cycle(1)} aria-label="下一方案"><Icon name="right" /></button>
    {!canvas && <><i className="lp-switcher-divider" /><button className={`lp-favorite ${favorite ? 'is-selected' : ''}`} aria-pressed={favorite} onClick={toggleFavorite}><Icon name={favorite ? 'check' : 'heart'} size={16} />{favorite ? '已加入候选' : '加入候选'}</button></>}
    {canvas && <a href={`/login?playground=1&variant=${variant.id}`} className="lp-canvas-back">返回 Playground</a>}
  </div>;

  if (canvas) return <div className="lp-canvas"><Scene onDemo={() => setDemo(true)} />{!embedded && !clean && switcher}{demo && <div className="lp-demo-toast" role="status"><Icon name="check" />登录按钮预览成功，正式页将使用现有飞书登录</div>}</div>;

  return <main className="lp-playground">
    <header className="lp-lab-header"><div className="lp-lab-title"><span className="lp-lab-mark"><span /><span /><span /><span /></span><strong>登录页 <span>Playground</span></strong><span className="lp-lab-badge">DESIGN EXPLORATION</span></div><a href="/cockpit"><Icon name="back" size={15} />返回工作台</a></header>
    <div className="lp-lab-body"><aside className="lp-sidebar"><div className="lp-sidebar-heading"><span className="lp-overline">PICK YOUR DIRECTION</span><h1>选择你的<br />第一印象。</h1><p>五种风格，同一个工作台。<br />找到最适合你的那一个。</p></div><nav aria-label="登录页设计方案">{variants.map(item => <button key={item.id} className={`lp-variant-tab ${variant.id === item.id ? 'is-active' : ''}`} aria-current={variant.id === item.id ? 'true' : undefined} onClick={() => update({ variant: item.id })}><span className={`lp-variant-thumbnail lp-thumb-${item.id}`} aria-hidden="true"><i /><i /><i /></span><span><small>方案 {item.id}</small><strong>{item.name}</strong></span>{favorites.includes(item.id) ? <Icon name="check" size={15} /> : variant.id === item.id && <span className="lp-active-dot" />}</button>)}</nav><div className="lp-sidebar-foot"><span>我的候选</span><p aria-live="polite">{favorites.length ? favorites.map(id => `${id} ${variants.find(v => v.id === id)!.name}`).join('、') : '喜欢的方案可以先标记下来'}</p><small>仅本地预览 · 不改变当前登录页</small></div></aside>
    <section className="lp-workbench" aria-label="设计预览"><div className="lp-preview-toolbar"><span><i />方案 {variant.id}<b>{variant.name}</b></span><div className="lp-preview-tools"><div className="lp-device-toggle" aria-label="预览尺寸"><button aria-pressed={!mobile} onClick={() => update({ viewport: 'desktop' })}><Icon name="desktop" size={16} />桌面</button><button aria-pressed={mobile} onClick={() => update({ viewport: 'mobile' })}><Icon name="phone" size={16} />手机</button></div><a href={canvasUrl} target="_blank" rel="noreferrer" title="全屏查看此方案" aria-label="全屏查看此方案"><Icon name="expand" size={16} /></a></div></div>
    <div ref={stage} className={`lp-preview-stage ${mobile ? 'is-mobile' : ''}`}><div className="lp-preview-scaled" style={{ width: previewWidth * previewScale, height: previewHeight * previewScale }}><iframe ref={frame} key={`${variant.id}-${mobile}`} title={`方案 ${variant.id} ${variant.name}${mobile ? '手机' : '桌面'}预览`} src={`${canvasUrl}&embedded=1`} className="lp-preview-frame" style={{ width: previewWidth, height: previewHeight, transform: `scale(${previewScale})` }} /></div></div>
    <div className="lp-design-note"><div><span className="lp-overline">{variant.en}</span><h2>{variant.name}<small>{variant.style}</small></h2><p>{variant.detail}</p></div><div className="lp-design-colors" aria-label="方案配色">{variant.colors.map(color => <span key={color} style={{ background: color }} title={color} />)}</div></div></section></div>
    <div className="lp-bottom-hint"><span>用 <kbd>←</kbd> <kbd>→</kbd> 也能切换</span><button onClick={() => { void copyLink(); }}><Icon name={copied ? 'check' : 'copy'} size={15} />{copied ? '链接已复制' : '复制当前方案链接'}</button></div>
    {switcher}
  </main>;
}
