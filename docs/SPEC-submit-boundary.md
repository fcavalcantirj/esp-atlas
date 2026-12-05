# Submission request boundary

`POST /api/submit` accepts a JSON object containing a GitHub repository URL, an
optional boards hint and a Turnstile token. Null, arrays, primitives and malformed
JSON return 400 before any external request. Missing service credentials remain 503.

An upstream repository is eligible only when GitHub explicitly reports `private: false`.
Private repositories return the same 404 as nonexistent repositories and never reach
issue search/creation. Missing or invalid visibility metadata is an upstream error (502).
Do not infer visibility from the token's presumed permissions.

Transport failures and malformed upstream JSON return a generic 502 with no exception,
token or upstream response content. A rejected Turnstile token remains 403. Existing
rate limits, archived-repo rejection, deduplication and valid issue creation remain intact.

Regression tests call the exported route handler using synthetic credentials and mocked
fetch responses. No test may reach the network. Verify invalid inputs stop before fetch,
private/unknown visibility stops before issue creation, upstream failures are contained,
and valid public creation and existing-issue responses still work.
