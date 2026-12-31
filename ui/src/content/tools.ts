// Tools, libraries and frameworks used by ch24. Versions are the pinned values in
// pyproject.toml and ui/package-lock.json. No Azure services are used.

export interface ToolEntry {
  name: string;
  version: string;
  role: string;
  where: string;
}

export interface ToolGroup {
  title: string;
  tools: ToolEntry[];
}

export const TOOL_GROUPS: ToolGroup[] = [
  {
    title: 'Backend (Python 3.12)',
    tools: [
      { name: 'Python', version: '3.12', role: 'Runtime for the API, pipeline and MCP server', where: 'Dockerfile (python:3.12-slim), pyproject.toml requires-python' },
      { name: 'FastAPI', version: '0.169.0', role: 'REST routes, OpenAPI document and Swagger UI', where: 'app/main.py' },
      { name: 'Uvicorn', version: '0.38.0', role: 'ASGI server that runs the API', where: 'Dockerfile CMD' },
      { name: 'Pydantic', version: '2.14.4', role: 'Request and response models', where: 'app/main.py (request and response models)' },
      { name: 'pydantic-settings', version: '2.10.1', role: 'Settings read from KNOWLEDGE_ environment variables', where: 'app/config.py' },
      { name: 'psycopg (binary)', version: '3.3.11', role: 'PostgreSQL driver for the store', where: 'app/store.py: PostgresStore' },
      { name: 'MCP Python SDK (FastMCP)', version: '1.30.0', role: 'MCP server over stdio with the same tools as REST', where: 'app/mcp_server.py' },
      { name: 'boto3', version: '1.40.0', role: 'AWS client for the S3 source and the Bedrock embedder (not exercised offline)', where: 'app/ingestion.py: S3Source; app/llm.py: BedrockEmbedder' },
      { name: 'pypdf', version: '7.4.2', role: 'Text extraction from PDF files', where: 'app/ingestion.py: _parse_pdf()' },
      { name: 'python-docx', version: '1.2.0', role: 'Text extraction from DOCX files', where: 'app/ingestion.py: _parse_docx()' },
    ],
  },
  {
    title: 'Data and retrieval',
    tools: [
      { name: 'PostgreSQL', version: '16', role: 'Stores collections, documents and chunks', where: 'docker-compose.yml (service postgres)' },
      { name: 'pgvector', version: 'pgvector/pgvector:pg16 image', role: 'vector column, cosine operator and HNSW index', where: 'app/store.py: PostgresStore' },
      { name: 'PostgreSQL full-text search', version: 'built-in (english config)', role: 'to_tsquery, ts_rank_cd and a GIN index for keyword retrieval', where: 'app/store.py: lexical_search()' },
    ],
  },
  {
    title: 'Testing',
    tools: [
      { name: 'pytest', version: '8.4.1', role: 'Offline unit tests', where: 'tests/unit/, pytest.ini' },
      { name: 'httpx', version: '0.29.0', role: 'HTTP client used by the FastAPI test client', where: 'tests/unit/test_api.py' },
      { name: 'pytest-cov', version: '6.2.1', role: 'Line coverage of app/', where: 'README test command' },
    ],
  },
  {
    title: 'UI (React)',
    tools: [
      { name: 'React', version: '18.3.1', role: 'Component model for the menus and pages', where: 'ui/src/' },
      { name: 'React Router', version: '7.18.8', role: 'Left-menu routes', where: 'ui/src/App.tsx' },
      { name: 'Vite', version: '7.3.8', role: 'Dev server, build and preview; proxies /v1, /health, /openapi.json and /docs', where: 'ui/vite.config.ts' },
      { name: 'TypeScript', version: '5.9.3', role: 'Type checking in the build script', where: 'ui/tsconfig.json' },
      { name: 'Vitest and Testing Library', version: '3.2.7 and 16.3.3', role: 'Offline UI tests (jsdom)', where: 'ui/src/**/*.test.tsx' },
    ],
  },
  {
    title: 'Delivery',
    tools: [
      { name: 'Docker Compose', version: 'compose spec', role: 'Runs postgres, api and ui together', where: 'docker-compose.yml' },
      { name: 'Node.js', version: '22 (alpine)', role: 'Builds and serves the UI container', where: 'ui/Dockerfile' },
    ],
  },
];

export const NOT_USED: string[] = [
  'LangChain and LangGraph. The pipeline is an ordered function and the agent is one retrieval plus one answer, so no graph or chain framework is needed (README, deviations).',
];
