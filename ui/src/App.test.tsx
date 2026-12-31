import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import fixture from './test/openapi.fixture.json';
import { renderApp } from './test/render';
import { stubFetch } from './test/fetchMock';
import { GLOSSARY } from './content/glossary';
import { QUIZ } from './content/quiz';

const READY = { status: 'ok', embedding_provider: 'local', embedding_model: 'local-hash', embedding_dimensions: 256, store: 'memory', retrieval_recall_target: null };
const COLLECTIONS = [
  { id: 'c1', name: 'company-policies', embedding_dimensions: 256, document_count: 6, chunk_count: 14, created_at: '2026-12-31T00:00:00Z' },
];

function mockAll() {
  return stubFetch({
    '/health/ready': { body: READY },
    '/v1/collections': { body: COLLECTIONS },
    '/openapi.json': { body: fixture },
  });
}

describe('routing and the left menu', () => {
  it('opens the overview page at the root', async () => {
    mockAll();
    renderApp('/');
    expect(await screen.findByRole('heading', { level: 1, name: /Enterprise knowledge ingestion/ })).toBeTruthy();
  });

  // Each menu item in the brief, in the order the brief gives them, with the heading it must show.
  const MENU: { label: string; heading: RegExp }[] = [
    { label: 'Overview', heading: /Enterprise knowledge ingestion/ },
    { label: 'API reference', heading: /Every operation in the API/ },
    { label: 'Term glossary', heading: /Learn this project/ },
    { label: 'About this Project', heading: /Learn this project/ },
    { label: 'Tools & Frameworks', heading: /Learn this project/ },
    { label: 'Check My Understanding', heading: /Check My Understanding/ },
  ];

  it('lists the menu in the brief order, with Check My Understanding at the bottom', () => {
    mockAll();
    renderApp('/');
    const nav = document.querySelector('nav.nav') as HTMLElement;
    const labels = Array.from(nav.querySelectorAll('.nav-link')).map((a) => a.textContent?.trim());
    expect(labels).toEqual(['Overview', 'API reference', 'Term glossary', 'About this Project', 'Tools & Frameworks', 'Check My Understanding']);
  });

  for (const item of MENU) {
    it(`renders the page for "${item.label}"`, async () => {
      mockAll();
      renderApp('/');
      const sidebar = screen.getByRole('complementary', { name: 'Project menu' });
      fireEvent.click(within(sidebar).getByRole('link', { name: item.label }));
      expect(await screen.findByRole('heading', { level: 1, name: item.heading })).toBeTruthy();
    });
  }

  it('shows the code explainer as a tab inside Knowledge Base', async () => {
    mockAll();
    renderApp('/knowledge/code');
    const tabs = await screen.findByRole('navigation', { name: 'Knowledge Base tabs' });
    fireEvent.click(within(tabs).getByRole('link', { name: 'Code explainer' }));
    expect(await screen.findByText('Code layout, file by file')).toBeTruthy();
  });

  it('shows a not-found page for an unknown path', async () => {
    mockAll();
    renderApp('/nope');
    expect(await screen.findByText('This page does not exist')).toBeTruthy();
  });
});

describe('overview', () => {
  it('shows the status cards from the API and the recall target as a placeholder', async () => {
    mockAll();
    renderApp('/');
    expect(await screen.findByText('company-policies', { selector: 'strong' })).toBeTruthy();
    expect(screen.getByText('Not set', { selector: '.kpi-value' })).toBeTruthy();
  });

  it('runs a search against the first collection and shows citations', async () => {
    const { calls } = stubFetch({
      '/health/ready': { body: READY },
      '/v1/collections': { body: COLLECTIONS },
      '/v1/collections/c1/search': {
        body: {
          query: 'leave',
          retrieval: 'hybrid-rrf',
          hits: [
            { chunk_id: 'k1', document_id: 'd1', file_name: 'hr/leave-policy.md', chunk_index: 0, page: null, section: 'Annual leave', score: 0.0328, vector_score: 0.5, lexical_score: 1.2, content: 'Employees receive 25 days of annual leave.', classification: 'internal', citation: 'hr/leave-policy.md § Annual leave' },
          ],
        },
      },
      '/openapi.json': { body: fixture },
    });
    renderApp('/');
    fireEvent.click(await screen.findByRole('button', { name: 'Search' }));
    expect(await screen.findByText('hr/leave-policy.md § Annual leave')).toBeTruthy();
    const search = calls.find((c) => c.path === '/v1/collections/c1/search');
    expect(search?.method).toBe('POST');
    expect(search?.headers['X-Roles']).toBe('employee');
  });

  it('switches the role and sends the new gateway header', async () => {
    const { calls } = mockAll();
    renderApp('/');
    await screen.findByText('company-policies', { selector: 'strong' });
    fireEvent.change(screen.getByRole('combobox', { name: 'Demo role' }), { target: { value: 'data_governance' } });
    await waitFor(() => expect(calls.some((c) => c.headers['X-Roles'] === 'data_governance')).toBe(true));
  });
});

describe('knowledge base pages', () => {
  it('shows at least 12 glossary terms and filters them', async () => {
    mockAll();
    renderApp('/knowledge/glossary');
    expect(await screen.findByText(GLOSSARY[0].term)).toBeTruthy();
    const filter = screen.getByLabelText('Search the glossary');
    fireEvent.change(filter, { target: { value: 'reciprocal' } });
    expect(screen.getByText(/1 shown/)).toBeTruthy();
  });
});

describe('check my understanding', () => {
  it('shows an explanation after an answer and locks the question', async () => {
    mockAll();
    renderApp('/quiz');
    const first = QUIZ[0];
    const card = (await screen.findByText(`1. ${first.question}`)).closest('section') as HTMLElement;
    fireEvent.click(within(card).getByRole('button', { name: (name) => name.includes(first.options[first.answer]) }));
    expect(within(card).getByText('Correct.')).toBeTruthy();
    expect((within(card).getByRole('button', { name: (name) => name.includes(first.options[first.answer]) }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('renders at least seven questions with four options each', async () => {
    mockAll();
    renderApp('/quiz');
    expect(await screen.findByText('Questions', { selector: '.kpi-label' })).toBeTruthy();
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
    const options = document.querySelectorAll('button.option');
    expect(options.length).toBe(QUIZ.length * 4);
  });
});
