# Integration smoke run

- date: 2026-12-15
- model: `nvidia/nemotron-3-ultra-550b-a55b:free` through https://openrouter.ai/api/v1
- document: `apache.org__airflow__2.5.3__openapi.yaml` with `OpenAPI30Retriever`

## LangChain: RetrieverMiddleware

The middleware runs `retrieve` itself on every question and puts the Context in front of the model, so a question with no tool calls was still answered through the retriever. The tool calls counted below are the model's own.

### Q1. Which HTTP method and path clears a DAG run, and what does the request body of that operation contain?

Tool calls made: 0; answered by the integration: 0

- (none)

Answer:

> Based on the provided API documentation, the operation to clear a DAG run is:
>
> **HTTP Method:** `POST`
> **Path:** `/dags/{dag_id}/dagRuns/{dag_run_id}/clear`
>
> **Request Body:**
> The request body is a JSON object with a single optional property:
>
> | Property | Type | Default | Description |
> |----------|------|---------|-------------|
> | `dry_run` | boolean | `true` | If set to `true`, the operation doesn't actually run; the response will contain a list of task instances planned to be cleared, but they won't be modified. |
>
> **Example request body:**
> ```json
> {
>   "dry_run": true
> }
> ```
>
> This endpoint was introduced in Airflow version 2.4.0. The path parameters `{dag_id}` and `{dag_run_id}` are required to identify the specific DAG run to clear.

Keyword hint: 3/3 expected items found (expect: post, /dags/{dag_id}/dagRuns/{dag_run_id}/clear, dry_run)

### Q2. What HTTP status code does deleting a pool return when it succeeds?

Tool calls made: 0; answered by the integration: 0

- (none)

Answer:

> Based on the API documentation for the DELETE /pools/{pool_name} endpoint, when deleting a pool succeeds, it returns **HTTP status code 204** (No Content).
>
> The response specification shows:
> ```json
> "responses": {
>   "204": { "description": "Success." },
>   ...
> }
> ```

Keyword hint: 1/1 expected items found (expect: 204)

### Q3. Which fields of the Pool schema are read-only?

Tool calls made: 0; answered by the integration: 0

- (none)

Answer:

> Based on the Pool schema shown in the API operations, the following fields are marked as **read-only** (`readOnly: true`):
>
> | Field | Type | Description |
> |-------|------|-------------|
> | `occupied_slots` | integer | The number of slots used by running/queued tasks at the moment. |
> | `open_slots` | integer | The number of free slots at the moment. |
> | `queued_slots` | integer | The number of slots used by queued tasks at the moment. |
> | `used_slots` | integer | The number of slots used by running tasks at the moment. |
>
> These fields are computed by the system and cannot be set directly when creating or updating a pool.
>
> The **writable** fields are:
> - `name` (string) – the pool name
> - `slots` (integer) – the maximum number of slots that can be assigned to tasks
> - `description` (string, nullable) – a description of the pool (added in version 2.3.0)

Keyword hint: 4/4 expected items found (expect: occupied_slots, open_slots, queued_slots, used_slots)

### Q4. Which security schemes does this API description define?

Tool calls made: 5; answered by the integration: 5

- `expand_ref({"pointer": "#/components/securitySchemes"})`
- `search({"jsonpath": "$.components.securitySchemes"})`
- `expand_ref({"pointer": "#/components/securitySchemes"})`
- `search_text({"query": "securitySchemes"})`
- `search({"keyword": "securitySchemes"})`

Answer:

> Based on the API specification, this Airflow API defines **three security schemes** in the `components/securitySchemes` section:
>
> 1. **Basic** - HTTP Basic Authentication
>    - Type: `http`
>    - Scheme: `basic`
>
> 2. **GoogleOpenId** - OpenID Connect with Google
>    - Type: `openIdConnect`
>    - OpenID Connect URL: `https://accounts.google.com/.well-known/openid-configuration`
>
> 3. **Kerberos** - HTTP Negotiate (Kerberos) Authentication
>    - Type: `http`
>    - Scheme: `negotiate`
>
> These match the authentication methods mentioned in the document's overview: "Auth: Basic (http), GoogleOpenId (openIdConnect), Kerberos (http)".

Keyword hint: 3/3 expected items found (expect: basic, googleopenid, kerberos)

### Q5. Which query parameter filters the list of runs of a DAG by state, and can it be given more than once?

Tool calls made: 0; answered by the integration: 0

- (none)

Answer:

> The query parameter that filters DAG runs by state is **`state`** (used in the `GET /dags/{dag_id}/dagRuns` endpoint).
>
> **Yes, it can be given more than once.** The parameter is defined as an array (`type: array` with `items: {type: string}`) and its description explicitly states:
> > “The value can be repeated to retrieve multiple matching values (OR condition).”
>
> This means you can pass `state=running&state=success&state=failed` (or repeat the `state` query parameter) to match any of those states.

Keyword hint: 2/2 expected items found (expect: state, repeated|more than once|multiple|or condition)

