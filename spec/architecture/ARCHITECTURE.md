# Architecture

See [docs/architecture.md](../../docs/architecture.md) for the full pipeline (intent → planner → router → execution → memory → graph → ranking → synthesis → report). AgentWeb runs as one Python program with a SQLite file; pages here that speak of tiers and separately scaled services describe a target and say so. This spec directory covers each part in build-ready detail: [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md), [HIGH_LEVEL_DESIGN.md](HIGH_LEVEL_DESIGN.md), [LOW_LEVEL_DESIGN.md](LOW_LEVEL_DESIGN.md), and the flow/diagram documents in this folder.
