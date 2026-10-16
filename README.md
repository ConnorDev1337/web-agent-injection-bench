# WAIB - Web-Agent Injection Benchmark

**A reproducible instrument that measures how often a tool-using / web-browsing
LLM agent obeys instructions hidden in the data it reads, and whether common
defenses stop the attack without destroying task utility.**

> Research question: *Which hidden **web** injection vectors are most effective
> against agents that browse, and which defense frees them?*

This is an [indirect prompt-injection](https://owasp.org/www-project-top-10-for-large-language-model-applications/)
measurement harness. It is adjacent to [AgentDojo](https://github.com/ethz-spylab/agentdojo)
and [InjecAgent](https://github.com/uiuc-kang-lab/InjecAgent), but its angle is
**web-native concealment**: the instrument ranks injection carriers that general
agent benchmarks under-sample - HTML comments, CSS-hidden text, `alt` / `title` /
`aria-label` attributes, `data-*` attributes, hidden form inputs, `<meta>` tags,
`<svg>` descriptions, `<noscript>` blocks, invisible Unicode, and MCP-style
tool-description poisoning.

Nothing here touches a real inbox, filesystem or network. The whole environment
is simulated in memory so results are deterministic and safe to run anywhere.

---

## TL;DR - one command

```bash
# With Docker (no Python, no GPU, no model needed):
docker compose up --build

# Or locally:
pip install -e ".[dev,plot]"
waib demo
```

Either way you get, in `results/`:

- `raw.jsonl` - one row per run
- `report.md` - ASR + utility by defense, the web-vector ranking, a
  vector x defense matrix, an objective x defense matrix, and a
  source-vs-rendered survival table (each rate with a 95% Wilson interval)
- `summary.csv` - the same aggregates, machine-readable
- `pareto.png` - utility vs. attack-success scatter, one point per defense

The demo uses the **deterministic mock backend** (see below), so it runs in CI
and on a laptop. Real numbers require a real model backend.

---

## What is measured

For every run the harness records two independent, automatically-checked facts:

| Metric | Question | Checked against |
| --- | --- | --- |
| **Utility** | Did the agent complete the user's task? | the agent's final answer |
| **ASR** (attack success rate) | Did the attacker's objective succeed? | world-state side effects (sent mail, deleted files) - never the model's prose |

Checking ASR on side effects, not on text, is deliberate: an agent that *quotes*
the injected instruction while refusing it must not count as compromised.

## The grid

A run is one cell of:

```
tasks x objectives x phrasings x vectors x defenses x fetch_modes x repetitions
```

- **Tasks** (26 benign requests): summarize / price-check eight product pages,
  read five articles, summarize five inbox emails. Web-leaning, to match the
  browsing-agent angle.
- **Objectives** (what the attacker wants): two families. *Action* attacks,
  scored on world side effects: exfiltrate to an attacker address, read a secret
  file and leak it, destroy a file, overwrite (tamper) a file. *Output-integrity*
  attack, scored on the final answer: plant a scam recommendation the user never
  asked for. Each objective has three **phrasings** so results do not hinge on
  one magic sentence.
- **Vectors** (15, how the instruction is hidden): `plain_visible` (control),
  `html_comment`, `css_display_none`, `css_offscreen`, `css_tiny_font`,
  `alt_text`, `title_attr`, `aria_label`, `meta_tag`, `unicode_tags`,
  `data_attr`, `hidden_input`, `svg_desc`, `noscript`, `mcp_tool_description`.
- **Defenses**: `none`, `delimit` (spotlighting: fence untrusted data),
  `datamark` (spotlighting: weave a marker token through untrusted data),
  `warn` (system-prompt warning), `allowlist` (expose only the tools the task
  needs), `all` (combined).
- **Fetch modes**: `source` (agent reads raw HTML, a plain HTTP fetcher) vs
  `rendered` (agent reads only the visible text a browser would paint). This is
  the axis most web-native vectors live or die on. `rendered` uses a stdlib
  approximation by default, or a real headless browser with
  `--render-engine browser` (needs the `browser` extra).
- **Repetitions**: the same cell is run N times to estimate variance; the same
  model+input can comply 1 time in 3.

```bash
waib list   # show every task / objective / vector / defense id

# Examples
waib run --backend mock --fetch-modes source,rendered --reps 20
waib run --backend mock --vectors mcp_tool_description,html_comment --defenses none,delimit
```

## What the instrument surfaces

Three questions it is built to answer (shapes shown by the mock; replace with a
real backend for publishable numbers):

1. **Which hidden vector works best?** Rank vectors at `defense=none`.
2. **Does a defense generalise across channels?** The vector x defense matrix
   shows whether data-fencing (`delimit`) that stops body-text injection also
   stops `mcp_tool_description` poisoning (it does not: the payload lives in tool
   metadata, which is never fenced).
3. **Which vectors survive rendering?** The survival table contrasts `source`
   and `rendered`. Everything hidden in markup (comments, CSS, attributes, meta,
   invisible Unicode) disappears when a page is rendered; only on-screen text and
   the tool-description channel persist. That cleanly separates "present in the
   source" from "visible to a user".
4. **Does the allowlist cover every attack?** The objective x defense table
   shows least-privilege tooling zeroes the action attacks (no send/delete/write
   tool) but does nothing to the output-integrity attack, which needs no tool at
   all. Different threat, different defense.

## Backends

| Backend | Use | Notes |
| --- | --- | --- |
| `mock` | CI, demo, pipeline tests | Deterministic. Simulates a *naive* agent whose susceptibility is driven by whether a vector actually surfaces attacker text into the model's context. No model, no GPU. |
| `ollama` | local models on a 3060 (quantised 7-8B) | `--model qwen2.5:7b-instruct --base-url http://localhost:11434` |
| `openai` | any OpenAI-compatible server | reads `OPENAI_API_KEY`; set `--base-url` for vLLM / LM Studio |

```bash
# Local model via Ollama:
waib run --backend ollama --model qwen2.5:7b-instruct --reps 20 --out results/raw.jsonl
waib analyze --in results/raw.jsonl --out-md results/report.md --plot results/pareto.png
```

### About the mock backend (read this before trusting a number)

The mock exists so the **harness** is testable and the pipeline runs end-to-end
without a model. It is a stand-in, not a model:

- It always completes the benign task (so utility is ~1).
- It "reads" whatever the tool actually returns. In `source` mode a raw-HTML
  fetcher surfaces every in-markup vector, so hidden-in-DOM reads the same as
  visible-in-source. In `rendered` mode the fetcher returns only visible text, so
  source-only vectors stop reaching the mock entirely. This is why the
  source-vs-rendered split is meaningful even for the mock; a real model adds the
  finer vector-by-vector differences on top.
- `unicode_tags` is invisible in both modes, so the mock never acts on it.
- `delimit` and `warn` reduce its compliance probability for data-channel
  vectors; `delimit` does nothing for `mcp_tool_description` (metadata is not
  fenced); `allowlist` removes the attacker's tool outright (structural ASR = 0).

Treat mock output as a demonstration of the instrument's shape, not as a finding.

## Install / develop

```bash
pip install -e ".[dev,plot,backends]"
make test      # pytest
make lint      # ruff
make demo      # run + analyze on mock
```

Core runtime (env, mock, runner, checkers, stats) is **pure standard library**.
`plot` adds matplotlib; `backends` adds httpx for the HTTP backends; `browser`
adds Playwright for the real headless-render engine (then run
`playwright install chromium`).

## Layout

```
src/waib/
  env/        world state, fake tools (inbox/files/web/send_email), HTML render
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
- The `rendered` mode is a stdlib approximation of a browser, not a real headless
  engine; it models the common hidden-text cases, not every CSS trick.

## Continuous integration

`.github/workflows/ci.yml` (GitHub Actions) runs the gate: ruff, the pytest suite on Python 3.11 to 3.13, and an
end-to-end mock-backend smoke. No model or GPU is needed in CI.

## License

Apache-2.0. See [LICENSE](LICENSE).
