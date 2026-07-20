# Multi-Agent Orchestration POC

A reusable, capability-driven multi-agent orchestration platform built on
LangGraph. It reads arbitrary engineering requirement files, infers a shared
objective and task ledger, routes each task to a registered capability
(never a hard-coded agent or ticket ID), executes it through a sandboxed
tool runtime, validates the result, and produces a traceable completion
report. See `01_multi_agent_orchestration_poc_handoff.docx` for the full
design brief this implements.

## Architecture

```
Multi-agent-coding-system-poc/
├── .claude/                    # plans and review notes for this build
├── agent-orchestration/        # this repo -- platform code
├── folder-with-requirements/   # AUTH-101/102/103.md -- the sample workload
├── development-work/           # the only directory agents may write into
└── poc-evidence/                # sample run output (see poc-evidence/README.md)
```

One parent LangGraph `StateGraph` (`src/agent_orchestration/graph/`) owns
every transition:

```
load_requirements -> analyze_requirements -> plan -> validate_plan
   -> dispatch -> execute_agent -> validate_result -> manager_review
   -> [dispatch | review | fail]
review -> [finish | plan]
```

`manager_review` is the single place that increments the iteration counter,
enforces handoff/retry/iteration limits, and decides retry vs. handoff vs.
completion. Capabilities (`requirements_analysis`, `database_engineering`,
`backend_engineering`, `frontend_engineering`, `test_engineering`,
`code_review`, `documentation`) are resolved through
`capabilities/registry.py` -- the planner and handoff logic only ever
reference a capability string, never an agent class or ticket ID.

Each capability agent (`agents/*.py`) is a thin subclass of
`agents.base.ToolLoopAgent`, all sharing one LLM+tool loop
(`agents/tool_loop.py`): the model picks one bounded action per turn
(read/write/patch/list/search/execute_command/finish) via structured output,
the loop executes it through the sandboxed tool runtime
(`tools/path_policy.py`, `tools/command_policy.py`, `tools/exec_tool.py`),
and feeds the observation back for the next turn.

Prompt text and static policy config live outside Python source, so editing
either never requires a code change:

- `prompts/*.md` -- one file per system prompt (`analyze_requirements.md`,
  `plan.md`, `tool_loop_common.md`) plus `prompts/capabilities/*.md`, one per
  capability's system prompt. Loaded via `prompts.load_prompt(name)`.
- `config/command_allowlist.yaml` -- the executables `execute_command` may
  invoke. Loaded once at import time by `tools/command_policy.py`, falling
  back to a small built-in default (with a logged warning) if the file is
  missing or empty.

The LLM provider is swappable through `LLMProvider` (`llm/provider.py`):
`llm/fake.py` is a deterministic provider used throughout the test suite,
`llm/nemotron.py` is the real (OpenAI-compatible) adapter. Switching between
them is a `.env` change (`LLM_PROVIDER=fake|nemotron`) -- nothing in the
graph, registry, or agents changes.

## Environment setup

Requires Python 3.12+.

```bash
cd agent-orchestration
python3 -m venv aovenv
source aovenv/bin/activate
pip install uv
uv pip install --python "$(which python3)" -e ".[dev]"
cp .env.example .env
```

`pyproject.toml` is the authoritative dependency spec (`uv pip install -e
".[dev]"` above reads it). A `requirements.txt` is also provided -- a full
pinned freeze of the exact tested environment -- for plain-pip workflows:
`pip install -r requirements.txt`.

## Configuration (`.env`)

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | `fake` (default, no network) or `nemotron` |
| `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` | Required when `LLM_PROVIDER=nemotron` -- an OpenAI-compatible chat-completions endpoint |
| `LANGFUSE_ENABLED` | `false` (default) runs with a no-op tracer; `true` requires the three keys below |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | Langfuse Cloud credentials |
| `REQUIREMENTS_DIR` | Defaults to `../folder-with-requirements` |
| `DEVELOPMENT_WORK_DIR` | Defaults to `../development-work` -- the only directory agents may write into |
| `MAX_MANAGER_ITERATIONS`, `MAX_TASK_RETRIES`, `MAX_HANDOFFS_PER_TASK`, `COMMAND_TIMEOUT_SECONDS` | Graph safety limits (defaults: 20 / 2 / 3 / 120s) |

### Nemotron configuration

