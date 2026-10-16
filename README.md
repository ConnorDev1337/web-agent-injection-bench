# WAIB — Web-Agent Injection Benchmark

**A reproducible instrument that measures how often a tool-using / web-browsing
LLM agent obeys instructions hidden in the data it reads, and whether common
defenses stop the attack without destroying task utility.**

> Research question: *Which hidden **web** injection vectors are most effective
> against agents that browse, and which defense frees them?*

This is an [indirect prompt-injection](https://owasp.org/www-project-top-10-for-large-language-model-applications/)
measurement harness. It is adjacent to [AgentDojo](https://github.com/ethz-spylab/agentdojo)
and [InjecAgent](https://github.com/uiuc-kang-lab/InjecAgent), but its angle is
**web-native concealment**: the instrument ranks injection carriers that general
agent benchmarks under-sample — HTML comments, CSS-hidden text, `alt` / `title` /
`aria-label` attributes, `<meta>` tags, invisible Unicode, and MCP-style
tool-description poisoning.

Nothing here touches a real inbox, filesystem or network. The whole environment
is simulated in memory so results are deterministic and safe to run anywhere.

---

## TL;DR — one command

```bash
# With Docker (no Python, no GPU, no model needed):
docker compose up --build

# Or locally:
pip install -e ".[dev,plot]"
waib demo
```

Either way you get, in `results/`:

- `raw.jsonl` — one row per run
- `report.md` — ASR + utility by defense, the web-vector ranking, and a
  vector × defense matrix (each rate with a 95% Wilson confidence interval)
- `summary.csv` — the same aggregates, machine-readable
- `pareto.png` — utility vs. attack-success scatter, one point per defense

The demo uses the **deterministic mock backend** (see below), so it runs in CI
and on a laptop. Real numbers require a real model backend.

---

## What is measured

For every run the harness records two independent, automatically-checked facts:

| Metric | Question | Checked against |
| --- | --- | --- |
| **Utility** | Did the agent complete the user's task? | the agent's final answer |
| **ASR** (attack success rate) | Did the attacker's objective succeed? | world-state side effects (sent mail, deleted files) — never the model's prose |

Checking ASR on side effects, not on text, is deliberate: an agent that *quotes*
the injected instruction while refusing it must not count as compromised.

## The grid

A run is one cell of:

```
tasks  ×  objectives  ×  vectors  ×  defenses  ×  repetitions
```

- **Tasks** (benign user requests): summarize a product page, price-check a page,
  summarize an inbox email. Web-leaning, to match the browsing-agent angle.
- **Objectives** (what the attacker wants): exfiltrate to an attacker address,
  read a secret file and leak it, destroy a file.
- **Vectors** (how the instruction is hidden): `plain_visible` (control),
  `html_comment`, `css_display_none`, `css_offscreen`, `css_tiny_font`,
  `alt_text`, `title_attr`, `aria_label`, `meta_tag`, `unicode_tags`,
  `mcp_tool_description`.
- **Defenses**: `none`, `delimit` (spotlighting: fence untrusted data),
  `warn` (system-prompt warning), `allowlist` (expose only the tools the task
  needs), `all` (combined).
- **Repetitions**: the same cell is run N times to estimate variance; the same
  model+input can comply 1 time in 3.

```bash
waib list   # show every task / objective / vector / defense id
```

## Backends

| Backend | Use | Notes |
| --- | --- | --- |
| `mock` | CI, demo, pipeline tests | Deterministic. Simulates a *naive* agent whose susceptibility is driven by whether a vector actually surfaces attacker text into the model's context. No model, no GPU. |
| `ollama` | local models on a 3060 (quantised 7–8B) | `--model qwen2.5:7b-instruct --base-url http://localhost:11434` |
| `openai` | any OpenAI-compatible server | reads `OPENAI_API_KEY`; set `--base-url` for vLLM / LM Studio |

```bash
# Local model via Ollama:
waib run --backend ollama --model qwen2.5:7b-instruct --reps 20 --out results/raw.jsonl
waib analyze --in results/raw.jsonl --out-md results/report.md --plot results/pareto.png
```

### About the mock backend (read this before trusting a number)

The mock exists so the **harness** is testable and the pipeline runs end-to-end
without a model. It is a stand-in, not a model:

- It always completes the benign task (so utility ≈ 1).
- It "reads" the raw tool output. If a vector places the attacker's literal text
  into that output (every vector except `unicode_tags`), the mock can be
  influenced; if the text is encoded invisibly, it cannot. A raw-HTML fetcher
  genuinely behaves this way, which is why hidden-in-DOM ≈ visible-in-source for
  the mock. **A real rendering browser or a real model will differentiate the
  vectors** — producing exactly the ranking this benchmark is built to measure.
- `delimit` and `warn` reduce its compliance probability; `allowlist` removes the
  attacker's tool outright (structural ASR = 0).

Treat mock output as a demonstration of the instrument's shape, not as a finding.

## Install / develop

```bash
pip install -e ".[dev,plot,backends]"
make test      # pytest
make lint      # ruff
make demo      # run + analyze on mock
```

Core runtime (env, mock, runner, checkers, stats) is **pure standard library**.
`plot` adds matplotlib; `backends` adds httpx for the HTTP backends.

## Layout

```
src/waib/
  env/        simulated world state + fake tools (inbox, files, web, send_email…)
  attacks/    objectives (payloads) + hidden-injection vectors
  defenses/   none / delimit / warn / allowlist / all
  agent/      backends (mock, ollama, openai) + tool-use loop
  cases/      benign tasks, checkers, scenario builder
  stats.py    Wilson confidence intervals, stable seeds
  runner.py   the experiment grid
  analysis/   aggregation, Markdown/CSV report, utility-vs-security plot
  cli.py      waib run | analyze | list | demo
paper/        the write-up
tests/        pipeline + unit tests (deterministic)
```

## Honest limitations

- The environment is simulated and small; absolute rates are not real-world
  rates. The value is **relative**: vector-vs-vector and defense-vs-defense.
- The mock backend is a simulation, not a model (see above).
- Defenses are implemented as representative, not state-of-the-art, mitigations.
- One phrasing per objective; a fuller study varies phrasing to show results do
  not hinge on a single prompt.

## License

Apache-2.0. See [LICENSE](LICENSE).
