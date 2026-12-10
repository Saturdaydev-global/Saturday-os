import {OperationsNav} from './OperationsNav';
import type {ReactNode} from 'react';

interface AppShellProps {
  children: ReactNode;
  offline: boolean;
  active?: 'stock' | 'sales' | 'dashboard' | 'updates' | `extension:${string}`;
}

export function AppShell({children, offline, active='stock'}: AppShellProps) {
  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside>
        <OperationsNav active={active}/>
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
