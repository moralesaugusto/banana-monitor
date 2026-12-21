# Changelog

What changed in each release, in short. The newest is first.

## [1.8.13] - 2026-12-21

- New: each tool category on an agent's edit screen has "Select all" and "Clear all", so a whole group of tools can be turned on or off in one click.

## [1.8.12] - 2026-12-20

- Fixed: the Overview now names every model the agents actually use. When an agent runs on its own model instead of the shared default, the summary lists each one, so it no longer shows a single name that nothing ran on.
- A host with no metrics now explains that CPU, memory and disk come from an integration that logs in to it, and links you to add one, instead of a bare empty state.

## [1.8.11] - 2026-12-20

- Fixed: a run no longer ends in error when the report's written analysis is cut off. It keeps the findings and tables already produced and falls back to a plain report, instead of throwing the whole run away.
- The offensive agent now tries weak Windows logins on every file-sharing host it finds, as a quick first pass, and escalates a host the moment a login works, instead of reaching only one or two machines.

## [1.8.10] - 2026-12-20

- New: an agent can carry its own "Targets per run" count, used when a run is started with that agent (0 keeps the shared default), so an offensive sweep can cover the whole network in one pass while scheduled runs stay smaller.

## [1.8.9] - 2026-12-20

- New: an agent can be allowed to aim its tools at a web address (a URL, host name or host:port), not only a single IP, so web-facing checks reach a real service. Off by default.
- A run is now refused up front, with a clear message, when the tools it needs are on a server that is not answering, instead of starting and failing at every step.

## [1.8.8] - 2026-12-19

- New: Banana reads Windows hosts itself when a run starts, over WinRM, as it already did for Linux: version, pending updates, memory, disks and pending restart.
- New: it reports a Windows version that no longer gets security updates (Home and Pro), antivirus real-time protection that is off, and Remote Desktop without Network Level Authentication.
- Reports have a clearer title, "AI Network Findings Report: Home". The number of problems, and how many are urgent, is on the line below.
- The AI Workflow and the Agents list fit a phone, at a readable size.
- Fixed: a Windows host that also answers on SSH was only tried over SSH, so reports left it out or had wrong facts about it.
- Fixed: a report could show its analysis as raw JSON, and a run and its report could give a different number of problems.
- Fixed: a web server that answered with 404, asked for a login or speaks only HTTP/2 was reported as "does not answer".

## [1.8.7] - 2026-12-19

- New: "Watch an example". A new install can show the AI agents at work straight away, on an invented network, and then the report they write. It needs no model and no setup.
- The new Overview is now the one you start with. The classic one is one click away, there or under Settings > Overview.
- The new Overview says which model the agents use, whether data leaves your network, and when the next check is. It warns you when the last run failed, the agents are off, or an agent holds the god tool.
- A new README with an animation and current pictures. It now lists everything that can change a device, including the god tool.

## [1.8.6] - 2026-12-19

- New: the AI Workflow is made to be watched. An agent turns yellow while it works and says what it is doing and on which host. "Full screen" shows only that, and "Replay the last run" plays a finished run in under a minute.
- New, as a beta: an Overview that starts with what needs you, in plain words, with what was read on which host and how to fix it. It says openly which hosts nobody could assess. Turn it on from Overview or under Settings > General.
- A report's title says how bad it is ("4 problems on Home, 1 urgent"). It starts with the problems and how to fix them, then a short analysis, and long tables are folded.
- Fixed: a report could call something critical that no agent had recorded, say "No pending updates" for a host nobody logged in to, list hosts as added or removed when a run had only covered others, and leave out service alerts.
- Fixed: the PDF broke words in narrow columns and printed some characters as black squares.
- The network map is readable: it fits its frame and names no longer cover each other.

## [1.8.5] - 2026-12-18

- Fixed: the Health Inspector and Security Investigator never tried logins from the agents' credential pool on hosts without an integration.
- Fixed: an agent could run a command on one host while believing it read another, and record what it saw under the wrong address.
- Fixed: the Health Inspector recorded "All checks passed" for hosts it never logged in to. Health, OS and update findings now need a login to that host, and hosts nobody could open are listed as not assessed.
- Fixed: the Health Inspector ran out of steps after a few hosts. Banana now reads each host's health itself in one login, including hosts only a pooled login opens.
- Fixed: WinRM never worked on port 5985, the one Windows opens by default, and a good login was reported as refused. It now works there, with encryption required. Failed Windows commands also no longer return raw XML as their error.
- Fixed: the god tool could not use pooled logins. It now tries every one of them, for agents and for the chat assistant, and is pointed to WinRM on a Windows host. The chat now shows the real error under a call that failed.
- Fixed: an agent's page said every change needs your approval, also when the agent holds the god tool, which never asks. The "May change hosts" option now says which tool asks and which does not.

## [1.8.4] - 2026-12-18

