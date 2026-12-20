# A4 local-agent review handoff

This is a review candidate, not a published release or a request to merge.
The existing PR #9451 and its audited HEAD 72316cb remain unchanged.

Source: A3 tools.py, advanced.py and test_anysearch_tools.py, verified against
their GitHub blobs. Host reference: b5677bd17128dcce5531a1cc521345af9a27a7e9.
Maintainer feedback: https://github.com/bytedance/deer-flow/issues/9328#issuecomment-7879149570
Reference pattern: https://github.com/deer-flow/deerflow-extension-tinyfish

## Review gates

- Build and install the wheel in fresh DeerFlow v2.2.0 and current-main environments.
- Run the package tests, Ruff lint and format; record commands, environment,
  HEAD, exit codes, skips, and log artifacts.
- Confirm installation alone and extension enablement without tool entries do
  not alter the baseline registry. Check advanced-only mode and independently
  replacing each generic provider; duplicate entries are not fallback.
- Exercise all four tools from actual config-loaded registry with mock transport.
- Inspect OpenAI strict and both Gemini adapter/SDK paths, including native
  Google Tools and str_replace where present. Validate string-item batch inputs,
  Python dict inputs, malformed items, Unicode, cancellation and sibling order.
- Check credentials, URL screening, output neutralization, and import/package
  compatibility. Retain existing tests; repair any reproducible issue minimally.
- Verify no core defaults, wizard, model adapter, middleware or lockfile changes.
- If feasible, run explicitly authorized anonymous live API smoke tests;
  never expose keys or incur paid quota without permission.

## Evidence limitation

The staging executor verified A3 source identity and local Python syntax/TOML.
It lacks DeerFlow, LangChain and the wheel build dependencies; network/DNS
access to GitHub is unavailable. No claim of passing integration tests or
upstream CI is made for this port. The batch schema change is a deliberate
design choice to avoid modifying the host Gemini adapter and needs independent
review. No bounty eligibility is asserted for the standalone distribution.

Return the resulting commit, diff, findings, gate results and any required fixes.
Do not close or modify PR #9451, publish packages, create upstream PRs or change
the existing claim without the contributor's approval.
