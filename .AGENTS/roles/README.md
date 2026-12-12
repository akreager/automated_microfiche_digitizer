# Agent roles

Standing briefs for the agents that work on MFDIG. Each one lets a new thread start work without replaying earlier conversations. They are not task handoffs: task handoffs stay in `~/Documents/mfdig/handoffs/`, outside the repository (AGENTS.md).

| Role | Brief | Owns |
|---|---|---|
| Architect | [architect.md](architect.md) | Design notes, decisions, task handoffs, review of returned work |
| Coding (build) | [coding.md](coding.md) | Capture-node and processing-server code, tests, fakes, configs, images |
| Bench | [bench.md](bench.md) | Hardware runs with the operator, test-log records, run folders and evidence |
| Document control | [document-control.md](document-control.md) | The register, status lines, links, evidence checksums, record hygiene |

**Starting a thread.** Give the agent its brief and, for a task, the handoff. Coding and bench are separate threads: a handoff marks each part with its role. AGENTS.md still applies to every role.

**Keeping them current.** Each brief carries an "as of" line. The agent that changes the state a brief describes updates that brief in the same commit series. Document control checks that they agree with the register.
