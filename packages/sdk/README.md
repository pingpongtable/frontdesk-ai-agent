# @workspace/sdk

Placeholder for a typed API client generated from the FastAPI OpenAPI schema
(`http://localhost:8000/openapi.json`). Planned: generate `src/schema.d.ts` with
`openapi-typescript` and wrap it with `openapi-fetch`. Until then, `createApiClient`
is a thin `fetch` wrapper.
