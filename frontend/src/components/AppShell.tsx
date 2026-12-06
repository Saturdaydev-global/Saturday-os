import type {ReactNode} from 'react';

interface AppShellProps {
  children: ReactNode;
  offline: boolean;
}

export function AppShell({children, offline}: AppShellProps) {
  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside>
        <div className="nav-title">Operations</div>
        <nav className="app-nav" aria-label="Main navigation">
          <a className="nav active" href="/sat/" aria-current="page">Stock finder</a>
          <a className="nav" href="/odoo">Management ↗</a>
        </nav>
        <div className="nav-bottom"><a href="/web/session/logout?redirect=/sat/">Sign out</a></div>
      </aside>
      <main id="main-content" tabIndex={-1}>
        <div className="connection-status" role="status">
          {offline ? 'No connection. Reconnect to check current stock.' : ''}
        </div>
        {children}
      </main>
    </div>
  );
}
