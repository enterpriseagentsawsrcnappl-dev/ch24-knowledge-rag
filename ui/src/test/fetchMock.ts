import { vi } from 'vitest';

export interface MockRoute {
  status?: number;
  body: unknown;
}

/**
 * Replaces fetch with a table of path -> response. Any path that is not in the table fails the test,
 * so a page that calls an unexpected endpoint is caught. The calls are returned for assertions.
 */
export function stubFetch(routes: Record<string, MockRoute>) {
  const calls: { path: string; method: string; headers: Record<string, string> }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    const method = init?.method ?? 'GET';
    const headers = Object.fromEntries(Object.entries((init?.headers ?? {}) as Record<string, string>));
    calls.push({ path: url.pathname, method, headers });
    const route = routes[url.pathname];
    if (!route) throw new Error(`Unmocked request: ${method} ${url.pathname}`);
    return new Response(JSON.stringify(route.body), {
      status: route.status ?? 200,
      headers: { 'Content-Type': 'application/json' },
    });
  });
  vi.stubGlobal('fetch', fn);
  return { calls, fn };
}
