# Banana

**AI agents that inspect your network and tell you what to fix first, inside a harness that shows you every step.**

![The top of an AI report: what to fix first, and why](assets/screenshots/report-closeup.png)

<sub>An AI report from Banana. The network shown is invented.</sub>

Monitoring tools tell you that something is down. AI can tell you what it means, but it is hard to trust an agent you cannot see. Banana does both jobs in the open: it finds and monitors what is on your network, lets AI agents investigate it on a model you choose, and records every request they make.

It is an open-source project for learning, not a commercial product. Use it to look after a home or small office network, and to see how AI agents really work.

## Why look at it

- **It gives you a decision, not a dashboard.** The report starts with what to fix today and what can wait.
- **You can check the AI.** Open any run and read what the model was told, what it asked for, what ran and what came back.
- **The model is not in charge.** It can only ask. The harness around it decides, and installing updates always waits for you.
- **It runs on your own machine.** One process, SQLite, and a local model if you want one. No Docker and no cloud account.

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
| Checks | Every request is checked before it runs: for example, scans stay inside the networks you configured and SSH commands must be read-only |
| Approval | Installing updates always waits for you. You can require approval for every other tool too |
| Limits | Run time, number of model calls, and a switch that blocks the agents' internet tools |
| Record | Every model reply and tool call is saved |

**Learn by watching:** in the app, **AI > Advanced > How it works** explains the loop, the harness and the messages between agents, and replays a real run from your own network.

## Try it

You need Linux and Python 3. If [uv](https://docs.astral.sh/uv/) is missing, Banana asks before downloading it into its own folder. nmap is optional: Banana and its agents find devices and services without it, and nmap names more of them. Install it with `sudo apt install nmap`.

```
curl -L https://github.com/moralesaugusto/banana-monitor/releases/latest/download/banana-monitor.tar.gz | tar xz
cd banana-monitor
python3 banana.py
```

1. Open https://localhost:8000 and accept the certificate once (it is made on your machine).
2. Sign in with `admin` / `admin` and choose a new password.
3. Follow the setup wizard: it finds your devices and turns on alerts.

### Open it from other computers

Open `https://<the machine's IP>:8000`. If it does not load, check that the firewall allows port 8000.

**Sign in and change the password right after the first start:** until then, anyone on your network can sign in with `admin` / `admin`. Use Banana only on a network you trust, never on the internet.

To keep it on this machine only, create a file called `.env` next to `banana.py` with this line, and start Banana again:

```
BANANA_HOST=127.0.0.1
```

### Update

Stop Banana, then run `./update` in its folder and start it again with `python3 banana.py`. It downloads the latest release from GitHub and keeps your data, password, logins and settings. `./update -h` explains each step.

### Try it without an AI model

Open **Reports > See an example** to read a full report straight away.

## The agents

| Agent | What it looks for |
|---|---|
| Master Discoverer (`discoverer`) | Open ports and the service behind each one. Uses nmap when it is installed, Banana's own probes when it is not. Hands anything suspicious to the Security investigator |
| Health inspector (`bellaco`) | Missing updates, full disks, failed services. Can install updates, after you approve each time |
| Security investigator (`sinverguenza`) | Failed logins, suspicious processes, changed accounts and SSH keys |
| Reporter (`reporter`) | Writes the summary of each report |

Agents never call each other: they pass messages you can read in the app, under the name in brackets.

They need a model: [Ollama](https://ollama.com), any OpenAI-compatible server on your network, or OpenRouter. With a local model, what the agents read is not sent to an outside AI service; with OpenRouter it is.

**Know the limits.** AI results can be wrong, so check a finding before you act on it. The harness limits what an agent can do; it does not make the model right.

**What can change a device?** Two things:

- **Installing updates** (Health inspector only). This always waits for your approval.
- **Web requests** to devices on your network (Health inspector and Security investigator). Most only read a page, but a web request can also change a setting. These do not wait for you by default. To review them first, require approval for tool calls on that agent, or switch off its `submit_http_form` tool.

Commands the agents run when they log in to a device are read-only.

## Useful without AI too

- **Discovery:** scans your networks, suggests names for what it finds, and you choose what to monitor.
- **Alerts:** down, too slow, disk full or silent, shown in the app and, once you connect a bot, sent to Telegram.
- **Coverage:** Linux (SSH), Windows (WinRM), Proxmox VE, AdGuard Home, Homebridge, TP-Link Omada, and HTTP, TCP, DNS and DHCP checks.
- **One list of what needs you:** what is down, what waits for a decision, and the button that deals with it.

## Screenshots

All data shown is invented.

| | |
|---|---|
| **The agent team**<br>![Agent workflow](assets/screenshots/workflow.png) | **Every run, kept**<br>![Run history](assets/screenshots/runs.png) |
| **What needs you**<br>![Overview](assets/screenshots/overview.png) | **What was found**<br>![Discovery](assets/screenshots/discovery.png) |
| **Devices**<br>![Devices](assets/screenshots/devices.png) | **Network map**<br>![Network map](assets/screenshots/network-map.png) |

## Security

- Made for a trusted network. Do not expose it to the internet. Other computers on your network can open it, unless you [keep it on this machine](#open-it-from-other-computers).
- There is one administrator account.

## Tajonaso, the optional offensive agent

A sixth agent, **Tajonaso**, is for authorized security testing. It is wired to call out to an external offensive-security tool server (HexStrike AI) that you have to run and configure separately - Banana ships no exploitation code itself. Unlike the other agents, Tajonaso runs without a human-approval gate once started.

It is switched off on a fresh install. It does nothing unless you enable AI Mode under Settings > AI, switch the agent on, point its tool server at an instance you control, and start it (AI > Agents). **Only ever point it at systems you own or are explicitly authorized to test.** If you don't want this capability in your install at all, delete the Tajonaso agent (AI > Agents) and don't configure a tool server for it.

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
