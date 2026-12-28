# Changelog

All notable changes to Kure Monitor are documented in this file.

The format is loosely based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.6.5] - 2026-12-28

Headline changes:
- **API Access Tokens (`KAN-120`)**: Added GitLab-style personal/automation API tokens (`kure_...`) managed by Admins under **Settings → API Tokens** (`GET/POST/DELETE /api/admin/tokens`). Supports scoped `read` or `write` permissions, optional expiration dates (or no expiration), SHA-256 hashed storage, one-time plaintext reveal on creation, instant revocation, and authentication via `Authorization: Bearer kure_...` or `X-API-Key: kure_...`.

## [2.6.4] - 2026-12-17

Headline changes:
- **Official Terraform Provider (`igor-koricanac/kure-monitor`)**: Published on the [HashiCorp Terraform Registry](https://registry.terraform.io/providers/igor-koricanac/kure-monitor/latest/docs) for declarative RBAC management (`kure_monitor_team`, `kure_monitor_team_membership` by email/username without `data` blocks, and `kure_monitor_user`).
- **Admin User Provisioning & Forced Password Change**: Added `POST /api/admin/users`, `GET /api/admin/users/{user_id}`, `Authorization: Bearer <token>` support for admin APIs, mandatory `email` on local account setup/invitations, **Username or Email** login, and `must_change_password` enforcement with a dedicated first-login password-change screen (`POST /api/auth/change-password`).
- **Full Helm Chart UI Parity & Secret/ConfigMap References**: All Admin UI settings (LLM providers, custom AI instructions, Slack/MS Teams notifications, suppressions, teams, advice detectors, mirror pod TTL, Keycloak SSO) can now be configured via `helm/values.yaml` with idempotent startup bootstrapping. Sensitive fields (`apiKey`, `proxyUrl`, `webhookUrl`, `botToken`, `signingSecret`, `appPassword`, `keycloak.*`, `postgresql.existingSecret`, `security.existingSecret`, `auth.existingSecret`) accept either plain text or `valueFrom.secretKeyRef` / `valueFrom.configMapKeyRef`. Added `backend.podAnnotations` (for HashiCorp Vault Agent Injector), `backend.extraEnv`, and `backend.extraEnvFrom`.
- **Corporate Proxy, TLS & GitHub Copilot Token Exchange**: Forwarded `proxy_url`, `tls_verify`, and `reasoning_effort` across both LLM test endpoints and all provider implementations. Added per-provider `tls_verify` toggle + custom CA bundle support (`LLM_CA_BUNDLE` / `SSL_CERT_FILE`), and implemented GitHub Copilot token exchange (`https://api.github.com/copilot_internal/v2/token` → `api.githubcopilot.com`).
- **Dynamic Per-Namespace Diagram Workloads**: Added `GET /api/diagram/workloads/{namespace}` so the Diagram workload-kind dropdown only displays kinds actually present in the selected namespace, and prioritized `kure-system` as the default first namespace.

## [2.6.3] - 2026-11-23

Headline changes:
- **Multi-Replica Backend HA Support (`backend.replicaCount: 2+`)**: Enabled safe horizontal scaling of the backend API without external dependencies using PostgreSQL `LISTEN/NOTIFY` for cross-replica WebSocket fanout and LLM config reload sync (with per-pod `instance_id` deduplication), plus PostgreSQL advisory-lock guarding for background cleanup tasks.
- **Admin-Only Audit Log & Real-Time Streaming**: Added comprehensive mutation auditing across Pods, Mirror Pods, AI/LLM configs, Security Scanner, Exclusions, AI Advice, Notifications, SSO, Auth, Users, and Teams. Events are persisted in PostgreSQL (`audit_logs` with `JSONB` details and configurable retention via Admin UI or Helm `auditLog.retentionDays`), emitted as structured JSON to `stdout` (`kure.audit`), and streamed live to `admin` WebSocket sessions. Includes an Admin-only **Audit Log** tab with search, action filtering, expandable JSON details, and CSV/JSON export. All secrets, API keys, passwords, and proxy credentials are automatically redacted.
- **LLM Reasoning Effort & HTTP/HTTPS Proxy Support**: Added optional `reasoning_effort` (`low`, `medium`, `high`, or model default) and optional `proxy_url` (supporting embedded credentials for air-gapped/corporate proxy environments) in **Admin Panel → AI Configuration**.
- **Topology Diagram Redesign & Navigation**: Upgraded Diagram resource cards with clean left color accents, icon badges, and live status dots; defaulted to Horizontal (`LR`) layout with orthogonal `smoothstep` edges; added **Find node...** jump-to-node search, **Core Only / All Resources** filter, interactive **MiniMap**, smart auto-collapse for busy namespaces, and friendly 404/403 error messages.

## [2.6.2] - 2026-11-19

Headline changes:
- **Fast `/api/pods/failed` Query on Large Clusters**: Rewrote `get_pod_failures()` to push the active status filter (`status IN ('new', 'investigating')`) inside the `DISTINCT ON (pod_name, namespace)` subquery and moved the `pod_failure_logs` `EXISTS` check to the outer query. Added composite (`idx_pod_failures_pod_ns_created`) and partial (`idx_pod_failures_active_status`) PostgreSQL indexes so dashboard loads scan only active failing pods instead of full historical tables, eliminating 60s `asyncpg` timeouts (`500` errors) on large clusters.
- **Node-Scoped DaemonSet Agent & Deduplication**: Injected `NODE_NAME` via the Kubernetes Downward API (`spec.nodeName`) into `kure-agent` so each DaemonSet pod only monitors workloads scheduled on its own node (plus unscheduled `Pending` pods), eliminating N× duplicate reporting across multi-node clusters. Added a PostgreSQL transaction-scoped advisory lock (`pg_advisory_xact_lock`) in `save_pod_failure()` to prevent concurrent duplicate inserts.
- **Automatic Resolved Pod Cleanup**: Added a lightweight background task in the backend (`prune_resolved_pod_failures`) that deletes `resolved` rows older than 24 hours on startup and every hour to prevent unbounded `pod_failures` table growth.
- **Improved Error Logging**: Updated `/api/pods/failed` error logging to include exception class names and stack traces so `asyncio.TimeoutError` and similar errors are never logged as blank strings.

## [2.6.1] - 2026-11-05

Headline changes:
- **Multi-Tenant Namespace Isolation Across All Tabs (KAN-102, KAN-103, KAN-104, KAN-106)**: Hardened backend API authorization and real-time WebSocket event filtering for team-scoped users across Pod Monitoring, Security Scanner, AI Advice, and Topology Diagram tabs.
  - **Pod Monitoring (KAN-102)**: Enforced namespace permission checks on pod detail, manifest, node detail, live log streaming, and AI troubleshooting endpoints. Scoped WebSocket broadcasts (`pod_failure`, `pod_update`, `pod_resolved`, `solution_generated`) so restricted users only receive events for their allowed namespaces.
  - **Security Scanner (KAN-103)**: Enforced finding-level namespace access checks on manifest retrieval, AI fix generation, dismissal, and restoration endpoints, plus client-side WebSocket event filtering.
  - **AI Advice (KAN-104)**: Enforced finding-level namespace access checks on detail, AI explain, dismissal, and restoration endpoints. Scoped `advice_scan_status` WebSocket broadcasts by scan namespace and filtered real-time `advice_finding` and `advice_finding_deleted` events in the UI.
  - **Topology Diagram (KAN-106)**: Enforced namespace access checks on direct workload and manifest API endpoints (`GET /api/diagram/workloads/{ns}/{kind}`, `workload/{ns}/{kind}/{name}`, `manifest/{ns}/{kind}/{name}`) and RBAC role endpoints (`GET /api/diagram/roles`, `role/{namespace}/{name}`). Restricted cluster-wide `ClusterRole` inspection (`GET /api/diagram/clusterrole/{name}`) for namespace-scoped users.
- **Searchable Namespace Dropdown in Security Scanner (KAN-106)**: Replaced the plain-text namespace filter input in the Security Scan tab with a searchable multi-select dropdown showing all accessible namespaces with `Select All` and `Clear All` controls.
- **Simplified Pod Lifecycle & Retention Removal (KAN-102, KAN-103)**: Removed legacy pod failure history, ignored-pod states, mirror-pod TTL settings, and data retention background jobs to keep pod monitoring focused on active real-time cluster state.

## [2.6.0] - 2026-10-15

Headline changes:
- **Teams & Granular Multi-Tenant RBAC (KAN-93)**: Multi-tenant team access control. Cluster admins can create teams, scope member access to specific namespaces (with live cluster namespace discovery) or all namespaces, assign allowed dashboard tabs (`pod_monitoring`, `security_scanner`, `diagram`, `ai_advice`), and set `read` vs `write` operational permissions.
- **Pod Monitoring Views: Failing Pods & Live Pods (KAN-94)**: Split Pod Monitoring into dedicated "Failing pods" and "Live Pods" views. The Live Pods view inventories all cluster pods in real time (Ready count, Status, Restarts, Age, Node) with namespace filtering.
- **Interactive Live Log Streaming (KAN-94)**: Added interactive live log streaming with Play/Pause controls. Users can stream real-time logs via Server-Sent Events (SSE) directly from either failing pods or healthy live pods, switch containers seamlessly, and download logs for offline analysis.
- **Keycloak Enterprise SSO (KAN-96)**: OpenID Connect (OIDC) single sign-on support configured via Helm chart values or dynamically via the Admin UI. Includes optional group-based access gating (`allowed_groups`), automatic admin role/group mapping (`admin_role`, `admin_group`), and secure `clientSecret` injection via existing Kubernetes Secrets (`existingSecret`, `existingSecretKey`).

## [2.5.0] - 2026-09-09

Headline changes:
- **Multi-LLM Provider Profiles**: Register multiple AI providers simultaneously (Ollama, OpenAI, Anthropic, Gemini, GitHub Copilot, custom endpoints). Set a default with automatic failover — if the primary provider fails, Kure tries the next active provider before falling back to rule-based analysis. Engineers can also pick a specific model per-triage from a dropdown in Pod Details.
- **Custom LLM Instructions**: Cluster admins can write a Markdown instruction document (up to 10KB) that gets prepended to every AI prompt. Write directly in the Admin Panel, or import/export `.md` files. Use it to document service mesh conventions, require Helm values.yaml diffs instead of raw kubectl, or point the model at internal runbooks.
- **GitHub Copilot / Models Provider**: Added `copilot` as a first-class provider type for GitHub Models inference.
- **Encryption Key Preservation**: The Helm chart now uses `lookup` to preserve the existing Fernet encryption key Secret across `helm upgrade`, preventing `InvalidToken` errors that previously invalidated all stored API tokens on every upgrade.
- **Website Redesign**: Complete landing page rebuild, contact page, three new guides (Air-Gapped Ollama, Cascading Failures Playbook, K8s AI Debugging), new comparison pages, legal pages, and updated interactive demo components.
- **Dashboard UI Refresh**: Consistent dark mode across all components, multi-LLM management panel, per-finding model attribution in AI Advice, and model selector dropdown in TroubleshootSection.

## [2.4.5] - 2026-08-04

Headline changes:
- **Grafana App Integration**: Kure Monitor now ships with a dedicated Grafana App plugin! Bring the proactive AI troubleshooting chat, failure feed, and AI Advice directly into your existing observability dashboards.
- **Custom Domain & SEO Expansion**: Migrated all official documentation, Helm charts, and plugin metadata to the new custom domain (`https://kuremonitor.com`). Created deep-dive error troubleshooting guides (CrashLoopBackOff, OOMKilled, ImagePullBackOff) to help users debug faster.
- **Documentation Overhaul**: Introduced an "Integrations" section and cleaned up legacy markdown files to keep the Astro Starlight site clean and focused on our four core pillars: AI Advice, Security Scanner, Diagram, and Pod Monitoring.

## [2.4.4] - 2026-07-28

Headline changes:
- **Slack ChatOps**: Full ChatOps parity for Slack. You can now reply directly to AI solutions in Slack threads to converse with Kure Monitor. We also introduced "Resolved" notifications that update the original thread with a green status when a pod recovers.
- **Microsoft Teams Interactive Mode**: Fully documented and exposed the Interactive mode for Microsoft Teams, allowing users to click a "Troubleshoot" button right from their Teams alerts to generate AI solutions in-channel.
- **Bug Fixes**: Fixed a race condition where multiple agents would trigger duplicate resolution notifications simultaneously. Unified Slack's Interactive and Events API endpoints.

## [2.4.3] - 2026-07-23

Headline changes:
- **Local AI Auto-Discovery**: Kure Monitor now automatically scans your Kubernetes cluster for local LLM services (Ollama, vLLM, LocalAI, etc.) and pre-fills your configuration with a single click.
- **Flexible Custom Provider**: Replaced rigid dropdowns for Ollama, Groq, and OpenAI with a powerful, unified "Custom" provider. It supports any OpenAI-compatible API and allows free-text typing for arbitrary model images (e.g., `llama-3.3-70b-versatile`, `qwen2.5:0.5b`).
- **UI & Branding**: Replaced default frontend icons with the official Kure Monitor logo across the dashboard, login screens, and the documentation website. Enforced a mandatory light theme for improved readability.
- **Infrastructure & Maintenance**: Upgraded the test environment to NodeJS v24, updated helmrelease pipelines, updated secrets, performed a repository migration, and removed strict egress NetworkPolicies from the Helm chart to ensure frictionless communication with local AI services on any port.

## [2.4.2] - 2026-05-21

Headline change: **AI Advice now ships 38 detectors** (up from 23). Sixteen
new detectors landed across resource hygiene, scheduling/availability,
networking, lifecycle, and storage. One detector
(`referenced-config-missing`) was removed because it false-positived on
every Secret reference — by design the backend has no Secret-read RBAC,
so it could never confirm a Secret existed. Genuinely missing
ConfigMap/Secret references are already reported by the pod-watcher as
`CreateContainerConfigError` with better evidence and timing.

The AI Advice panel also replaces the "Show dismissed" checkbox with
**Active / Ignored tabs**, matching the Pod Monitoring tab's UX.

No breaking changes. No RBAC updates. No schema migrations. Drop-in upgrade.

### Added

- **Sixteen new AI Advice detectors:**
  - **Resource hygiene** — `missing-requests-limits`,
    `requests-equal-limits-burstable`, `cpu-limit-throttling-risk`,
    `oom-prone-memory-headroom`
  - **Scheduling / availability** — `missing-pod-anti-affinity-replicas`,
    `missing-topology-spread-constraints`,
    `single-replica-behind-service`, `missing-priority-class`
  - **Networking** — `service-target-port-mismatch`,
    `ingress-host-collision`, `networkpolicy-selects-nothing`
  - **Lifecycle** — `prestop-missing-short-grace`,
    `job-restart-policy-mismatch`, `image-pull-always-with-mutable-tag`
  - **Storage** — `pvc-no-storage-class`, `rwo-pvc-multi-replica`

  All sixteen are Layer 1 (manifest-only) detectors and work on any
  Kubernetes cluster without extra components. They show up in the
  Admin → AI Advice detector toggle list and can be disabled
  individually per detector id.

- **Active / Ignored tabs in the AI Advice panel** (`AdvicePanel.js`).
  Replaces the "Show dismissed" checkbox. Each tab has a live count;
  dismiss/restore is optimistic; WebSocket upserts route to the right
  tab; the export button only exports the currently visible tab. The
  backend ignore APIs (`DELETE /advice/findings/{id}`,
  `PUT /advice/findings/{id}/restore`,
  `?include_dismissed` / `?dismissed_only`) already existed — this
  release exposes them in the UI.

### Changed

- **Net detector count: 23 → 38** (one removed, sixteen added).
- **Image tags** for `agent`, `security-scanner`, `backend`, and
  `frontend` move from `2.4.1` to `2.4.2`. Helm values default to the
  matching chart version.

### Fixed

- **`referenced-config-missing` detector removed.** Deleted
  `backend/services/advice/detectors/referenced_config_missing.py` and
  its tests; the entry was removed from `ALL_DETECTORS`. The detector
  flagged every Secret reference as "missing" because the topology
  service can never list Secrets (the backend ServiceAccount has no
  Secret-read RBAC, by design). The pod-watcher already surfaces
  genuinely missing ConfigMap/Secret references as
  `CreateContainerConfigError` with the missing object's name and the
  exact container that needs it.

### Removed

- `referenced-config-missing` detector and its tests.

### Notes

- **No breaking changes**, no RBAC changes, no schema migration.
  `helm upgrade` is sufficient. If you had explicitly disabled
  `referenced-config-missing` via the detector toggle map, the stored
  key becomes a no-op and can be cleaned up but does not need to be.
- **Helm only.** Raw `k8s/` manifests, where they still exist in-tree,
  use placeholder image strings (`BACKEND_IMAGE`, etc.) rather than
  pinned tags, so no `k8s/` edits were required for the version bump.

## [2.4.1] - 2026-05-20

Headline feature: **optional feature toggles**. The four dashboard features
(Pod Monitoring, Security Scan, Diagram, AI Advice) can now be enabled or
disabled individually via Helm values. All four default to `true`, so existing
deployments behave identically. Disabling a feature hides its dashboard tab
and, where applicable, skips deploying any workloads, RBAC, and
NetworkPolicies dedicated to it.

No breaking changes. No RBAC updates. No schema migrations. Drop-in upgrade.

### Added

- **`features.*` Helm values** in `helm/values.yaml` (and matching schema
  entry in `helm/values.schema.json`):

  ```yaml
  features:
    podMonitoring: true   # kure-agent DaemonSet + its RBAC/NetworkPolicy + Pod Monitoring tab
    securityScan: true    # kure-security-scanner Deployment + its RBAC/NetworkPolicy + Security Scan tab
    diagram: true         # Diagram tab (topology view; backend keeps the API)
    aiAdvice: true        # Advice tab (AI advisor; backend keeps the API)
  ```

- **Chart templates gated on the matching flag.**
  - `helm/templates/agent-daemonset.yaml` wrapped in
    `{{- if .Values.features.podMonitoring }}`.
  - `helm/templates/security-scanner-deployment.yaml` wrapped in
    `{{- if .Values.features.securityScan }}`.
  - `helm/templates/rbac.yaml` gates the agent and security-scanner
    ServiceAccounts / ClusterRoles / ClusterRoleBindings behind their
    respective feature flags.
  - `helm/templates/network-policies.yaml` gates the agent and
    security-scanner NetworkPolicies behind their flags, as well as the
    backend ingress rules that exist only to admit traffic from those
    workloads.

- **Backend `/api/config` reports the feature set.** The endpoint now
  returns a `features` dict (`podMonitoring`, `securityScan`, `diagram`,
  `aiAdvice`) so the dashboard can render the correct set of tabs without
  a separate round-trip. Backed by four new `FEATURE_*` settings in
  `backend/core/config.py` (all default `true`); the
  `backend-deployment.yaml` template wires the matching env vars through
  from `.Values.features.*`.

- **Frontend hides disabled tabs.** `Dashboard.js` reads the `features`
  dict from `/api/config` on load and skips rendering any tab whose flag
  is `false`. If the currently selected tab is disabled, it falls back to
  the first enabled tab.

### Notes

- **No breaking changes.** No RBAC updates, no schema migration, no Helm
  values rename. `helm upgrade` is sufficient. Installations that don't
  override `features.*` are bit-identical (apart from the new
  `FEATURE_*` env vars on the backend pod) to a 2.4.0 install.
- **Image tags** for `agent`, `security-scanner`, `backend`, and
  `frontend` move from `2.4.0` to `2.4.1`. Helm values default to the
  matching chart version.
- **Helm only.** The raw `k8s/` manifests were removed in 2.4.0; this
  release continues to ship via Helm exclusively.

## [2.4.0] - 2026-05-13

Headline feature: **AI Advice** — a new dashboard tab that proactively detects
architectural mismatches across two layers. 23 detectors ship out of the box
covering scaling, reliability, networking, data, config, capacity, scheduling,
supply-chain, and startup categories. Scans are LLM-cost-optimised: findings
are persisted with `explanation: null` and the LLM is only called when a user
expands a card (then the explanation is cached, so re-expand never re-calls).

This release also renames the PostgreSQL resources with the `kure-monitor-`
prefix, consolidates the three-role system (`admin`/`write`/`read`) down to
two (`admin`/`member`) via an idempotent migration, and tightens the agent's
WebSocket auth and reconnect behaviour. No API-level breaking changes.

### Added

- **AI Advice tab.** A new "Advice" tab in the dashboard, scoped per
  namespace (and optionally per workload / pod). Selecting a namespace
  auto-runs a scan; narrowing to a workload requires an explicit
  **Run scan** click.
- **23 detectors out of the box** — 7 original + 16 added in this release —
  across categories: scaling, reliability, networking, data, config,
  capacity, scheduling, supply-chain, startup.
- **Layer-1 detectors (20 of 23)** work without any extra infrastructure;
  they read manifests already available via the backend's existing K8s
  permissions.
- **Layer-2 detectors (3-4 of 23)** require Cilium Hubble
  (e.g. `fan-out-pattern`, `websocket-on-deployment`, `all-to-all-replicas`,
  `ephemeral-processes`). The Hubble client is currently a stub; the panel
  shows a **Needs Hubble** badge on those detectors and a coverage banner
  when Hubble is unavailable.
- **Detector Settings admin modal.** Enable/disable any detector, grouped
  by category, with search and bulk **Enable all** / **Disable all** /
  **Reset to defaults**. Hubble-gated detectors are visually marked and
  their toggles disable when Hubble is unavailable.
- **Findings export** to JSON or CSV.
- **Lazy rendering** on the findings list: first 5 cards render initially,
  `IntersectionObserver` loads 5 more as you scroll, with a **Load more**
  link as a fallback.
- New example manifests under `examples/`: `ai-advice-demo.yaml` (one
  Deployment that trips 4 detectors in a single scan), regenerated
  `security-scan-tests.yaml` covering 10 distinct security rules, plus
  `test-insecure-pod.yaml` / `test-recovery.yaml`.
- New top-level docs: `docs/AI-ADVICE.md` and `docs/AI-ADVICE-LAYER2.md`
  (Hubble deep-dive). New website release-notes page
  `website/src/content/docs/release-notes/2-4-0.md`.

### Changed

- **LLM cost optimisation for AI Advice.** Scans run only the detectors and
  persist findings with `explanation: null`. Cards collapse by default;
  expanding a card lazily calls
  `POST /api/advice/findings/{id}/explain`, which generates the explanation
  and caches it on the finding. The call is idempotent — re-expanding never
  re-invokes the LLM.
- **Anti-invention prompt constraints** on the AI Advice explainer: the
  prompt forbids inventing replica counts, image names, container names,
  ports, or labels that are not present in the finding's `evidence` dict.
- **PostgreSQL resources renamed** with the `kure-monitor-` prefix:
  StatefulSet, Service, Secret, and ConfigMap now use
  e.g. `kure-monitor-postgresql`. `helm upgrade` handles the rename; the
  old PVC is orphaned (rebuild-empty migration plan — no data carries over).
- **Role consolidation.** The three-role system (`admin`/`write`/`read`)
  is collapsed to two (`admin`/`member`). The DB migration is idempotent;
  existing `read`/`write` users are auto-mapped to `member` on first boot.
  No manual action required.
- **Login rate limiting is now DB-backed** (`login_attempts` table) instead
  of an in-memory dict, so all backend replicas share state.
- **Service-token rotation paths cleaned up.** The `SERVICE_TOKEN` env var
  is the source of truth and overwrites the DB row on boot if the two
  differ.
- **Agent WebSocket auth defaults to the `X-Service-Token` header**
  instead of `?token=` query param, so the secret never lands in proxy or
  access logs. Falls back to query-param with
  `AGENT_AUTH_VIA_HEADER=false` / `SCANNER_AUTH_VIA_HEADER=false` for
  compatibility with older backend builds.
- **Agent WebSocket reconnects** now use exponential backoff with jitter.
  Tunable via `AGENT_WS_RECONNECT_MAX_SECONDS` and
  `AGENT_WS_HEARTBEAT_SECONDS` env vars.
- **Defensive cleanup across all four services** (backend, agent,
  security-scanner, frontend): Pydantic v2 migration, `asyncio.to_thread`
  + `asyncio.Lock` + `asyncio.wait_for` timeouts on K8s API calls, shared
  `aiohttp.ClientSession`, async shutdown lifecycle in the scanner.
- **Frontend modal accessibility.** Several modals adopted a shared
  `useModalA11y` hook: `role=dialog`, `aria-modal`, focus trap, Escape to
  close, backdrop click to close.
- **Tab order.** AI Advice slots into the dashboard nav as
  Monitoring -> Security -> **Advice** -> Diagram -> Admin (Advice and
  Diagram swapped order).
- **Docs / install path.** Installation is **Helm-only** for end-users —
  the website and this CHANGELOG no longer point at raw `k8s/` manifests.
  CI still uses `k8s/` internally; that's expected.

### Operator action

- **Upgrading from 2.3.x:** the PostgreSQL rename means the old
  `kure-postgresql` StatefulSet / Service / Secret / ConfigMap are no
  longer managed by the chart. `helm upgrade` will reconcile to the new
  `kure-monitor-postgresql` names; the old PVC is orphaned and can be
  deleted at your convenience. Data does not carry over — this is the
  accepted "rebuild empty" migration plan.
- **Users with `read` or `write` roles** are auto-mapped to `member` on
  first backend boot. No manual action needed.
- **Hubble is optional.** If you want the Layer-2 Advice detectors to
  produce findings, install Cilium Hubble. Without it those detectors
  stay greyed out with a **Needs Hubble** badge; the other 20 detectors
  work normally.

## [2.3.4] - 2026-05-10

This release refreshes the LLM-provider experience: the **default provider for
new installs switches from Ollama to Groq**, and the **model catalogs for all
six providers are bumped to current (May 2026) latest models** — both in the
frontend AI Configuration dropdowns and the backend `default_model()` for each
provider. No RBAC changes, no schema migrations, no operator action required.

### Changed

- **Default LLM provider switched from Ollama to Groq.** New installations now
  land on Groq pre-selected in the **Admin Panel → AI Configuration** dropdown.
  Existing installations keep whatever provider is already configured — this
  only affects the initial pre-selection. Implemented in
  `frontend/src/components/LLMSettings.js`.
- **Model lists refreshed across all providers.** Both frontend dropdown
  options and backend `default_model()` (in `backend/llm_providers/`) updated
  to the May 2026 latest models. Backend tests
  (`backend/tests/test_llm_factory.py`,
  `backend/tests/test_copilot_provider.py`) updated to assert the new IDs.

  | Provider | Models (default in **bold**) | Previous |
  |----------|-------------------------------|----------|
  | OpenAI | `gpt-5.5`, **`gpt-5.5-mini`**, `gpt-5.4-mini` | `gpt-5`, `gpt-5-mini`, `gpt-4.1` |
  | Anthropic | `claude-opus-4-7`, **`claude-sonnet-4-6`**, `claude-haiku-4-5` | `claude-opus-4-5`, `claude-sonnet-4-5`, `claude-haiku-4-5` |
  | Google Gemini | `gemini-3.1-pro`, **`gemini-3-flash`**, `gemini-3.1-flash-lite` | `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-2.5-flash-lite` |
  | Groq | `openai/gpt-oss-120b`, **`meta-llama/llama-4-scout-17b-16e-instruct`**, `llama-3.3-70b-versatile`, `openai/gpt-oss-20b` | Maverick, Scout, `llama-3.3-70b-versatile` |
  | Ollama | **`llama4:scout`**, `llama3.3`, `qwen3` | `llama3.3`, `llama3.2`, `qwen2.5` |
  | GitHub Copilot | `openai/gpt-5.5`, **`openai/gpt-5.5-mini`**, `anthropic/claude-sonnet-4-6` | `openai/gpt-5`, `openai/gpt-5-mini`, `anthropic/claude-sonnet-4` |

### Notes

- **No breaking changes.** No RBAC updates, no schema migration, no Helm
  values rename. `helm upgrade` (or rolling the new image tags into raw
  manifests) is sufficient.
- **Existing API keys are preserved.** Provider config stored in the database
  is untouched by this release; only the *defaults shown in the UI* changed.

## [2.3.3] - 2026-05-09

This release extends the **Diagram tab** with **RBAC visualization**: a new
Roles mode that graphs Roles / ClusterRoles together with their bindings,
synthesized Permission nodes, and the Users / Groups / ServiceAccounts they
grant access to. The backend ClusterRole gains read permissions on RBAC
resources; cluster operators must reapply RBAC after the upgrade.

### Added

- **Diagram tab: Roles mode.** New top-level mode in the Diagram tab that
  renders an RBAC-focused graph.
  - **Namespace scope** -- pick a namespace + Role; the graph shows the Role,
    its RoleBindings, the synthesized Permission nodes (one per
    `(apiGroup, resource)` tuple, plus `nonResourceURLs`), and the Subjects
    (`User`, `Group`, `ServiceAccount`) the Role is bound to.
  - **Cluster scope** -- pick a ClusterRole; the graph shows the ClusterRole,
    its ClusterRoleBindings, the synthesized Permission nodes, and the
    Subjects the ClusterRole is bound to.
  - **Click a synthesized node** (Permission, Subject:User, Subject:Group)
    -> a new `RbacSummaryModal` opens with the data already present on the
    node (verbs, resource names, kind, namespace) -- no fetch is performed
    because these nodes have no underlying Kubernetes manifest.
  - **Click a real RBAC node** (Role / ClusterRole / RoleBinding /
    ClusterRoleBinding / ServiceAccount) -> the existing manifest side
    panel opens with the live manifest.
- **Backend RBAC topology endpoints** in
  `backend/api/routes_diagram.py`, all gated by `require_read`:
  - `GET /api/diagram/roles` -- lists Roles (per namespace) and ClusterRoles.
  - `GET /api/diagram/role/{namespace}/{name}` -- per-Role graph.
  - `GET /api/diagram/clusterrole/{name}` -- per-ClusterRole graph.
- **Topology service: RBAC graph builder**
  (`backend/services/topology_service.py`). Builds a deterministic graph
  from `Role` / `ClusterRole` rules and `RoleBinding` /
  `ClusterRoleBinding` subjects:
  - `Permission` nodes synthesized one-per-`(apiGroup, resource)` tuple, with
    verbs and `resourceNames` carried in the node metadata.
  - `Subject:User`, `Subject:Group`, and `Subject:ServiceAccount` nodes
    derived from binding subjects.
  - Edges: Role/ClusterRole -> Permission; Role/ClusterRole -> Binding ->
    Subject.
  - Manifest endpoint accepts `Role`, `ClusterRole`, `RoleBinding`,
    `ClusterRoleBinding`, and `ServiceAccount` (in addition to the existing
    workload kinds); rejects synthesized kinds (`Permission`,
    `Subject:User`, `Subject:Group`) with HTTP 400.
- **Frontend.**
  - New `RbacSummaryModal` component for synthesized Permission / Subject
    nodes (no fetch, renders `node.metadata` directly).
  - New `DiagramTab.test.js` and `RbacSummaryModal.test.js` tests; existing
    `TopologyGraph.test.js` extended for the RBAC node types.
  - New node-type styling in `nodeTypes.js` for `Role`, `ClusterRole`,
    `RoleBinding`, `ClusterRoleBinding`, `Permission`, and `Subject:*`.

### Changed

- **OPERATOR ACTION REQUIRED: backend ClusterRole expanded.** The
  `kure-backend` ServiceAccount now needs read access to RBAC resources to
  power the Roles mode:
  - `rbac.authorization.k8s.io`: `roles`, `clusterroles`, `rolebindings`,
    `clusterrolebindings` (get, list).

  After upgrading, reapply RBAC:

  ```bash
  # Helm
  helm upgrade kure-monitor kure-monitor/kure -n kure-system --version 2.3.3

  # Raw manifests
  kubectl apply -f k8s/rbac.yaml
  ```

  Without this step, the new Roles mode of the Diagram tab will return
  HTTP 403. The rest of the dashboard is unaffected. No data migration is
  needed.

- **Image tags** for `agent`, `security-scanner`, `backend`, and
  `frontend` move from `2.3.2` to `2.3.3`. Helm values default to the
  matching chart version.

- **Agent and security-scanner are unchanged** in this release.

### Notes

- This release does **not** grant the backend access to Secret values --
  the Diagram tab's existing "no read access by design" stance for
  Secrets is preserved. The new RBAC permissions only cover the four
  RBAC resources listed above.

## [2.3.2] - 2026-04-27

This release adds the **Diagram tab** -- an interactive Kubernetes topology
graph with click-to-view-manifest and click-to-focus-a-path. The backend
ClusterRole has been expanded; cluster operators must reapply RBAC after
the upgrade.

### Added

- **Diagram tab.** New top-level dashboard tab that renders an interactive
  Kubernetes topology graph. Two modes:
  - **Per-namespace** -- shows all workloads in a namespace and how they
    connect through services, endpoints, ingresses, HPAs, network
    policies, and volume / `envFrom` references.
  - **Per-workload** -- focuses on a single workload (Deployment,
    StatefulSet, DaemonSet, Job, CronJob) plus its ancestors and
    descendants.
  - **Click a node** -> opens a side panel with the live manifest fetched
    from the cluster. Secret nodes intentionally show a "no read access by
    design" info banner instead of fetching (see Security note below).
  - **Click an edge** -> focus that path. Ancestors and descendants stay
    highlighted, everything else dims. Click the same edge again or the
    background to clear.
  - **Group collapse / expand** by `app.kubernetes.io/name` (or `app`)
    label.
  - Layout via [`reactflow`](https://reactflow.dev/) (`^11.11.4`) and
    [`@dagrejs/dagre`](https://github.com/dagrejs/dagre) (`^3.0.0`).
- **Backend topology service** (`backend/services/topology_service.py`).
  Deterministic graph builder from owner refs, label selectors,
  service -> endpoints, ingress backends, HPA targets, NetworkPolicy
  selectors, and volume / envFrom references. 15s in-memory TTL cache.
  EndpointSlice with Endpoints fallback. 21 new unit tests in
  `backend/tests/test_topology_service.py`.
- **Backend diagram API** (`backend/api/routes_diagram.py`). Four new
  endpoints, all gated by `require_read`:
  - `GET /api/diagram/namespaces`
  - `GET /api/diagram/namespace/{ns}`
  - `GET /api/diagram/workload/{ns}/{kind}/{name}`
  - `GET /api/diagram/manifest/{ns}/{kind}/{name}`
- **New Pydantic models** in `backend/models/models.py`: `DiagramNode`,
  `DiagramEdge`, `DiagramGroup`, `DiagramResponse`.
- **Frontend tests.** Two new tests in `TopologyGraph.test.js` cover the
  edge-focus toggle (click to focus, click again / click background to
  clear). Full frontend suite (173 tests) green.

### Changed

- **`ManifestModal` is now reusable.** Added opt-in props: `title`,
  `subtitle`, `infoMessage`, `loading`. All four are backwards-compatible
  -- existing call sites are unaffected.
- **Frontend Jest config moved into `package.json`.** The standalone
  `jest.config.js` was being ignored by Create React App; the equivalent
  config now lives under the `jest` key in `package.json`. A
  `structuredClone` polyfill was added to `setupTests.js` for the new
  topology tests.

### Notes for operators

- **Reapply RBAC after upgrade.** The backend ClusterRole has been
  expanded so the new topology service can read the resources it graphs.
  New permissions for the `kure-backend` ServiceAccount:
  - `core` (`""`): `namespaces` (list), `services / endpoints /
    configmaps / persistentvolumeclaims` (get, list), `serviceaccounts`
    (get).
  - `apps`: extended from `deployments` to `deployments / replicasets /
    statefulsets / daemonsets` (get, list).
  - `batch`: `jobs / cronjobs` (get, list).
  - `networking.k8s.io`: `ingresses / networkpolicies` (get, list).
  - `discovery.k8s.io`: `endpointslices` (get, list).
  - `autoscaling`: `horizontalpodautoscalers` (get, list).

  After upgrading, reapply RBAC:

  ```bash
  # Helm
  helm upgrade kure-monitor kure-monitor/kure -n kure-system --version 2.3.2

  # Raw manifests
  kubectl apply -f k8s/rbac.yaml
  ```

  Without this step, the backend will get HTTP 403s from the Kubernetes
  API and the Diagram tab will fail to load. No data migration is needed.

- **`secrets` is intentionally NOT granted.** Secret nodes in the diagram
  are derived purely from workload spec references (env, envFrom, volume
  mounts). The manifest endpoint hard-rejects `kind=Secret` with HTTP
  403 by design and the UI shows a "no read access by design" info
  banner. This is a deliberate security choice: Kure Monitor never reads
  Secret values.

- **Image tags** for `agent`, `security-scanner`, `backend`, and
  `frontend` move from `2.3.0` to `2.3.2`. Helm values default to the
  matching chart version.

- **Agent and security-scanner are unchanged** in this release.

## [2.3.0] - 2026-04-14

This release contains **two breaking changes** (auth overhaul, cluster metrics
removal). See [docs/MIGRATING-2.2-TO-2.3.md](docs/MIGRATING-2.2-TO-2.3.md) for
the upgrade guide.

### Changed

- **BREAKING: Auth overhaul.** The legacy single-key `AUTH_API_KEY` /
  `auth.apiKey` model has been removed. The dashboard now uses **user
  accounts**: on first install, visitors are prompted to create an **admin**
  account, and the admin invites further users with **read**, **write**, or
  **admin** roles. Agent and security scanner authenticate to the backend with
  a separate shared **`SERVICE_TOKEN`** (`X-Service-Token` header;
  `?token=<value>` for WebSocket).
  The Helm chart auto-generates both tokens in a `<release>-bootstrap` Secret
  on first install and preserves them across `helm upgrade` via `lookup`. Raw
  k8s manifests ship a placeholder `k8s/bootstrap-secret.yaml` whose values
  must be replaced with `openssl rand -hex 32` output before applying.
- **LLM provider model refresh.** Latest three models surfaced per provider:
  - OpenAI: `gpt-5`, `gpt-5-mini` (default), `gpt-4.1`
  - Anthropic: `claude-opus-4-5`, `claude-sonnet-4-5` (default), `claude-haiku-4-5`
  - Gemini: `gemini-2.5-pro`, `gemini-2.5-flash` (default), `gemini-2.5-flash-lite`
  - Ollama: `llama3.3`, `llama3.2` (default), `qwen2.5`
  - Groq: unchanged

### Added

- **New LLM provider: GitHub Copilot (GitHub Models).** OpenAI-compatible API
  served at `https://models.github.ai/inference`, authenticated with a GitHub
  fine-grained Personal Access Token with the `Models` permission. Aliases:
  `copilot`, `github`, `github_models`. Default model: `openai/gpt-5-mini`.
  Example models include `openai/gpt-5`, `openai/gpt-5-mini`, and
  `anthropic/claude-sonnet-4`.

### Removed

- **BREAKING: Cluster metrics feature removed.** The Monitoring tab, cluster
  metrics ingestion, pod metrics history, and the `metrics-server` dependency
  have been removed. The agent no longer collects or reports metrics. The
  `agent.clusterMetrics` Helm values have been removed and will be silently
  ignored if set. Only `/api/metrics/security-scan-duration` (a Prometheus
  scrape for scanner duration) remains on the metrics endpoint.

### Fixed

- **Admin user couldn't see Admin tab.** `/api/auth/me` returns
  `{user: {...}}` (wrapped), but `AuthContext.js` was calling `setUser(me)`
  directly so `user.role` was always `undefined` and the Admin tab never
  rendered. Fixed by unwrapping `me.user` across all four auth flows
  (refresh, login, setup, accept-invitation).
- **Log-Aware Troubleshoot ordering.** For CrashLoopBackOff and OOMKilled
  pods, the Log-Aware Troubleshoot section now renders **above** the
  AI-Generated Solution (it was previously rendering below it).

## [2.2.0] - 2026-03-26

- Mirror pod testing: deploy a temporary copy of a failing pod with
  AI-generated fixes applied to test before committing to Git
- Mirror pod manifest editor: review and modify AI-generated fixes before
  deploying
- Admin-configurable mirror pod TTL with auto-cleanup (default 3 minutes)
- Comprehensive dark theme improvements across 14+ components
- Security fix manifest cleanup: strips Kubernetes runtime fields before LLM
  analysis
- Improved diff algorithm ignores whitespace-only changes
- Code block rendering fix for react-markdown v9 compatibility
- Exclusions tab renamed to Suppressions in admin panel
- Backend RBAC updated with pod create/delete and event list permissions for
  mirror pod feature
- **BREAKING**: removed `auth.apiKey` in favor of the bootstrap Secret model
  (fully overhauled in 2.3.0)

[2.4.1]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.4.1
[2.4.0]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.4.0
[2.3.4]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.3.4
[2.3.3]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.3.3
[2.3.2]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.3.2
[2.3.0]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.3.0
[2.2.0]: https://github.com/igor-koricanac/kure-monitor/releases/tag/v2.2.0
