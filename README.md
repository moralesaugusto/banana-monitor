# Banana

**AI agents that inspect your network and tell you what to fix first, inside a harness that shows you every step.**

![Banana's agents at work: each turns yellow while it works, and its answer travels to the next one](assets/screenshots/workflow.gif)

<sub>The example run that comes with Banana, at double speed. The network is invented.</sub>

**[Watch the 2-minute demo](https://github.com/moralesaugusto/banana-monitor/releases/download/v1.8.12/banana-demo-overview-2min.mp4)** - a short tour of the agents, the harness, and what Banana finds. The link downloads a 5 MB MP4 you can play in any video player.

Monitoring tools tell you that something is down. AI can tell you what it means, but it is hard to trust an agent you cannot see. Banana does both jobs in the open: it monitors what is on your network, lets AI agents investigate it on a model you choose, and records every request they make.

It is an open-source project for learning, not a commercial product. Use it to look after a home or small office network, and to see how AI agents really work.

## Why look at it

- **It gives you a decision, not a dashboard.** It starts with what to fix today, and how.
- **You can check the AI.** Every problem shows what was read on which host, with a link to each step behind it.
- **It says what it does not know.** A host nobody could log in to is "Not assessed", not "fine".
- **It runs on your own machine.** One process, SQLite, and a local model if you want one. No Docker and no cloud account.

| | |
|---|---|
| **What needs you first**<br>![Overview: problems in order, with the evidence for each](assets/screenshots/overview.png) | **A report you can act on**<br>![A report: how many problems and how urgent, then each one with its fix](assets/screenshots/report.png) |

<sub>All data shown is invented.</sub>

## Try it

You need Linux and Python 3.

```
curl -L https://github.com/moralesaugusto/banana-monitor/releases/latest/download/banana-monitor.tar.gz | tar xz
cd banana-monitor
python3 banana.py
```

1. Open https://localhost:8000 and accept the certificate once (it is made on your machine).
2. Sign in with `admin` / `admin` and choose a new password. **Do this right away:** until then, anyone on your network can sign in.
3. Click **Watch an example** to see the agents work and read their report. It needs no model and no network.
4. Follow the setup wizard: it finds your devices, turns on alerts and connects a model.

If [uv](https://docs.astral.sh/uv/) is missing, Banana asks before downloading it into its own folder. nmap is optional and helps to name more services: `sudo apt install nmap`.

**From other computers:** open `https://<the machine's IP>:8000`, and allow port 8000 in the firewall if it does not load. Use Banana only on a network you trust, never on the internet. To keep it on this machine only, create a file called `.env` next to `banana.py` with the line `BANANA_HOST=127.0.0.1`, and start it again.

**Update:** stop Banana, run `./update` in its folder and start it again. It keeps your data, password, logins and settings.

## How it works

```mermaid
flowchart LR
    M["AI model<br/>(reads and writes text)"] -- "asks for a tool" --> H["Banana, the harness<br/>tools, checks, limits"]
    H -- "result" --> M
    H -- "allowed requests only" --> N["Your network"]
    N -- "what it found" --> H
    Y["You"] -- "approve updates" --> H
    H --> R["Report and full record"]
```

A model only reads and writes text. The **harness** is everything around it that turns it into an agent and keeps it under control:

| Part of the harness | What it does in Banana |
|---|---|
| Tools | An agent can only use the tools switched on for it |
| Checks | Every request is checked before it runs. A finding about a host's health is refused if nobody logged in to that host |
| Approval | Installing updates always waits for you. You can require approval for every other tool too |
| Limits | Run time, number of model calls, and a switch that blocks the agents' internet tools |
| Record | Every model reply and tool call is saved, and a finished run can be replayed |

**Learn by watching:** in the app, **AI > Advanced > How it works** explains the loop, the harness and the messages between agents.

## The agents

| Agent | What it looks for |
|---|---|
| Master Discoverer (`discoverer`) | Open ports and the service behind each one |
| Health Inspector (`bellaco`) | Missing updates, full disks, failed services. Can install updates, after you approve each time |
| Security Investigator (`sinverguenza`) | Failed logins, suspicious processes, changed accounts and SSH keys |
| Reporter (`reporter`) | Writes the analysis in each report |

Agents never call each other: they pass messages you can read in the app, under the name in brackets.

They need a model: [Ollama](https://ollama.com), any OpenAI-compatible server on your network, or OpenRouter. With a local model, what the agents read is not sent to an outside AI service; with OpenRouter it is.

**AI results can be wrong**, so check a finding before you act on it. The harness limits what an agent can do; it does not make the model right.

### What can change a device?

As installed, the commands agents run when they log in to a device are read-only, and only two things can change one:

- **Installing updates** (Health Inspector). This always waits for your approval.
- **Web requests** to devices on your network (Health Inspector and Security Investigator). Most only read a page, but one can also change a setting. They do not wait for you unless you require approval on that agent, or switch off its `submit_http_form` tool.

Two more are off until you turn them on yourself:

- **The god tool** (`god_shell`) runs **any command** on a host, with no checks and no approval. You can give it to an agent or to the chat assistant. Banana asks you to confirm, marks the agent "god tool on" and logs every command. Leave it off unless you accept that a model can break things.
- **Tajonaso**, a fifth agent for authorized security testing. It uses an external tool server (HexStrike AI) that you run yourself, and works without approval once started. Banana ships no exploitation code. **Only point it at systems you own or are authorized to test.**

## Useful without AI too

- **Discovery:** scans your networks, suggests names for what it finds, and you choose what to monitor.
- **Alerts:** down, too slow, disk full or silent, shown in the app and, once you connect a bot, sent to Telegram.
- **Coverage:** Linux (SSH), Windows (WinRM), Proxmox VE, AdGuard Home, Homebridge, TP-Link Omada, and HTTP, TCP, DNS and DHCP checks.
- **A map** of your networks, devices and services:

![Network map](assets/screenshots/network-map.png)

## Security

Made for a trusted network, with one administrator account. Do not expose it to the internet.

## Running from source

A clone also needs Node.js 20 or newer, because the web pages are built on first start. The command is the same: `python3 banana.py`, again after every `git pull`. [`INSTRUCTIONS.md`](INSTRUCTIONS.md) has the full walkthrough.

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
