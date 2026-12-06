import type {ReactNode} from 'react';

interface AppShellProps {
  children: ReactNode;
  offline: boolean;
  active?: 'stock' | 'sales';
}

export function AppShell({children, offline, active='stock'}: AppShellProps) {
  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside>
        <div className="nav-title">Operations</div>
        <nav className="app-nav" aria-label="Main navigation">
          <a className={active==='stock'?'nav active':'nav'} href="/sat/" aria-current={active==='stock'?'page':undefined}>Stock finder</a>
          <a className="nav" href="/sat/?production=1">Production</a>
          <a className={active==='sales'?'nav active':'nav'} href="/sat/?view=sales" aria-current={active==='sales'?'page':undefined}>Sales &amp; billing</a>
          <a className="nav" href="/sat/?area=purchasing">Purchasing and expenses</a>
          <a className="nav" href="/sat/employees">Employees</a>
          <a className="nav" href="/odoo">Management ↗</a>
        </nav>
        <div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
      </aside>
      <main id="main-content" tabIndex={-1}>
        <div className="connection-status" role="status">
          {offline ? 'No connection. Reconnect to continue.' : ''}
        </div>
        {children}
      </main>
    </div>
  );
}
