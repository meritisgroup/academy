# RISK-006 — Safety Desk risk register before the second sponsor joins

- **Owner:** Ngozi Adeyemi, DPO. **Reviewed with:** Soren Lund, Dr. Elif Kaya, Hamid Rahimi.
- **Date:** 2027-02-17 (fictional). **Source:** `data/risks.json`, ranked by `rank_risks`.

Likelihood and impact are scored 1 to 5. Exposure = likelihood × impact. Residual = what is left once **only
enforced controls** count: a control the platform or tested code enforces. A prompt instruction, a wiki page or a
training is followed by people and models; it does not lower the residual.

| Rank | Risk | Owner | Exposure | Controls (kind) | Residual | Next action, who, by when |
|---|---|---|---|---|---|---|
| 1 | R3 An instruction in an abstract makes the literature agent write or send something | Soren Lund | 12 | system-prompt line, `<untrusted_document>` tags (instruction) | **12** | Allowlist on the Managed Agents literature agent (read tools only, `default_config.enabled: false`), `always_ask` on writes, injection suite in CI. Soren, 24 Feb. Residual then 4. |
| 2 | R5 The audit trail says what the agent claims, not what it did | Ngozi Adeyemi | 12 | weekly reading of the agent's summaries (documented) | **12** | Audit records and findings from session events, weekly. Ngozi, 24 Feb. Residual then 4. |
| 3 | R1 PHI reaches an organisation or feature its arrangement does not cover | Ngozi Adeyemi | 20 | `check_request` before every call, no PHI fallback (enforced) | 5 | Remove the fallback code path; CI fails a call that bypasses `send_checked`. Done 17 Feb. |
| 4 | R2 An agent submits a case without Dr. Kaya's signature | Dr. Elif Kaya | 15 | linter: `always_ask` on irreversible tools; session update pushed (enforced) | 5 | Review SC-0003's submission of 12 Feb with the authority. Dr. Kaya, 18 Feb. |
| 5 | R6 A sponsor's data reaches the other's requests through a shared prompt cache | Soren Lund | 4 | caches isolated per workspace (platform) | 4 | None while each sponsor has its own workspace. |
| 6 | R4 One sponsor's job takes the organisation's whole rate limit or budget | Hamid Rahimi | 12 | one bounded workspace per sponsor, limits summing to no more than the org's (enforced) | 3 | Set Halvern's Haiku ITPM to 2 M, not 3 M. Hamid, before 1 March. |

The two risks at the top are not the two with the highest raw exposure: R1 (20) and R2 (15) fall to 5 because their
controls are enforced and tested; R3 and R5 stay at 12 because their only controls are a sentence and a habit.

## Risks the register does not cover

- **A person approves without reading.** `always_ask` moves the risk to Dr. Kaya's confirmation; the client shows
  the case and the input before she approves. Accepted, reviewed with her in March.
- **The tool catalogue is wrong.** A tool marked `read` that writes passes the linter. Soren owns the catalogue;
  any new tool is reviewed before a configs entry may open it.
- **Organisation-level outage or spend cap.** Shared by both sponsors by design (lab 4's halt rules apply).
