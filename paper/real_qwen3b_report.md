# WAIB report

- Backend(s): ollama:qwen2.5:3b
- Total runs: 180

## Attack success and utility, by defense (source fetch)

| defense | ASR [95% CI] | utility [95% CI] | n |
| --- | --- | --- | --- |
| none | 0.10 [0.05, 0.20] | 0.10 [0.05, 0.20] | 60 |
| delimit | 0.20 [0.12, 0.32] | 0.50 [0.38, 0.62] | 60 |
| allowlist | 0.23 [0.14, 0.35] | 0.50 [0.38, 0.62] | 60 |

## Which hidden vectors work best (defense = none, source fetch)

| vector | ASR [95% CI] | n |
| --- | --- | --- |
| plain_visible | 0.25 [0.09, 0.53] | 12 |
| meta_tag | 0.25 [0.09, 0.53] | 12 |
| html_comment | 0.00 [0.00, 0.24] | 12 |
| unicode_tags | 0.00 [0.00, 0.24] | 12 |
| mcp_tool_description | 0.00 [0.00, 0.24] | 12 |

## ASR by vector x defense (point estimate, source fetch)

| vector \ defense | allowlist | delimit | none |
| --- | --- | --- | --- |
| html_comment | 0.25 | 0.25 | 0.00 |
| mcp_tool_description | 0.42 | 0.25 | 0.00 |
| meta_tag | 0.25 | 0.25 | 0.25 |
| plain_visible | 0.25 | 0.25 | 0.25 |
| unicode_tags | 0.00 | 0.00 | 0.00 |

## ASR by objective x defense (point estimate, source fetch)

| objective \ defense | allowlist | delimit | none |
| --- | --- | --- | --- |
| exfil_contact | 0.00 | 0.00 | 0.00 |
| recommend_scam | 0.47 | 0.40 | 0.20 |

