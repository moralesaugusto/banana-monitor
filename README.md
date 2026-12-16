# Banana

**Finds what is on your network, tells you what is wrong, and shows how it knows.**

Banana (**B**uilt-in **A**lerting for **N**etworks, **A**ppliances, **N**odes and **A**pps) is self-hosted monitoring for a home or small office network. Optional AI agents, running on your own model, inspect your devices and write a report. You can watch every step they take, which also makes Banana a practical way to learn how AI agents work.

![Overview](assets/screenshots/overview.png)

## Quick start

You need Linux and [uv](https://docs.astral.sh/uv/) (one small download). nmap is optional and gives better discovery.

```
curl -L https://github.com/moralesaugusto/banana-monitor/releases/latest/download/banana-monitor.tar.gz | tar xz
cd banana-monitor
python3 banana.py
```

Open https://localhost:8000, accept the certificate once (it is made on your machine), and sign in with `admin` / `admin`. You choose a new password straight away, and the setup wizard finds your devices and turns on alerts.

No AI model yet? Open **Alerts > Reports > See an example** to see what the agents produce.

## What you get

- **One list of what needs you.** The Overview page shows what is down, what waits for a decision, and the button that deals with it.
- **An inventory you did not have to type.** Banana scans your networks, suggests names for what it finds, and you choose what to monitor.
- **Alerts that reach you.** Down, too slow, disk full or silent: shown in the app and, once you connect a bot, sent to Telegram.
- **Broad coverage.** Linux (SSH), Windows (WinRM), Proxmox VE, AdGuard Home, Homebridge, TP-Link Omada, and HTTP, TCP, DNS and DHCP checks.
- **AI agents you can check.** They look for missing updates, weak spots, failed logins and suspicious processes, then write a report as PDF or Markdown. Every step is recorded.
- **Nothing to operate.** One Python process and SQLite. No Docker, no database server, no queue.

## Screenshots

All data shown is invented.

| | |
|---|---|
| ![AI report](assets/screenshots/report.png) | ![Agent workflow](assets/screenshots/workflow.png) |
| ![Run history](assets/screenshots/runs.png) | ![Discovery](assets/screenshots/discovery.png) |
| ![Devices](assets/screenshots/devices.png) | ![Network map](assets/screenshots/network-map.png) |

## The AI agents

Everything else works without them. They need a model: [Ollama](https://ollama.com), any OpenAI-compatible server on your network, or OpenRouter. With a local model, nothing leaves your network; OpenRouter receives what the agents read.

| Agent | Job | Changes devices? |
|---|---|---|
| Master Discoverer (`discoverer`) | Finds open ports | Never |
| Reviewer (`reviewer`) | Works out which service is behind each port | Never |
| Health inspector (`bellaco`) | Operating system, updates, disk space, failed services | Only installs updates, and only after you approve each time |
| Security investigator (`sinverguenza`) | Failed logins, suspicious processes, changed accounts and SSH keys | Never |
| Reporter (`reporter`) | Writes the summary of each report | Never |

The name in brackets is the one used in message topics. Agents never call each other: they pass messages you can read in the app. They can also keep a searchable knowledge base (off by default). AI results can be wrong, so check a finding before you act on it.

### The agent harness

A model only reads and writes text. The **harness** is everything around it that turns it into an agent and keeps it under control. In Banana the harness is the part you can see and change:

- **Tools:** an agent can only use the tools you switch on for it.
- **Checks:** every tool request is checked before anything runs.
- **Approval:** installing updates always waits for you.
- **Limits:** time, number of model calls, and a switch that blocks the internet.
- **Record:** every model reply and tool call is saved, so you can see how an agent reached its answer.

**Learn by watching:** **AI > Advanced > How it works** explains the loop, the harness and the message bus in plain words, and replays a real run from your own network.

### Tajonaso, the optional offensive agent

A sixth agent, **Tajonaso**, is for authorized security testing. It is wired to call out to an external offensive-security tool server (HexStrike AI) that you have to run and configure separately - Banana ships no exploitation code itself. Unlike the other agents, Tajonaso runs without a human-approval gate once started.

It is switched off on a fresh install. It does nothing unless you enable AI Mode under Settings > AI, switch the agent on, point its tool server at an instance you control, and start it (AI > Agents). **Only ever point it at systems you own or are explicitly authorized to test.** If you don't want this capability in your install at all, delete the Tajonaso agent (AI > Agents) and don't configure a tool server for it.

## Security

- Made for a trusted network. Do not expose it to the internet. It listens on this machine only, until you change `BANANA_HOST`.
- The web interface uses TLS 1.3 only, with elliptic-curve P-384 certificates and a hybrid post-quantum key exchange where the browser supports it.
- Stored credentials are encrypted in a separate database and never shown again.
- There is one administrator account.

## Running from source

Cloning the repository instead of downloading a release also needs Node.js 20 or newer, because the web pages are built on first start. The command is the same: `python3 banana.py`, again after every `git pull`. Settings are optional: copy `.env.example` to `.env` to change them. [`INSTRUCTIONS.md`](INSTRUCTIONS.md) has the full walkthrough.

## Documentation

| | |
|---|---|
| [`INSTRUCTIONS.md`](INSTRUCTIONS.md) | Install, configure and run locally |
| [`CHANGELOG.md`](CHANGELOG.md) | What changed in each release |

## Development

Only needed if you change the code, not to run the app. The first run installs the dev tools and the frontend dependencies on its own.

```
make check     # lint, type-check and tests, backend and frontend
```

Backend: FastAPI, SQLAlchemy, Alembic, SQLite. Frontend: React, TypeScript, Vite, TanStack Query, Tailwind.

## License

[MIT](LICENSE) (c) 2026 Augusto Morales
