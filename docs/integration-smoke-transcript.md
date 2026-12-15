# Integration smoke run

- date: 2026-12-15
- model: `nvidia/nemotron-3-ultra-550b-a55b:free` through OpenRouter
- document: `apache.org__airflow__2.5.3__openapi.yaml` with `OpenAPI30Retriever`

## LangChain: RetrieverMiddleware

The middleware runs `retrieve` itself on every question and puts the Context in front of the model, so a question with no tool calls was still answered through the retriever. The tool calls counted below are the model's own.

### Q1. Which HTTP method and path clears a DAG run, and what does the request body of that operation contain?

Tool calls: made 0, answered 0, returned as an error 0

- (none)

Answer:

> **HTTP Method & Path:**
> `POST /dags/{dag_id}/dagRuns/{dag_run_id}/clear`
>
> **Request Body:**
> A JSON object with a single optional property:
>
> | Property | Type | Default | Description |
> |----------|------|---------|-------------|
> | `dry_run` | boolean | `true` | If set to `true`, the operation is not actually executed; the response will list the task instances that would be cleared, but no changes are made. |
>
> **Example request body:**
> ```json
> {
>   "dry_run": true
> }
> ```
>
> This endpoint (added in Airflow 2.4.0) clears all task instances associated with the specified DAG run. When `dry_run` is `false`, the task instances are actually cleared (reset to a state that allows them to be re‑run).

Keyword hint: 3/3 expected items found (expect: post, /dags/{dag_id}/dagRuns/{dag_run_id}/clear, dry_run)

### Q2. What HTTP status code does deleting a pool return when it succeeds?

Tool calls: made 0, answered 0, returned as an error 0

- (none)

Answer:

> Based on the API documentation for the DELETE /pools/{pool_name} endpoint, when deleting a pool succeeds, it returns **HTTP status code 204** (No Content).
>
> The response schema shows:
> ```json
> "responses": {
>   "204": { "description": "Success." },
>   ...
> }
> ```

Keyword hint: 1/1 expected items found (expect: 204)

### Q3. Which fields of the Pool schema are read-only?

Tool calls: made 1, answered 1, returned as an error 0

- `expand_ref({"pointer": "#/components/schemas/Pool"})`

Answer:

> Based on the Pool schema definition, the following fields are marked as **read-only** (`readOnly: true`):
>
> | Field | Description |
> |-------|-------------|
> | **occupied_slots** | The number of slots used by running/queued tasks at the moment. |
> | **open_slots** | The number of free slots at the moment. |
> | **queued_slots** | The number of slots used by queued tasks at the moment. |
> | **used_slots** | The number of slots used by running tasks at the moment. |
>
> These fields are computed by the system and cannot be set directly via the API.
>
> The **writable** fields (not marked read-only) are:
> - `name` – The name of the pool.
> - `slots` – The maximum number of slots that can be assigned to tasks.
> - `description` – The description of the pool (nullable, added in version 2.3.0).

Keyword hint: 4/4 expected items found (expect: occupied_slots, open_slots, queued_slots, used_slots)

### Q4. Which security schemes does this API description define?

Tool calls: made 2, answered 2, returned as an error 1

- `expand_ref({"pointer": "#/components/securitySchemes"})`
- `search({"keyword": "securitySchemes"})`

Answer:

> Based on the API description, this OpenAPI document defines **three security schemes** in the `components/securitySchemes` section:
>
> 1. **Basic** - HTTP Basic Authentication
>    - Type: `http`
>    - Scheme: `basic`
>
> 2. **GoogleOpenId** - OpenID Connect with Google
>    - Type: `openIdConnect`
>    - OpenID Connect URL: `https://accounts.google.com/.well-known/openid-configuration`
>
> 3. **Kerberos** - HTTP Negotiate/Kerberos Authentication
>    - Type: `http`
>    - Scheme: `negotiate`
>
> These match the authentication methods mentioned in the document's overview: "Auth: Basic (http), GoogleOpenId (openIdConnect), Kerberos (http)". The global `security` array is empty (`security: []`), meaning no security scheme is required by default for all endpoints - individual endpoints would need to specify which schemes they accept.

Keyword hint: 3/3 expected items found (expect: basic, googleopenid, kerberos)

### Q5. Which query parameter filters the list of runs of a DAG by state, and can it be given more than once?

Tool calls: made 0, answered 0, returned as an error 0

- (none)

Answer:

> The query parameter is **`state`**.
>
> Yes, it can be given more than once—the parameter accepts an array of strings, and the description explicitly states: “The value can be repeated to retrieve multiple matching values (OR condition).”

Keyword hint: 2/2 expected items found (expect: state, repeated|more than once|multiple|or condition)

MCP tools offered: `retrieve`, `find_operations`, `get_operation`, `expand_ref`, `search_text`, `search`, `aggregate`, `list_values`

## MCP: python -m jsonrag.integrations.mcp over stdio

### Q1. Which HTTP method and path clears a DAG run, and what does the request body of that operation contain?

Tool calls: made 2, answered 2, returned as an error 0

