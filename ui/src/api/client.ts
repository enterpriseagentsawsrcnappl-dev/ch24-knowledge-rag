import type { ErrorEnvelope } from './types';

/** The gateway identity the UI sends. In production a gateway sets these headers; the demo UI sets them itself. */
export interface Identity {
  tenantId: string;
  principalId: string;
  roles: string[];
}

export const DEMO_ROLES = ['employee', 'knowledge_owner', 'data_governance'] as const;

export const DEFAULT_IDENTITY: Identity = {
  tenantId: 'tenant-demo',
  principalId: 'emp-1',
  roles: ['employee'],
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, envelope: Partial<ErrorEnvelope>) {
    super(envelope.message ?? `Request failed with status ${status}`);
    this.name = 'ApiError';
    this.status = status;
    this.code = envelope.code ?? `http_${status}`;
  }
}

export function identityHeaders(identity: Identity): Record<string, string> {
  return {
    'X-Tenant-Id': identity.tenantId,
    'X-Principal-Id': identity.principalId,
    'X-Roles': identity.roles.join(','),
  };
}

/** Calls the API through the same-origin proxy. Errors use the {code, message} envelope. */
export async function apiRequest<T>(
  path: string,
  options: { method?: 'GET' | 'POST' | 'DELETE'; body?: unknown; identity: Identity },
): Promise<T> {
  const { method = 'GET', body, identity } = options;
  const headers: Record<string, string> = { Accept: 'application/json', ...identityHeaders(identity) };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await response.text();
  const data = text ? (JSON.parse(text) as unknown) : null;
  if (!response.ok) {
    const envelope = (data ?? {}) as Partial<ErrorEnvelope>;
    throw new ApiError(response.status, envelope);
  }
  return data as T;
}

/** Turns any thrown value into a line that can be shown to the user. */
export function describeError(err: unknown): string {
  if (err instanceof ApiError) return `${err.message} (${err.code}, HTTP ${err.status})`;
  if (err instanceof Error) return err.message;
  return 'Unknown error';
}
