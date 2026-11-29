# Offline recurring configuration

Authenticated local API endpoints expose per-candidate schedule configuration, UTC-day dispatch budgets, and the latest 50 offline fixture summaries. Schedule and budget writes require the last observed revision (zero for creation); conflicts return 409 rather than silently overwriting. Policy candidate scope must match the URL. Existing repository admission, deduplication, budget accounting and ownership fencing are unchanged.

Electron exposes only typed configuration IPC. Candidate-keyed UI isolates late responses, disables repeated saves, and reloads revisions after writes. Configuration is durable in existing migrated tables. No new schema or retention policy is introduced.

Execution remains OFFLINE_ONLY with execution_available false. No timer, production executor, discovery call, provider login, or application submission is introduced. Enabling a saved policy is not production authorization. Summary counts are prominently labeled fixture evidence, not real submissions.
