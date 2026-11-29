# ADR 0113: Native-reviewed next-start runtime capabilities

Status: Accepted implementation boundary, live-provider qualification still required.

The packaged desktop formerly relied on undocumented environment variables to enable any provider workflow. A local versioned non-secret runtime-capabilities.json now stores the explicit native-reviewed capability selection. Missing settings default to every capability off. Invalid or oversized settings fail closed without overwriting the file. The settings contain no credentials, candidate facts, origin grants or application authority.

The main process validates exact schemas, provider enums, dependent flags and revision compare-and-swap. Only the live desktop main frame may request review. Cancel is the default; duplicate reviews, explicit cancellation, window closure and stale file revisions cannot commit. Writes use a new exclusive temporary file and an atomic rename; application single-instance ownership provides the process boundary. Operating-system access to the settings file is not treated as an adversarial security boundary.

A startup snapshot is passed to BackendSupervisor and overrides inherited capability environment flags. Browsers remain visible. Saving changes does not mutate the running backend, restart processes, cancel effects, broaden an existing session origin set, or recreate lost-response operations. The user must pause runs as appropriate and close/reopen normally, preserving existing shutdown and restore-admission gates. The UI shows active and pending settings separately. Disable is also next-start, explicitly not an emergency stop.

Browser/source/account reviews, exact application grants, source readiness, document/answer pins, runtime permits, provider supports, challenge holds and final-submission reviews remain independent mandatory gates. Enabling submission review merely permits that existing separate review flow; an application grant still never authorizes final submission. This implementation does not change the user's actual runtime settings during development.