MCP tools offered: `retrieve`, `find_operations`, `get_operation`, `expand_ref`, `search_text`, `search`, `aggregate`, `list_values`

## MCP: python -m jsonrag.integrations.mcp over stdio

### Q1. Which HTTP method and path clears a DAG run, and what does the request body of that operation contain?

Tool calls made: 2; answered by the integration: 2

- `retrieve({"query": "clear DAG run"})`
- `get_operation({"id": "/paths/~1dags~1{dag_id}~1dagRuns~1{dag_run_id}~1clear/post"})`

Answer:

> **HTTP Method and Path:**
> `POST /dags/{dag_id}/dagRuns/{dag_run_id}/clear`
>
> **Request Body:**
> The request body is required and accepts a JSON object with a single optional property:
>
> | Property | Type | Default | Description |
> |----------|------|---------|-------------|
> | `dry_run` | boolean | `true` | If set, don’t actually run the operation. The response will contain a list of task instances planned to be cleared, but they will not be modified in any way. |
>
> **Example request body:**
> ```json
> {
>   "dry_run": true
> }
> ```
>
> If you want to actually clear the DAG run, set `"dry_run": false`.

Keyword hint: 3/3 expected items found (expect: post, /dags/{dag_id}/dagRuns/{dag_run_id}/clear, dry_run)

### Q2. What HTTP status code does deleting a pool return when it succeeds?

Tool calls made: 2; answered by the integration: 2

- `find_operations({"query": "delete a pool", "tag": "Pool"})`
- `get_operation({"id": "/paths/~1pools~1{pool_name}/delete"})`

Answer:

> When deleting a pool via the Airflow API, a successful deletion returns **HTTP 204 (No Content)**. This is shown in the operation's responses where `"204": { "description": "Success." }` is the first response code listed.

Keyword hint: 1/1 expected items found (expect: 204)

### Q3. Which fields of the Pool schema are read-only?

Tool calls made: 2; answered by the integration: 2

- `search({"keyword": "Pool", "scope": "keys"})`
- `get_operation({"id": "/components/schemas/Pool"})`

Answer:

> Based on the Pool schema from the API specification, the **read-only fields** are:
>
> | Field | Type | Description |
> |-------|------|-------------|
> | `occupied_slots` | integer | The number of slots used by running/queued tasks at the moment. |
> | `open_slots` | integer | The number of free slots at the moment. |
> | `queued_slots` | integer | The number of slots used by queued tasks at the moment. |
> | `used_slots` | integer | The number of slots used by running tasks at the moment. |
>
> These four fields are marked with `"readOnly": true` in the schema, meaning they are computed by Airflow and cannot be set via the API (they're ignored on create/update).
>
> The **writable fields** (not read-only) are:
> - `name` (string, required) — the pool name
> - `slots` (integer) — the maximum number of slots that can be assigned to tasks
> - `description` (string, nullable) — optional description (added in version 2.3.0)

Keyword hint: 4/4 expected items found (expect: occupied_slots, open_slots, queued_slots, used_slots)

### Q4. Which security schemes does this API description define?

Tool calls made: 2; answered by the integration: 2

- `retrieve({"query": "security schemes authentication"})`
- `search({"keyword": "securitySchemes"})`

Answer:

> Based on the API specification, this Airflow API defines **three security schemes** in its `components/securitySchemes`:
>
> | Security Scheme | Type | Details |
> |-----------------|------|---------|
> | **Basic** | `http` | HTTP Basic authentication (`scheme: basic`) |
> | **GoogleOpenId** | `openIdConnect` | Google OpenID Connect with discovery URL: `https://accounts.google.com/.well-known/openid-configuration` |
> | **Kerberos** | `http` | HTTP Negotiate/Kerberos authentication (`scheme: negotiate`) |
>
> These are defined at the root level of the OpenAPI document (not per-operation), and the global `security` array is empty (`security: []`), meaning authentication requirements are likely specified per-operation or left to the deployment configuration.

Keyword hint: 3/3 expected items found (expect: basic, googleopenid, kerberos)

### Q5. Which query parameter filters the list of runs of a DAG by state, and can it be given more than once?

Tool calls made: 2; answered by the integration: 2

- `find_operations({"query": "list DAG runs", "tag": "DAGRun"})`
- `get_operation({"id": "/paths/~1dags~1{dag_id}~1dagRuns/get"})`

Answer:

> The query parameter is **`state`**, and **yes, it can be given more than once**.
>
> From the `GET /dags/{dag_id}/dagRuns` operation (List DAG runs):
>
> - **Parameter**: `state` (query parameter)
> - **Type**: array of strings
> - **Description**: "The value can be repeated to retrieve multiple matching values (OR condition)."
>
> This means you can pass `state` multiple times in the query string (e.g., `?state=running&state=success&state=failed`) to filter for DAG runs that match any of the specified states (an OR condition).

Keyword hint: 2/2 expected items found (expect: state, repeated|more than once|multiple|or condition)