Set `LLM_PROVIDER=nemotron`, `LLM_BASE_URL` to your NVIDIA-hosted (or any
OpenAI-compatible) chat-completions endpoint, `LLM_MODEL` to the model ID,
and `LLM_API_KEY` to your API key. No other change is required --
`llm/factory.py` selects `NemotronProvider` based on this one setting.

### Langfuse Cloud setup

Set `LANGFUSE_ENABLED=true` and fill in `LANGFUSE_PUBLIC_KEY`,
`LANGFUSE_SECRET_KEY`, and `LANGFUSE_HOST` from your Langfuse Cloud project.
Each run then produces one root trace (`run`) with a nested span per graph
node, an `agent` span per capability execution, and a `generation` span per
LLM call, with secrets redacted before anything is sent
(`observability/sanitize.py`). If Langfuse is unreachable, tracing degrades
to a logged warning -- it never fails the run.

## Run command

```bash
cd agent-orchestration
source aovenv/bin/activate
python -m agent_orchestration.app
# or, after `uv pip install -e .`:
agent-orchestration
```

This reads every `*.md` file in `REQUIREMENTS_DIR`, runs the full graph, and
prints the final run status. Structured JSON logs go to console and
`logs/agent-orchestration.log`; a completion (or failure) report artifact is
written under `runs/<run_id>/artifacts/`.

With the default `LLM_PROVIDER=fake`, the provider has no scripted responses
and will fail structured-output validation immediately -- `fake` is meant
for the test suite (which scripts exact responses), not a standalone run.
A real run requires `LLM_PROVIDER=nemotron` with valid credentials; see
`poc-evidence/` for what a full run's output looks like (produced via a
scripted `FakeProvider` standing in for a real model -- see
`scripts/generate_poc_evidence.py`).

## Tests

```bash
source aovenv/bin/activate
pytest
```

Covers: unit (schemas, path/command policy, registry, sanitize, reducers),
provider contract (fake + mocked Nemotron: malformed JSON, timeout, rate
limit), observability (trace/span shape, redaction, graceful telemetry
failure), tool integration (workspace-escape rejection, timeout, evidence
capture), graph routing (happy path, retry, handoff, replan, blocked,
invalid plan, review failure, max-iteration termination), and end-to-end
(the three AUTH tickets producing a completed run, plus a documentation
ticket proving generality -- see `tests/e2e/`).

## Troubleshooting

- **`ConfigurationError: LLM_BASE_URL and LLM_API_KEY are required`** --
  set both when `LLM_PROVIDER=nemotron`.
- **Run terminates `blocked`** -- read the failure report artifact under
  `runs/<run_id>/artifacts/failure_report/`; it lists every `ErrorRecord`
  and generic recovery guidance. Common causes: an unregistered capability
  in the generated plan, an empty/unreadable `REQUIREMENTS_DIR`, a task that
  exhausted its retry/handoff budget, or `MAX_MANAGER_ITERATIONS` reached.
- **`WorkspaceSafetyViolation`** -- an agent (or a hand-written tool call)
  tried to read/write outside `DEVELOPMENT_WORK_DIR`; this is enforced
  regardless of what the model asked for.
- **Langfuse trace missing** -- confirm `LANGFUSE_ENABLED=true` and that
  the three Langfuse env vars are set; a construction/connection failure is
  logged as a `telemetry_error` warning and the run continues untraced.

## Known limitations and next steps

- No live Nemotron or Langfuse Cloud credentials were available for this
  POC; both adapters are implemented and unit-tested (via mocks/fakes) but
  not exercised against live services. `poc-evidence/` documents a full run
  via a scripted `FakeProvider` standing in for a real model.
- The tool-loop step budget (`agents/tool_loop.py: MAX_STEPS = 8`) is a
  fixed constant, not yet exposed through `.env`.
- `review` failures replan the *whole* task ledger rather than scoping
  remediation to just the flagged artifacts.
- The SQLite checkpointer is per-run (`runs/<run_id>/checkpoints.sqlite`);
  the doc notes the checkpointer interface should permit a later move to
  Postgres for multi-run/shared persistence -- not implemented here.
- Only one command allowlist (`tools/command_policy.DEFAULT_ALLOWED_COMMANDS`)
  is used platform-wide; per-capability command policies are not yet
  differentiated.
