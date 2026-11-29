import { createHash } from "node:crypto";
import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type {
  ApplicationAuthorityContext,
  ApplicationAuthorityScope,
  ApplicationAuthorityReview,
  ApplicationAuthorityApproveInput,
  ApplicationAuthorityCommandInput,
  ApplicationAuthorityPreviewRequest,
  ApplicationAuthorization,
  ApplicationAuthorizationRequest,
} from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import { stepText } from "./full-application-step.js";

type Client = Pick<
  BackendClient,
  | "listWorkflows"
  | "getJobReadiness"
  | "listSupervisedPortalRuns"
  | "listBrowserSessions"
  | "listApplicationAnswers"
  | "getEmployerHandoffState"
  | "listApplicationAuthorities"
  | "previewApplicationAuthority"
  | "approveApplicationAuthority"
  | "listApplicationAuthoritySteps"
  | "revokeApplicationAuthority"
  | "runApplicationAuthority"
>;
const scopeKeys = ["application_id", "profile_id"];
const reviewKeys = [...scopeKeys, "review_id"];
const previewKeys = [
  "run_id",
  "answer_ids",
  "destination_binding_id",
  "destination_binding_revision",
];
const budgetKeys = [
  "max_steps",
  "max_navigation_steps",
  "max_run_seconds",
  "expires_in_minutes",
];
const contextKeys = [
  "application_id",
  "profile_id",
  "workflow_id",
  "job_id",
  "run_id",
  "browser_session_id",
  "portal",
  "profile_name",
  "engine",
  "origin",
  "browser_context_id",
  "account_context_fingerprint",
  "current_url_fingerprint",
  "source_fingerprint",
  "readiness_fingerprint",
  "evidence_fingerprint",
  "document_version_id",
  "document_sha256",
  "destination_binding_id",
  "destination_binding_revision",
  "answers",
];
function record(value: unknown, keys: string[]): Record<string, unknown> {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value)) ||
    Reflect.ownKeys(value).length !== keys.length ||
    Reflect.ownKeys(value).some(
      (k) => typeof k !== "string" || !keys.includes(k),
    )
  )
    throw new TypeError("Invalid application authority request.");
  return value as Record<string, unknown>;
}
function input(args: unknown[], keys: string[]) {
  if (args.length !== 1)
    throw new TypeError("One exact authority request required.");
  return record(args[0], keys);
}
function integer(value: unknown, min: number, max: number): number {
  if (
    !Number.isSafeInteger(value) ||
    Number(value) < min ||
    Number(value) > max
  )
    throw new TypeError("Invalid authority bound.");
  return Number(value);
}
function hash(value: unknown): string {
  if (typeof value !== "string" || !/^[a-f0-9]{64}$/.test(value))
    throw new Error("Invalid pinned fingerprint.");
  return value;
}
function scope(raw: Record<string, unknown>): ApplicationAuthorityScope {
  return {
    application_id: stepText(raw.application_id, "id"),
    profile_id: stepText(raw.profile_id, "id"),
  };
}
function review(raw: Record<string, unknown>): ApplicationAuthorityReview {
  return { ...scope(raw), review_id: stepText(raw.review_id, "uuid") };
}
function previewInput(
  raw: Record<string, unknown>,
): ApplicationAuthorityPreviewRequest {
  if (
    !Array.isArray(raw.answer_ids) ||
    raw.answer_ids.length < 1 ||
    raw.answer_ids.length > 100
  )
    throw new Error("Select reviewed answers.");
  const answer_ids = raw.answer_ids.map((id) => stepText(id, "id"));
  if (new Set(answer_ids).size !== answer_ids.length)
    throw new Error("Duplicate answer identity.");
  const destination_binding_id =
    raw.destination_binding_id === null
      ? null
      : stepText(raw.destination_binding_id, "id");
  const destination_binding_revision =
    raw.destination_binding_revision === null
      ? null
      : integer(raw.destination_binding_revision, 1, Number.MAX_SAFE_INTEGER);
  if (!!destination_binding_id !== !!destination_binding_revision)
    throw new Error("Pair binding identity and revision.");
  return {
    run_id: stepText(raw.run_id, "id"),
    answer_ids,
    destination_binding_id,
    destination_binding_revision,
  };
}
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value !== null && typeof value === "object")
    return `{${Object.keys(value)
      .sort()
      .map(
        (k) =>
          `${canonical(k)}:${canonical((value as Record<string, unknown>)[k])}`,
      )
      .join(",")}}`;
  const encoded = JSON.stringify(value);
  if (encoded === undefined) throw new Error("Invalid authority value.");
  // Match Python's sorted, compact JSON with ensure_ascii=True, including surrogate pairs.
  return encoded.replace(
    /[\u007f-\uffff]/g,
    (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`,
  );
}
export function applicationContextFingerprint(
  context: ApplicationAuthorityContext,
): string {
  return createHash("sha256").update(canonical(context), "utf8").digest("hex");
}
function same(a: unknown, b: unknown): boolean {
  return canonical(a) === canonical(b);
}
function display(value: string): string {
  return [...value]
    .map((character) => {
      const code = character.charCodeAt(0);
      return code < 32 ||
        (code >= 127 && code <= 159) ||
        (code >= 0x202a && code <= 0x202e) ||
        (code >= 0x2066 && code <= 0x2069)
        ? " "
        : character;
    })
    .join("");
}
function validateContext(
  c: ApplicationAuthorityContext,
  selected: ApplicationAuthorityScope,
) {
  record(c, contextKeys);
  for (const key of [
    "application_id",
    "profile_id",
    "workflow_id",
    "job_id",
    "run_id",
    "browser_session_id",
    "document_version_id",
  ] as const)
    stepText(c[key], "id");
  if (
    c.application_id !== selected.application_id ||
    c.profile_id !== selected.profile_id ||
    !["chromium", "chrome", "msedge"].includes(c.engine) ||
    typeof c.profile_name !== "string" ||
    !c.profile_name ||
    c.profile_name.length > 100 ||
    typeof c.portal !== "string" ||
    !c.portal ||
    c.portal.length > 80 ||
    !/^[A-Za-z0-9_-]{43}$/.test(c.browser_context_id)
  )
    throw new Error("Authority identity changed.");
  const origin = new URL(c.origin);
  if (
    origin.protocol !== "https:" ||
    origin.origin !== c.origin ||
    origin.username ||
    origin.password ||
    origin.port
  )
    throw new Error("One exact HTTPS origin required.");
  for (const key of [
    "account_context_fingerprint",
    "current_url_fingerprint",
    "source_fingerprint",
    "readiness_fingerprint",
    "evidence_fingerprint",
    "document_sha256",
  ] as const)
    hash(c[key]);
  previewInput({
    run_id: c.run_id,
    answer_ids: c.answers.map((a) => a.answer_id),
    destination_binding_id: c.destination_binding_id,
    destination_binding_revision: c.destination_binding_revision,
  });
  for (const pin of c.answers) {
    record(pin, [
      "answer_id",
      "revision",
      "content_fingerprint",
      "canonical_field",
      "question_fingerprint",
    ]);
    integer(pin.revision, 1, Number.MAX_SAFE_INTEGER);
    hash(pin.content_fingerprint);
    hash(pin.question_fingerprint);
    if (
      typeof pin.canonical_field !== "string" ||
      !pin.canonical_field.trim() ||
      pin.canonical_field.length > 160
    )
      throw new Error("Invalid answer pin.");
  }
}
function validateGrant(
  g: ApplicationAuthorization,
  selected: ApplicationAuthorityScope,
) {
  record(g, [
    "id",
    "revision",
    "status",
    "context",
    "request",
    "issued_at",
    "updated_at",
    ...(Object.hasOwn(g, "continuations") ? ["continuations"] : []),
  ]);
  stepText(g.id, "id");
  integer(g.revision, 1, 22);
  validateContext(g.context, selected);
  record(g.request, [
    "expected_context_fingerprint",
    "expires_at",
    "max_steps",
    "max_navigation_steps",
    "max_run_seconds",
    "final_submission",
    "confirmation_phrase",
  ]);
  integer(g.request.max_steps, 1, 100);
  integer(g.request.max_navigation_steps, 0, 20);
  integer(g.request.max_run_seconds, 1, 3600);
  const issued = Date.parse(g.issued_at),
    updated = Date.parse(g.updated_at),
    expires = Date.parse(g.request.expires_at);
  if (
    !["ACTIVE", "REVOKED", "COMPLETED"].includes(g.status) ||
    g.request.final_submission !== "SEPARATE_REVIEW_REQUIRED" ||
    g.request.confirmation_phrase !== "AUTHORIZE THIS APPLICATION" ||
    g.request.expected_context_fingerprint !==
      applicationContextFingerprint(g.context) ||
    ![issued, updated, expires].every(Number.isFinite) ||
    updated < issued ||
    expires <= issued ||
    expires > issued + 7 * 86400_000
  )
    throw new Error("Returned authority changed.");
  continuationContexts(g);
}
function continuationContexts(
  g: ApplicationAuthorization,
): ApplicationAuthorityContext[] {
  if (Object.hasOwn(g, "continuations") && !Array.isArray(g.continuations))
    throw new Error("Invalid continuation history.");
  const links = g.continuations ?? [];
  if (
    !Array.isArray(links) ||
    links.length > g.request.max_navigation_steps ||
    links.length > 20
  )
    throw new Error("Invalid authority continuation budget.");
  if (g.revision !== links.length + (g.status === "ACTIVE" ? 1 : 2))
    throw new Error(
      "Authority revision does not match its continuation history.",
    );
  const contexts = [g.context],
    receipts = new Set<string>(),
    actions = new Set<string>();
  for (const [index, link] of links.entries()) {
    record(link, [
      "prior_revision",
      "receipt_id",
      "browser_action_id",
      "action_fingerprint",
      "from_context_fingerprint",
      "from_page_fingerprint",
      "to_page_fingerprint",
      "current_url_fingerprint",
      "destination_binding_revision",
    ]);
    const before = contexts.at(-1)!;
    if (
      link.prior_revision !== index + 1 ||
      link.from_context_fingerprint !== applicationContextFingerprint(before)
    )
      throw new Error(
        "Continuation does not reference the exact previous context.",
      );
    const receipt = stepText(link.receipt_id, "id"),
      action = stepText(link.browser_action_id, "id");
    if (receipts.has(receipt) || actions.has(action))
      throw new Error("Continuation proof was reused.");
    receipts.add(receipt);
    actions.add(action);
    hash(link.action_fingerprint);
    hash(link.current_url_fingerprint);
    if (
      ![link.from_page_fingerprint, link.to_page_fingerprint].every(
        (value) => typeof value === "string" && /^[a-f0-9]{32}$/.test(value),
      ) ||
      link.from_page_fingerprint === link.to_page_fingerprint
    )
      throw new Error("Continuation requires an exact changed page.");
    const bindingRevision =
      before.destination_binding_revision === null
        ? null
        : before.destination_binding_revision + 1;
    if (link.destination_binding_revision !== bindingRevision)
      throw new Error(
        "Only the same employer binding may advance one revision.",
      );
    if (bindingRevision !== null)
      integer(bindingRevision, 1, Number.MAX_SAFE_INTEGER);
    contexts.push({
      ...before,
      current_url_fingerprint: link.current_url_fingerprint,
      destination_binding_revision: bindingRevision,
    });
  }
  return contexts;
}

export function registerApplicationAuthorityIpc(client: Client): void {
  const busy = new Set<string>();
  const reviews = new Map<
    string,
    {
      sender: IpcMainInvokeEvent["sender"];
      scope: ApplicationAuthorityReview;
      cancelled: boolean;
    }
  >();
  async function workflow(s: ApplicationAuthorityScope) {
    const rows = (await client.listWorkflows()).filter(
      (w) =>
        w.application_id === s.application_id && w.profile_id === s.profile_id,
    );
    if (rows.length !== 1)
      throw new Error("Selected candidate or application changed.");
    return rows[0]!;
  }
  async function grants(s: ApplicationAuthorityScope) {
    const w = await workflow(s),
      values = await client.listApplicationAuthorities(s.application_id);
    if (
      !Array.isArray(values) ||
      new Set(values.map((g) => g.id)).size !== values.length
    )
      throw new Error("Invalid authority list.");
    for (const g of values) {
      validateGrant(g, s);
      if (g.context.workflow_id !== w.workflow_id)
        throw new Error("Workflow changed.");
    }
    return values;
  }
  async function current(
    s: ApplicationAuthorityScope,
    request: ApplicationAuthorityPreviewRequest,
  ) {
    const w = await workflow(s),
      ready = await client.getJobReadiness(s.application_id);
    if (
      ready.application_id !== s.application_id ||
      ready.profile_id !== s.profile_id ||
      ready.workflow_id !== w.workflow_id ||
      ready.status !== "READY" ||
      !ready.supported ||
      !ready.source ||
      !ready.selection_review
    )
      throw new Error(
        "A current ready source and immutable resume are required.",
      );
    const c = await client.previewApplicationAuthority(
      s.application_id,
      request,
    );
    validateContext(c, s);
    if (
      c.workflow_id !== w.workflow_id ||
      c.job_id !== ready.job_id ||
      c.source_fingerprint !== ready.source_fingerprint ||
      c.document_version_id !== ready.selection_review.document_version_id ||
      c.run_id !== request.run_id ||
      c.destination_binding_id !== request.destination_binding_id ||
      c.destination_binding_revision !== request.destination_binding_revision ||
      !same(
        c.answers.map((a) => a.answer_id).sort(),
        [...request.answer_ids].sort(),
      )
    )
      throw new Error("Authority preview scope changed.");
    const [runs, sessions, answers] = await Promise.all([
      client.listSupervisedPortalRuns(),
      client.listBrowserSessions(w.workflow_id),
      client.listApplicationAnswers(s.application_id),
    ]);
    const run = runs.find((r) => r.id === c.run_id),
      session = sessions.find((b) => b.id === c.browser_session_id),
      observed = session?.observation;
    if (
      !run ||
      !session ||
      !observed ||
      run.workflow_id !== c.workflow_id ||
      run.browser_session_id !== c.browser_session_id ||
      run.portal !== c.portal ||
      ["STOPPED", "SUBMISSION_CONFIRMED", "SUBMISSION_UNCERTAIN"].includes(
        run.state,
      ) ||
      session.workflow_id !== c.workflow_id ||
      !["ACTIVE", "USER_TAKEOVER"].includes(session.state) ||
      session.profile_name !== c.profile_name ||
      session.engine !== c.engine ||
      !same(run.allowed_origins, [c.origin]) ||
      !same(session.allowed_origins, [c.origin]) ||
      observed.origin !== c.origin ||
      observed.authority_context?.browser_context_id !== c.browser_context_id ||
      observed.authority_context?.account_context_fingerprint !==
        c.account_context_fingerprint ||
      observed.authority_context?.current_url_fingerprint !==
        c.current_url_fingerprint ||
      !Number.isFinite(Date.parse(observed.observed_at)) ||
      Date.parse(observed.observed_at) > Date.now() + 5000 ||
      Date.now() - Date.parse(observed.observed_at) > 120_000
    )
      throw new Error("Exact browser account, URL or session changed.");
    for (const pin of c.answers) {
      const matches = answers.filter((a) => a.id === pin.answer_id);
      const a = matches[0];
      if (
        matches.length !== 1 ||
        !a ||
        a.application_id !== s.application_id ||
        a.profile_id !== s.profile_id ||
        a.job_id !== c.job_id ||
        a.revision !== pin.revision ||
        a.canonical_field !== pin.canonical_field ||
        !["REVIEWED", "PROMOTED"].includes(a.status) ||
        !["APPLICATIONS", "ANY"].includes(a.reuse_permission) ||
        !a.answer?.trim()
      )
        throw new Error(
          "Selected answer is not currently approved for this application.",
        );
    }
    if (c.destination_binding_id) {
      const state = await client.getEmployerHandoffState(s.application_id);
      const b = state.bindings.find((b) => b.id === c.destination_binding_id);
      if (
        state.application_id !== s.application_id ||
        !b ||
        b.status !== "ACTIVE" ||
        b.revision !== c.destination_binding_revision ||
        b.context.application_id !== c.application_id ||
        b.context.profile_id !== c.profile_id ||
        b.context.workflow_id !== c.workflow_id ||
        b.context.job_id !== c.job_id ||
        b.context.document_version_id !== c.document_version_id ||
        b.context.document_sha256 !== c.document_sha256 ||
        b.context.source_fingerprint !== c.source_fingerprint ||
        b.run_id !== c.run_id ||
        b.browser_session_id !== c.browser_session_id ||
        b.destination_origin !== c.origin ||
        b.destination_url_fingerprint !== c.current_url_fingerprint ||
        b.account_context_fingerprint !== c.account_context_fingerprint ||
        b.browser_context_id !== c.browser_context_id
      )
        throw new Error("Reviewed employer binding changed.");
    } else if (observed.private_context)
      throw new Error(
        "Private destination needs an existing approved binding.",
      );
    return { context: c, workflow: w };
  }
  async function locked<T>(
    event: IpcMainInvokeEvent,
    s: ApplicationAuthorityReview,
    action: (check: () => void) => Promise<T>,
  ): Promise<T> {
    assertPlanningSender(event);
    if (busy.has(s.application_id) || reviews.has(s.review_id))
      throw new Error("An application authority operation is already open.");
    busy.add(s.application_id);
    const token = { sender: event.sender, scope: s, cancelled: false };
    reviews.set(s.review_id, token);
    const check = () => {
      assertPlanningSender(event);
      if (token.cancelled)
        throw new Error(
          "Authority review was dismissed or the candidate changed.",
        );
    };
    try {
      return await action(check);
    } catch {
      throw new Error(
        "Application authority needs a fresh review. Refresh its state before retrying; an action may already have started. No automatic retry was made.",
      );
    } finally {
      busy.delete(s.application_id);
      reviews.delete(s.review_id);
    }
  }
  async function confirm(
    event: IpcMainInvokeEvent,
    check: () => void,
    message: string,
    detail: string,
    button: string,
  ) {
    check();
    const response = await dialog.showMessageBox(
      BrowserWindow.fromWebContents(event.sender)!,
      {
        type: "question",
        title: "Review this application only",
        message,
        detail,
        buttons: ["Cancel", button],
        defaultId: 0,
        cancelId: 0,
        noLink: true,
      },
    );
    check();
    return response.response === 1;
  }
  function details(
    c: ApplicationAuthorityContext,
    request: ApplicationAuthorizationRequest,
    w: Awaited<ReturnType<typeof workflow>>,
  ) {
    return `Candidate: ${display(w.candidate_display_name)} (${c.profile_id})\nJob: ${display(w.title)} at ${display(w.employer)}\nApplication: ${c.application_id}\nExact origin: ${c.origin}\nBrowser profile: ${display(c.profile_name)} (${c.engine})\nRun: ${c.run_id}\nSession: ${c.browser_session_id}\nURL fingerprint: ${c.current_url_fingerprint}\nAccount fingerprint: ${c.account_context_fingerprint}\nImmutable resume: ${c.document_version_id}\nResume SHA-256: ${c.document_sha256}\nEmployer binding: ${c.destination_binding_id ?? "Saved source job"}${c.destination_binding_revision ? `, revision ${c.destination_binding_revision}` : ""}\n\nPinned approved answer fields:\n${c.answers.map((a) => `${display(a.canonical_field)}: ${a.answer_id}, revision ${a.revision}`).join("\n")}\n\nMaximum ${request.max_steps} steps, ${request.max_navigation_steps} navigation steps, ${request.max_run_seconds} seconds. Expires ${request.expires_at}.\n\nThis grant allows exact reviewed answers, the pinned immutable resume upload and supported non-final Next steps within the selected budgets. Unknown questions, new claims, login, challenges, legal controls, secrets, critically sensitive data, changed URL/account/source/resume/answer/binding and uncertain outcomes require a new review. Final submission is NEVER authorized by this grant and requires separate review. Revocation stops new actions but cannot undo an action already started.`;
  }
  ipcMain.handle(
    "application-authority:cancel-review",
    (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const s = review(input(args, reviewKeys));
      const token = reviews.get(s.review_id);
      if (
        token &&
        token.sender === event.sender &&
        token.scope.application_id === s.application_id &&
        token.scope.profile_id === s.profile_id
      )
        token.cancelled = true;
    },
  );
  ipcMain.handle(
    "application-authority:list",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const s = scope(input(args, scopeKeys));
      const values = await grants(s);
      assertPlanningSender(event);
      return values;
    },
  );
  ipcMain.handle(
    "application-authority:steps",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = input(args, [...scopeKeys, "authorization_id"]),
        s = scope(raw),
        id = stepText(raw.authorization_id, "id");
      const g = (await grants(s)).find((g) => g.id === id);
      if (!g) throw new Error("Unknown application authority.");
      const values = await client.listApplicationAuthoritySteps(
        s.application_id,
        id,
      );
      const contexts = continuationContexts(g);
      if (
        !Array.isArray(values) ||
        new Set(values.map((v) => v.id)).size !== values.length ||
        values.some(
          (v) =>
            v.authorization_id !== id ||
            !Number.isSafeInteger(v.authorization_revision) ||
            v.authorization_revision < 1 ||
            v.authorization_revision > contexts.length ||
            v.context_fingerprint !==
              applicationContextFingerprint(
                contexts[v.authorization_revision - 1]!,
              ) ||
            ![
              "ADMITTED",
              "DISPATCHING",
              "VERIFIED",
              "BLOCKED",
              "UNCERTAIN",
            ].includes(v.state),
        )
      )
        throw new Error("Step receipt scope changed.");
      assertPlanningSender(event);
      return values;
    },
  );
  ipcMain.handle(
    "application-authority:approve-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = input(args, [...reviewKeys, ...previewKeys, ...budgetKeys]);
      const s = review(raw),
        preview = previewInput(raw);
      const data: ApplicationAuthorityApproveInput = {
        ...s,
        ...preview,
        max_steps: integer(raw.max_steps, 1, 100),
        max_navigation_steps: integer(raw.max_navigation_steps, 0, 20),
        max_run_seconds: integer(raw.max_run_seconds, 1, 3600),
        expires_in_minutes: integer(raw.expires_in_minutes, 1, 10080),
      };
      return locked(event, s, async (check) => {
        const before = await current(s, preview);
        const authorization: ApplicationAuthorizationRequest = {
          expected_context_fingerprint: applicationContextFingerprint(
            before.context,
          ),
          expires_at: new Date(
            Date.now() + data.expires_in_minutes * 60_000,
          ).toISOString(),
          max_steps: data.max_steps,
          max_navigation_steps: data.max_navigation_steps,
          max_run_seconds: data.max_run_seconds,
          final_submission: "SEPARATE_REVIEW_REQUIRED",
          confirmation_phrase: "AUTHORIZE THIS APPLICATION",
        };
        if (
          !(await confirm(
            event,
            check,
            `Authorize ${display(before.workflow.title)} at ${display(before.workflow.employer)}?`,
            details(before.context, authorization, before.workflow),
            "Authorize this application",
          ))
        )
          return null;
        const after = await current(s, preview);
        if (
          !same(before, after) ||
          Date.parse(authorization.expires_at) <= Date.now()
        )
          throw new Error("Reviewed context changed.");
        check();
        const result = await client.approveApplicationAuthority(
          s.application_id,
          { ...preview, authorization },
        );
        validateGrant(result, s);
        if (
          result.status !== "ACTIVE" ||
          result.revision !== 1 ||
          !same(result.context, before.context) ||
          !same(
            { ...result.request, expires_at: authorization.expires_at },
            authorization,
          ) ||
          Date.parse(result.request.expires_at) !==
            Date.parse(authorization.expires_at)
        )
          throw new Error("Grant outcome needs review.");
        check();
        return result;
      });
    },
  );
  for (const operation of ["run", "revoke"] as const)
    ipcMain.handle(
      `application-authority:${operation}-reviewed`,
      async (event, ...args: unknown[]) => {
        assertPlanningSender(event);
        const raw = input(args, [
          ...reviewKeys,
          "authorization_id",
          "expected_revision",
        ]);
        const s: ApplicationAuthorityCommandInput = {
          ...review(raw),
          authorization_id: stepText(raw.authorization_id, "id"),
          expected_revision: integer(
            raw.expected_revision,
            1,
            Number.MAX_SAFE_INTEGER,
          ),
        };
        return locked(event, s, async (check) => {
          const g = (await grants(s)).find((g) => g.id === s.authorization_id);
          if (!g || g.revision !== s.expected_revision || g.status !== "ACTIVE")
            throw new Error("Authority changed.");
          const w = await workflow(s),
            c = continuationContexts(g).at(-1)!;
          const request = {
            run_id: c.run_id,
            answer_ids: c.answers.map((a) => a.answer_id),
            destination_binding_id: c.destination_binding_id,
            destination_binding_revision: c.destination_binding_revision,
          };
          if (
            operation === "run" &&
            (Date.parse(g.request.expires_at) <= Date.now() ||
              !same((await current(s, request)).context, c))
          )
            throw new Error("Authority no longer current.");
          if (
            !(await confirm(
              event,
              check,
              `${operation === "run" ? "Run" : "Revoke"} authority for ${display(w.title)} at ${display(w.employer)}?`,
              details(g.context, g.request, w) +
                `\n\nRuntime revision: ${g.revision}. Verified Next continuations: ${g.continuations?.length ?? 0}. Original approval above is unchanged.`,
              operation === "run" ? "Run reviewed answers" : "Revoke authority",
            ))
          )
            return null;
          if (!same(w, await workflow(s)))
            throw new Error("Selected candidate changed.");
          const fresh = (await grants(s)).find((v) => v.id === g.id);
          if (!same(fresh, g))
            throw new Error("Authority changed during review.");
          if (
            operation === "run" &&
            (Date.parse(g.request.expires_at) <= Date.now() ||
              !same((await current(s, request)).context, c))
          )
            throw new Error("Current application changed.");
          check();
          if (operation === "revoke") {
            const result = await client.revokeApplicationAuthority(
              s.application_id,
              g.id,
              g.revision,
            );
            validateGrant(result, s);
            if (
              result.id !== g.id ||
              result.revision !== g.revision + 1 ||
              result.status !== "REVOKED" ||
              !same(result.context, g.context) ||
              !same(result.continuations ?? [], g.continuations ?? []) ||
              !same(result.request, g.request) ||
              result.issued_at !== g.issued_at
            )
              throw new Error("Revocation outcome needs review.");
            check();
            return result;
          }
          const result = await client.runApplicationAuthority(
            s.application_id,
            g.id,
            g.revision,
          );
          record(result, [
            "authorization_id",
            "verified_steps",
            "status",
            "reason",
            "last_receipt_id",
            "submitted",
          ]);
          if (
            result.authorization_id !== g.id ||
            result.submitted !== false ||
            ![
              "REVIEW_REQUIRED",
              "BLOCKED",
              "UNCERTAIN",
              "BUDGET_REACHED",
            ].includes(result.status) ||
            typeof result.reason !== "string" ||
            !result.reason
          )
            throw new Error("Run result needs review.");
          integer(result.verified_steps, 0, g.request.max_steps);
          check();
          return result;
        });
      },
    );
}
