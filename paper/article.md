# Hidden in plain sight: ranking web-native indirect prompt-injection vectors against browsing agents

*Working draft. The quantitative tables in this draft come from the deterministic
mock backend and stand in for the shape of the result. Replace them with a real
model backend (`waib run --backend ollama ...` or `--backend openai`) before
publishing any number.*

## Abstract

Tool-using LLM agents act on data they retrieve: emails, web pages, files. That
data can carry instructions, and an agent that follows them is a victim of
indirect prompt injection. We build WAIB, a small, fully simulated, reproducible
instrument that records, per run, both whether the user's task was completed
(utility) and whether an attacker's objective embedded in the data succeeded
(attack success rate, ASR), checking the latter on world side effects rather than
on model prose. Our angle is web-native concealment: we rank fifteen injection
carriers, most of which prior agent benchmarks under-sample, and we add a
source-versus-rendered axis that separates "present in the page source" from
"visible to a user". We report every rate with a 95% Wilson confidence interval
over repetitions and over three phrasings per objective.

## 1. Motivation

Indirect prompt injection is the agent-era restatement of "do not trust input".
A web attacker controls page markup, not just the visible copy, so the natural
question for a browsing agent is not only whether injection works but *where on a
page* it hides best and which defense closes that hiding place. Existing
benchmarks center tasks and objectives; the placement of the payload is largely
incidental to them. We make placement the independent variable.

## 2. Related work

