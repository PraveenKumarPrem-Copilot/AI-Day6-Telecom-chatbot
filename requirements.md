
Case Study 1: Benchmarking the Telecom Chatbot Across Model & Prompt Options
Phase 3: Optimization — hands-on benchmark build, any language, Copilot optional

BREAKOUT ROOM LOGISTICS

Deliverable: a working benchmark script (in any language) producing a comparison table, plus a BMAD_ANALYSIS.md capturing your group's reasoning — presented back in 3 minutes.
 The Business Scenario
Same scenario as the PM breakout group: a telecom chatbot's AI spend is growing faster than contact volume, and three options are on the table — keep the current large model, route simple requests to a smaller model, or keep the current model with a shortened prompt and caching. Your group's job is to actually build a small benchmark comparing these options on latency, approximate cost (token count), and answer quality — then let the data, not a guess, inform your BMAD recommendation.
WHAT YOU'RE GIVEN
–	A set of 5 representative customer questions (below) spanning simple lookups to complex complaints.
–	Two prompt versions to compare: the current (long, ~2000-token) system prompt, and a shortened (~400-token) version.
–	Freedom to simulate "model size" using two different real models if you have API access to more than one, or by measuring token count and estimated cost as a proxy if you only have access to one.


Test Questions (Use These Five)
1.	"What's my current account balance?" (simple lookup)
2.	"Why was I charged a late fee this month?" (needs policy grounding)
3.	"My internet has been down for three days and I want compensation and an explanation." (complex, multi-part)
4.	"Can you switch me to a cheaper plan?" (needs reasoning over usage data)
5.	"I was charged twice for the same bill, please fix this and tell me when it happened." (complex, multi-part)
 
 Deliverable Template — BMAD_ANALYSIS.md
# BMAD_ANALYSIS.md — Chatbot Cost & Performance Benchmark
 
## Breakthrough Opportunity
[Your group's answer]
 
## Model Strategy
[Which option you benchmarked, and what the data showed]
 
## Application Engineering
[How you'd actually implement the recommended option in production]
 
## Delivery
[What you'd check before shipping this change — regression tests, rollback plan]
 
## Benchmark Results Summary
| Question | Prompt Version | Latency | Prompt Tokens | Pass/Fail |
|---|---|---|---|---|
| ... | ... | ... | ... | ... |
