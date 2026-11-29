# SPEC — model providers for Jr's agent lanes: OpenAI first, Anthropic second (2026-11-29)

Owner, 2026-11-29: "I prefer openai api then anthropic … dont remove, make it work with both (api's)."

## Measured (origin/main, 2026-11-29)

| Lane | Code | Provider today | Billing |
|---|---|---|---|
| Review, fallback lane | `.github/workflows/agent-review.yml` (`claude -p`, `--model claude-opus-5-5`) | Anthropic | metered API (`ANTHROPIC_API_KEY` secret) |
| Review, primary lane | `jr/agent_review.py` → the operator's coding delegate | Anthropic (Claude Agent SDK) | subscription |
| Coding work (demand executor, heal fixes) | the operator's launcher and heal supervisor → the coding delegate | Anthropic (Claude Agent SDK) | subscription |
| README and PR summaries | `jr/groq_enrich.py`, `jr/pr_summary.py` | Groq (OpenAI-compatible) | Groq API |
| Site intent, ask and wizard | `apps/core/src/esp_atlas_core/llm.py` | Groq | Groq API |

OpenAI is used nowhere today. The Anthropic load is every review and every coding run.

## Rules
1. **One committed, human-only policy file, `jr/providers.json`,** holds the ordered providers per lane and each
   provider's model and effort:

   ```json
   {"review":  [{"provider": "openai", "model": "gpt-6.2-astra", "effort": "high"},
                {"provider": "anthropic", "model": "claude-opus-5-5"}],
    "coding":  [{"provider": "openai", "model": "gpt-6.2-astra", "effort": "high"},
                {"provider": "anthropic", "model": "claude-opus-5-5"}]}
   ```

   - The Groq lanes are unchanged (not Anthropic, not in scope).
   - Model ids are verified against `GET /v1/models` with the project's key before they enter the file; on
     2026-11-29 the key reaches `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-5.5` and others.
   - Add `jr/providers.json` to `scripts/code_canary.HUMAN_ONLY`.
2. **Fallback, never both:**
   - A lane tries its providers in order. It moves to the next ONLY on a provider failure: missing key, auth
     error, quota or rate limit (429), 5xx, timeout, or no verdict produced.
   - A real answer is final: a review BLOCK is never retried on another provider to get a PASS.
   - Every output records the provider and model that produced it:
     - the review verdict JSON gains `provider` and `model`;
     - the coding delegate's verdict and the work receipt gain `provider`.
3. **OpenAI mechanics: the Codex CLI with the API key, never the ChatGPT subscription login:**
   - `codex exec -m <model> -c model_reasoning_effort=<effort> -s <sandbox>`, with stdin closed (`< /dev/null`;
     the CLI otherwise waits on stdin).
   - Auth: `printenv OPENAI_API_KEY | codex login --with-api-key` into a dedicated `CODEX_HOME` per lane, so it
     never touches a person's own Codex login.
   - Review: sandbox `read-only`, the same `docs/REVIEW-CONTRACT.md` prompt, and the same verdict JSON on stdout.
   - Coding: sandbox `workspace-write` inside the work branch's worktree, the same task text
     (`docs/demand/EXECUTOR-PROMPT.md` / `docs/ops/HEAL-PROMPT.md`), never `--dangerously-bypass-…`.
4. **One adapter in the repo, `jr/agents.py`:**
   - `run(lane, prompt, workdir, *, env) -> {verdict, provider, model, output}` implements rules 1–3.
   - `jr/agent_review.py`, the launcher (`jr/launcher.py`, landing with PR #2213) and the heal supervisor
     (`jr/heal_supervisor.py`, landing with PR #2222) call it.
   - The operator's Claude delegate stays the `anthropic` coding provider, unchanged. The `openai` provider is
     the Codex CLI.
5. **Keys and secrets:**
   - `OPENAI_API_KEY` is a repository secret (set 2026-11-29) and, on the runner, an env file outside the repo
     readable only by its user.
   - Never in the repo, in logs, or in a PR or comment.
   - **A step holding a model key never executes the PR's code.** The review contract asks the reviewer to run the
     PR's tests, and code the PR adds could read the key from the environment. So the Actions lane splits:
     - a keyless job runs the PR's tests (read-only token, as the fallback job does today) and uploads their
       output;
     - the keyed review step reads the diff and that output, with Codex's sandbox set to `read-only` and its
       shell restricted to read commands (`git diff/show/log`, `cat`, `grep`, `ls`); it runs no Python,
       `pytest`, `npm` or the PR's scripts;
     - the same rule holds on the runner: the coding lane runs the agent in the work branch's worktree, but the
       key is passed only to the agent CLI process and never exported to the tests it runs (the agent's own
       sandbox environment drops it), and the review lane never executes the PR's code with the key present.
   - A test asserts the keyed step's environment holds the key and the test step's environment does not.
6. **Cost:**
   - per-lane daily caps in `jr/providers.json` (`max_runs_per_day`);
   - kill variables `JR_PROVIDER_OPENAI=0` / `JR_PROVIDER_ANTHROPIC=0` drop a provider from every lane at once;
   - the owner sets a monthly spend limit on the OpenAI project.

## Order (spike first)
1. **Spike, offline plus one real call:** `codex exec` headless with the API key in a scratch `CODEX_HOME`,
   read-only sandbox, on a fixture PR diff. Prove auth works, the run exits on its own, the verdict JSON parses,
   and measure wall time and tokens. Prove a forced 401 (bad key) falls back to the next provider.
2. **PR A, human-only:** `jr/providers.json` + `HUMAN_ONLY`, and `jr/agents.py` with tests (order, fallback on
   each failure class, no fallback on a real BLOCK, provider recorded, caps, kill variables).
3. **PR B:** the Actions fallback lane runs `jr/agents.py run review` (the Codex step installed and pinned;
   `claude -p` stays as the second provider).
4. **PR C:** `jr/agent_review.py` and, once #2213 and #2222 have merged, `jr/launcher.py` and
   `jr/heal_supervisor.py` use `jr/agents.py`.
5. **[REAL] acceptance:**
   - one week of reviews where the verdict JSON shows `provider: openai` for at least 90% of runs, with Anthropic
     used only on recorded OpenAI failures;
   - review quality held: every BLOCK in that week independently checked by the author.
