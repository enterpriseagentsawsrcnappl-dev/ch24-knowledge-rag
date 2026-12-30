# MCP tool calls and the agent

The MCP server in `app/mcp_server.py` (FastMCP) exposes four tools: `knowledge.collections`, `knowledge.search`, `knowledge.answer` and `knowledge.upload`. The host verifies the principal (tenant, principal id and roles) and passes it in each call, so the model never chooses the scope. `knowledge.upload` is the only write, and it runs only from an explicit call. The MCP tools and REST routes call the same functions in `app/tools.py`. The `KnowledgeAgent` in `app/agent.py` is a single retrieval plus a grounded answer: it answers only from a cleared sentence that shares at least two query terms with the question (or all of them for a one-term question), and otherwise denies.

```mermaid
sequenceDiagram
  participant Host as MCP host with verified principal
  participant MCP as app/mcp_server.py
  participant Agent as KnowledgeAgent app/agent.py
  participant Tools as app/tools.py
  participant Store as Store
  Host->>MCP: knowledge.answer(tenant_id, principal_id, roles, collection_id, question)
  MCP->>Agent: answer(principal, collection_id, question)
  Agent->>Tools: search top_k 3 (clearance applied in the store)
  Tools->>Store: vector and lexical searches
  Store-->>Tools: cleared candidates
  Tools-->>Agent: fused hits
  alt a cleared sentence shares enough terms
    Agent-->>MCP: grounded answer with sources, masked
  else nothing cleared matches
    Agent-->>MCP: no-source answer, grounded false
  end
  MCP-->>Host: answer, grounded, sources, trace
```

```mermaid
sequenceDiagram
  participant Host as MCP host
  participant MCP as app/mcp_server.py
  participant Tools as app/tools.py
  Host->>MCP: knowledge.upload(... content_base64)
  MCP->>MCP: decode base64 (invalid is 422)
  MCP->>Tools: upload_document (requires knowledge:write)
  Tools-->>MCP: created flag, document id, status, classification
  MCP-->>Host: result
```