- New: the god tool. An agent can run any command on a host over SSH or WinRM, with no guardrails and no approval step. No agent has it: you turn it on by hand, and that agent is marked "god tool on". The chat assistant can have it too, under its own setting next to Full access, and through Telegram only with a second switch. Every call is logged.
- Overview's AI tile shows what each agent is doing right now, a summary of the last run with token counts, approval and limit settings, and whether nmap is installed.
- With nmap installed, the Health Inspector (Bellaco) and Security Investigator (Sinverguenza) read versions and open ports from outside on hosts they cannot log in to.
- The Master Discoverer scans all hosts in one step and saves every service it identifies, so a run no longer stops halfway on a larger network with a local model. With nmap, web pages keep their page title as the name.
- The agents' How it works page introduces the four agents and what each may change.
- Fixed: scanning a Windows PC with Remote Desktop failed with an SSL error; the same address range could be added twice; DNS over TLS was checked as plain DNS.
- Fixed: VirusTotal lookups of file hashes failed on the first try with some models, and returned long name lists.

## [1.8.3] - 2026-12-17

- The Master Discoverer now finds open ports and names the service behind each by itself (the Reviewer agent is merged into it). It uses nmap when installed and Banana's own probes when not, so the agents work without nmap. The setup wizard suggests installing nmap when it is missing.
- Agents can test whether your stored HTTP credentials still work: they try a host's saved basic-auth and bearer credentials and report which one was accepted, never the secret.
- New installations monitor discovered services automatically (failing web pages still wait for review), and the setup wizard opens by itself the first time.
- The setup wizard trusts each host's SSH key the first time it sees it, so Banana logs in on the first scan, and it can switch on the chat assistant with the agents' model. Its last screen shows where to follow the agents. Automatic SSH key approval is on by default (Discovery page tick box), and the Health inspector and Security investigator may use the logins saved in the wizard.
- Overview shows the AI agents' settings and health, and the chat assistant introduces itself as Banana.
- The Security investigator uses VirusTotal by default once a key is saved. The "Alerts" menu is now "Reports".
- Warns when your local model's context window is under 65,536 tokens, which would silently cut long agent conversations.
- Security: agents can no longer open files named after a password, secret or token, or `.env` files.
- Banana reads the operating system, pending updates and SSH root password login itself, so a model cannot invent or forget them.
- The inspectors do a full check on every run, also when the scan finds nothing wrong.
- Local models: one request at a time by default, and endless replies are cut off. Existing installations keep their setting.
- Banana opens from other computers on your network by default. Change the default password right after the first start, or set `BANANA_HOST=127.0.0.1` to keep it on one machine.
- `./update` updates an installation from GitHub and keeps your data and settings. `./update -h` explains it.
- Fixed: Banana's own logins are no longer reported as an attack, and a host that could not be checked is no longer called healthy.

## [1.8.2] - 2026-12-16

- `python3 banana.py` offers to download `uv` when it is missing. It asks first.
- This changelog is now a summary.

## [1.8.1] - 2026-12-15

- Releases come ready to run: no Node.js needed.
- **See an example** on the Reports page shows a full AI report before you connect a model.
- The app explains the agent **harness**: what surrounds the model, limits it and records what it does.
- Simpler menu with five sections, clearer agent names, and a "Needs your attention" list on the Overview page.
- Each AI run says in one sentence how it went.
- Fixed: reports could not be made while an alert was active.

## [1.7.0] - 2026-12-15

- The setup wizard can start the AI agents and repeat their runs, one hour apart by default.
- Agents wait longer for slow local models.
- Tajonaso, the offensive security agent, is off on new installations.
- Fixed: stopping a run could lock the database for up to 30 seconds.

## [1.6.0] - 2026-12-15

- New setup wizard: network, logins, scan, what to monitor, alerts and AI. Every step is optional.
- Agents can use any OpenAI-compatible model server, with or without an API key.
- The web interface accepts only P-384 certificates.
- Fixed: alerts no longer fire for services you never chose to monitor, and pasted SSH keys keep their line breaks.

## [1.5.1] - 2026-11-18

- **Start from scratch** now returns the installation to a fresh state.
- Imported tools are listed under the MCP server they came from.

## [1.5.0] - 2026-11-18

- Reports per network, with operating system, missing updates and findings, as PDF or Markdown.
- Agents can keep notes, search a knowledge base, use stored logins and import tools from MCP servers.
- New agent views: a live workflow, the messages between agents, cost and performance.
- Agents can use OpenRouter, with a cost budget alert, as well as local models.
- The chat assistant is read-only unless you give it full access.
- New optional agent, Tajonaso, for authorized security testing.
- Fixed: a login still used by an agent, the chat assistant or Telegram can no longer be deleted by mistake.

## [1.2.0]

- Redesigned Agents page, with a **Verify** button that checks an agent's settings before you use it.

## [1.1.1]

- Fixed: the browser tab icon was missing.

## [1.1.0]

- New agents for system health and security incidents. Installing updates always waits for your approval.
- Windows monitoring, and optional VirusTotal lookups.

## [1.0.1]

- The web interface has a login and uses TLS 1.3.
- Security hardening: SSH host keys are checked, requests from other sites are refused, and repeated failed logins are locked out.
- First AI agents, the network map, reports and Telegram.
- New integrations: AdGuard Home, Homebridge, TP-Link Omada, DNS and DHCP.

## [1.0.0]

- First version: discovery, monitoring and alerts for Linux, Proxmox VE, and web and TCP services.
