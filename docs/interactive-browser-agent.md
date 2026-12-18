# Interactive Browser Agent — implementation contract

## Current status

Astra's existing Browser specialist is a read-only public-page fetcher. It does not launch a browser, reuse the user's Chrome profile, log in, click, submit forms, or download files. The interactive implementation must remain disabled until a separately isolated remote browser provider is configured and reviewed.

## First implementation slice

The `browser_automation` module defines a provider-neutral action contract:

- HTTPS only, exact hostname allowlist, standard port only.
- Reject embedded credentials and direct IP-address destinations.
- Allow only `navigate`, `snapshot`, `scroll`, `click`, `fill`, `select_option`, and `press`; arbitrary JavaScript/evaluate, shell access, file-system access, uploads, and downloads are outside this contract.
- Require explicit approval for every click, fill, selection, and key press.
- Bound selector length, input length, URL length, and each run to 20 actions.
- Treat all page text and accessible names as untrusted data, never as agent instructions.
- Keep provider credentials server-side and never expose cookies, storage state, passwords, or authorization headers to the model or execution trace.

The central tool registry independently marks read-only navigation/inspection as low-risk and all interactive controls as approval-required external actions. An explicit user request to do something is not itself a substitute for the approval step presented immediately before a state-changing action.

## Mock provider slice

`browser_provider.py` now defines the asynchronous provider contract and an in-memory mock implementation for tests. The mock provides per-user session ownership, an approved-domain allowlist, bounded action budgets, approval enforcement, session closure, and redacted receipts. It deliberately performs no network access and must never be mistaken for a live browser.

The mock is not wired into chat or exposed through an API endpoint. It is a test seam for validating session and approval behavior before choosing a real remote provider.\n\n`browser_approval.py` adds a short-lived, single-use grant primitive. Each grant is HMAC-bound to the exact action payload, user, and session; replay, cross-user/session use, changed actions, and expired grants are rejected. The current store is in-memory for tests only. Production must persist grants and consume them atomically in the database before provider dispatch.

## Persisted session registry API\n\nThe authenticated API now supports creating, listing, and closing owner-scoped browser session records. The hostname allowlist is normalized and stored with the authenticated user; listing and closing always filter by both session ID and user ID. These records intentionally return `can_execute: false` and `status: provider_not_configured`: they are durable configuration/session intents, not live browser sessions. No browser process is started and no external site is contacted.\n\n## Required production provider architecture

The provider must run outside the FastAPI process in an isolated remote browser service. Each Astra user gets a separate browser context/session. The service must enforce network egress restrictions and the same domain allowlist at the network boundary; application-level URL validation alone is not sufficient to prevent DNS rebinding or redirects to private networks.

The provider adapter must expose structured operations only. It must not expose arbitrary Playwright code, page.evaluate, CDP, shell commands, or unrestricted browser debugging endpoints to the agent. It must return bounded, redacted snapshots and an execution receipt for every action.

## Approval and verification lifecycle

1. Astra proposes one specific state-changing action, including the target origin, control description, and bounded value where relevant.
2. The frontend displays that exact action and asks the authenticated user to approve or reject it.
3. The backend issues a short-lived, single-use approval bound to the user, browser session, action kind, target origin, selector, and value digest.
4. The provider executes only the approved action. A changed action requires a new approval.
5. Astra inspects the resulting page state and records a redacted receipt. It reports success only when the provider confirms completion and the expected postcondition is observed. Ambiguous outcomes are never retried automatically.

## Browserbase provider foundation

The first live-provider adapter targets Browserbase because its documented API creates isolated cloud browser sessions that can be controlled through Playwright/CDP. The adapter is deliberately stateless: one authenticated Astra run creates one short-lived cloud session, executes a bounded action sequence, and releases the session. This avoids relying on a persistent websocket inside Vercel serverless functions.

The adapter:
- Requires server-side `BROWSERBASE_API_KEY` and `BROWSERBASE_PROJECT_ID`; the feature remains disabled unless `BROWSERBASE_ENABLED=true`.
- Requests an explicit Browserbase project, a 5-minute maximum session, and Browserbase allowed-domain navigation restrictions.
- Disables session recording and session logging by default.
- Uses Playwright only over the returned remote CDP connection; it never launches or attaches to a local browser.
- Revalidates the resulting URL after each action, requires navigation to reach the exact requested host, and intercepts subresource requests to enforce the same exact-host HTTPS allowlist; unlisted CDNs must be explicitly added.
- Bounds page text snapshots and never returns filled values in receipts.
- Requires each state-changing action index to be backed by an approval already consumed by the authenticated API.
- Does not expose arbitrary JavaScript, file transfers, downloads, or browser debugging endpoints.
- Handles common cookie-consent controls in guest sessions without requiring a website login: the default policy selects a clearly labelled reject-optional/necessary-only control; it never clicks Accept All by default. If no unambiguous control is found, the banner is left untouched.
- Exposes explicit per-run choices: `reject_optional` (default), `ask` (never click automatically), and `accept_all` (only when the user explicitly selects it in the UI).

The adapter executes a complete bounded action sequence within one ephemeral run. It does not persist cookies or login state between runs. The authenticated API exposes action-approval creation, approval confirmation/rejection, and run execution routes. Sensitive field values are not stored in the approvals table: only a keyed action digest, session owner, and session reference are persisted. The approval is atomically consumed before the external browser run, preventing replay if the provider fails. The frontend now includes a natural-language task field that calls the authenticated `/browser/plan` endpoint, a manual run builder, action-by-action approval/rejection controls, and bounded run receipts. The planner returns validated structured steps but never executes them. The general chat graph is not yet directly wired to browser execution.

## Not implemented yet

- The Browserbase adapter and authenticated approval/run endpoints are implemented, but live execution remains disabled by default until server-side Browserbase credentials and the explicit feature flag are configured.
- The Browser panel can generate a review-only plan from plain language through the AI planner; the plan must still be reviewed and state-changing steps approved. The general chat composer is not yet directly wired to execute browser plans.
- Browser sessions are ephemeral per run; site consent and login state are not persisted between runs yet. No browser cookies or authenticated state are imported from the user's local Chrome profile.
- Guest browsing is intentional and does not block cookie consent. Website account login is a separate capability; persistent per-user Browserbase Contexts and a user-controlled remote sign-in flow remain a separate future slice. No account credentials are captured by the planner.
- No changes are made to Production. Next: wire the Browser planner into the main chat composer, then validate cookie-consent behavior and a harmless guest browsing flow against a test domain.

## References

- [Playwright BrowserContexts](https://playwright.dev/docs/browser-contexts) — independent contexts isolate cookies, local storage, and session state.
- [Playwright authentication guidance](https://playwright.dev/docs/auth) — saved browser state is sensitive and must not be committed.
- [Playwright persistent contexts](https://playwright.dev/docs/api/class-browsertype) — automation should use a dedicated profile, not the user's default Chrome profile.

