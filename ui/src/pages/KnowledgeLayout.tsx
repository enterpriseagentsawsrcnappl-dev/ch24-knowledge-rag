import { NavLink, Outlet } from 'react-router-dom';
import { PageHeader } from '../components/ui';

const TABS = [
  { to: '/knowledge/glossary', label: 'Term glossary' },
  { to: '/knowledge/about', label: 'About this Project' },
  { to: '/knowledge/tools', label: 'Tools & Frameworks' },
  { to: '/knowledge/code', label: 'Code explainer' },
];

/** Shared frame for the Knowledge Base pages. The code explainer is reached as a tab. */
export function KnowledgeLayout() {
  return (
    <>
      <PageHeader eyebrow="Knowledge Base" title="Learn this project" subtitle="Terms, scope, tools and code, each checked against the repository." />
      <nav className="tabbar" aria-label="Knowledge Base tabs">
        {TABS.map((t) => (
          <NavLink key={t.to} to={t.to} className={({ isActive }) => (isActive ? 'tab tab-active' : 'tab')}>
            {t.label}
          </NavLink>
        ))}
      </nav>
      <div className="enter">
        <Outlet />
      </div>
    </>
  );
}