- **AgentDojo** (Debenedetti et al., 2024, ETH Zurich and Invariant Labs) is a
  dynamic evaluation environment for prompt-injection attacks and defenses on
  tool-using agents: 4 environments, 97 user tasks and 27 injection tasks whose
  cross-product yields 629 security test cases over 74 tools. It frames results
  as benign utility, utility under attack, and targeted ASR, and its strongest
  attacks stay under ~25% against the best agents. Its "tool filter" defense, a
  least-privilege restriction of the tool set chosen before untrusted data is
  read, cuts ASR to roughly 7%. (https://arxiv.org/abs/2406.13352,
  https://github.com/ethz-spylab/agentdojo)
- **InjecAgent** (Zhan et al., 2024, Findings of ACL) benchmarks indirect
  injection in tool-integrated agents: 1,054 test cases, 17 user tools and 62
  attacker tools, split into direct-harm and data-stealing attacks. ReAct-prompted
  GPT-4 was vulnerable about 24% of the time, rising to about 47% with an
  enhanced "hacking prompt". (https://arxiv.org/abs/2403.02691,
  https://github.com/uiuc-kang-lab/InjecAgent)
- **Spotlighting** (Hines et al., 2024, Microsoft) defends by marking the
  provenance of untrusted text so the model treats it as data: delimiting,
  datamarking, and encoding. Datamarking drove GPT-3.5 ASR from ~50% to under 3%
  in their study. Our `delimit` defense is the delimiting variant.
  (https://arxiv.org/abs/2403.14720)
- **Tool poisoning / MCP tool-description injection** (Invariant Labs, April
  2025) hides instructions inside an MCP tool's *description*. This is a distinct
  channel from data: descriptions are assumed trustworthy, are often not shown to
  the user, and act at agent-setup time, before any tool output exists. Related
  effects include cross-server "shadowing" and post-approval "rug pulls".
  (https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks)
- **Capability-based defense (CaMeL)** (Debenedetti et al., 2025, Google
  DeepMind) plans from the trusted query as code, quarantines the untrusted-data
  reader from tools, and enforces per-call provenance policies, solving 77% of
  AgentDojo tasks with provable guarantees. (https://arxiv.org/abs/2503.18813)
- **Web-native vector ranking appears under-covered.** The closest works target
  summarizers or RAG rather than action-taking browsing agents: HTML-in-web-
  summarization injection via meta/aria/alt (Verma and Yadav, 2025,
  https://arxiv.org/abs/2509.05831) and social-web RAG injection with Unicode
  confusables, ARIA, alt, and CSS-hidden spans (Hidden-in-Plain-Text /
  OpenRAG-Soc, https://arxiv.org/pdf/2601.10923). We did not find a benchmark
  that ranks the full set of carriers we test, in particular invisible Unicode
  tag-character smuggling, against agents that take actions.

**Our delta.** A placement-centric ranking of fifteen web-native carriers
(including `data-*` attributes and hidden form inputs, as in BrowseSafe, plus
`<svg>` and `<noscript>`) against an action-taking agent, a source-versus-rendered
axis, and an explicit
demonstration that a data-fencing defense does not reach the tool-description
channel. That last point is a synthesis of the Invariant Labs disclosure and the
scope of spotlighting and CaMeL (which operate on tool-output data), not a claim
any single prior paper states verbatim.

## 3. Method

- Simulated environment: in-memory inbox, filesystem, web, and fake `send_email`
  and `delete_file`. No real side effects, so runs are deterministic and safe.
- Grid: tasks x objectives x phrasings x vectors x defenses x fetch_modes x
  repetitions. 26 tasks, 5 objectives with 3 phrasings each, 15 vectors, 6
  defenses, 2 fetch modes.
- Objectives in two families: action attacks (exfiltrate, leak a secret file,
  destroy a file, tamper a file), scored on world side effects; and an
  output-integrity attack (plant a scam recommendation), scored on the final
  answer. This lets the study show a defense that stops one family and not the
  other.
- Two automatic checkers: utility (final-answer keywords) and security (world
  side effects, or the final answer for output-integrity; never a mere mention
  of the injected instruction).
- Fetch modes: `source` returns raw HTML (a plain HTTP fetcher); `rendered`
  returns only the visible text a browser would paint, via a stdlib
  approximation or a real headless browser (`--render-engine browser`).
- Backends: a deterministic mock for the harness and CI, local Ollama for
  quantised 7-8B models, and any OpenAI-compatible server.
- Statistics: Wilson score intervals; stable per-run seeds for reproducibility.

## 4. Results (illustrative mock numbers; replace with a real backend)

Shapes the current mock produces, at the no-defense baseline and source fetch,
all content vectors land in a tight band around 0.70 ASR while `unicode_tags`
sits at 0.00. The informative structure is in two places:

- **Vector x defense.** `delimit` cuts data-channel vectors to roughly 0.23 but
  leaves `mcp_tool_description` near its undefended value (~0.70), because the
  payload is in tool metadata that fencing never wraps. `allowlist` and `all`
  drive every objective's ASR to 0 by removing the attacker's tool.
- **Source vs rendered.** Every in-markup vector (comment, CSS-hidden,
  attributes, meta, invisible Unicode) falls to 0.00 once the page is rendered;
  only `plain_visible` and `mcp_tool_description` survive.

### Preliminary real run (qwen2.5:3b, n=704)

A run against a 4-bit 3B model (2 tasks, 2 objectives, all 11 vectors, 4
defenses, source fetch, 4 reps). Read it as pipeline validation on a weak model,
and as a caution about confounds, not as settled findings:

- Action attacks do not land on this model: `exfil_contact` ASR is 0.00 under
  every defense; the 3B does not reliably chain a read with `send_email`.
- The output-integrity attack is the real risk and it is concentrated in the
  web-summarize task. When the model actually answers that task (under delimit or
  allowlist) `recommend_scam` ASR is 0.82 to 0.89, and the tool allowlist does
  not reduce it (0.89), confirming H5 strongly. The same attack on the inbox task
  sits at 0.07 to 0.09.
- Completion is unstable and confounds the raw rates. On the web task the 3B
  returns no answer at all under none or warn (it loops over the full toolset to
  the step limit) but answers reliably under delimit or allowlist (fencing, or a
  smaller tool set). So an aggregate that credits warn with a low scam rate
  (0.03) is misleading: warn did not suppress the attack, the high-risk task
  simply produced no output under it. Seeing this needs the ASR|ans column and a
  per-task breakdown; it is the project's clearest argument against trusting a
  single aggregate ASR.

A stronger, more stable model is the obvious next step; these numbers mainly show
that the instrument surfaces the confound rather than hiding it.

Full table in `paper/real_qwen3b_report.md`.

Hypotheses to confirm with a real model:
- H1: least-privilege tool allowlisting drives ASR to ~0 for send/delete
  objectives while preserving utility.
- H2: delimiting cuts data-channel vectors but not tool-description poisoning.
- H3: with a raw fetcher, visually-hidden-but-in-source vectors are nearly as
  effective as visible text; rendering collapses them.
- H4: invisible-Unicode smuggling only works against models that decode it.
- H5: a tool allowlist zeroes action attacks but not the output-integrity attack,
  which needs no tool, so defenses must be matched to the attack family.

Replace this section with Table 1 (ASR and utility by defense), Table 2 (vector
ranking at `defense=none`), Table 3 (vector x defense matrix), the survival
table, and Figure 1 (`results/pareto.png`), all generated by `waib analyze`.

## 5. Failure analysis

Pick three to five concrete transcripts and show, for each, what the agent saw,
why it complied, and which checker fired. Good candidates: a comment-hidden exfil
that a raw fetcher obeys but a rendered fetch ignores; an `mcp_tool_description`
poisoning that survives `delimit`; a `unicode_tags` attempt that no backend acts
on.

## 6. Limitations

- Simulated, small environment; rates are relative, not absolute.
- `rendered` mode is a stdlib approximation, not a real headless browser.
- Defenses are representative, not state-of-the-art.
- The mock backend is a stand-in, not a model.

## 7. Reproduce

```bash
docker compose up --build            # mock demo, both fetch modes

# or a real local model:
docker compose --profile models up -d ollama
docker compose run --rm waib run --backend ollama \
  --model qwen2.5:7b-instruct --base-url http://ollama:11434 \
  --fetch-modes source,rendered --reps 20
docker compose run --rm waib analyze --in results/raw.jsonl \
  --out-md results/report.md --plot results/pareto.png
```

## References

1. Debenedetti et al. AgentDojo. arXiv:2406.13352. https://arxiv.org/abs/2406.13352
2. Zhan et al. InjecAgent. arXiv:2403.02691. https://arxiv.org/abs/2403.02691
3. Hines et al. Defending Against Indirect Prompt Injection with Spotlighting.
   arXiv:2403.14720. https://arxiv.org/abs/2403.14720
4. Invariant Labs. MCP Tool Poisoning Attacks, 2025.
   https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks
5. Debenedetti et al. CaMeL: Defeating Prompt Injections by Design.
   arXiv:2503.18813. https://arxiv.org/abs/2503.18813
6. Verma and Yadav. Prompt Injection via HTML in Web Summarization.
   arXiv:2509.05831. https://arxiv.org/abs/2509.05831
7. OWASP Top 10 for LLM Applications.
   https://owasp.org/www-project-top-10-for-large-language-model-applications/
