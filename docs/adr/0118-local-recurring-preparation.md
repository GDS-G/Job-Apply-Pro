# ADR 0118: Local preparation from recurring discovery

Status: Implemented; validation is separate from live provider qualification.

Recurring search occurrences remain read-only and create no applications. An explicit local prepare action retains an eligible historical listing in a separate encrypted receipt. The receipt pins the candidate, occurrence, grant, canonical identity, exact listing and source fingerprint. SQLite serialized writes and candidate-scoped uniqueness make repeated and concurrent preparation idempotent. A later duplicate preserves the first saved provenance.

The UI labels these records as needing a full posting. Search snippets never establish readiness, generate facts, create application grants, open a browser or send a submission. Historical preparation remains available after a search is paused or revoked without resuming that search. A missing or inactive candidate cannot create new preparation.

A prepared result may link an existing local full-posting workspace only when candidate, canonical URL, recognized immutable source, source identity, job fields and description hash agree. Corrupt or ambiguous matches provide no link. Otherwise the UI directs the user to the existing supervised capture/import controls. This is a local workflow handoff, not proof that a live employer site is supported or permission to execute it.

Migration 0040 adds the preparation table. Encrypted restore authentication validates receipts against retained occurrence/grant evidence, and exact-set preservation prevents provenance erasure or replacement. Nonempty downgrade is refused. Earlier revisions are compatible only when the new table is absent as declared by the restore policy.

Native IPC validates the live main-frame sender, candidate/source identifiers, result scope and bounded list sizes. Duplicate pending writes are rejected. UI responses from a previous candidate or unmounted panel are ignored; an uncertain write suggests reloading rather than retrying automatically. Final submission and all external authorization boundaries are unchanged.
