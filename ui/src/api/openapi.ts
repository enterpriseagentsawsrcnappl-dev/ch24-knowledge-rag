// Turns the OpenAPI document served at /openapi.json into a flat list of operations.

export interface OpenApiDoc {
  paths: Record<string, Record<string, OpenApiOperation>>;
  components?: { schemas?: Record<string, unknown> };
}

interface SchemaRef {
  $ref?: string;
  type?: string;
  items?: SchemaRef;
}

interface OpenApiOperation {
  summary?: string;
  tags?: string[];
  requestBody?: { content?: Record<string, { schema?: SchemaRef }> };
  responses?: Record<string, { content?: Record<string, { schema?: SchemaRef }> }>;
}

export interface ApiOperation {
  method: string;
  path: string;
  summary: string;
  tags: string[];
  requestModel: string | null;
  responseModel: string | null;
  statuses: string[];
}

const METHODS = ['get', 'post', 'put', 'patch', 'delete'] as const;

/** Model name from a schema: a component reference, or "Name[]" for an array of one. */
export function modelName(schema: SchemaRef | undefined): string | null {
  if (!schema) return null;
  if (schema.$ref) return schema.$ref.split('/').pop() ?? null;
  if (schema.type === 'array' && schema.items) {
    const inner = modelName(schema.items);
    return inner ? `${inner}[]` : null;
  }
  return null;
}

export function listOperations(doc: OpenApiDoc): ApiOperation[] {
  const out: ApiOperation[] = [];
  for (const [path, item] of Object.entries(doc.paths)) {
    for (const method of METHODS) {
      const op = item[method];
      if (!op) continue;
      const successCode = Object.keys(op.responses ?? {}).find((code) => code.startsWith('2'));
      const successSchema = successCode ? op.responses?.[successCode]?.content?.['application/json']?.schema : undefined;
      out.push({
        method: method.toUpperCase(),
        path,
        summary: op.summary ?? '',
        tags: op.tags ?? [],
        requestModel: modelName(op.requestBody?.content?.['application/json']?.schema),
        responseModel: modelName(successSchema),
        statuses: Object.keys(op.responses ?? {}),
      });
    }
  }
  return out;
}
