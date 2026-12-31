import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { Card, PageHeader } from './components/ui';
import { AboutPage } from './pages/AboutPage';
import { ApiReferencePage } from './pages/ApiReferencePage';
import { CodeExplainerPage } from './pages/CodeExplainerPage';
import { GlossaryPage } from './pages/GlossaryPage';
import { KnowledgeLayout } from './pages/KnowledgeLayout';
import { OverviewPage } from './pages/OverviewPage';
import { QuizPage } from './pages/QuizPage';
import { ToolsPage } from './pages/ToolsPage';

/** Route table. The left menu in AppShell links to these paths. */
export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OverviewPage />} />
        <Route path="api" element={<ApiReferencePage />} />
        <Route path="knowledge" element={<KnowledgeLayout />}>
          <Route index element={<Navigate to="glossary" replace />} />
          <Route path="glossary" element={<GlossaryPage />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="tools" element={<ToolsPage />} />
          <Route path="code" element={<CodeExplainerPage />} />
        </Route>
        <Route path="quiz" element={<QuizPage />} />
        <Route
          path="*"
          element={
            <>
              <PageHeader eyebrow="Not found" title="This page does not exist" subtitle="Use the left menu to choose a page." />
              <Card><p className="muted">No route matches this address.</p></Card>
            </>
          }
        />
      </Route>
    </Routes>
  );
}
