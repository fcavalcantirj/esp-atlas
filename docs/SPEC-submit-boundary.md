# Submission request boundary

`POST /api/submit` accepts a JSON object containing a GitHub repository URL, an
optional boards hint and a Turnstile token. Null, arrays, primitives and malformed
JSON return 400 before any external request. Missing service credentials remain 503.

The Turnstile widget sends action `submit`. A successful Siteverify response is accepted
only when its `action` is exactly `submit` and its `hostname` exactly matches the
server-configured `TURNSTILE_EXPECTED_HOSTNAME` (default `esp-atlas.com`). The configuration
is trimmed and lowercased; an explicitly empty value makes submissions unavailable (503).
Use a hostname, without scheme, port or path. An alternate deployment must explicitly
configure its expected hostname and the widget's allowed domains together. Never derive
the expected hostname/action from request headers, URL or body. Missing, malformed or
mismatched verification context returns 403 before any GitHub call. Transport failures
or invalid JSON remain generic 502 responses. This binding does not prove benign intent
or guarantee atomic single-use business execution.

An upstream repository is eligible only when GitHub explicitly reports `private: false`.
Private repositories return the same 404 as nonexistent repositories and never reach
issue search/creation. Missing or invalid visibility metadata is an upstream error (502).
Do not infer visibility from the token's presumed permissions.

Transport failures and malformed upstream JSON return a generic 502 with no exception,
token or upstream response content. A rejected Turnstile token remains 403. Existing
rate limits, archived-repo rejection, deduplication and valid issue creation remain intact.

Issue creation requires a successful, complete duplicate lookup with an `items` array.
A failed search, explicitly incomplete search, or malformed search result returns 502
before issue creation. An existing item must contain a positive integer issue number
and a nonempty URL before it is returned. This is a fail-closed lookup boundary, not
an atomic uniqueness guarantee: concurrent empty searches still require shared business
deduplication to prevent duplicate issue creation.

Regression tests call the exported route handler using synthetic credentials and mocked
fetch responses. No test may reach the network. Verify invalid inputs stop before fetch,
private/unknown visibility stops before issue creation, upstream failures are contained,
and valid public creation and existing-issue responses still work.

## Shared submission quota

Keep the existing five attempts per address in a rolling hour, counting valid repository
URLs before challenge verification. Enforce the quota across function instances with
one atomic Redis script through the existing Upstash REST configuration
(`KV_REST_API_URL`, `KV_REST_API_TOKEN`). Use the database clock, prune expired entries,
count and conditionally insert in that same script. At most five entries are retained
per address, expiring one hour after the most recent accepted attempt. Concurrent
requests and instance restarts must not reset or exceed the shared limit.

Keys contain an HMAC of the address under a submission-specific label and the server
Turnstile secret, never the raw address. All instances must use the same database and
secret. Secret rotation or loss/eviction of database keys resets this accounting; the
limiter is not a durable financial ledger. Use a trusted ingress: on Vercel the edge
supplies X-Forwarded-For; other hosts must enforce an equivalent proxy trust boundary.

Missing/invalid store configuration, a refused/timed-out/redirected request or malformed
Redis result returns a generic 503 before challenge/GitHub calls, with no local fallback.
Quota denial returns 429 plus a positive Retry-After based on the oldest retained attempt.
Invalid input still returns 400 without external calls. Store requests use HTTPS and
do not follow redirects with credentials. No newsletter subscriber state is involved.

Test route integration with independent module instances and a shared transport fixture;
test the actual script concurrently against a disposable local Redis with no public
listener, including expiry and key TTL. Hosted Upstash configuration remains an integration
check before enabling submissions. This per-address quota is neither repository-operation
deduplication nor an application-wide budget, and does not establish benign intent.

References: https://upstash.com/docs/redis/features/restapi and
https://redis.io/docs/latest/commands/eval/ (atomic script execution).
