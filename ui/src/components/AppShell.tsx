import { NavLink, Outlet } from 'react-router-dom';
import { DEMO_ROLES } from '../api/client';
import { useIdentity } from '../identity';
import { Icon, type IconName } from './icons';

const ROLE_LABEL: Record<string, string> = {
  employee: 'Employee (internal)',
  knowledge_owner: 'Knowledge owner (confidential)',
  data_governance: 'Data governance (confidential)',
};

function MenuLink({ to, icon, label, end = false }: { to: string; icon: IconName; label: string; end?: boolean }) {
  return (
    <li>
      <NavLink to={to} end={end} className="nav-link">
        <Icon name={icon} />
        <span>{label}</span>
      </NavLink>
    </li>
  );
}

/** Left menu, the role picker and the routed page. Menu order follows the project brief. */
export function AppShell() {
  const { identity, setRole } = useIdentity();
  const role = identity.roles[0] ?? 'employee';
  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Project menu">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <Icon name="book" />
          </div>
          <div>
            <strong>ch24 Knowledge RAG</strong>
            <div className="brand-sub">Ingestion and hybrid retrieval</div>
          </div>
        </div>
        <nav className="nav">
          <div className="nav-group">
            <ul>
              <MenuLink to="/" icon="overview" label="Overview" end />
              <MenuLink to="/api" icon="api" label="API reference" />
            </ul>
          </div>
          <div className="nav-group">
            <p className="nav-label">Knowledge Base</p>
            <ul>
              <MenuLink to="/knowledge/glossary" icon="book" label="Term glossary" />
              <MenuLink to="/knowledge/about" icon="about" label="About this Project" />
              <MenuLink to="/knowledge/tools" icon="tools" label={'Tools & Frameworks'} />
            </ul>
          </div>
          <hr className="nav-divider" />
          <div className="nav-group nav-footer">
            <ul>
              <MenuLink to="/quiz" icon="check" label="Check My Understanding" />
            </ul>
          </div>
        </nav>
      </aside>
      <div className="main-col">
        <header className="topbar">
          <div className="topbar-meta">
            <span className="chip">
              <span className="chip-label">Tenant </span>
              {identity.tenantId}
            </span>
            <span className="chip">
              <span className="chip-label">Principal </span>
              {identity.principalId}
            </span>
          </div>
          <label className="field-inline">
            <span className="small muted">Role</span>
            <select
              aria-label="Demo role"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              {DEMO_ROLES.map((r) => (
                <option key={r} value={r}>{ROLE_LABEL[r]}</option>
              ))}
            </select>
          </label>
          <a className="btn btn-ghost btn-sm" href="/docs" target="_blank" rel="noreferrer">Swagger UI</a>
        </header>
        <main id="main" className="content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