- `retrieve({"query": "clear DAG run"})`
- `get_operation({"id": "/paths/~1dags~1{dag_id}~1dagRuns~1{dag_run_id}~1clear/post"})`

Answer:

> **HTTP Method & Path**
> `POST /dags/{dag_id}/dagRuns/{dag_run_id}/clear`
>
> **Request Body**
> The request body is a JSON object with one optional property:
>
> | Property | Type | Default | Description |
> |----------|------|---------|-------------|
> | `dry_run` | boolean | `true` | If set, the operation is simulated: the response will list the task instances that would be cleared, but no actual changes are made. |
>
> **Example request body**
> ```json
> {
>   "dry_run": false
> }
> ```
>
> **Notes**
> - The operation requires two path parameters: `dag_id` (the DAG ID) and `dag_run_id` (the DAG run ID).
> - The request body is required (the schema is an object, but `dry_run` is optional and defaults to `true`).
> - On success (200), the response returns either the cleared DAG run details or a collection of task instances that were (or would be) cleared, depending on the `dry_run` value.

Keyword hint: 3/3 expected items found (expect: post, /dags/{dag_id}/dagRuns/{dag_run_id}/clear, dry_run)

### Q2. What HTTP status code does deleting a pool return when it succeeds?

Tool calls: made 2, answered 2, returned as an error 0

- `find_operations({"query": "delete a pool", "tag": "Pool"})`
- `get_operation({"id": "/paths/~1pools~1{pool_name}/delete"})`

Answer:

> When deleting a pool succeeds, the Airflow API returns **HTTP status code 204** (No Content). The operation's response definition shows:
>
> - **204** – "Success." (no response body)

Keyword hint: 1/1 expected items found (expect: 204)

### Q3. Which fields of the Pool schema are read-only?

Tool calls: made 3, answered 3, returned as an error 0

- `search_text({"query": "Pool schema"})`
- `search({"keyword": "Pool", "scope": "keys", "filters": [{"key": "tag", "equals": "Pool"}]})`
- `expand_ref({"pointer": "#/components/schemas/Pool"})`

Answer:

> Based on the Pool schema definition in the Airflow API, the following fields are **read-only** (marked with `readOnly: true`):
>
> | Field | Type | Description |
> |-------|------|-------------|
> | `occupied_slots` | integer | The number of slots used by running/queued tasks at the moment. |
> | `open_slots` | integer | The number of free slots at the moment. |
> | `queued_slots` | integer | The number of slots used by queued tasks at the moment. |
> | `used_slots` | integer | The number of slots used by running tasks at the moment. |
>
> These fields are computed by Airflow based on the current state of tasks and cannot be set directly via the API.
>
> The **writable** fields (which you can set when creating or updating a pool) are:
> - `name` (string) – the pool name
> - `slots` (integer) – the maximum number of slots
> - `description` (string, nullable) – optional description

Keyword hint: 4/4 expected items found (expect: occupied_slots, open_slots, queued_slots, used_slots)

### Q4. Which security schemes does this API description define?

Tool calls: made 3, answered 3, returned as an error 1

- `retrieve({"query": "security schemes authentication"})`
- `search({"keyword": "securitySchemes"})`
- `expand_ref({"pointer": "/components/securitySchemes"})`

Answer:

> Based on the API specification, this Airflow API defines **three security schemes** in its `components/securitySchemes` section:
>
> | Security Scheme | Type | Details |
> |-----------------|------|---------|
> | **Basic** | `http` | HTTP Basic authentication (`scheme: basic`) |
> | **GoogleOpenId** | `openIdConnect` | OpenID Connect with Google, using the discovery URL `https://accounts.google.com/.well-known/openid-configuration` |
> | **Kerberos** | `http` | HTTP Negotiate authentication (`scheme: negotiate`) |
>
> These correspond to the authentication backends mentioned in the overview: Basic auth, Google OpenID Connect, and Kerberos (SPNEGO). The global `security` array is empty (`security: []`), meaning no security scheme is required by default on all operations—individual endpoints can override this.

Keyword hint: 3/3 expected items found (expect: basic, googleopenid, kerberos)

### Q5. Which query parameter filters the list of runs of a DAG by state, and can it be given more than once?

Tool calls: made 2, answered 2, returned as an error 0

- `find_operations({"query": "list runs of a DAG", "tag": "DAGRun"})`
- `get_operation({"id": "/paths/~1dags~1{dag_id}~1dagRuns/get"})`

Answer:

> The query parameter is **`state`**, and **yes, it can be given more than once**.
>
> In the `GET /dags/{dag_id}/dagRuns` operation, the `state` parameter is defined as:
>
> - **Name:** `state`
> - **Location:** query
> - **Schema:** array of strings (`type: array`, `items: {type: string}`)
> - **Description:** “The value can be repeated to retrieve multiple matching values (OR condition).”
>
> Because it’s an array parameter, you can pass it multiple times (e.g., `?state=running&state=success`) to filter for DAG runs that match any of the specified states.

Keyword hint: 2/2 expected items found (expect: state, repeated|more than once|multiple|or condition)
