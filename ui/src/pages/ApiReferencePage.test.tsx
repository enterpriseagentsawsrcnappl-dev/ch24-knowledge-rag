import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import fixture from '../test/openapi.fixture.json';
import { renderApp } from '../test/render';
import { stubFetch } from '../test/fetchMock';

describe('API reference page', () => {
  it('renders every operation from the openapi.json fixture with its models', async () => {
    stubFetch({ '/openapi.json': { body: fixture } });
    renderApp('/api');
    const list = await screen.findByRole('list', { name: 'API operations' });
    const items = within(list).getAllByRole('listitem');
    expect(items).toHaveLength(13);
    for (const path of Object.values((fixture as { paths: Record<string, unknown> }).paths)) {
      expect(path).toBeDefined();
    }
    const paths = Object.keys((fixture as { paths: Record<string, unknown> }).paths);
    for (const p of paths) {
      expect(within(list).getAllByText(p).length).toBeGreaterThan(0);
    }
    expect(list.textContent).toContain('Request: DocumentIn');
    expect(screen.getByRole('link', { name: 'Open Swagger UI' }).getAttribute('href')).toBe('/docs');
    expect(screen.getByText('13', { selector: '.kpi-value' })).toBeTruthy();
  });

  it('shows the error envelope when the document cannot be read', async () => {
    stubFetch({ '/openapi.json': { status: 503, body: {} } });
    renderApp('/api');
    await waitFor(() => expect(screen.getByText(/HTTP 503/)).toBeTruthy());
  });
});
