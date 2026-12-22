export function LaunchShell() {
  return (
    <div className="ais-boot-shell" role="status" aria-busy="true" aria-label="正在加载自动询价系统">
      <aside className="ais-boot-sider" aria-hidden="true">
        <div className="ais-boot-brand" />
        <div className="ais-boot-nav">
          {Array.from({ length: 6 }, (_, index) => <div key={index} className="ais-boot-nav-row" />)}
        </div>
      </aside>
      <main className="ais-boot-main" aria-hidden="true">
        <header className="ais-boot-header"><div className="ais-boot-header-line" /></header>
        <section className="ais-boot-content">
          <div className="ais-boot-card-row" />
          <div className="ais-boot-card-block" />
        </section>
      </main>
      <span className="ais-boot-sr">正在加载自动询价系统</span>
    </div>
  );
}

export function PageLoading() {
  return (
    <div className="ais-page-loading" role="status" aria-busy="true" aria-label="页面加载中">
      <div className="ais-page-loading-heading" />
      <div className="ais-page-loading-grid">
        <div />
        <div />
        <div />
      </div>
      <div className="ais-page-loading-panel" />
      <span className="ais-boot-sr">正在加载页面</span>
    </div>
  );
}
