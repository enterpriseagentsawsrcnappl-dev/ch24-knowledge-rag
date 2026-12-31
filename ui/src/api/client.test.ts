import { describe, expect, it } from 'vitest';
import { ApiError, DEFAULT_IDENTITY, apiRequest, describeError, identityHeaders } from './client';
import { stubFetch } from '../test/fetchMock';

describe('identityHeaders', () => {
  it('sends the gateway headers, with roles comma separated', () => {
    expect(identityHeaders({ ...DEFAULT_IDENTITY, roles: ['employee', 'data_governance'] })).toEqual({
      'X-Tenant-Id': 'tenant-demo',
      'X-Principal-Id': 'emp-1',
      'X-Roles': 'employee,data_governance',
    });
  });
});

describe('apiRequest', () => {
  it('sends identity headers and parses the JSON body', async () => {
    const { calls } = stubFetch({ '/v1/collections': { body: [] } });
    const out = await apiRequest<unknown[]>('/v1/collections', { identity: DEFAULT_IDENTITY });
    expect(out).toEqual([]);
    expect(calls[0].headers['X-Principal-Id']).toBe('emp-1');
  });

  it('turns the {code, message} envelope into an ApiError', async () => {
    stubFetch({ '/v1/collections': { status: 403, body: { code: 'FORBIDDEN', message: 'Missing permission knowledge:read' } } });
    const err = await apiRequest('/v1/collections', { identity: DEFAULT_IDENTITY }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(403);
    expect(describeError(err)).toBe('Missing permission knowledge:read (FORBIDDEN, HTTP 403)');
  });

  it('sends a JSON body on POST', async () => {
    const { calls } = stubFetch({ '/v1/collections/c1/search': { body: { hits: [] } } });
    await apiRequest('/v1/collections/c1/search', { method: 'POST', body: { query: 'leave' }, identity: DEFAULT_IDENTITY });
    expect(calls[0].method).toBe('POST');
  });
});
