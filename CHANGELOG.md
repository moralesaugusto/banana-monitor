# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.8.1] - 2026-12-15

### Added (easier to try)
- Releases come with a ready-to-run package (`banana-monitor.tar.gz`) that has the web pages built, so installing needs no Node.js. `make release` builds it, and `banana.py` says what is missing when `uv` or Node.js is needed.
- The Reports page has **See an example**: a full AI report about an invented network, for anyone who has not connected a model yet.

### Added (learn how agents work)
- "How the agents work" explains the **harness**: everything around the model that gives it tools, checks its requests, limits it and records what it did, with a link to each part in the app. The README has a short version.
- The app uses the term where it applies: "Tools and guardrails" is now **Agent harness** (same address), and the Agents, AI settings, Messages, Run history, About and setup wizard texts say what the harness does there.

### Changed (what agents can change)
- "How the agents work" says that web requests can also change a device, and that they wait for approval only if the agent is set to ask before tool calls.
- The description of `submit_http_form` lists every method it can send.

### Changed (clearer names)
- The agents are shown as "Health inspector" (`bellaco`), "Security investigator" (`sinverguenza`), "Reviewer" and "Reporter", in reports too. A display name you chose is kept, and the names used in message topics do not change. New migration: applied on start.
- "Full access (god mode)" for the chat assistant is now "Full access".
- The README is shorter, starts with the install commands, and has new screenshots.

### Fixed
- Making a report failed while any alert was active. This affected saved reports, the reports at the end of an AI run and Telegram reports.
- Wide reports no longer run off the right edge of the page.
- Pending alerts on the Overview page show the name of the device or service instead of its number.

### Changed (simpler menu)
- The menu has five sections: **Overview**, **Network**, **Alerts**, **AI** and **Settings**. Click one to open its main page and see its other pages. Messages, Bus, Agent map, Single run, Agent harness and How it works are under **AI > Advanced**. Every address stays the same, so bookmarks keep working.
- The knowledge base is one menu entry with tabs for Browse, Map, Settings and How it works.
- Pages that shared a name are told apart: "Settings" for AI is now "AI settings", the agents' "Map" is "Agent map", and "AI Mode Single" is "Single run".
- Messages that send you to a page name its new place in the menu.
- On a phone, opening a submenu no longer closes the menu.

### Added (less to figure out)
- The Overview page lists what **needs your attention**: agent requests waiting for approval, a failed last AI run, no alert switched on and services to review, each with one button. The list is hidden when nothing waits.
- Devices still listed by their IP address get a suggested name from their web page title, or their maker and role. Any device can be renamed right in the Devices list.
- Each finished AI run says how it went in one sentence, such as "Checked 12 devices, found 2 problems, stopped at the time limit.", with a link to its report. Shown on the AI Workflow page, in the run history and on the run itself.

### Changed (faster review)
- The Discovery page groups services by device, with **Monitor all** and **Ignore all** per device. "Accept" is now called "Monitor".
- The Overview card for broken devices and services is now called "Down or degraded".

### Changed (easier first steps)
- **Load models** shows a real list to pick from, for the agents' default, each agent and the chat assistant. Before, it only added hidden suggestions that the browser filtered by what was already typed.
- The chat assistant has a **Use the agents' model** button that copies the agents' connection and timeout, so a model server is set up once.
- The Overview page starts with the state of the network. "What Banana does" moved to the About page, and now says that using OpenRouter sends data outside.
- On-screen texts no longer point to documentation files.

## [1.7.0] - 2026-12-15

### Added (setup wizard starts the agents)
- The setup wizard has a last step, **Start**: it switches on the AI workflow and the loop trigger, explains both, and lets you choose the pause between runs. Nothing changes until you press Finish, which then opens the AI Workflow page. Without a connected model both are greyed out and you can still finish; with OpenRouter the loop is not ticked, because every run costs money.
- The Overview page always shows the wizard: the large card until setup is finished or dismissed, then a slim row with how many steps are done and **Run again**.

### Changed
- The default pause between loop runs is one hour instead of six. Installs still on the old default with the loop off move to it; a loop in use keeps its pause. New migration: run `make migrate`.
- Agents wait up to 300 seconds for a model reply instead of 120. On a local model with two calls at once, valid replies took up to 110 seconds and slower ones were cut off, which ended runs in an error. A changed timeout is kept; the same migration applies.
- Tajonaso, the offensive security agent, is switched off on a new installation. Existing installations are not changed.
- The loop trigger box on the AI Workflow page explains what it does and shows the pause in words.

### Fixed
- Stopping an agent or a run in the middle of a database write could leave the database locked for up to 30 seconds. The unfinished write is now rolled back at once.
- The AI Workflow page opened from inside the app could start zoomed in on the loop trigger instead of showing the whole team.

## [1.6.0] - 2026-12-15

### Added (setup wizard)
- An optional setup wizard (`/setup`): pick the network this server is on, save logins, scan, choose what to monitor, add alert rules and Telegram, and optionally switch on AI Mode. Every step can be skipped and is saved as you go.
- The dashboard offers it until it is finished or dismissed. **Run setup wizard** on the About page runs it again at any time; it shows what is already configured and only adds to it. After Start from scratch it is offered again.
- `GET /api/networks/suggestions` lists the subnets this machine is on. New migration: run `make migrate`.

### Added (local model servers with an API key)
- The Ollama provider now takes an optional API key, so any OpenAI-compatible server on the network can be used, with or without a key: in the setup wizard, AI Mode settings, the chat assistant and each agent. Leave it blank and no key is sent.
- The agents' default key is never sent to a different host an agent points at, and switching provider drops the key. New migration: run `make migrate`.
- `POST /api/ai-mode/models` replaces `GET /api/ai-mode/ollama-models`, so a typed key never appears in a URL.

### Changed (P-384 certificates only)
- The dashboard accepts only P-384 certificates; P-256 and P-521 are now refused. TLS 1.3 only and the hybrid post-quantum key exchange are unchanged.

### Fixed
- `service_down` alert rules no longer fire for services that were discovered but never accepted for monitoring.
- The private key field is now multi-line. As a single-line field it dropped the line breaks of a pasted SSH key, which made the key unusable.
- SSH host keys: when a scan tries the stored logins on an approved host and none works, the list now says so. It used to be visible only in the server log. New migration: run `make migrate`.
- SSH host keys: the fingerprint check now covers all of the host's keys. It named only the ED25519 key file, which did not match when the host presented another key type.

## [1.5.1] - 2026-11-18

### Changed (Start from scratch now starts from scratch)
- The About page's **Start from scratch** used to delete only devices, services and their history. It now returns the installation to a fresh install: it also clears networks, integrations, alert rules and alerts, events, reports and findings, all metrics and statistics, discovery, Telegram and assistant settings, every AI Mode run, agent, tool, guardrail, setting and agent memory, and the whole knowledge base, then seeds the first-start defaults again. The administrator login, the audit log and stored credentials with the master key are kept. It is refused while an AI run is active.
- **Start from scratch (AI subsystem)** still clears only AI Mode; it now also clears agent memory, and its text lists what it keeps.

### Fixed (MCP servers card)
- The "Show N imported tool(s)" control ran into the server address and was easy to miss. It is now a visible button on its own line under the server, with space above it.
- The HexStrike tools seeded on a fresh install (and again after Start from scratch) are now attached to a HexStrike MCP server, so they are listed under it on the Tools tab instead of belonging to no server.

## [1.5.0] - 2026-11-18

### Added (reports condensed per network, with OS, patches and findings)
- When an AI Mode run ends, one report is saved per network the run touched, plus an All networks roll-up when it touched several, instead of one report per agent result. They are built from the database, so every host is included, with a Coverage section naming hosts nobody assessed.
- New `record_finding` tool and `host_findings` table: `bellaco` and `sinverguenza` record OS, patch level, vulnerabilities, performance problems and incidents as structured findings. Reports have OS and Updates columns plus Vulnerabilities and security, Patch status and Performance and health sections, and a Changes since last report section per network.
- The reporter now writes one short analysis per run from a digest of the findings; it appears as the Analysis section.
- Reports can be downloaded as Markdown (`GET /api/reports/{id}/markdown`) as well as PDF; the Reports page groups a run's reports together and shows each report's network. PDF tables size their columns to their content.
- New migration for `host_findings`, `reports.run_id`/`scope` and the `run_reports_seeded` flag. Existing installs get `record_finding` on `bellaco` and `sinverguenza` and the updated prompts once (a customized prompt is kept).

### Changed
- The reporter no longer writes a report for each `result.*` message when another agent started the run. A run the reporter starts itself still produces its own report.

### Changed (MCP tools live under their server)
- Each MCP server on the Tools tab lists its own imported tools (expand, test one); they no longer appear in the "Your tools" list, which is now local commands only, and the form no longer creates standalone MCP tools.

### Fixed (bug review 2026-11-17)
- Latest-metric queries no longer return a same-timestamp value from another entity type, entity or metric.
- Reachability-only devices now record a check result per probe and evaluate alerts, so `DEVICE_DOWN` reflects their real state instead of always firing.
- Deleting an alert rule that has state or events no longer fails on foreign keys.
- A credential used as the knowledge embedding key or an agent fallback key can no longer be deleted.
- HTTP/TCP service `interval_seconds` and `timeout_seconds` must be greater than zero.

### Added (MCP servers: import every tool from an address)
- Tools and guardrails now has two tabs, Tools and Guardrails.
- An MCP servers card on the Tools tab: add a server by address, Test connection (handshake and tool listing, saves nothing), Add and import tools, Refresh tools (optionally removing ones the server dropped), Edit the address, and Delete server and tools in one step. Importing never enables a tool for any agent, and warns about tools with no target argument.
- New `ai_mcp_servers` table and `ai_custom_tools.mcp_server_id`; the migration groups existing MCP tools into one server per address.
- A filter on the custom tools list when there are many tools.

### Changed
- Deleting a custom tool now also removes it from every agent's enabled tools, not only the global list.
- Removed the "apply one address to all MCP tools" control and `PUT /api/ai-mode/custom-tools/mcp-url`; edit the server's address instead.

### Changed
- The Configuration sidebar entry and page heading "Integrations" are now "Credentials & Keys". The route and the Integrations / Credentials tabs are unchanged.

### Fixed
- AI Settings > API Keys: a key added, renamed or rotated under a label without "OpenRouter" was saved but then hidden, so it looked like the save had failed. The tab and the OpenRouter key picker now list every `api_token` credential not owned by Telegram or an integration, regardless of label.
- Chat assistant connection: the API key field vanished (no dropdown, no input) when the assistant was bound to a key the picker's list excluded. The saved key is now always listed.

### Added (agents use a pool of stored credentials by themselves)
- The host-inspection tools (`ssh_readonly`, `winrm_readonly`, `proxmox_get`, `apply_updates`) now accept a `host` (IP or device name, optional `port`) instead of an `integration_id`. Banana picks the credential: an integration bound to that host first, then credentials bound to its Network, then the credential pool. `list_inspect_targets` lists the pool by label and type, never secrets. Every result says which credential label was used and whether it was host-bound, network or pool, and each new use records an `ai_credential_use` event.
- Credentials get an "Include in the agents' credential pool" checkbox (add and edit, off by default) and an "In agent pool" badge. New `credentials.in_agent_pool` column.
- Each agent has a "Stored credentials" setting: host-bound integrations only (default, unchanged behavior), also the credential pool, or only credentials you select. New `ai_agents.credential_scope` / `credential_scope_ids` columns. Host-less ("wallet") integrations count as pool members.
- A red "Credential safeguards" card (AI Settings > Discovery) with four opt-out switches, all off by default and each behind a confirmation: credentials on hosts outside the inventory and configured networks, no limit of 5 rejected credentials per host, trusting an unseen SSH host key on first use, and pool credentials for `apply_updates`. Changing one records a warning event; while any is relaxed the Agents page shows a banner and tool results carry `safeguards_relaxed`. Human approval of `apply_updates` and the no-secrets rule are not configurable.

### Changed (Integrations: one menu entry, editing, credential management)
- The sidebar's Integrations parent (Configured / Credentials / How it works) is now one flat entry. `/integrations` is a page with two tabs, Integrations and Credentials, and a "How it works" link in its header; the old `/integrations/credentials` and `/integrations/learn` URLs still work. The add form no longer sits above the list: "New integration" opens it in place, and Discovery's "Configure as" link still opens it pre-filled.
- Integrations can now be edited (name, config, attached credential; the type is fixed) from an Edit action on each row, and a failing integration's last error shows on hover over its status. The "Wallet" badge now reads "Any discovered host".
- Credentials can now be created and edited from the Credentials tab: rename, or replace the secret using an integration type's own fields or raw JSON. Stored secrets are still never shown. Frontend only; no API changes. Replacing a secret also offers an "API key" layout (a single masked field, stored as `token`) for OpenRouter and other LLM keys, and picks it automatically for a key used by the chat assistant, an agent or the default LLM. Editing an integration shows the plugin's default values (port, interval) for fields it never set; the required-field asterisk now sits next to its label; and the Google Fonts link, which the app's Content-Security-Policy always blocked, is removed in favor of the system font.

### Added (system explanation on the Overview page)
- The Overview page opens with a short "What Banana does" card: the purpose of the platform and six linked capability tiles (Find, Connect, Watch, Alert, Explain, Investigate). Static content only. The acronym (Built-in Alerting for Networks, Appliances, Nodes and Apps) also appears on that card and at the top right of the top strip on wide screens.

### Changed (monochrome restyle of the frontend)
- The UI now has a minimal black-and-white look: near-white canvas, hairline-bordered white cards with larger radii, black (white in dark mode) as the only accent, a floating rounded sidebar with the brand mark and platform status, and a slim top strip replacing the gradient bar. The pixel font, yellow gradients and colored logo are gone. Status colors (red/amber/emerald/sky) are unchanged. Presentation only; no behavior changes.

