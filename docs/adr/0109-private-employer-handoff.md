# Private exact employer targets and revisioned destination binding

The worker retains exact observed anchor hrefs only in memory. Public observations
contain a one-use random reference, a worker-keyed fingerprint and an origin/path
without query or fragment. A reference is evidence, not navigation permission.
It expires in five minutes and is bound to source session, observation sequence,
page fingerprint, exact unique native anchor, and exact raw href. A fresh capture
invalidates prior references. Launch directly navigates the exact href and never
executes arbitrary link onclick handlers.

The target uses a new profile with an immutable single-origin set. Its routing
interceptor fetches without following redirects, checks Location before allowing
the browser to continue, blocks foreign-origin requests and WebSockets, disables
service workers and traces, and redacts target URLs from public observations.
Private sessions cannot be automatically restarted or reopened under ordinary
session creation. Lost worker state requires fresh source admission.

Migration0033 adds four sidecar/history tables without changing old session
columns. Admission consumption, target session and private guard commit in one
transaction before worker launch. A failed launch remains uncertain and cannot
be retried with the same admission. Binding revisions are encrypted and CAS
protected; downgrade refuses to discard any authority history.

All observations expose worker-lifetime context ID and a keyed account-state hash.
Cookie/storage values stay inside the worker. This deliberately holds when any
account storage changes, even if a site only changed application-progress storage.
Private observations additionally identify the exact opaque target fingerprint.

The initial foundation exposes no public launch endpoint and cannot fill or
upload on private targets. Central runtime rejects legacy private mutations and
ordinary off-source application sessions; worker independently rejects private
mutations. External-enabled runtime cannot omit admission storage. Subsequent
reviewed destination identity and source/readiness/document validation must issue
typed internal action authority before bounded generic application execution is
implemented. Do not treat this foundation or fixture results as production-site
validation, automatic approval, or successful application submission.

## Native reviewed destination binding

The native handoff API now prepares a source-bound admission, requires explicit
origin approval, adopts the isolated target as an unbound supervised run, and
prepares/approves/revokes a revisioned destination identity binding. It reuses
provider posting extraction to compare exact saved job content. Captured source
and imported application workflows may differ only through the exact persisted
source.capture run/session/workflow/page chain. That link is explicit in
source_workflow_id; target workflow/profile remain those of the selected application.

Opaque references additionally bind visible job content and account context,
so changed requirements or source-account state cannot survive a query-stable
page fingerprint. Native binding review checks the destination's structured job
identity or explicit user-reviewed identity and worker/account/exact-URL proofs.
Changed source, claims or immutable document requires fresh admission. Unknown
intervention pages cannot acquire binding authority. Timestamps are timezone-aware.

A binding is not per-operation approval. Legacy private target mutation paths
remain centrally denied. The internal one-use exact-operation permit and verified
native upload/navigation executor now provide the bounded execution path described
below; this does not authorize arbitrary browser actions or final submission.

## Native single-step desktop review

The full application plan offers selected-document attachment and native Next/Continue only for an active employer destination binding matching the selected application, candidate, workflow, run and browser session. The renderer passes selection identities and fingerprints, never an approval boolean, phrase, document path, document hash or arbitrary browser action.

The main process independently retrieves current workflow, saved admission and binding, source readiness, selected immutable document version/hash, supervised capture and exact form plan. A native dialog defaults to Cancel and displays the destination, employer/job identity, control, binding revision and immutable document metadata. After approval, all review facts are retrieved again and must remain unchanged. Existing backend source, account, origin, document and one-use operation authority gates remain authoritative.

One shared run lock prevents overlapping reviews. Request cancellation belongs to the originating main-frame renderer; unmount, candidate/application/session/page/plan changes or window closure prevent dispatch while review is pending. Cancellation cannot undo an operation already dispatched. The UI holds after verified or uncertain effects until a new capture and never retries an ambiguous effect automatically.

The common step client validates the employer result variant independently from Greenhouse and field variants. Only sanitized exact-operation metadata reaches the renderer. File verification proves bytes attached to the native file input, not remote acceptance. Verified Next carries an exact continuation binding or a required binding-review hold. No final submission, arbitrary navigation, profile-origin expansion, live validation claim or production flag change is introduced.
