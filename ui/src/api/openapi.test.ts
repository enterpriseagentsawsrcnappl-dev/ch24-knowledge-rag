import { describe, expect, it } from 'vitest';
import fixture from '../test/openapi.fixture.json';
import { listOperations, modelName, type OpenApiDoc } from './openapi';

// The same 13 routes as app/main.py, in method and path form.
const ROUTES = [
  ['GET', '/health/live'],
  ['GET', '/health/ready'],
  ['GET', '/v1/collections'],
  ['POST', '/v1/collections'],
  ['GET', '/v1/collections/{collection_id}/documents'],
  ['POST', '/v1/collections/{collection_id}/documents'],
  ['POST', '/v1/collections/{collection_id}/scan'],
  ['GET', '/v1/documents/{document_id}'],
  ['DELETE', '/v1/documents/{document_id}'],
  ['POST', '/v1/collections/{collection_id}/search'],
  ['POST', '/v1/collections/{collection_id}/answers'],
  ['POST', '/v1/evaluation/recall'],
  ['GET', '/v1/collections/{collection_id}/classification'],
];

describe('listOperations', () => {
  const ops = listOperations(fixture as OpenApiDoc);

  it('returns every operation in the real openapi.json fixture', () => {
    expect(ops).toHaveLength(ROUTES.length);
    for (const [method, path] of ROUTES) {
      expect(ops.some((o) => o.method === method && o.path === path), `${method} ${path}`).toBe(true);
    }
  });

  it('names the request and response models', () => {
    const upload = ops.find((o) => o.method === 'POST' && o.path === '/v1/collections/{collection_id}/documents');
    expect(upload?.requestModel).toBe('DocumentIn');
    expect(upload?.responseModel).toBe('DocumentUploadOut');
    const list = ops.find((o) => o.method === 'GET' && o.path === '/v1/collections');
    expect(list?.responseModel).toBe('CollectionOut[]');
    const health = ops.find((o) => o.path === '/health/live');
    expect(health?.requestModel).toBeNull();
  });

  it('carries the summary and tags', () => {
    const search = ops.find((o) => o.path === '/v1/collections/{collection_id}/search');
    expect(search?.summary).toMatch(/Hybrid search/);
    expect(search?.tags).toEqual(['retrieval']);
  });
});

describe('modelName', () => {
  it('reads component references and arrays', () => {
    expect(modelName({ $ref: '#/components/schemas/ErrorOut' })).toBe('ErrorOut');
    expect(modelName({ type: 'array', items: { $ref: '#/components/schemas/Hit' } })).toBe('Hit[]');
    expect(modelName(undefined)).toBeNull();
    expect(modelName({ type: 'string' })).toBeNull();
  });
});
