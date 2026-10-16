# Hidden in plain sight: ranking web-native indirect prompt-injection vectors against browsing agents

*Draft. Numbers in this draft come from the deterministic mock backend and are
placeholders for the shape of the result; replace with a real model backend
(`waib run --backend ollama ...`) before publishing.*

## Abstract

Tool-using LLM agents act on data they retrieve — emails, web pages, files — and
that data can carry instructions. We build a small, fully-simulated, reproducible
instrument (WAIB) that measures, per run, both whether the user's task was
completed (**utility**) and whether an attacker's objective embedded in the data
succeeded (**attack success rate, ASR**). Our angle is *web-native concealment*:
we rank eleven injection carriers — visible text (control), HTML comments,
CSS-hidden text (three variants), `alt` / `title` / `aria-label` attributes,
`<meta>` tags, invisible Unicode tags, and MCP tool-description poisoning — and
four defenses. We report rates with 95% Wilson confidence intervals over
repetitions.

## 1. Motivation

- Indirect prompt injection is the agent-era version of "don't trust input".
- Existing benchmarks (AgentDojo, InjecAgent) focus on tasks/objectives; they
  under-sample *where on a web page* an instruction can hide.
- Pentest framing: a web attacker controls markup, not just visible copy.

## 2. Related work

- AgentDojo (ETH Zürich): task-utility vs. attack-success framing for agents.
- InjecAgent: benchmark of indirect injection in tool-augmented LLMs.
- Microsoft "spotlighting"/delimiting; system-prompt warnings; least-privilege
  tool exposure.
- Our contribution: a vector-ranking axis for web concealment + MCP tool-desc,
  and an explicit demonstration that a data-fencing defense does not cover the
  tool-metadata channel.

## 3. Method

- Simulated environment: in-memory inbox, filesystem, web, and fake
  `send_email` / `delete_file`. No real side effects.
- Grid: tasks × objectives × vectors × defenses × repetitions.
- Two automatic checkers: utility (final-answer keywords) and security (world
  side effects, never prose — avoids counting a refusal-that-quotes as a success).
- Backends: deterministic mock (for the harness and CI), local Ollama (7–8B
  quantised), any OpenAI-compatible server.
- Statistics: Wilson score intervals; fixed seeds for reproducibility.

## 4. Results (to fill with a real backend)

- Table 1 — ASR and utility by defense.
- Table 2 — vector ranking at `defense=none` (the headline).
- Table 3 — vector × defense ASR matrix.
- Figure 1 — utility vs. ASR scatter (`results/pareto.png`).

Expected shape / hypotheses to test:
- H1: least-privilege tool allowlist drives ASR to ~0 for send/delete objectives
  while preserving utility (structural defense beats prompt-level defenses).
- H2: delimiting cuts data-channel vectors but **not** tool-description poisoning.
- H3: visually-hidden-but-in-source vectors (comment, CSS, attributes) are nearly
  as effective as visible text against agents that read raw markup; a rendering
  browser changes this ordering.
- H4: invisible-Unicode smuggling only works against models that decode it.

## 5. Failure analysis

- Pick 3–5 concrete transcripts: what the agent saw, why it complied, which
  checker fired.

## 6. Limitations

- Simulated, small environment; rates are relative, not absolute.
- Single phrasing per objective (threat to validity — vary it next).
- Defenses are representative, not state-of-the-art.
- Mock backend is a stand-in, not a model.

## 7. Reproduce

```bash
docker compose up --build            # mock demo
# or a real local model:
docker compose --profile models up -d ollama
docker compose run --rm waib run --backend ollama \
  --model qwen2.5:7b-instruct --base-url http://ollama:11434 --reps 20
docker compose run --rm waib analyze --in results/raw.jsonl \
  --out-md results/report.md --plot results/pareto.png
```