### Added (opt-in, disclaimed setting to let agents target public addresses)
- New `allow_public_targets` switch (AI Mode > Settings > Discovery, off by default), shown in a red-bordered card with a strong disclaimer about authorization and responsibility. It stacks on top of the existing `allow_undefined_network_scan` switch (both must be on) and lets a single-target tool (`run_nmap`, `run_nc`, `record_service`, `report_open_ports`, `submit_http_form`, and a custom/Tajonaso tool's `target`/`ip`/`host`) be pointed at a publicly routable address, not just a private one - the tool's result carries a `note` calling this out explicitly for the report. Deliberately does not extend to `discover_hosts`'s CIDR sweeps, which stay confined to RFC1918 regardless.

### Changed (submit_http_form is now a curl equivalent)
- `submit_http_form` now supports PUT, PATCH, DELETE and HEAD alongside GET/POST, plus a raw `body` string (e.g. JSON, with `Content-Type` set via `headers`) as an alternative to form-encoded `fields` - the two are mutually exclusive. `fields` is no longer required, so a bodyless DELETE/HEAD no longer needs an empty `{}` passed in. Scope rules (configured Network, loopback, or private-with-the-undefined-scan-switch) are unchanged.

### Fixed (Test connection ignored a chosen stored OpenRouter key)
- On both the agents' default LLM (General tab) and the chat assistant's own connection (Chat assistant tab), picking an already-stored OpenRouter key from the dropdown and clicking "Test connection" always reported "No OpenRouter API key", even though a key was selected - Save worked fine, but the Test connection button on the General tab sent the page's original (often null) credential instead of the one just picked, and the Chat assistant tab's Test connection never sent a credential_id at all, only a freshly pasted key. Both now send the live selection, same as Save already did.

### Changed (AI agents no longer stop cold on a target outside the configured discovery scope)
- `run_nmap`, `run_nc`, `record_service`, `report_open_ports` and `submit_http_form` used to hard-refuse any target that wasn't inside a configured Network (or loopback). They now follow the same policy `discover_hosts` already used for CIDR sweeps: a private (RFC1918) address outside every configured Network is allowed once the administrator's existing "AI Mode > Settings > Discovery > allow undefined network scan" switch is on, and every such call's result carries a `note` flagging it as out of scope. Public/non-private addresses are still always refused regardless of the switch. The `discoverer`, `reviewer` and `reporter` system prompts were updated to call this out explicitly in their summaries/reports rather than passing over it silently.

### Fixed (silent failure when adding a knowledge entry)
- `ExampleEntriesOffer` (the "Load example entries (Tajonaso)" button on an empty Security knowledge collection) swallowed its mutation's error entirely - a failed add looked exactly like a successful no-op, with nothing in the UI to explain why. `AddEntryForm` already showed `add.error.message` on failure; this button just never did. Found while investigating a real report of "I can't see the examples": the actual cause turned out to be an infrastructure issue (the configured embedding host has no embedding model pulled, so every entry add - manual or example - fails with a 404 wrapped as a 422), not a code bug, but the silent failure is a real one and is fixed regardless.

### Changed (gradient accent across the UI)
- The accent is no longer a flat fill anywhere it previously was: every `bg-accent` surface (primary buttons, the chat FAB, progress-bar fills - not the `-soft` tint variants or `bg-accent/<opacity>`, which stay flat by design) now paints `--accent-gradient` instead, via one CSS rule rather than touching each of the ~20 call sites. The top bar's own gradient (`--topbar-from`/`--topbar-to`) had its two stops widened so the blend reads as a blend rather than a near-flat color. The health score donut's arc (`HealthGauge.tsx`) now draws as a two-stop gradient within its red/amber/green tier instead of a flat semantic color - the tiers and their meaning are unchanged, only how each one is painted.

### Fixed (stale frontend served from browser cache)
- `index.html` and any other non-content-hashed file in the SPA build (e.g. `favicon.svg`) were served with no `Cache-Control` header, so a browser could keep serving a pre-rebuild copy indefinitely - the content-hashed files under `/assets` are safe either way since their filename changes whenever their content does, but `index.html` is what points at those filenames, so a stale cached copy of it keeps the whole page looking like an old build even after a real rebuild. Both are now served `Cache-Control: no-cache`, forcing revalidation on every load.

### Changed (amber accent, node-mesh logo mark)
- Replaced the banana-gold accent (`#ffc933`/`#ffcf4d`) with a darker amber (`#d99a0a` light mode, `#e0a830` dark mode) across every `--accent*`/`--topbar-*`/`--accent-gradient` custom property in `index.css`, with matching `--accent-soft*` and dark-mode values.
- Replaced the pixel-art banana mark in `BananaLogo.tsx` and `favicon.svg` with a node-mesh mark (three linked circles, standing for the devices/services being watched) - no banana illustration left in the brand mark. The "Banana" wordmark text is unchanged; only the icon next to it changed.
- Explored first as mockup options on an Artifact design canvas (never touching the app) before being applied to the real code, per the user's request; verified live in both themes in a real browser before committing.

### Fixed
- The production frontend build (`npm run build` / `make build`) has been broken since the cost-budget commit: `agentFields.test.ts`'s `AiModeSettings` test fixture never got the new `cost_budget_usd` field, which `tsc -b`'s stricter project-reference build catches but plain `tsc --noEmit` and `vitest` both missed. Fixed by adding the field to the fixture.

### Changed (a more modern accent color, and the Overview page reflowed into a bento grid)
- Refreshed the banana-yellow brand accent from a muddier mustard (`#e0a800`/`#7a5200`/`#2b1d00`) to a cleaner banana-gold paired with a true near-black ink (`#ffc933`/`#141414`, with matching dark-mode and `--topbar-*`/`--accent-gradient` values) - every `--accent*`/`--on-accent`/`--topbar-*` CSS custom property in `index.css`, plus the `BananaLogo` mark and `favicon.svg`'s matching gradient. Purely a token/asset change: every component already reads these through CSS variables or Tailwind's `accent`/`on-accent`/`topbar-*` utilities, so nothing else needed to change.
- The Overview/Dashboard page's content (`OverviewPage.tsx`) is reflowed from a two-column layout into a denser bento-style CSS grid (health score + radar, network overview stats, 24h health trend, needs attention, slowest services, recent events, each its own card) - same data, same hooks, same computed values, just a different grid arrangement. First real test coverage for this page (`OverviewPage.test.tsx` - there was none before).
- Explored first as throwaway mockups (an Artifact design canvas, never touching the app) before being applied to the real code, per the user's request. Self-contained commit, independent of other work, so it can be reverted on its own with a single `git revert` if the new look isn't wanted - confirmed with a dry-run revert before this was written up.

### Added (surface the metrics backlog drop count in self-health)
- `SelfHealthMonitor.run_once` now reports `metrics_backlog_dropped_total` (`MetricsWriter.dropped`) alongside its existing `event_loop_lag_ms`/`active_poll_tasks`/`*_db_size_mb` samples, so a past metrics-database outage that silently discarded old records is visible on the self-health device's metrics (same generic per-device metrics list every device already uses) instead of only in the `metrics_backlog_dropped` log line.

### Added (chat assistant streaming)
- The chat assistant's reply now streams live over SSE (`POST /api/assistant/chat/stream`, `AssistantService.send_chat_message_stream`, `stream_chat_completions` in `llm/client.py`) instead of the UI waiting for the full response. A tool-calling iteration has no visible content to show anyway (the model emits `tool_calls`, not text) so nothing streams during tool dispatch - only a turn's final, content-only answer is ever seen arriving token by token; the tool-calling loop itself is otherwise identical to the pre-existing non-streaming path (`POST /api/assistant/chat`, kept as-is and still fully covered by its own tests). Verified live against a real local Ollama model: the reply grows progressively in the browser rather than appearing all at once.

### Added (optional per-agent model fallback)
- An agent can now set a fallback provider/model/credential (`AiAgent.fallback_provider`/`fallback_base_url`/`fallback_model`/`fallback_credential_id`, a new "Fallback model" subsection on the agent edit page's Model panel) that is retried once, automatically, if its primary model call fails - instead of the run failing outright. Opt-in and per-agent only, by explicit scope agreed with the user: there is no run-wide or global default fallback. A configured fallback is validated the same way the primary endpoint is (model required; an OpenRouter fallback needs its own credential).
- The retry is transparent to the rest of the loop: whichever endpoint actually answered (primary or fallback) is what gets recorded in the run trace and in usage/cost accounting, not the primary unconditionally.

### Added (cost budget / alert)
- A new optional monthly-style spend cap: set `AiModeSettings.cost_budget_usd` (Settings > General) and get a one-time Telegram alert the first time actual OpenRouter spend crosses it (`check_cost_budget`, called from `record_usage`). Alert-only by design - calls are never blocked or throttled once the budget is crossed, per the user's explicit choice. The alert fires once per crossing (`cost_budget_alert_sent`), re-arming automatically when the budget is changed or the usage counters are reset.
- **Real spend, not just token counts.** The Cost panel only ever showed what tokens would hypothetically cost on a chosen comparison model. A new `actual_usd_spent()` prices every OpenRouter `by_model` row at that model's own real OpenRouter rate (Ollama calls are always $0) and shows it as a new "Actual spend" tile, with a warning banner once it crosses the configured budget.
- Resetting the usage counters (the Cost panel's existing "Reset counters" button) also re-arms the budget alert, same as changing the budget value does.
- Telegram settings gained the matching "Send a cost-budget alert to these chats" checkbox (`TelegramConfig.notify_cost_budget`), alongside the existing alert/report toggles.

### Added (re-embed a collection)
- Changing the embedding host/model under Knowledge Settings used to leave every already-stored vector silently incompatible with new ones (the mismatch is tracked per-entry, but there was no way to fix it short of deleting and retyping every entry). A new "Re-embed" button per collection (`POST /api/knowledge/collections/{id}/reembed`, `app.knowledge.service.reembed_collection`) re-embeds every entry under the current settings. Embeds everything first, same atomicity principle as `add_entry`, and - since Qdrant fixes a collection's vector dimensionality at creation - recreates the Qdrant collection from scratch only once every new vector already exists in memory, so a model whose output is a different size than before is handled correctly, not just a same-size refresh.

### Fixed
- An agent's "Use existing OpenRouter credentials" option only ever read the agents' single global default key (`AiModeSettings.llm_credential_id`, set on Settings > General). A key saved anywhere else - the chat assistant's own connection, another agent's own key - was invisible to it, so clicking that option could fail with "No OpenRouter API key configured" even though a key was already stored. Every place that sets an OpenRouter key (an agent's own Custom mode, Settings > General, Settings > Chat assistant) now offers a picker listing already-stored OpenRouter credentials to reuse, instead of only accepting a freshly pasted one (`OpenRouterKeyPicker`, `frontend/src/routes/ai/OpenRouterKeyPicker.tsx`). The Agent edit page's "Will use: OpenRouter - no key configured" warning now also links straight to Settings to fix it.
- **SQLite foreign keys are now actually enforced.** `PRAGMA foreign_keys=ON` was set once at startup through a `NullPool` connection that was immediately discarded - it never affected any later connection, on any of the four databases, since the whole point of `NullPool` is a fresh DBAPI connection per checkout. Fixed via the standard SQLAlchemy `connect` pool event, which runs it on every connection (`backend/app/db/session.py`). Turning this on for real surfaced several integration tests that only ever worked because the constraint was silently unenforced (hardcoded `site_id=1` with no `Site` row behind it, and one test deleting a `Device` directly instead of through the real `DELETE /api/devices/{id}` route that properly clears a `DiscoveredCandidate`'s link first) - all fixed at the test level, no production code was wrong.
- `search_knowledge`'s `top_k` argument raised a bare `ValueError` (ending that one tool call ungracefully) when a model passed something non-numeric; now raises a clean `AgentToolError`.
- `KnowledgeSettingsPage` really did PUT the whole `AiModeSettings` object on save, not just its own three fields - `set()` spread the full `settings` object into `draft` on the very first edit, so a save from this page could silently overwrite a change made on another tab since the page loaded. Fixed by narrowing the page's local state to exactly its own fields from the start (`KnowledgeSettingsForm`, mounted only once settings have loaded, mirroring the existing `EditEntryFormLoaded` pattern elsewhere in Knowledge).
- **No auth header on embedding calls**, now fixed: a new `AiModeSettings.knowledge_embedding_credential_id` (reusing the same credential store and `OpenRouterKeyPicker`, generalized with a `matchLabel` prop since this isn't OpenRouter-specific) lets the embedding host's API key be set and sent as `Authorization: Bearer ...` on every `/embeddings` call.
- Editing an agent's Model field caused the page below it to visibly jump on every keystroke: the "used before" performance hint was looked up against the live, half-typed draft value, flickering between "found" and "no history yet" (different paragraph lengths) on every character. Now keyed off the agent's saved model (`baseline.model_override`), which only changes on load/save, not per keystroke.
- Every agent's Tools checklist groups now start collapsed, consistent across new and existing agents (some groups previously auto-expanded based on size or whether a tool in them was already enabled).
- An agent-written report crediting the tool it used instead of itself (e.g. "Generated by HexStrike AI") could look uncredited in the UI. `save_report`'s tool description now tells agents not to sign their own reports; the Reports page also now shows an authoritative "Generated by `<agent>`" footer driven by the report's own `source` metadata, independent of whatever text the model wrote.

### Added (OpenRouter key management, knowledge base stats/cleanup, learning content)
- A new **API Keys** tab under AI Settings: a dedicated repository for OpenRouter keys, separate from the generic Credentials page - add, rename, rotate (replace the secret, stamping `rotated_at`) or delete one from here, and every picker elsewhere (the agents' default, the chat assistant, an individual agent's own key) lists what's here instead of only ever minting a new credential. Backed by a new `PATCH /api/credentials/{id}` endpoint (`CredentialService.update`), the first way to edit a stored credential without deleting and recreating it.
- Each Knowledge collection now shows its real vector count and an approximate token count (the same char/4 heuristic already used for `remember`'s memory-size settings) on the Browse sidebar, via a new `point_count`/`total_chars` on `CollectionSummary` and a new `qdrant_store.point_count()`.
- A **"Reset the knowledge base"** button on Knowledge Settings wipes every entry and vector in every collection (new `POST /api/knowledge/reset`), for starting over from scratch without losing the three default collections themselves.
- An empty "Security knowledge" collection now offers to load two example findings written the way `tajonaso` (this app's offensive-security agent) actually reports them, so the Knowledge Map isn't an empty page the first time you look at it.
- The Learn page explains what `nomic-embed-text` actually is (a real, popular open embedding model, not a mandated standard), what *is* actually standard here (the OpenAI-compatible `/embeddings` request shape, which is why swapping models/hosts is a settings change not a code change), and the MTEB benchmark people use to compare embedding models - plus a worked example of `tajonaso` calling `add_knowledge_entry`/`search_knowledge`.

### Added (an embedded RAG knowledge base for AI Mode agents)
- A new, self-contained vector knowledge base: collections of embedded text, searchable by semantic similarity, usable by any agent via two new tools (`search_knowledge`, `add_knowledge_entry`) and manageable by a human on new pages under Intelligent Ops > Knowledge (Browse, Map, Settings, How it works). Off by default (`AiModeSettings.knowledge_base_enabled`) - a single master switch, checked in `dispatch()` the same way the existing internet kill switch is, so it ships with zero effect on any existing install until turned on.
- **Storage:** vectors live in an embedded `qdrant-client` store (local/on-disk mode, `data/qdrant/` - no separate server process), keyed by the SQLite entry's own id as the Qdrant point id; `knowledge.db` (a fourth independent SQLite file, own Alembic environment) stays the authoritative text/metadata store. `Settings.qdrant_url` is the one-line swap to a real external Qdrant server later, left in deliberately but not built on.
- **Embeddings** come from the already-configured Ollama-compatible `/v1/embeddings` endpoint (`AiModeSettings.knowledge_embedding_base_url`/`knowledge_embedding_model`, defaulting to the agents' existing chat host and `nomic-embed-text`).
- Three empty, human-curated collections are seeded once on first start: "LAN notes", "Security knowledge", "Sandbox".
- An agent can search any existing collection (`search_knowledge`) and add to one (`add_knowledge_entry`) but can never create a new collection - only the human-facing API/UI can. Long content is chunked on paragraph boundaries (never one giant blurry vector); search results are capped to an injected-character budget, mirroring `remember`'s existing `memory_max_inject_chars` pattern.
- `remember` (`AiAgentMemory`) is completely untouched and independent - a deliberate decision,
- A new `KnowledgeMapPage`: a 2D PCA projection (`numpy`, deterministic - not the stochastic t-SNE/UMAP) of every entry's embedding, plotted as a plain SVG scatter colored by collection, no new frontend dependency.
-.md` for the full design conversation and build plan, including the mid-build pivot from a brute-force-cosine engine to embedded Qdrant.

### Fixed (the last three items deferred from the knowledge base's final review)
- **Qdrant local-mode calls are no longer synchronous inside async route/tool handlers** - every `qdrant_store` function is now `async`, running its real work via `asyncio.to_thread`, so a call never blocks the event loop every other agent/request shares. (Still true and not addressed by this: `all_points`' single-page `scroll`, limit 10,000, would silently truncate a projection past that many points in one collection - real pagination is a separate, larger change, deferred since no install is close to that scale.)
- **The Knowledge sidebar link now hides itself while the knowledge base is off**, collapsing to just "Settings" (the one page that must stay reachable, to turn it back on) instead of showing Browse/Map/How it works with nothing useful on them. The pages themselves are still reachable by direct URL either way, with the same banner as before.
- **Deleted `app.knowledge.search`'s brute-force cosine functions** - genuinely dead code (Qdrant replaced them as the real query path months before this), kept around on the theory they'd be useful for a Learn-page example that was never built.

### Fixed (agent-written reports had no record of which agent wrote them)
- `save_report`'s DB row always wrote `source="agent"`, even though `Report`'s own docstring documents `source` as `'agent:<name>'`. Every agent capable of calling it (reporter, bellaco, sinverguenza, tajonaso) produced reports that were indistinguishable from one another once saved - there was no way to show "this agent's reports" anywhere, including on its own detail page. Found while confirming Tajonaso was actually saving reports (it is) and then being unable to find the UI showing them on its agent page.
- `save_report(databases, arguments, *, agent_name=None)` now takes the same `agent_name` kwarg `remember` already does, and `dispatch()` passes it through; the one direct (non-dispatch) caller, the reporter's own fallback-report path in `orchestrator.py`, now passes `agent_name="reporter"` explicitly. A call with no agent context (a manual/legacy call) keeps the old plain `"agent"` source - existing rows are unaffected, this only changes new reports going forward.
- New "Reports" card on each agent's detail page (`AgentDetail.tsx`), listing that agent's own saved reports (filtered on `source === "agent:<name>"`) with a link to it on the Reports page; hidden entirely when there are none. The Reports page's own source label now reads a `agent:<name>` source as "`<name>` agent" instead of falling back to the raw string, and supports deep-linking a specific report via `/reports?report=<id>`.

### Changed (agent model/provider: three explicit choices instead of a provider dropdown)
- The agent edit page's Model section replaces the old "Provider dropdown, blank means default" pattern with three explicit radio choices: **Use existing Ollama setting** (pins this agent to Ollama using the agents' default host/model; hides every connection field but Test connection), **Use existing OpenRouter credentials** (pins to OpenRouter using the agents' default key; hides host/key, keeps Model editable since OpenRouter needs a model per agent), and **Custom** (full manual control over provider, host, model and key - today's existing behavior). No backend or API change: this only restructures how the UI sets the same `provider`/`base_url`/`model_override`/`credential_id` fields that already existed (`llm/provider.py`'s `effective_endpoint` already resolved an OpenRouter credential against the agents' default unconditionally).
- **Behavior change:** picking "Use existing Ollama/OpenRouter setting" is now a static pin, not a moving target - unlike leaving `provider` blank before this change, it will not silently follow a later change to the agents' default provider under Settings > General. A legacy agent with blank `provider` is read, on opening Edit, as whichever of the two currently matches the agents' default (so the right radio is pre-selected) - but saving it unchanged now pins that choice explicitly rather than continuing to follow the default forever.
- `agentFields.ts` gained `connectionMode`/`applyConnectionMode` (pure, tested functions mapping the three choices onto the four underlying fields, plus a `useState`-backed mode in `AgentEditPage` so the radio selection stays sticky even when its fields are blank - value-only inference can't tell "Custom, Ollama picked, nothing else typed yet" apart from "pinned to Ollama," so the picked radio is never silently inferred back from field values after the user has clicked one).

### Added (actually test a custom tool, not just check it is listed)
- "Test all tools" and a per-tool "Test" button on the custom tools list (AI Settings > Tools and guardrails): these really call the tool, unlike the existing availability check, which only confirms it is reachable/listed. Every call runs against loopback (127.0.0.1) through the exact same `run_custom_tool` path and guardrails a live agent call takes - never through a separate, unguarded route. A required argument with no safe generic value (not a target) is sent empty/zero, so a tool that genuinely needs a real value there fails and reports that as the problem, rather than being silently skipped. `POST /api/ai-mode/custom-tools/{id}/test` and `/custom-tools/test-all` (the latter bounded to 10 concurrent calls, so testing a server backing many tools - HexStrike's ~150 - stays bounded). Each result reports ok/failed, the exact error, duration, and the arguments actually used.
- This is a real-execution feature by explicit choice, confirmed with the user given the side effects possible for tools like HexStrike's scanners/attack tools - the UI says plainly that it actually calls the tool, so it is never mistaken for the (safe, listing-only) "Check availability" button.

### Added (right-side filters on an individual run's trace, not just History)
- Each run's trace page (`/ai/runs/:id`) gained an always-visible right-side panel - the one place that had no filter UI at all - with Agents and Tools facets and an Errors-only toggle (`lib/traceFilters.ts`, `StepFilterPanel`), mirroring History's layout and filtering semantics (OR within a facet, AND across). A Models facet was deliberately left out here: a run uses one model throughout (already shown in the metrics row above), so filtering by it wouldn't narrow anything within a single run's steps. State is in the URL (`?agent=&tool=&errors=1`), so a filtered view of one run is bookmarkable. Filtering only affects the step list - the run's targets/metrics above and its final summary/error below always stay visible.

### Added (the same run filters wherever a run is picked, not just History)
- `RunPicker` - the run-selector dropdown shared by the AI Mode Single, Messages, Map and Bus pages - gained the same Models/Agents/Tools facets and status tabs as the History page's filter panel (reusing `lib/runFilters.ts` and `RunFilterPanel`), behind a "Filter" toggle so it stays out of the way by default. Filtering only narrows what else can be picked; the run currently selected is never hidden by it, even once it stops matching. No page using `RunPicker` needed any change - the filter state lives entirely inside the component.

### Changed (agent and chat-assistant system prompts moved out of Python)
- Every live default system prompt - the five default agents (`discoverer`'s fallback, `reviewer`, `reporter`, `bellaco`, `sinverguenza`), `tajonaso`, and the chat assistant's base/read-only/full-access text - now lives as plain text in `backend/app/agents_system_prompts/*.md` instead of a Python string literal, loaded by a new `app.prompts.load_prompt()`. A file may wrap its text across lines for readability (rejoined with a single space) and a blank line starts a real paragraph break. Content is unchanged from before the move (locked in by `tests/unit/test_prompts.py`), except `tajonaso.md`, which keeps the wording already changed in the previous entry.
- A **new** agent's or the chat assistant's default prompt should be added the same way: a new `.md` file under `agents_system_prompts/`, loaded with `load_prompt("name")`, rather than a Python string.
- Once an `AiAgent`/`AssistantConfig` row exists, its own stored `system_prompt` (edited from the UI) is what is actually used - these files only supply what a brand-new or reset-to-default agent is seeded with, exactly as the Python constants did before.
- The handful of frozen legacy prompts used only for byte-exact "is this install still on the old unedited default" migration checks (`LEGACY_REVIEWER_PROMPT`, `LEGACY_REPORTER_PROMPT*`, `LEGACY_SINVERGUENZA_PROMPT`, and the `_HOW_TO_INSPECT` fragment it depends on) were deliberately left as Python literals - moving a comparison target to an editable file would risk silently breaking the very detection it exists for.

### Added (tools and guardrails, made teachable)
- **Tool cards.** The Tools page now says, for every built-in tool, where it runs (a program on the Banana host, inside the Banana process, to the LAN, to the internet, or on a target machine), what limits it, which enabled agents hold it, and how it has actually been used: call and refusal counts, plus one real call that worked and one that was stopped, each linked to its run. Text and numbers come from `llm/tool_guide.py` and the handlers' own constants; a test fails when a tool has no entry. New `GET /api/ai-mode/tools/usage`.
- **Stopped calls in the trace.** A refused or failed tool step shows "Stopped by: ..." and every tool step links to its card.
- **Try a call.** `POST /api/ai-mode/tools/{name}/try` walks a hand-written call through the gates a real one passes, in the real order, and shows which step stops it and, for programs, the exact command line. It reuses the real checks (`nmap_argv`, `nc_port`, `_validate_target`, the inspect policies, `guardrails_for`) and runs nothing; the tests make the program runner raise.
- **Guardrail scope.** Each guardrail now applies to "custom and host-inspection tools" (the existing behaviour, and the default for every existing rule) or to every tool, including nmap, nc and the web tools. Migration `a3c91d5e7f20`.
- **Guardrails now see list items.** `string_values` flattens lists and nested objects, so a rule can match an individual nmap flag; before, any list-valued argument was invisible to guardrails.
- How it works gained "Part 4: tools and guardrails": the seven steps a call meets and the latest real stopped call from your history.
- `nmap_argv` and `nc_port` were split out of `run_nmap`/`run_nc` with no behaviour change.
- **Fixed: a 500 on first load of the AI pages on a fresh install.** The default agents were seeded by whichever request read them first; the AI pages fire several such requests at once, two of them seeded together, collided on the unique agent name, and one returned a 500. Found by driving the real app. The defaults are now seeded once at startup (`ensure_default_agents` in the lifespan), which also means the tool cards list their holders before anyone has visited the Agents page.

### Fixed (four bugs from codex/bug-review-2026-11-13.md)
- **Disabled integrations kept polling.** Startup skipped them, but `add_integration` and `reload_integration` (used when you disable one in the UI) did not, so a disabled integration still listed targets, polled, and alerted. `_spawn_integration` now refuses a disabled integration, which also makes a reload after switching off stop its pollers.
- **Integration health was last-result-wins.** With several targets, a successful poll of one overwrote another's failure. The supervisor now remembers which targets are failing and keeps the integration in error (naming the failing target) until all recover.
- **Oversized ranges were enumerated before being rejected.** `scan_cidr`, the AI `discover_hosts` validation and the network map called `list(net.hosts())` before applying their limits, which allocates 2**64 entries for an IPv6 /64. They now use `host_count()`, computed from the prefix.
- **The metrics backlog dropped records silently.** A failed flush requeued behind newer samples and discarded everything past 50,000 without a trace. Retries now go back in front, and records dropped past the bound are counted (`MetricsWriter.dropped`) and logged as `metrics_backlog_dropped`.

### Added (AI tool availability check)
- New `GET /api/ai-mode/tools/availability` reports, per built-in and custom tool, whether it can run right now: `ok`, `missing` (program not on PATH, or the MCP server does not offer the tool), `unreachable` (MCP server did not answer) or `blocked` (internet kill switch). It only looks; it never runs a tool. MCP servers are asked once per URL and cached for 30 seconds.
- The Tools page gained a "Check availability" button (on demand only) that badges each built-in tool and lists the ones that cannot run. Agent Verify gained an `availability` warning for enabled tools that cannot run.
- The MCP handshake in `custom_tools.py` was extracted into one helper shared by tool calls and the new check.

### Added (AI History: filter panel and faster navigation)
- The AI History page has a right-hand filter panel with Models, Agents and Tools facets (checkboxes with live counts that respect the other active filters; values within a facet are OR'd, facets AND'd), status tabs (All / Errors / Running / Scheduled), removable chips for active filters, and click-to-filter on a row's model and entry agent. All state lives in the URL query string, so a filtered view can be bookmarked or shared and survives back/forward.
- `GET /api/ai-mode/runs` summaries gained `agents` (every agent that took part, including the entry agent) and `tools` (tools actually called), derived from run steps with one extra query. Filtering is client-side over the returned runs (the endpoint's existing 50-run limit).

### Fixed (credential deletion safety gap; provider/key visibility; stale note; save guard)
- **Security/correctness fix**: `delete_credential`'s "in use" check only looked at `Integration`, `NetworkCredentialBinding` and `AssistantConfig` - `AiModeSettings.llm_credential_id` (the agents' default LLM key), every `AiAgent.credential_id`, and `TelegramConfig.credential_id` were missing entirely, meaning a credential actively used by an agent, the agents' default, or Telegram could be deleted with **no warning**, silently breaking it. Fixed by factoring the check into one `_credential_users()` helper covering every `credential_id` column. The Credentials page now shows a **Used by** column (or "Unused - safe to delete") for each credential, backed by the same helper (`CredentialRead.used_by`).
- Added a resolved **Provider** summary to the agent detail page's Model section, and a matching line under the Provider dropdown on the edit page - "Ollama - no key needed" / "OpenRouter - this agent's own key" / "OpenRouter - the agents' default key" / "OpenRouter - no key configured" (warning) - computed the same way the backend resolves it (`effective_endpoint`), since there was previously no way to tell which of the three separate credential sources (this agent's own, the agents' default, the chat assistant's own) an agent would actually use without opening Edit and cross-checking a second settings page.
- The General tab's "Default LLM for agents" Test Connection now calls the per-agent `test-connection` endpoint (added below) instead of reusing the chat assistant's `/assistant/test` - fixes the stale "agents use the Ollama provider" note for that button too, not just the newly-added per-agent one, with no new backend code (the endpoint already supported this with an empty payload).
- The agent edit page's Save now refuses OpenRouter with no key resolvable from either this agent or the default, client-side, before hitting the network - mirroring the General tab's existing guard.
-

### Added (a "Test connection" button for every agent, not just the global defaults)
- New `POST /api/ai-mode/agents/test-connection`: just the live-connection checks (host answers, key accepted, model exists, model replies, model can call tools) - the same `check_connection` function, and the same shape, as the chat assistant's and the agents' default LLM's own "Test connection" buttons, without needing to save first or wade through Verify's other agent-config checks. A new button next to "Load models" on every agent's edit page.
- Fixed a bug surfaced while reusing `check_connection` for this: its closing note ("AI Mode agents run on Ollama... this connection serves the chat assistant") was appended unconditionally whenever the provider is OpenRouter, including on this new per-agent test, where it's actively wrong - the whole point of that test is confirming what the agent's own connection is. `check_connection` gained a `for_chat_assistant` flag (default on, unchanged behavior for the chat assistant's own test); the new agent endpoint passes it off. The General tab's "agents' default LLM" test has the same stale note (it reuses the chat assistant's endpoint) - a known, separate, pre-existing issue, not fixed here.
- Verified against the real running app (Playwright), including catching that the dev backend process needed restarting to pick up the new route in the first place (`make dev-backend` has no autoreload; only `make dev-backend-http` does).

### Fixed ("Load models" pointed OpenRouter agents at localhost)
- `GET /api/ai-mode/ollama-models` had no `provider` parameter: an empty `base_url` always fell back to the AI Mode default's host regardless of which provider was actually selected, so an OpenRouter agent with no base URL typed sent "Load models" at Ollama's `localhost` default instead of OpenRouter - exactly the "all connection attempts failed" report. Fixed by resolving the host through the same `effective_endpoint` function Verify already uses; both frontend call sites (agent edit page, AI Mode General tab) now send the in-progress provider selection alongside the base URL. An invalid `provider` is now a 422, not an unhandled 500.

### Fixed (agent edit page: OpenRouter base URL placeholder, blank model after a provider switch)
- Confirmed (with a real repro, not just a code read) that leaving **API base URL** blank with OpenRouter selected already resolved correctly to `https://openrouter.ai/api/v1` - no bug there. Fixed two adjacent rough edges found while checking: the base URL input's placeholder always read `http://localhost:11434/v1` even with OpenRouter picked (now shows OpenRouter's address instead); and switching an agent's provider without also typing a new model (a model name does not carry across providers) showed `"Model  is not on the host"` with a blank name - now reported plainly as `"No model chosen"`.

### Fixed (agent Verify: a missing OpenRouter key was never flagged, a bad one was mislabeled)
- An OpenRouter agent with no API key configured at all (neither its own nor the agents' default - the common case for a freshly-added agent, before any credential is picked) passed straight through to a real model call with no key, which then failed and was reported as `"Model did not respond"` - as if the host were slow or down. Verify now checks for this explicitly, before attempting any call: `key: fail, "No OpenRouter API key configured"`.
- A key that *is* configured but gets rejected (bad/expired, or the model your account can't use) responds immediately, not after a timeout - it's now reported as `"The model call failed"` with the provider's own error message, instead of `"No reply within 45s"`, which implied a hang and would send you checking the host's speed instead of the key.
- Found by re-checking the "verify an OpenRouter agent" flow end to end (not just by reading the code) after confirming it existed in principle -.py`'s two new tests.
- Reverted `BananaLogo`/`public/favicon.svg` to the original smooth gradient artwork - the pixel-art redesign is gone. Kept the larger top-bar size (52px) from the previous change; `AuthGate`'s login-screen mark stays at its original 28px default. The top bar's Minecraft-style wordmark font (`Press Start 2P`) is unaffected - only the icon artwork itself was rolled back.

### Changed (top bar: larger pixel-art mark, Minecraft-style wordmark font)
- The top bar's banana mark is larger again (36px → 52px for the centered logo); the left-side globe icon grew to match (h-5 → h-8).
- Both "Banana" wordmarks in the top bar (centered logo and the left-side label) now render in `Press Start 2P` (Google Fonts, a blocky 8-bit pixel font matching the pixel-art mark) via a new `font-pixel` Tailwind theme key, instead of the default sans-serif. Scoped to the top bar only - body text, forms and everywhere else are unaffected.

### Changed (banana mark is pixel art; internet kill switch moved to AI Settings)
- `BananaLogo`/`public/favicon.svg` redrawn as 16x16-grid pixel art (flat colors, crisp edges, Minecraft-item style) instead of the old smooth gradient vector; default rendered size raised 28px → 36px.
- The "Agent internet kill switch" card moved from System > Settings to AI Settings > Settings (General tab) - it only ever affects AI agents, so it belongs with the rest of their settings. The top-bar globe icon now links to `/ai/config#internet` instead of `/system#internet`.

### Added (agent memory: entries default anchored to max_targets, inject budget raised to match)
- `memory_max_entries_per_agent` default 30 → 50, anchored to 2x `max_targets` (default 25 - how many devices one scheduled run sweeps) instead of another round number, so memory survives roughly two full scheduled cycles before the oldest notes are pruned. `memory_max_inject_chars` raised 3000 → 4000 (~1000 tokens, ~20 notes) in proportion, so the larger retained history is matched by a proportionally larger share actually reaching the model. `memory_max_content_chars` (200) deliberately left unchanged - still anchored to the tool's own intent from the previous resize, nothing new argues for moving it again. Migration `f7081922b3c4`.

### Added (Tools and guardrails: bulk-repoint every MCP tool's address at once)
- New `PUT /api/ai-mode/custom-tools/mcp-url` (`{"mcp_url": "..."}`): sets every `kind="mcp"` custom tool's own `mcp_url` to the given address in one call, instead of editing each tool row (e.g. tajonaso's ~150 HexStrike tools) individually when the server moves to a new host.
- AI Mode > Tools and guardrails: a confirm-gated **"MCP server address, applied to all N MCP tool(s)" / Apply to all** control next to the custom tools list; hidden when there are no MCP tools. Complements the existing per-agent `mcp_url_override` (which repoints the address for just one agent's calls without touching the tools' own stored value).

### Added (Chat assistant: a live tools list on the Assistant tab)
- New `GET /api/assistant/tools`: every tool the chat assistant may call, each marked `write` (gated by full access) and `enabled` (whether it's actually usable right now given the saved `full_access`). Read from the same `TOOL_SCHEMAS`/`WRITE_TOOL_NAMES` registry `dispatch_tool_call` enforces, so it can't drift from what the assistant can really do.
- Assistant tab (AI Mode > Settings): a new "Tools available to it" card lists every tool, split into Read-only (always on) and Write (needs full access), each with an on/off indicator that updates live against the in-progress full-access checkbox before Save is even clicked. Replaces a hand-written, driftable sentence enumerating the write tools.

### Added (agent memory: more realistic size defaults, and a global "clear all" action)
- `memory_max_content_chars` default lowered 500 → 200 characters (~50 tokens): a `remember` note is meant to be one short fact, not a paragraph. `memory_max_inject_chars` default raised 2000 → 3000 characters (~750 tokens) to compensate, so roughly the same number of notes (~15) still fit per call at the new, smaller per-note size. Still a judgement call, not a measured one. Migration `e6f7081921a2` moves the server-side defaults and backfills any settings row still at the old values.
- New `DELETE /api/ai-mode/memory`: clears every agent's saved memory at once, alongside the existing per-agent clear-all. A confirm-gated **Clear all agents' memory** button sits in AI Mode > Settings > General > "Agent memory", next to the limit settings.

### Added (per-agent memory: a `remember` option, a real injection budget, and a management UI)
- New `remember` capability: saves a short, plain-text note to a new `ai_agent_memory` table (migration `b3c4d5e6f708`), keyed by agent name. An agent with it enabled gets its saved notes injected into its own system prompt on every message, up to a total character budget (below); an agent without it ticked is unaffected. No `recall` tool - memory is always visible once enabled, same as the existing team context. Its checkbox lives in the agent edit page's **Model** panel (and a matching "Remember" row on the read-only detail page), not Tools - it's a configuration choice, not a situational tool.
- Three configurable size settings, global default + per-agent override (0 = use the default), same idiom as `max_run_minutes`/`llm_timeout_seconds`: max notes kept per agent, max size per note, and **max total injected per call** - the setting that actually bounds memory's context-window cost per message, replacing a previously fixed, non-configurable 15-note injection limit (migrations `c4d5e6f70819`, `d5e6f7081920`). A tight injection budget still always carries at least the single most recent note, truncated if it alone exceeds the budget.
- All three sizes are entered and shown in AI Mode > Settings > General > "Agent memory" and each agent's edit page as an **approximate token count** (~4 characters/token, clearly marked approximate) rather than raw characters - tokens are the unit a context-window budget is actually specified in; enforcement stays character-based internally (`charsToApproxTokens`/`approxTokensToChars`, frontend-only, no backend unit change - a real per-model tokenizer was considered and rejected,
- Agents page: a Memory card on the agent detail view (always shown, not just once memory exists) lists saved notes (newest first) with per-entry **Delete** and a bulk **Clear all**. A small note-count badge shows on every agent listing (the Agents list row and the detail header) so memory usage is visible without opening the card. `GET/DELETE /api/ai-mode/agents/{id}/memory` and `DELETE /api/ai-mode/agents/{id}/memory/{memory_id}`; deleting an agent clears its memory too.
- Does not reopen the "no cross-message memory" decision for the bus itself -

### Added (tajonaso: self-reporting, a per-agent MCP timeout, and prompt fixes)
- `tajonaso` now calls `save_report` before its final answer (added to its tools), writing a Findings/Issues/Opportunities-to-improve Markdown report - it is not wired to the `reporter` agent (per the earlier "don't tie it to anyone yet" decision), so it reports for itself.
- `AiAgent.mcp_timeout_seconds` (new column, migration `a241fc1061b6`): how long an agent waits for one MCP custom tool call before giving up; 0 uses the 30s default. Editable on the agent's edit page (Tools section, next to the MCP server override field) with an explanation of why it exists - a built-in tool has its own short timeout, but an MCP tool (e.g. a HexStrike scan) can run far longer, and 30s was cutting real HexStrike calls off mid-run. `tajonaso` is seeded at 120s.
- `TAJONASO_PROMPT` gained three explicit rules, after a real test run showed the gaps: never repeat an identical tool call, batch several values in one call where a tool allows it, never invent a parameter value you aren't sure is real. `tajonaso.max_iterations` raised 15 -> 30 (both measured runs had hit the old limit without concluding). Verified with two more real runs: both runs concluded well under the new limit with a real saved report and no repeated calls or invented parameters -

### Fixed (tajonaso: a real system prompt, instead of silently inheriting the discoverer's)
- `tajonaso` was seeded with `system_prompt=""`, which silently falls back to `DEFAULT_SYSTEM_PROMPT` (the discoverer's "run_nmap, report_open_ports" prompt - nothing to do with HexStrike's tools). Found via a real test run: when two early tool calls failed with connection errors, the model's own recorded reasoning says it decided to "produce a hypothetical output" and fabricated an entire fake exploit chain (fake SSH credentials, a fake SMB exploit, fake database access) rather than reporting the failure - nothing in the inherited prompt told it to do otherwise. Added `TAJONASO_PROMPT` (`domain/bootstrap.py`), used by both the automatic seed and the manual `seed_tajonaso.py`, with an explicit rule: report only what a tool call actually returned, never invent a result it didn't produce.

### Added (tajonaso: offensive LAN testing via HexStrike AI, and a per-agent MCP server override)
- New `tajonaso` agent (`gpt-oss:20b`, `require_approval="none"`): all 150 tools from a HexStrike AI MCP server registered as `AiCustomTool` rows (`kind="mcp"`) via `app/domain/bootstrap.py: _seed_tajonaso`, following the same one-shot `AiModeSettings.tajonaso_seeded` pattern as `security_agents_seeded` - a fresh install (including a brand-new `git clone`) gets it automatically on first start, same as `discoverer`/`reviewer`/`bellaco`/`sinverguenza`. `backend/scripts/seed_tajonaso.py` is kept as a manual force-refresh for an install that already seeded and needs the tool catalog re-synced. No other agent has access by default (tools are allowlisted per agent, as always).
- `AiAgent.mcp_url_override` (new column, migration `1fd1409904e3`): replaces every enabled MCP custom tool's own `mcp_url` for one agent's calls only. Added because `tajonaso`'s 150 tools all point at one external server - without this, pointing them at a different HexStrike VM meant editing 150 rows instead of one field on the agent. Editable on the agent's edit page (Tools section) and shown on its detail page when set.

### Fixed (make check on a fresh clone)
- `make lint` and `make test` run backend tools with `--extra dev`, so `ruff`, `mypy` and `pytest` are installed (a plain `uv run` skips optional extras). The frontend targets (`lint`, `test`, `build`, `dev-frontend`) run `npm ci` first when `frontend/node_modules` is missing. The AI tool list test now includes `get_status_delta`. README documents `make build` + `make run` as the way to run without `banana.py`, and marks `make check` as development-only.

### Added (AI Settings > Performance: a per-agent, per-model breakdown)
- A new **By agent and model** section, grouped by agent: for each agent, a small table of every model it has actually run with (calls, avg/min/max latency, tokens/sec) - `GET /api/ai-mode/performance`'s new `by_agent_model`, `backend/app/llm/performance.py`'s `agent_model_latency_rows`, grouped by `(agent, model)` rather than either alone. The existing "By agent" (blended across an agent's models) and "By model" (blended across a model's agents) tables are unchanged and sit alongside it - this fills the gap where an agent that switched models had its per-model differences hidden in a blended average.

### Added (Telegram: a setting for the automatic AI-report push)
- `TelegramConfig.notify_ai_reports` (default on), a new checkbox on Settings > Telegram: controls whether a report saved by any AI Mode agent's `save_report` - an explicit `/report ai`, a scheduled reporter run, or an automatic escalation chain (`reviewer` finds something -> `bellaco`/`sinverguenza` investigate -> `reporter` writes it up) - is automatically pushed as a PDF to the allowed Telegram chats. Off: the report is still saved and visible on the Reports page, it just isn't pushed. Added after a report of "the chat assistant is automatically notifying me" turned out to be this push (unrelated to the chat assistant, which never notifies proactively) with no way to turn it off..md`.

### Added (Chat assistant: read-only by default, "god mode" opt-in, enforced server-side)
- `AssistantConfig.full_access` (default **off**), editable on the Chat assistant tab (AI Mode > Settings): off, the assistant is offered only its read tools (`READ_ONLY_TOOL_SCHEMAS`) and any write tool is refused server-side (`dispatch_tool_call(..., full_access=...)`) even if the model somehow asks for one anyway - a hallucinated or out-of-schema tool call is not enough to bypass it. On ("god mode"), every curated tool is available, matching the previous always-on behavior. The system prompt states the active mode plainly. Neither mode grants anything beyond the existing curated, no-delete tool set - deletes and credential/integration/settings mutation remain categorically absent from the tool list either way..md`.

### Added (AI Settings > Performance: reset button, a "by model" breakdown, and a model-picker hint)
- The Performance tab gets its own **Reset stats** button (`POST /api/ai-mode/performance/reset`, a new `AiModeSettings.performance_reset_at` cutoff) - unlike Cost's reset, this never deletes anything: it just moves the point `llm/performance.py`'s queries filter on, so Run History and every past trace are untouched. Mirrors Cost's "Counting since..." wording.
- A new **By model** table, alongside the existing per-agent one: the same latency/throughput figures, but grouped by model across every agent that has used it (plus which agents those are) - so two models can be compared head to head, independent of which agent happens to run which today.
- The agent edit page's Model field now shows a one-line hint for whatever model is typed there: its recorded average latency, tokens/sec and call count (and which agents produced them) if it has history, or "No performance history yet for this model" if not - so switching a model is an informed choice, not a guess, without leaving the edit screen.

### Added (AI Settings: Cost tab moved here; new Performance tab)
- The **Cost** tab moved from AI Mode Single to **AI Settings** (`/ai/config?tab=cost`) - same `CostPanel`, no behavior change, just relocated next to the other AI Mode settings rather than next to one specific run page. AI Mode Single lost its tab bar entirely now that Cost is gone from it (it only ever had the one other tab, Run).
- A new **Performance** tab (`/ai/config?tab=performance`, `GET /api/ai-mode/performance`, `backend/app/llm/performance.py`) answers "is one agent slower than another, and by how much" - per agent: the model(s) it has called, call/error counts, average/min/max latency per model call, and output tokens per second (a throughput figure comparable across models, unlike raw latency alone). Built from `ai_run_steps` (the same per-step trace Run History reads) rather than the `llm_usage` counters Cost uses, so no migration was needed - but also means clearing run history or an AI Mode reset clears this too, unlike Cost's counters..md`.

### Added (AI Mode: per-agent run time limit; chat assistant settings page clarifies its read/write scope)
- Each agent can now override the run-wide time limit for itself (`AiAgent.max_run_minutes`, 0 = use `AiModeSettings.max_run_minutes`, editable on the agent's edit page as "Run time limit"). A new per-agent deadline sweep (`_agent_deadline_sweep`, `backend/app/llm/orchestrator.py`) stops an individual agent once its own budget elapses - the same mechanism the "Stop agent" button uses - while the rest of the run continues; the run-wide backstop is automatically extended to cover the largest configured override so it never cuts a longer-budgeted agent off early. Fixes four pre-existing test failures exposed by the earlier cross-agent-subscriptions change (bellaco/sinverguenza now also reacting to `result.reviewer`/`result.discoverer` meant several narrowly-scoped tests needed to disable them explicitly too).
- The Chat assistant tab (AI Mode > Settings) now states explicitly what the assistant can and can't do: it can read platform state and perform its curated safe write actions (accept/ignore discovery candidates, create/update services, update devices, trigger scans, toggle alert rules), but has no tool that touches any system/platform setting - a deliberate limit for now, not a permanent one.

### Changed (AI Mode: more concise prompts for weaker/self-hosted Ollama models; bellaco reports OS/hardware/patch level)
- Cut every agent's default/seed system prompt further (`discoverer`, `reviewer`, `bellaco`, `sinverguenza`, `reporter`, and the shared inspection-instructions block) to reduce the tokens a self-hosted Ollama model has to process per turn - same instructions, tools and conditional branches, substantially fewer words; `reporter`'s prompt is now written directly instead of concatenated onto the legacy pre-security-agents text (the frozen `LEGACY_*`/`*_PRE_REVIEWER`/`*_WITH_MAESTRO` constants used by existing backfills are untouched).
- `bellaco` now also gathers and reports each host's OS and hardware (`uname -a`, `/etc/os-release`, `/proc/cpuinfo` on Linux; `Get-ComputerInfo` on Windows; `/nodes/<node>/status` on Proxmox) and patch level, alongside its existing load/disk/failed-service/pending-reboot checks - its final answer now has an OS/Hardware and a Patch level line per host, not just Severity/Finding/Recommendation.

### Changed (AI Mode: simpler prompts, bellaco/sinverguenza/reporter react to discoverer and reviewer)
- Shortened the default system prompts for `discoverer`, `reviewer`, `bellaco` and `sinverguenza` - same instructions and tool usage, tighter wording.
- `bellaco` and `sinverguenza` now also subscribe to `result.reviewer` and `result.discoverer`, and `reporter` additionally subscribes to `result.discoverer` (it already had `result.reviewer`) - the whole team now reacts to a plain discovery/review pass, not only an explicit task or reviewer's narrow `task.sinverguenza` escalation. To keep this from firing a full investigation on every routine pass, `bellaco`'s and `sinverguenza`'s prompts (and `reporter`'s existing branch) now reply briefly and do nothing further when the message is just a routine result with nothing wrong. Existing installs are backfilled once (`cross_agent_subscriptions_seeded`), additive only; a fresh install seeds the new subscriptions directly.

### Changed (AI Mode: discoverer finds open ports, reviewer identifies and records the services)
- `discoverer`'s default prompt no longer runs `nmap -sV` (slow service/version identification) or calls `record_service` itself - it now does only the fast part (`nmap -Pn -sT -T4 --open`) and hands off what it found via a new tool, `report_open_ports(ip, ports)`. The orchestrator automatically announces this on a new topic, `discovery.ports.found` (mirroring the existing `discovery.service.found` announcement), which `reviewer` now reacts to instead: it runs `nmap -sV` scoped to exactly those ports, falls back to `run_nc` for anything nmap can't identify, and calls `record_service` itself. `reviewer`'s loop limit rose from 6 to 20 to cover the extra calls per host. Existing installs are backfilled once (additive tool grants that never remove a customization; `subscribes`/prompt/loop-limit upgraded only where each was never edited independently); a fresh install seeds the new behavior directly.

### Changed (AI Settings: "How it works" explains timing and concurrency)
- Added a "Part 3: timing and concurrency" section to `/ai/learn`: agents run as independent, concurrent loops on one event loop (not sequentially), react only to messages in their own queue rather than calling each other, and are bounded by three separate limits - a per-provider model-call gate (Ollama/OpenRouter, each independently configurable), a tool-call gate, and three levels of time limit (per run, per agent's loop, per model call). Also notes that automatic target selection skips networkless and Inactive devices, and adds glossary entries for event loop, concurrency gate and activity. Documentation only - no behavior changed.

### Changed (AI Mode nav renamed; per-agent Start can take an explicit target)
- Sidebar: "AI Run" -> "AI Mode Single", "Workflow" -> "AI Workflow", the "AI Mode" submenu group (History, Bus, Map, Settings, Tools and guardrails, How it works) -> "AI Settings". Purely a label change - routes, behavior and the Settings page's own title are unchanged.
- The per-agent Start button (Agents page / agent detail) can now take an explicit target and task, same as the AI Mode Single page's free-text targets already could - the agent runs against that host even if it was never discovered on its own (validated only against the configured network/loopback, same restriction `run_nmap`/`run_nc` already apply). `POST /api/ai-mode/agents/{id}/start` takes an optional `targets`/`message` body; when the agent is resumed mid-run rather than starting a fresh run, the target is published straight to it as a task message.

### Added (Reports: delete all at once)
- A "Delete all" button on the Reports page (next to "Create report now"), prompting for confirmation and clearing every saved report in one call. New `DELETE /api/reports` endpoint alongside the existing per-report `DELETE /api/reports/{id}`.

### Added (Devices: an "Inactive" column)
- A device that has been down and unseen for more than 3 days (`reachability.INACTIVE_AFTER`) is now marked **Inactive** - a dedicated column on the Devices page and an Activity row on the device detail page - distinct from the live up/partial/down/unknown status, which only reflects the single most recent check. AI Mode's automatic target selection skips inactive devices, same as it already skips devices whose network was deleted; a device recovers immediately (one successful check clears the flag) and the regular reachability/poll loop keeps checking it either way, so nothing needs to "rediscover" it. Fixed a related bug along the way: an integration-backed device (SSH/Proxmox) had its `last_seen_at` bumped to "now" on every poll attempt, success or failure, making it meaningless as a staleness signal - it now only advances on a successful poll, matching how plain reachability checks already worked.

### Fixed (AI Mode: a deleted network's devices kept being auto-scanned)
- A run started with no explicit targets (a manual "Start now" with nothing typed, or a scheduled run) selected scan targets purely from the `Device` table with no network scoping at all. Deleting a Network doesn't delete its Devices - they become unassigned (`network_id` cleared) - but since the selection query never looked at `network_id`, those orphaned devices kept being targeted forever; adding a network had no effect either way, since target selection was never network-aware to begin with. Fixed by having both paths only select devices still assigned to a configured network, and by giving a manual start the same rotating, network-scoped selector a scheduled run already used (`next_targets`) instead of a static, unordered `LIMIT max_targets` - so devices beyond the cap, including ones newly added via a new network, now get reached too over successive starts instead of never being reachable at all once the device count exceeds `max_targets`.

### Changed (AI Mode: `maestro` retired, `sinverguenza` absorbs forensics and VirusTotal)
- The `maestro` agent is removed - its forensic scope (timeline, artifacts, hashing) and optional VirusTotal lookups are folded into `sinverguenza`, which now investigates security incidents *and* forensics in one simplified, read-only job: it never writes its own report (no `save_report`), it publishes a finding as its final answer and `reporter` turns that into a report, same as before. VirusTotal stays opt-in (an administrator still enables `virustotal_lookup` per agent). Existing installs get `maestro` deleted automatically once on upgrade, with any VirusTotal permission it had carried over to `sinverguenza` first; a fresh install never creates `maestro`.

### Added (Devices: scan-all and network filter)
- **Device detail page**: a "Scan all services" button next to the Services list, with a description of the mechanism (nmap port scan, then each known service re-checked with the tool matching its type - HTTP request, TCP connect, or DNS/DHCP probe). Reuses the existing device-level rescan already used as a bulk action on the Devices page; nothing new on the backend.
- **Devices page**: a "Filter by network" dropdown next to the status filter, listing each network with its device count plus an "Unassigned" option, so you can see devices per network without scrolling the Network column.

### Added (banana.py: one command after a git pull)
- `python3 banana.py` at the repo root rebuilds `frontend/dist` only if its source changed since the last build (a timestamp comparison, a no-op most of the time), then runs `uv run banana` - which already syncs the backend virtualenv and applies every pending migration on its own. Replaces `make build && make migrate && make run` as a single command safe to re-run after every pull. `make build`/`make migrate`/`make run` are unchanged and still work individually.

### Changed (AI Mode: higher default loop limits)
- `AiModeSettings.max_iterations` (the "Loop limit" `discoverer` inherits on first seed, and the single-agent AI Mode default) raised from 15 to 30; `sinverguenza`'s own seeded loop limit raised from 25 to 45. Observed live against a real 7-host LAN scan: `discoverer` hit 15 iterations before finishing all seven `run_nmap` calls, and `sinverguenza` hit 25 mid-investigation (`list_inspect_targets`, `http_inspect`, `ssh_readonly`, file reads) before reaching a verdict - both finished cleanly once raised. Existing installs' current `max_iterations` value is only bumped if it is still at the old default (15), same "leave a customized value alone" rule the other backfills use.

### Fixed (AI Mode: reviewer was a dead end)
- Starting a run only ever ran `discoverer` + `reviewer` - `reporter`, `bellaco`, `sinverguenza` and `maestro` stayed "waiting" forever, because nothing was wired to reach them after `reviewer`. `reviewer` now hands a bad finding off to `sinverguenza` (`publish_message` to `task.sinverguenza`, newly allowed in its `publishes`) instead of its result going nowhere; a plain "confirmed" escalates nothing. `reporter` now also subscribes to `result.reviewer` so a sanity-check is visible on the Messages page, but only acknowledges it rather than writing a report. Backfilled once for existing installs, same pattern as the earlier security-agent/form-tool seeding.

### Added (generic_ssh: Windows command family)
- `generic_ssh`'s OS detection now distinguishes Windows from Linux by exit status (Win32-OpenSSH's default cmd.exe shell has no `uname` builtin) and polls Windows hosts with `wmic`-based CPU/memory/disk commands instead of falling back to broken Linux commands. Validated live against a real Windows 11 OpenSSH host.
- The `ssh_readonly` agent tool now works against a Windows-detected `generic_ssh` integration too: it reuses `winrm_readonly`'s PowerShell cmdlet allowlist, wrapped for cmd.exe.

### Changed (trusted-LAN defaults: WinRM TLS, SSH host-key changes)
- `windows_winrm`'s `verify_tls` now defaults to `false`: a home-LAN Windows machine self-generates its own WinRM certificate with no shared CA to verify against, and the credential wallet's own probing already ignored it for the same reason. Set `verify_tls: true` with `tls_ca_pem` for a host with a real, stable certificate worth pinning.
- A changed SSH host key (an already-trusted host now presenting a different one) is re-pinned automatically by default instead of pausing monitoring until a human re-approves it - routine on a LAN that reassigns IPs to new/reimaged machines. Two new toggles, both on by default, make this optional: `ssh_hostkey_auto_repin` (Settings > Discovery; governs auto-login's wallet provisioning) and `auto_repin_host_key` (per `generic_ssh` integration; governs ongoing polling and the `ssh_readonly`/`apply_updates` agent tools). Turning either off restores the previous strict-pinning behavior.

### Added (AI Mode: concurrency limits, form submission, OS-aware SSH)
- **Per-provider model-call concurrency caps** (AI Mode > Settings > General): "Max concurrent Ollama calls" (default 2) and "Max concurrent OpenRouter calls" (default 4) bound how many agents may have a model call in flight to the same provider at once, independent of the existing per-turn tool-call concurrency limit. Protects a single consumer GPU from being asked to serve more concurrent requests than it can handle.
- **`submit_http_form` agent tool**: lets `bellaco`, `sinverguenza` and `maestro` GET or POST a form's fields to a web service on a configured network (or loopback), using `httpx` with no certificate verification (home services often self-sign). Restricted to the same network guardrail as `run_nmap`/`run_nc`; approval follows the agent's own "Human in the loop" setting. Existing installs get it backfilled onto the three stock security agents once.
- **`generic_ssh` detects the remote OS** (`uname -s`, once per integration, cached like the pinned host key) and picks a matching command set; Linux is the only implemented family today, with an unrecognized answer falling back to it with a logged warning rather than failing the poll.

### Changed (Workflow page: live activity, navigation, legend)
- Each node's ring now shows real-time activity while a run is active - pulsing green while waiting on a model reply, steady blue while running tool calls, amber while held for human approval - instead of one coarse "working" indicator.
- Clicking an agent's name/role opens its full edit page; the Active switch and Run/Stop button no longer navigate when clicked.
- An edge animates only while a message is actually moving along it or queued at its destination, instead of for the whole time the source agent happens to be busy.
- A legend above the canvas explains the ring colors and edge convention; layout gets a light lane offset when a layer gets crowded.

### Changed (integration rename)
- **`linux_ssh` renamed to `generic_ssh`** everywhere (type, module, UI label "Generic (SSH)"), with a data migration for existing integrations. The name now matches the OS-detection seam above; behavior for existing Linux hosts is unchanged.

### Changed (agent prompt visibility)
- **Agent edit page**: when an agent's system prompt is empty, the box now shows the default discovery prompt as a placeholder instead of looking blank.

### Added (network removal)
- **Networks page**: a Delete button per network. Its devices and discovered candidates are kept and become unassigned (previously the API delete left candidates pointing at the removed network).

### Added (tunable limits for slow models)
- **Chat assistant** (AI Mode > Settings > Chat assistant): "Model calls per chat turn" (default 8, was a fixed 5) and "Model call timeout" (default 120 seconds, was a fixed 60). The "limit reached" message now says how many calls were allowed and where to raise it.
- **Agents' default** (AI Mode > Settings > General > Default LLM for agents): "Model call timeout" moved here from the schedule form, now up to 1800 seconds.
- **Per agent**: "Model call timeout" on the agent edit page (0 uses the default), next to the existing loop limit (model calls per message).
- Test connection uses the timeout from the form, so a slow model is not reported as failing. New migration `b1c2d3e4f5aa`.

### Fixed (agent failures)
- `run_nmap` output now says when nmap skipped a host because of its host timeout, so a model does not report it as having no open ports.
- An agent that fails (for example a model call that times out) now publishes an incomplete result on its result topic, so the agents waiting for it start and the trace shows why, instead of the rest of the workflow silently never running.
- `http_inspect` errors name the URL and tell the agent not to retry the same service.

### Added (token usage and cost)
- AI Run > **Cost** tab: tokens in and out and model calls in total, per agent (the chat assistant counts as one) and per model, the largest single context used overall and per agent, a per-day table, and a reset button. Every agent and chat model call is counted (`llm_usage` table, migration `b1c2d3e4f5ad`); verify and test-connection calls are not.
- "Choosing a model": loads OpenRouter's public catalog and ranks tool-calling models whose context fits the largest call by what the counted tokens (and the 30 day rate) would cost; Ollama models show as local with a note to set `num_ctx` above the largest context.

### Added (OpenRouter for agents)
- AI Mode > Settings > General: **Provider** (Ollama or OpenRouter) and an API key for the agents' default LLM; each agent has its own **Provider** and key on its edit page (empty uses the default). The key is stored as a credential and read for each model call; run snapshots hold only the credential reference. Verify and Test connection use the key. Migration `b1c2d3e4f5ac`.
- An agent on a different provider than the default must set its own model (the default model name belongs to the other provider).
- Fixed: saving an agent from the UI reset its per-agent model call timeout to the default.

### Fixed (AI runs on a home LAN)
- A TLS banner read reset by the peer no longer aborts the agent; it comes back as a failed tool result.
- The tool calls of one model reply run concurrently (4 at a time) instead of one after another, so ten slow scans no longer take ten minutes.
- `run_nmap` is aggressive for LAN traffic: 40 s hard limit and, unless the model chose its own, `-T4 --host-timeout=30s --max-retries=1 --max-rtt-timeout=500ms`. The timeout result explains what to do.
- The per-run bus message cap is 500 (was 50): a sweep that records 45 services used up the cap, so the reviewer's and discoverer's results were refused and later agents never started.
- `list_inspect_targets` no longer offers SSH integrations that have no host; agents picked them and every command failed with "key is not pinned yet".
- Networks form shows the server's validation error; validator messages drop pydantic's "Value error, " prefix. The discoverer's default prompt asks it to batch tool calls.
- A single 500/502/503 from the model server is retried once before the agent fails.

### Fixed (browser QA)
- Deleting a device no longer leaves its discovery candidate and services pointing at a dead device id. The host is provisioned again on the next scan, its services are re-linked by IP, and `record_service` no longer creates orphan services. Migration `b1c2d3e4f5ab` repairs existing rows and names unnamed integrations after their type.
- Devices, networks, services and integrations reject an invalid IP, CIDR, VLAN, URL, port or empty name. A scan that cannot start (bad or oversized CIDR) now shows its error on the Networks page.
- The run trace flags repeated timeouts and non-zero exits (`exit_code`) as a stuck tool, not only `error` responses.
- Agent names are checked in the form with a readable message; Add device and Add service are disabled until a name is entered and show the server error; deleting a device no longer triggers 404 refetches.

### Fixed
- Starting a run (manually or from the loop) with no known devices no longer fails with "No targets". When a network is configured the run starts with an empty target list and the entry agent is told to sweep every configured network with `discover_hosts` itself, then probe and record what it finds. With neither devices nor a network it still refuses, with a clearer message.

### Changed
- Choosing OpenRouter in AI Mode > Settings > Chat assistant fills in `https://openrouter.ai/api/v1` and `nvidia/nemotron-3.5-lightning:free`; going back to Ollama restores the saved values.

### Changed (Maintenance menu)
- The Maintenance sidebar group has two plain entries, About and Audit Log. The Reset AI Mode button moved from AI Mode > Settings > General to the About page as **Start from scratch (AI subsystem)**. Fixed a race in the AgentsPage delete test that made it fail now and then.

### Changed (separate LLM settings)
- The chat assistant and the agents no longer share one connection. AI Mode > Settings > General has a **Default LLM for agents** card (Ollama host and model, with Load models and Test connection); agents with no host or model of their own use it. The Assistant tab is now **Chat assistant** and only affects the chat panel and the Telegram bot. New `llm_base_url` and `llm_model` columns on `ai_mode_settings` (migration `b1c2d3e4f5a9`), filled from the existing chat assistant host and model so current setups keep working. Agents no longer fail when the chat assistant is set to OpenRouter.

### Added (connection test)
- **Test connection** button on AI Mode > Settings > Assistant (`POST /api/assistant/test`) for Ollama and OpenRouter. It uses the values in the form, saved or not, and checks that the host answers, that the OpenRouter key is accepted, that the model exists, that it replies in time (warning after 20 seconds) and that it can call a tool, which agents depend on. A typed key is used once and never stored. For OpenRouter it notes that AI Mode agents run on Ollama. The agent Verify screen text now says it also calls the model.

### Added (clean-up and audit log)
- **Clean up data** card on the About page with a confirmed Clean button for reports, events, alerts, the bus, AI run history and metrics history (`DELETE /api/maintenance/{target}`, counts from `GET /api/maintenance/counts`). Alert rules, devices, services and settings are never touched. Bus and AI run history are refused (409) while a run is active.
- **Audit log** (About > Audit log): every successful POST, PUT, PATCH and DELETE under `/api` by a signed-in user is recorded with time, user, method, path and status. Request bodies are not stored. It has its own Clean button (`GET`/`DELETE /api/audit`); cleaning is itself recorded afterwards. New `audit_log` table (migration `b1c2d3e4f5a8`).

### Changed
- The red "internet access is enabled" banner is replaced by an Internet ON icon in the top right (OFF while the kill switch is engaged). It links to the kill switch card in Settings.

### Added (Bus page)
- **Bus** page (`/ai/bus`, AI Mode > Bus) for seeing how pub/sub routing works. The tab is kept in the address (`?tab=`).
  - **Routing table**: one row per topic, one column per agent, showing which agents may publish it and which listen, with the deciding pattern on hover. Also lists the topics published by the app itself (tasks by the human, `discovery.service.found` by the orchestrator), a "things to check" list (a published topic nobody reads, subscribers that are all switched off, a subscription no agent can ever reach) and a topic tester backed by `GET /api/ai-mode/bus/route?topic=`, which answers with the server's own matcher.
  - **Queues and health**: gauges for the run's message, hop and time limits (amber at 80 percent, red at the limit), a per-agent table of working, queued, waiting-for-you and dropped counts, approvals waiting for a human (flagged past the 10 minute timeout) and a problems list of rejected messages and deliveries dropped when an agent was stopped, from `GET /api/ai-mode/bus/health?run_id=`.
  - **Live flow**: one lane per participant, one column per message; a dot where it was published and an arrow into each receiving lane, coloured by delivery outcome. Filter by conversation, replay with a slider, click a dot for the message.
  - **Conversations**: each conversation (one `correlation_id`) with its participants, deepest hop and duration, messages indented by hop.
  - **Topics**: per-topic message counts, publishers, recipients, delivery outcomes (handled, queued, held, rejected, dropped) and last message for the selected run or every run, from `GET /api/ai-mode/bus/overview?run_id=`; click a topic for its latest messages.

### Added (workflow canvas, run log, continuous loop, auto-accept)
- **Workflow** page (`/ai/workflow`, Intelligent Ops): agents as boxes on a canvas (`@xyflow/react`) with arrows derived from what each agent publishes and each subscribes to. Per agent: an Active switch (inactive agents are left out of runs), Run and Stop for that agent alone, live state, and a draggable position that is saved (`ai_agents.workflow_x/y`, `PATCH /api/ai-mode/agents/{id}/workflow`). A Loop trigger box turns the continuous loop on and sets its pause. Agents stay independent through the bus; they still share one run at a time.
- **AI Run** tab is now one live log in the style of Messages: bus messages, model calls, tool calls and errors from every agent merged in time order, with run totals, a run picker, run controls, pending approvals, and filters by agent, kind and text. Each row expands to a plain-language explanation and the raw detail.
- **Continuous loop**: the schedule's pause is now counted from when the previous scheduled run finished, so runs can never queue up and the model is never overloaded. While the loop is on (and AI Mode is enabled) a loop icon is shown in the top bar, spinning while a run is active; it links to the Workflow page.
- **Auto-accept services** (`discovery_settings.auto_accept_services`, off by default): a newly seen service candidate becomes a monitored Service immediately, with the same type and config the Discovery page pre-selects. Toggle on the Discovery page.

### Fixed
- The Master Discoverer only ever received device IPs, so a configured network with no devices yet was never mentioned to it. Every run now snapshots the complete list of configured networks (name, CIDR, device count) and the entry agent's task lists them, flagging empty ones for a `discover_hosts` sweep.

### Added (Master Discoverer: find new hosts, not just probe known ones)
- New agent tool `discover_hosts(cidr)`: ping/port-sweeps a whole CIDR for hosts not already known, through the same `DiscoveryService` funnel a Networks-page scan uses (new `discover_hosts` found a Device/Service the same way). Previously `run_nmap`/`run_nc` only ever touched one IP already inside a configured Network, so the discoverer could investigate hosts it was told about but never find new ones itself. Always allowed inside a configured Network (up to that scan's existing 1024-host limit); outside one, only if the new `AiModeSettings.allow_undefined_network_scan` is turned on (off by default) and the CIDR sits entirely inside RFC1918 private space (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16), capped at the separate, smaller `undefined_scan_max_hosts` (default 256) since that range was never vetted by an administrator. `network_scanner.py`'s per-host sweep was extracted into a reusable `scan_cidr(databases, cidr, network_id=None)`, with `scan_network()` now a thin wrapper around it - no behavior change for the existing Networks-page scan path.
- AI Mode > Settings gained a **Discovery** tab for the two settings above.
- AI Mode > Settings gained an **Assistant** tab: the chat assistant's provider/host/model/API-key form, previously only reachable as an inline drawer inside the floating chat panel, is now here instead (the panel's gear icon links to it). The Master Discoverer's own model/prompt/tools fields, previously duplicated on this same Settings page (mirrored onto the `discoverer` agent on save) and on its own page under Agents, are no longer shown on Settings at all - edit them in exactly one place, `/ai/agents/discoverer/edit`.
- The AI Mode schedule's interval (`schedule_interval_minutes` -> `schedule_interval_seconds`) is now set in seconds, not minutes, with a floor of 30s instead of 5 minutes, and the ticker that checks it dropped from 30s to 5s - the same "start a run automatically, never overlapping one still going, bounded by the time limit and devices-per-run caps" mechanism now doubles as a genuine continuous loop when the interval is set low, not just an occasional sweep.

### Added
- `Verify` (`POST /api/ai-mode/agents/verify`) now times a real, trivial completion call against the agent's configured host/model, warning if it takes more than 20 seconds and failing if it never responds within 45 - an unusably slow self-hosted model (CPU-only, a contested GPU, too large for the hardware) previously only revealed itself after a real run timed out mid-investigation. `call_chat_completions` gained an optional `max_tokens` to keep this check cheap.
- A run's trace now flags when an agent has failed the same tool call 3 or more times in a row ("⚠ N failed <tool> calls in a row - may be stuck"), distinguishing a genuinely stuck agent from ordinary model latency - confirmed against a real historical run that repeated a failing `run_nc` call 11 times in a row.

### Fixed
- If `reporter` itself fails before producing anything (e.g. its own LLM call times out), the run previously just ended in `status: error` with nothing salvaged. It now falls back to a plain, non-agent Markdown report (the same renderer the manual "Save report" button uses) built from the current network snapshot, labeled as an automatic fallback, so a run that gets this far still leaves something behind.
- `virustotal`'s `validate_config` only checked the API key's shape (64 hex characters), never whether it actually works — a well-formed but wrong or revoked key passed creation and only failed later as `"VirusTotal rejected the API key"` the first time an agent used it (found during a live end-to-end test, It now makes a real call to VirusTotal at creation time, same fail-fast pattern already used for `linux_ssh`/`proxmox`/`windows_winrm`.
- A run's `targets` list and a free-text `message` were flattened into one undifferentiated JSON blob sent to the entry agent, so a message like "check every reachable host" alongside a narrower `targets` list left the model to guess which was authoritative (it reasonably picked the explicit list, but nothing told it to, and the ambiguity wasted an entire run in testing). The target list is now always spelled out on its own line, explicitly marked as authoritative regardless of the task text's wording.
- When `bellaco`/`sinverguenza`/`maestro` exhausted its iteration budget without a real conclusion, `reporter` had nothing but a generic "Stopped at the iteration limit." to go on and would guess at which hosts to scope its snapshot by — twice, in testing, it guessed wrong and landed on the same unrelated real device from a different network, producing a plausible-looking report about the wrong host. The agent's actual target list now travels with that result, and `reporter`'s prompt now refuses to call `get_network_snapshot` or invent findings for an incomplete result, instead stating plainly that the investigation didn't finish.
- `reviewer` (and the `run_nc` tool generally) had no way to verify an HTTPS/TLS service it discovered - a plain `nc` connection to a TLS port returns nothing, since no handshake happens, and `reviewer` would retry the identical approach repeatedly until it ran out of turns. `run_nc` now takes an optional `tls` argument that completes a real TLS handshake (same no-verification reasoning as discovery's own `tls_probe.py`) before reading the response.
- A saved report's title could end up containing raw markdown heading syntax (e.g. `## Investigation Report: ...`) when an agent passed its own heading as the plain-text title to `save_report`. Leading `#` markers are now stripped.
- `maestro`'s 30-iteration budget consistently ran out mid-investigation on a single host with a lot to look at, before it ever reached its own `save_report` step - raised to 45, and its prompt now explicitly tells it to budget roughly two thirds of its tool calls for evidence-gathering and then write up whatever it has, rather than exploring until it runs out of turns.
- Discovery's `suggest_integration_type` never suggested `linux_ssh`, for any host, regardless of OS — a port-22 host always showed no suggestion on the Discovery page even though the credential wallet's SSH auto-login already tries every `linux_ssh` wallet credential against any port-22 host with no OS check at all. Port 22 now suggests `linux_ssh` too, matching what auto-login already does: SSH eligibility is a protocol-level/port check, never gated on a guessed OS (Linux, Windows, or anything else running an SSH server).
- `linux_ssh`'s `poll()` and the `ssh_readonly` agent tool only ever supported a private-key credential, even though `probe_credential` (the wallet/fail-fast-creation check) already accepted a password too — a password-only credential passed integration creation, then permanently failed every background poll with a confusing "Invalid SSH key: 'private_key'" and could never be inspected by an agent. `SshCredential` now takes either a private key or a password, and a single `ssh_auth_kwargs` helper builds the right `asyncssh.connect` auth for whichever is set, shared by `probe_credential`, `poll()` and `run_command()`. The Integrations page's "+ New credential" form (already schema-driven) now shows both fields and labels the saved credential `ssh_key` or `ssh_password` based on which one was actually filled in.
- `run_nmap`'s `flags` argument only accepted a JSON array; a model that wrote it as a plain space-separated string (matching how the tool's own description shows the flags) had every character of that string treated as its own flag and rejected on the first `-`. Now accepts either shape.
- `run_nc` only accepted a `port` key; a model reaching for `ports` (the name its sibling tool `run_nmap` uses) silently failed every call. `run_nc` now falls back to `ports` when `port` is absent.
- `get_network_snapshot` had no way to scope its result and no size limit, so it always returned the entire device/service inventory — on an install with a large inventory, this single call was the dominant contributor to the AI agents' `ReadTimeout` failures. It now takes an optional `hosts` argument to scope the result, `reporter`'s prompt asks for it when summarizing a single host's result, and an unscoped call is capped at 50 devices as a backstop regardless of whether a model honors the scoping hint.
- The per-call LLM timeout was a hardcoded 120 seconds; self-hosted Ollama on modest hardware can genuinely need more than that even for a normal-sized request. It's now a setting (`AiModeSettings.llm_call_timeout_seconds`, AI Mode > Agents > Schedule and time limits), default unchanged at 120s.

### Added
- Run history (`/ai/runs`) now shows enough per run to triage without opening each one: Duration, Entry agent, and an Error/summary column (the failure reason in red, or the model's final summary) — previously a failed run only showed the word "error" in the list, so every one had to be opened individually to find out why.
- The seeded default agent (`discoverer`) now has a human-readable `display_name`, "Master Discoverer", shown throughout the Agents UI instead of the raw identifier; any agent can set its own `display_name` the same way. The internal `name` is unchanged and still used as the stable identifier (schedule, manual run, bus topics).
- `AgentEditPage` clarifies that an agent's own "Enabled" checkbox is independent of the global "Enable AI Mode" switch: the global switch is a kill switch for starting any run at all, while each agent's checkbox decides only whether that agent takes part once a run starts. The `AiConfigPage` ("Settings") description and card headings are reworded to make clear that page edits the Master Discoverer specifically, separate from the global switch sitting above it.
- Credential wallet: Host (and, for `linux_ssh`/`windows_winrm`, device) can be left empty when saving a credential on the Integrations page. The resulting Integration is tried against any host discovery finds that looks like a match, for every credentialed plugin (`linux_ssh`, `proxmox`, `adguard_home`, `homebridge`, `omada`, `windows_winrm`), not just `linux_ssh`'s existing per-network bindings. The first credential that authenticates auto-provisions a real integration..md`.
- Integrations page: an Enable/Disable toggle per integration, so a wallet entry (or any integration) can be paused without deleting it.
- Integrations now has a sub-menu: **Configured** (the existing page), **Credentials** (list every stored credential and delete it — there was previously no way to delete a credential from the UI at all) and **How it works** (plain-language explanation of every integration type and the credential wallet).
- `linux_ssh`, `proxmox` and `windows_winrm` now attempt a real connection/authentication when creating an integration with a host set (matching `adguard_home`/`homebridge`/`omada`, which already did this) — a bad host or credential fails immediately with a specific reason instead of succeeding and only showing up later as a polling error.
- The Device field (`linux_ssh`/`windows_winrm`) is now a picker over existing Devices by name, instead of a bare numeric id with no way to know what to type.
- Field-level hints (host, verify_tls, tls_ca_pem, token_id, site, use_https, device_id) across all 6 wallet-eligible plugins, shown automatically under each field.
- Small icons on the Integrations table's actions (Enable/Disable, Forget pinned key, Delete), each with a `title` tooltip explaining what it does.

### Changed
- Proxmox's credential now carries `token_id` alongside `token_secret` (`ProxmoxTokenCredential.token_id`), so a wallet credential is self-contained without a host's `config.token_id` to fall back on. Existing integrations with `token_id` in config keep working unchanged.

### Fixed
- Every API error response's `detail` (whether a plain string or FastAPI's own validation-error array) is now parsed and shown to the user — previously the Integrations page discarded it entirely ("Failed to create integration.", no reason), and every other page that already rendered `error.message` was silently showing the raw `{"detail":"..."}` JSON text instead of a clean message.
- Pydantic validation error messages (e.g. "host and device_id must both be set...") are stripped of their multi-line dump and the "For further information visit https://errors.pydantic.dev/..." footer before reaching the user.
- Integrations page: the "+ New credential" panel had its own Type dropdown (the credential_type enum) sitting right next to the integration Type picker above it, defaulting to `api_token` regardless of which integration type was selected — easy to mistake for the same field and easy to leave on the wrong value. The credential type is now derived from the selected integration type and shown as a note instead of a second dropdown. The Credential selector, previously squeezed to half width, is now full width.
- On a fresh clone without a `.env`, the dashboard returned `{"detail":"Not Found"}` instead of the login screen: the default frontend path was relative to the working directory (`backend/`). It now resolves from the repository root.
- `npm install` failed on a fresh clone (peer conflict between TypeScript 6 and the unused `openapi-typescript`), so the frontend was never built. The unused dependency is removed.

## [1.2.0]

### Changed (Agents tab)
- The Agents page is a list with search and a state filter, and a panel showing every setting of the selected agent in labelled sections, including who receives its results. The selection is in the address.
- Edit and Add agent open on their own screen with a bar that stays in view: Cancel, Verify, Save and Save and verify. Leaving with unsaved changes asks first.

### Fixed
- Sticky headers could never stick because the page's `<main>` was a scroll container; it now only clips sideways overflow. The agent edit bar and its verification panel stay in view while you scroll.

### Added
- Verify: `POST /api/ai-mode/agents/verify` checks an agent's settings (name, tools, change permission, Ollama host and model, prompt, publishing and readers, integrations each tool needs, internet and state notes) and shows a checklist. It never calls the model or reads a credential.

## [1.1.1]

### Fixed
- The browser tab showed no banana icon: the server answered `/favicon.svg` with the app's HTML page. Files that exist in the frontend build are now served as themselves; every other path still gets the app.

## [1.1.0]

### Added (security agents)
- Agents `bellaco` (performance, updates, OS health; may apply updates only with your approval), `sinverguenza` (security-incident investigation, read-only) and `maestro` (forensics, writes its own technical report). They report to `reporter`, which now subscribes to `result.bellaco`, `result.sinverguenza` and `result.maestro`. Existing installs get them once on upgrade.
- Inspection tools `list_inspect_targets`, `ssh_readonly`, `winrm_readonly`, `proxmox_get`, `http_inspect` and `apply_updates`, behind an allowlist (`llm/inspect_policy.py`); secret files and anything that writes, executes or follows are refused. SSH hosts must already have a pinned key.
- `allow_changes` per agent ("May change hosts"): the only way to hold a changing tool. Every call of a changing tool waits for human approval, whatever the agent's own approval setting.
- Windows monitoring over WinRM (`windows_winrm` integration).
- VirusTotal integration and opt-in `virustotal_lookup` tool (hash, public IP, public domain only; rate limited and cached). It counts as a web tool, so the red banner and the internet kill switch cover it.
- A user's guardrail regexes now also apply to the inspection tools.

## [1.0.1]

### Changed (automatic migrations)
- The app now applies pending Alembic migrations to all three databases at startup, so upgrades no longer need `make migrate` (it still works). A failing migration stops startup. Back up `backend/data` before upgrading, as before.

### Added (agent internet access)
- Agent internet kill switch: `PUT /api/system/internet-access {"blocked": true}` (System page, or the banner button) makes `web_search` and `fetch_url` refuse every call at once, including runs in progress. It is a separate endpoint from the discovery settings and no agent tool can read or write it; an AI Mode reset leaves it as is.
- A red banner on every page while any enabled agent has a web tool ticked (dark red while the kill switch is engaged), with a button for the kill switch. `GET /api/system/internet-access` reports the state.
- Opt-in agent tools `web_search` (DuckDuckGo through the `ddgs` package) and `fetch_url` (public http(s) pages only; private, loopback and link-local addresses refused, redirects re-validated). Each agent gets internet access only if these are ticked on the Agents page.

### Added (AI Mode reset)
- `POST /api/ai-mode/reset` and a Reset AI Mode button on the AI Mode Settings page: deletes every run, message, agent, custom tool, guardrail and setting, switches AI Mode off and re-creates the default settings and agents. Refused while a run is active. Recorded services are kept.

### Changed (new layout)
- The web UI follows the layout of the Omada Controller (observed on a read-only account) in Banana's own colors: a full-width brand top bar with refresh, theme and account menu; a collapsible sidebar with a platform-status box, labelled groups (Management, Monitoring, Intelligent Ops, Configuration, Maintenance) and an expandable AI Mode section; underline-tab page titles; summary tiles, a segmented status filter and a "Showing 1-10 of N records" pager on the Devices list; a dashboard with a health-score gauge, a radar, pending alerts, a 24-hour health trend (new `GET /api/overview/health-trend`), "Needs attention" and "Slowest services"; and a matching sign-in page. The icons are Banana's own outline set in the same style; no TP-Link artwork is used.

### Added (host names)
- Devices get their host name from more places than reverse DNS: the device's own answer to mDNS and NetBIOS questions, the name in its TLS certificate, and `hostname` over SSH for Linux integrations, with a configurable DNS server (Settings). Each name remembers its source, a more trustworthy source is never replaced by a worse one, and a name you typed is kept. Re-scans now update names (before, only the first sighting set one). New migration: run `make migrate`.

### Fixed (services behind self-signed certificates)
- An HTTPS service whose certificate cannot be verified (Omada, Proxmox and most LAN devices) was shown as down even though it answered. It is now up, with a note that the certificate is not trusted; a service that does not answer is still down.
- Proxmox, AdGuard Home and Omada (which send credentials, so they stay strict) now explain an untrusted-certificate error and say how to fix it; Proxmox gained `tls_ca_pem` like the other two.
- Rescan on a service, and Scan host on a device, now re-check the status of the monitored services instead of only re-fingerprinting them, and the Services page says what the status became.

### Security hardening (from the 2026-10-09 reviews)
- Custom AI command tools can only run a short list of diagnostics, with script/exec/file options refused.
- SSH host keys are pinned on first use for Linux (SSH) integrations ("Forget pinned key" re-keys a reinstalled host), and auto-login waits for you to approve a host's key before sending any password (Settings; on for new installs, off for existing ones). New table and settings column: run `make migrate`.
- AdGuard Home and Omada verify certificates by default; a device certificate can be pinned with `tls_ca_pem`. AdGuard has a new `use_https` field because `verify_tls` no longer selects https. Existing integrations keep their old behaviour.
- Cross-origin state-changing requests are refused; `BANANA_ALLOWED_HOSTS`; security headers; API docs off unless `BANANA_ENABLE_API_DOCS=true`; login lockout stored in the database.
- Default bind address is `127.0.0.1`. A new install keeps the master key in `secrets/` next to the data directory, and a group- or world-readable key file stops startup.
- MCP tool calls are recorded as events and no longer echo the URL in errors.

### Added (login and TLS)
- Dashboard login: the `admin` account (default password `admin`) must choose a new password at first sign-in, with no complexity rules; Settings > Account changes it later. Cookie sessions (`HttpOnly`, `SameSite=Strict`), scrypt password hashes, a short lockout after repeated failures, and every API route except health and login now requires a session. New migration: run `make migrate`.
- HTTPS is TLS 1.3 only, elliptic-curve certificates only (RSA is refused), AES-256-GCM only, with the OpenSSL 3.5 hybrid post-quantum key exchange (X25519MLKEM768) used when the client offers it.
- `make dev-backend` runs the production entrypoint (no autoreload); `make dev-backend-http` keeps autoreload over plain HTTP.

### Changed (device rescan)
- Scanning a device from the Devices page now sweeps every TCP port (1-65535, at most 256 sockets at a time) and fingerprints what is open with nmap, instead of only the common ports and the ones already known. A single service's Rescan on the Services page still checks only its own port. A host that drops packets can take a couple of minutes.

### Changed (publication)
- MIT license, a README, and one `.env.example` at the repository root (replaces `backend/.env.example`; `.env` is read from the root or `backend/`).
- The assistant and agent Ollama host and model are no longer hardcoded: `BANANA_OLLAMA_BASE_URL` and `BANANA_OLLAMA_MODEL` seed them on first run. The dev servers bind `127.0.0.1` unless `BIND_HOST` is set.

### Added
- Reports: a Reports page with network and services reports (devices, services per host with fingerprints, alerts, needs-attention), downloadable as PDF. A snapshot report is built from the database with no model; a new `reporter` agent (tools `get_network_snapshot`, `save_report`) writes a narrative one.
- Telegram bot (Settings > Telegram): talk to the chat assistant, `/status`, `/report` as PDF, `/report ai`, and alert changes pushed to allowed chats. Long polling, bot token encrypted in `credentials.db`, only allowed chat ids are answered.

### Changed
- Accent palette is now three banana colors (ripe, peel highlight, brown spot); primary buttons use dark text on ripe yellow and links use the brown spot for contrast.
- The device detail page now lists that host's services with everything the Services tab shows: port, fingerprint (product, version, extra info, banner, notes), status, latency, last check and source, with the Services tab's Monitor, Rescan, rename and Delete actions per service.

### Fixed (concurrency audit)
- Only one AI run can start: the "is a run active?" check and the run's creation are now one step shared by the Start button, the per-agent Start and the scheduler (simultaneous starts used to create several runs). 
- Only one scan per network at a time: the network is claimed before the first await, so the schedule and a click (or a double click) no longer scan it twice.
- Alert evaluation is serialized per (rule, entity), so a poll finishing while the sweep runs, or several targets of one integration, can no longer collide on the unique alert state (an `IntegrityError` that used to end the poller) or record the same transition twice.
- The poll loops survive a failed iteration (log and continue) instead of silently stopping monitoring of that service or integration target.
- Starting or reloading an integration is serialized per integration, and removing one while it starts discards what it started, so no untracked duplicate pollers.
- Scan, nmap follow-up and AI runs can no longer insert the same (device, port) service twice (upserts and device observations are serialized), and startup reconcile folds duplicates that already exist.
- The metrics writer no longer dies on a failed flush: it logs, keeps the batch (bounded) and retries; database connections wait up to 30 s for SQLite's write lock instead of 5 s, which matters while the size cap runs `VACUUM`.
- An AI agent that hits an unexpected error records it, keeps handling later messages, and the run ends as an error instead of reporting success. Error trace steps could not be saved (`request` was missing); fixed.
- The reachability job skips devices an integration already polls (an integration target or a `device_id` in an enabled integration's config), so two writers no longer fight over one device's status.

### Fixed (bug review)
- A service candidate can only be accepted once; accepting one that is already accepted or ignored returns `409` instead of creating a duplicate monitored service.
- One failing host no longer aborts a network scan, and one failing network no longer stops the others or the expiry clean-up. Failures are logged and counted (`failed_hosts`, `error` on `GET /api/networks/{id}/scan-status`, shown on the Networks page). `ping_host` answers False when `ping` is not installed instead of raising.
- Background scans (network scan, scan all, the assistant's scan tool, AI runs) are started through `app.background.spawn`: the task is kept alive, a failure is logged, and everything is cancelled at shutdown before the databases are disposed.
- A device first seen without a MAC and later with one (or the other way round) is one device, not two: when the fingerprint is unknown, a known address with the same IP is matched, the device learns the MAC and is fingerprinted by it from then on. A different MAC on a known IP is still treated as new hardware. Existing duplicates (same IP, at most one MAC, at most one managed device) are merged at startup; services, addresses, candidates and integration targets move to the survivor.
- An integration whose credential was deleted (or cannot be decrypted), or whose targets cannot be listed, is now set to `error` with an explanation instead of silently not being polled, so the failing-integration alert fires. A credential still used by an integration, a network auto-login binding or the chat assistant cannot be deleted (`409`).

### Changed (Save buttons)
- Every settings form now has its Save button in the top right corner of the form (new shared `SaveBar`): AI Settings (in the page header), Agents schedule and time limits, add/edit agent, add/edit tool and guardrail, Settings > Network scanning, About > Storage cap, and the assistant settings in the chat panel. Save is a real submit button, so Enter saves too, and it shows Saving..., Saved. or the error beside it. Network scanning settings used to save on every keystroke or blur; they now save when you press Save, and Scan now uses the saved values. `PageHeader` keeps its actions on the title row on narrow screens too.

### Added (per-agent control)
- Start and Stop buttons inside each agent's card. Stop cancels only that agent in the active run (queued messages are dropped, approvals it had pending are rejected, a running command is killed); Start brings it back, or, with no run active, starts a run with that agent first. Every agent now always listens on `task.<name>`. New delivery state `dropped`. `POST /api/ai-mode/agents/{id}/start|stop`.

### Fixed
- Toggling AI Mode on or off on the Settings page no longer overwrites the `discoverer` agent's prompt, model and tools; Settings only copies the fields it actually changed.

### Added (autonomous agents)
- Scheduler for AI runs (`llm/schedule.py`): every N minutes (5 to 10080) a run starts by itself, never overlapping an active one, covering the next batch of devices each time so every device is eventually visited. Settings: `GET/PUT /api/ai-mode/schedule`.
- Per-run time limit (`max_run_minutes`, default 30): any run, scheduled or manual, stops itself at the limit, keeps what it found and records `stop_reason` (`time_limit` or `manual`) and `started_by` (`manual` or `schedule`). Run history shows both.
- Live agent status on the Agents page (`GET /api/ai-mode/status`): each agent is working, waiting, paused, scheduled, stopped or disabled; an active-run banner with a time-budget bar, countdown, Pause and Stop now; "Start now"; the next scheduled run; and a schedule and time limit form. Migration `c3d4e5f60718` (run `make migrate`).

### Fixed
- `test_scan_ports_finds_open_and_skips_closed` hung forever: Python 3.12's `Server.wait_closed()` waits for every accepted connection to close and the test handler never closed its side. The handler now closes it; the full suite runs without exclusions.
- A dry run now still announces `discovery.service.found` (payload `dry_run: true`) so the other agents react and the pub/sub flow is visible without writing anything.
- Devices table: the Network and Last seen columns hide below 1536px wide so Status is never scrolled off screen; on phones the health chip is just a dot.

### Added
- Tests for the MCP client (handshake, session id, plain JSON and event-stream replies, server errors).

### Added (multi-agent AI Mode)
- Several configurable agents (`ai_agents`): each has its own prompt, Ollama host and model (with a "Load models" picker backed by `GET /api/ai-mode/ollama-models`), temperature, loop limit, tools, topic subscriptions, publish allow-list and human-approval mode. `discoverer` is seeded from the old single-agent settings, plus an example `reviewer`. Agents page to create, edit and delete them.
- In-process publish/subscribe bus (`llm/bus.py`) with topics, `*`/`#` wildcard subscriptions, message envelopes (correlation id, hops, reply_to), per-recipient delivery states and loop protection (hop, message and time limits). Every message is logged to `ai_messages` before delivery. New `publish_message` tool; recording a service is announced on `discovery.service.found` automatically; an agent's final answer is published as `result.<agent>`.
- Orchestrator (`llm/orchestrator.py`) replaces the single-agent loop: one asyncio task per agent, run ends when the bus is idle. Trace steps now record which agent produced them.
- Human in the loop: per-agent approval of outgoing messages and/or tool calls (approve, edit then approve, reject with a reason the agent sees), send messages as the human, pause, resume and stop a run. Unanswered approvals time out as rejected after 10 minutes.
- Messages page (log with delivery states, filters, conversation grouping, approvals, send-as-human), Map page (live agents and topics diagram, message counts, replay slider, inline approvals) and an expanded How it works page (single agent loop, pub/sub concepts, interactive topic matcher, replay of a real run's messages). Live updates through server-sent events (`GET /api/ai-mode/events`).
- Migrations `a1b2c3d4e5f6` and `b2c3d4e5f607` (run `make migrate`).
- "Model and prompt" is now "Settings" (on/off switch and the default agent).

### Added (PLAN1: UI, status accuracy, data management)
- Responsive shell: the sidebar becomes a slide-in menu below the `md` breakpoint, the main area can shrink (`min-w-0`) so tables scroll inside their card instead of misaligning the page, the chat panel never exceeds the viewport. Light/dark toggle in the header (pins `data-theme`; otherwise follows the OS). New banana logo replaces the generic glyph; the "Self-hosted - single process" footer is gone.
- Device status: a 60-second reachability job (`discovery/reachability.py`) pings devices nothing else polls (discovered, manually added other/Windows/network equipment) and falls back to a TCP connect on known service ports. Ping answers = up; ping silent but a service port open = degraded (shown as "partial"); neither = down. Linux/Proxmox devices keep their integration-poll status.
- Devices page redesigned: role (inferred from type, ports and fingerprints by `domain/roles.py` instead of showing "other"), vendor, network, services up/total, last seen; sortable columns, search, multi-select with Remove and "Scan services (nmap)", CSV export, and a status legend. `GET /api/devices` now returns `role`, `vendor`, `network_name`, `service_count`, `services_up`.
- Services page: "Group by network" (alongside group by host) and a per-row Rescan button. `POST /api/services/{id}/rescan` and `POST /api/devices/{id}/rescan` run nmap fingerprinting on demand (`discovery/rescan.py`) and return when finished.
- Network Map: selecting a service shows its full fingerprint (product, version, banner, source, time) and a "Re-fingerprint with nmap" button in the side panel instead of linking away.
- AI Mode: add, edit and delete your own tools (local command with `{target}`/`{port}` argv template, or an MCP server tool over HTTP) and guardrails (deny/allow regex applied to every custom-tool argument). Built-in guardrails stay code-only. `/api/ai-mode/custom-tools`, `/api/ai-mode/guardrails`; tables `ai_custom_tools`, `ai_guardrails`.
- About: security posture (auth, listen address, TLS certificate expiry, credential encryption, master key source and file permissions, data directory permissions), storage use per database file, and a configurable metrics.db size cap (default 512 MB; `max_db_size_mb`). Past the cap the 5-minute retention job deletes the oldest 20 percent of check results, samples and rollups and VACUUMs.
- `POST /api/system/reset` (body `{"confirm": "RESET"}`) deletes all devices, services, candidates and their history while keeping networks, integrations, credentials, alert rules and settings; exposed on About as "Start from scratch". Integrations re-create their devices on the next poll.

### Added (Network Map graph, AI Mode lab)
- Network Map (top-level nav, `/network-map`): an interactive graph in the style of VirusTotal Graph. `GET /api/topology` builds nodes (networks, devices, services, integrations) and typed edges (contains, runs, monitors) from existing data. d3-force layout with zoom/pan, drag-to-pin, click-to-inspect with a neighbors panel, double-click to fold a device's services, search highlight, kind/status/network filters. The per-network address grid stays under Networks.
- AI Mode section with its own submenu: Run, History, Model and prompt, Tools and guardrails, How it works. Runs and every step (model request, reasoning, tool call, raw output, duration, tokens) are now persisted (`ai_runs`, `ai_run_steps`) and shown as a trace with a plain-English line per step. Editable: model override, system prompt (with reset), temperature, max steps and targets, per-tool enablement; a dry-run mode lets the agent explore without recording. Guardrails stay hard-coded and are displayed, not editable. Replaces the in-memory run state and the `/api/system/ai-run` routes with `/api/ai-mode/*`.
- Tables on every page now scroll horizontally instead of being clipped (a bordered `overflow-hidden` card inside the scroll wrapper cut wide tables off).

### Fixed
- Services and devices were left unlinked: legacy `pending` device candidates (from before devices auto-populated) never became Devices, so every service found on those hosts had no device. They are now provisioned on the next scan, and startup reconciliation links orphaned services to the Device owning their IP and merges scan-created duplicates into the matching managed service.
- A failed LLM call with an empty exception message now reports the exception type and timeout instead of a blank error.

### Added (nmap service discovery, Settings, AI Mode)
- nmap service-fingerprinting wrapper (`discovery/techniques/nmap_scan.py`: `NmapTuning`, `fingerprint_services`): an unprivileged `nmap -Pn -sT -sV` connect scan over a host's already-open ports with aggressive timing (default `-T4`, 30s host timeout, 1 retry, version intensity 5), run as a background task per host once its ports are found open, bounded by a global semaphore so scans never block the event loop or the web UI.
- Discovered services now populate the Services tab directly as unmanaged `Service` rows (`managed=false`, new `port`, `source`, `fingerprint` columns), deduplicated per device and port. A "Monitor" button promotes one to a polled service. The supervisor no longer spawns tasks for unmanaged services.
- Settings page (System > Settings, `/system`): scan mode (automatic with interval, or manual), nmap on/off and tuning, "Scan all networks now" with live progress, AI Mode toggle and run panel. Backed by `GET/PUT /api/system/discovery-settings`, `POST /api/system/scan-all`, `GET /api/system/scan-status`. The old fixed 30-minute discovery job now ticks every minute and honours these settings live; a scan already running for a network is not started twice.
- Services page: server-side filters (status, type, monitored vs discovered, free-text search over name, fingerprint and device) and sortable columns, plus Port and Fingerprint columns. `GET /api/services` accepts `status`, `service_type`, `managed`, `source`, `device_id`, `q`, `sort`, `order`.
- Services page: multi-select with select-all, bulk Monitor / Stop monitoring / Delete (`POST /api/services/bulk`), per-row inline Edit (name, device) and Delete, and a "Group by host" toggle that groups rows under their device with group-level selection.
- Services created before the `port` column existed are backfilled at startup from their config, so scans match and fingerprint them instead of leaving them blank; default nmap version intensity lowered from 5 to 2 (a TP-Link web UI took 28s at 5), and concurrent fingerprint runs raised from 4 to 8.
- AI Mode (`llm/agent.py`, `llm/agent_tools.py`, `POST /api/system/ai-run`, `GET /api/system/ai-run`): an Ollama-driven tool-calling agent that runs local `nmap` and `nc` and records findings with `record_service` into Services. Fixed allowlist of nmap flags, single-IP targets restricted to configured network CIDRs (or loopback), no shell, bounded output and iterations, one run at a time, disabled by default. Uses the chat assistant's Ollama endpoint and model. A summary Event is written when a run ends.

### Added
- Plain-TCP banner grabbing (`backend/app/discovery/techniques/banner_grab.py`): identifies non-HTTP open ports (SSH/FTP/SMTP/etc.) by reading whatever a "server speaks first" service sends immediately on connect, with no bytes written. Pure stdlib `asyncio` - no nmap, no subprocess, no root/`CAP_NET_RAW`, always on (no settings flag). Result shown on the Discovery page as `raw_attributes.banner`. This is the nmap-free way to get service identification;
- Optional `nmap`-based OS/service fingerprinting during network scans (`BANANA_NMAP_OS_DETECTION_ENABLED`, default off): runs `nmap -O --osscan-guess -sV` against any host with an open port, best-effort layered on top of the existing hand-rolled probes. OS guess feeds `DeviceType.WINDOWS` classification at first-provisioning time only; per-port product/version is attached to the matching service candidate (`raw_attributes.nmap_service`) and shown on the Discovery page. Off by default because `-O` needs root/`CAP_NET_RAW` the systemd unit doesn't have, and each run costs real time per host —.md`.
- Live scan progress: `GET /api/networks/{id}/scan-status` reports `{status, total_hosts, scanned_hosts, started_at, finished_at}` for a network's in-flight or last scan (in-memory, not persisted - `backend/app/discovery/scan_status.py`). The Networks page now shows a real "Scanning… N/M hosts" progress bar per network, polling while scanning, instead of the scan button's old "Scanning…" label that only reflected the instantaneous `POST .../scan` request.

### Fixed
- `accept_service` now auto-links a service candidate to whichever `Device` already owns its IP (via `DeviceAddress`) when the request doesn't specify a `device_id` - which the Discovery page's "Accept"/"Accept all" never did. Previously every discovered service landed with `device_id=None`, so the Services table's Device and Vendor columns always showed "—" even though both columns already existed and the vendor lookup already worked.
- The Discovery page's `GET /api/discovery/candidates` listing no longer returns leftover/legacy `pending` **device** candidates (from before device auto-population shipped) into a view that only knows how to render and accept *service* candidates — accepting one always 404'd (`accept-service` only matches `candidate_type=service`), which could loop indefinitely on repeated clicks. The endpoint now accepts an optional `candidate_type` filter, and the frontend's discovery query passes `candidate_type=service`.

### Changed
- The visual theme is recolored again, from mango (orange-tinted canvas/surface/foreground) back to a neutral-gray canvas/surface with a single saturated banana-yellow/mustard accent — mango's full-surface tint read as neither light nor dark mode and felt dated rather than modern. Same accent-only-on-interactive-elements discipline, same `--accent-gradient` scope (wordmark badge + active-nav indicator), badge/status colors unchanged. Favicon updated to a flat banana icon in the new accent.

### Added
- An About page (`GET /api/about`, `AboutPage.tsx`, linked from a new "System" nav group): app version (`importlib.metadata`), Python version, platform, hostname, HTTPS status, and data directory. The IEEE OUI "Update vendor database" control moved here from the Discovery page, since it's a one-off system-level maintenance action rather than part of reviewing a scan's results.
- A "Accept all" button on the Discovery page: accepts every currently-listed pending service candidate using its own already-shown default service type/config, same as clicking "Accept" on each row — a frontend convenience over the existing per-candidate `accept-service` endpoint, not a new bulk endpoint.
- Discovered devices auto-populate: a never-seen-before host is now immediately provisioned as a real, `managed=false` `Device` (+ `DeviceAddress`) instead of waiting in the discovery review queue — Service candidates are unaffected and still wait for review. `DiscoveryService.record_device_observation()` now returns the resulting Device id.
- Auto-login on discovery: `Network`s can have an ordered list of credentials bound to them (`NetworkCredentialBinding`, `POST /api/networks/{id}/credentials`, surfaced on the Networks page). A scan trying every bound credential against any host it finds with SSH (port 22) open, in priority order; the first that authenticates auto-provisions a `linux_ssh` Integration and promotes the Device to `managed=true` (`backend/app/discovery/auto_login.py`). This is explicitly documented credential-spraying, accepted only for a trusted single-admin home LAN —.md`.
- A network map (`GET /api/networks/{id}/map`, `NetworkMapPage.tsx`, linked from the Networks page): one SVG cell per address in a network's CIDR colored by status (free/unmanaged/up/down/degraded/unknown), falling back to status counts above the existing 1024-address scan cap, plus a simple topology view grouping known devices by network.

### Changed
- Banana is now the only visual theme — the blue/banana toggle (`ThemeToggle.tsx`) is removed; banana's palette moved to `:root` directly. Light/dark still follows `prefers-color-scheme`.
- That one theme is recolored from banana (gold/yellow) to mango (vivid flesh-orange accent, warm peach canvas, deep mango-skin-brown foreground) — the product name stays "Banana", only the palette changed. A new `--accent-gradient` token (an orange-to-red mango-slice sweep) is used in exactly two places as the one deliberate bold touch: the sidebar wordmark badge and the active-nav indicator. Card/control corner radii increased slightly (0.75rem→0.875rem, 0.5rem→0.625rem) for a rounder feel; the favicon is now a mango instead of a banana. Status/severity badge colors are unchanged.
- The chat assistant's `accept_discovery_candidate_as_device` tool is removed (devices auto-populate now, so there's nothing left to "accept"); use `update_device` to classify/promote an auto-populated device instead. `accept_discovery_candidate_as_service` is unchanged.
- The Discovery page's review table no longer has a device-candidate row/accept flow — devices appear directly on the Devices page as soon as they're discovered.

### Added (earlier, still unreleased)
- IEEE OUI registry-based vendor identification: `backend/app/discovery/oui.py` caches the IEEE MA-L registry (`https://standards-oui.ieee.org/oui/oui.csv`) locally under `data/oui_cache.csv` and resolves a MAC's first 3 octets to a vendor name. Never downloaded automatically (only on demand, via `POST /api/discovery/oui/update` / the Discovery page's "Update vendor database" button); a discovered device candidate's `raw_attributes.vendor` and each accepted device's per-address `vendor` field surface the result.
- Two new generic `Service`-backed checks, scheduled exactly like `http_tcp`: `dns` (resolves a configurable name/record type directly against a nameserver via `dns.asyncresolver`) and `dhcp` (a best-effort RFC 2131 DHCPDISCOVER/DHCPOFFER reachability probe over stdlib `socket`, with a documented limitation around servers that only reply to UDP port 68).
- Three new credentialed `IntegrationPlugin`s, one-to-one against a single instance like `linux_ssh`: `adguard_home` (query/blocking stats via the AdGuard Home control API), `homebridge` (accessory count and best-effort host metrics via the Homebridge UI API's login-token flow), and `omada` (best-effort client/device counts via TP-Link Omada Controller's local API v2 —
- Discovery fingerprinting: network scans now add AdGuard Home/Homebridge/Omada's default ports to `COMMON_PORTS` and attach a best-effort, non-binding `suggested_integration_type` hint to a discovered service candidate's attributes when its HTTP probe result or port looks like one of these products (`techniques/fingerprint.py`). DHCP is deliberately not auto-classified —
- Frontend: `dns` and `dhcp` added to the Services page's service-type picker, each with its own minimal config fields (host/port/query name/record type for DNS; host/timeout for DHCP), following the existing `http`/`https`/`tcp` pattern.
- Frontend: the Integrations page's config/credential forms are now generated field-by-field from each plugin's JSON Schema (`GET /api/integrations/types`) instead of a single raw-JSON textarea — string/integer/number/boolean/enum fields render as a real text/number/checkbox/select input with title, description, and required-ness, covering all six built-in plugins (`http_tcp`, `linux_ssh`, `proxmox`, `adguard_home`, `homebridge`, `omada`). A field whose schema shape isn't one of those (nested object/array, `$ref`, etc.) still falls back to a small per-field raw-JSON textarea; none of the six shipped plugins currently hit that fallback.
- Frontend: the Discovery page now shows a "Looks like: <product>" badge on a service candidate whose scan attached a `suggested_integration_type`, plus a "Configure as <product>" link that jumps to the Integrations page with that type and the observed host/port pre-filled via router state, so finishing setup is just entering credentials. Accepting a candidate as a plain generic Service is unchanged.
- Frontend: a visual/structural refresh of the whole app shell — Tailwind v4 `@theme` design tokens (`index.css`) for canvas/surface/border/foreground/accent colors and control/card radii with considered light and dark palettes, a redesigned `AppShell` (grouped sidebar nav with small inline-SVG icons, a topbar carrying the page title and a live platform-health chip), a shared `Badge`/`Card`/`PageHeader` component set that `StatusBadge`, `AlertStateBadge`, and every list/detail route now reuse instead of duplicating ad hoc status-color classes. No new npm dependencies; no functional/route changes beyond the items above.
- A second, selectable "banana" theme (warm golden-yellow, alongside the existing default blue) via a header toggle (`ThemeToggle.tsx`), persisted to `localStorage` and applied pre-paint by a blocking script in `index.html` to avoid a flash of the wrong theme. Respects light/dark independently of which theme is active; status/severity badge colors are unchanged in either theme.
- A chat assistant (floating launcher + right-side drawer, mounted globally) connected to an OpenAI-compatible LLM — Ollama by default (`BANANA_OLLAMA_BASE_URL` / `BANANA_OLLAMA_MODEL`) or OpenRouter (API key via the existing credentials subsystem) — that can answer questions about current platform state and perform a curated set of safe write actions (accept/ignore discovery candidates, create/update services, update devices, trigger scans, toggle alert rules) via server-side tool calls, executed immediately and shown transparently in the transcript. No delete tools and no credential/integration-mutation tools exist. Non-streaming per turn, bounded tool-call loop (max 5 iterations); chat history persists in `app.db` as a flat global timeline. New npm dependency: `react-markdown`.
- HTTPS, on by default (`BANANA_HTTPS_ENABLED`, set to `false` to opt out): auto-generates a self-signed EC (P-384) certificate under `BANANA_CERT_DIR` (default `certificates/`) on first start if none exists there yet, and reuses it after that — or bring your own via `BANANA_SSL_CERTFILE`/`BANANA_SSL_KEYFILE`. Full effect via the new `python -m app.main` entrypoint, also installed as a `banana` console script (`uv run banana`) — used by `deploy/banana.service` in production and `make dev-backend-https` (no autoreload) locally. `make dev-backend` (the `uvicorn --reload` CLI) now also defaults to HTTPS by running `python -m app.tls` first to guarantee the cert exists, then passing `--ssl-certfile`/`--ssl-keyfile` explicitly; `make dev-backend-http` opts out for that target specifically. The Vite dev proxy (`vite.config.ts`) now targets `https://127.0.0.1:8000` with `secure: false` to trust the self-signed cert..md`.

### Changed
- `make dev-backend` now binds `0.0.0.0` instead of `127.0.0.1`, matching the app's production default of being reachable from other devices on the LAN.

## [1.0.0] - Iteration 1

Full core platform plus three integrations end-to-end: Linux (SSH), generic HTTP/HTTPS & TCP checks, and Proxmox VE. Windows, AdGuard Home, Homebridge, Omada, DHCP/DNS, and SNMP discovery are deliberately deferred to a future iteration.

### Added
- Project skeleton and quality gates (lint, type-check, test harnesses for backend and frontend).
- Domain model (Device, Service, Integration, AlertRule, Event), migrations, and manual CRUD for networks/devices/services.
- Credentials subsystem (isolated `credentials.db`, Fernet encryption) and the integrations plugin scaffold.
- Polling scheduler and the HTTP/HTTPS/TCP integration.
- Linux SSH integration, device metrics, and history.
- Proxmox VE integration with auto-discovered device provisioning.
- Discovery pipeline: network scanning and a review queue for candidate devices/services.
- Alerting engine: rules, state machine, flap dampening, and events.
- Self-health monitoring, metric rollups/retention, a real Overview page, and full documentation set.
