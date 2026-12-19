"""Findings turned into problems a person can act on: the same one on several hosts is one problem that names
each host once. What Banana and the inspectors commonly find gets fixed wording here, so a plain sentence does
not depend on a model; anything else keeps the title its agent gave it. Overview and the reports use it."""

import re
from dataclasses import dataclass
from typing import Any

from app.llm.host_facts import ROOT_LOGIN, repeats_root_login

URGENT, SOON, LATER = "urgent", "soon", "later"
LEVELS = (URGENT, SOON, LATER)
_LEVEL_OF = {"critical": URGENT, "high": URGENT, "medium": SOON, "low": LATER}


@dataclass(frozen=True)
class _Known:
    key: str
    pattern: str
    one: str
    many: str
    """`{n}` is the number of hosts."""
    why: str
    fix: str


_KNOWN = (
    _Known(
        "updates",
        r"^\d+ pending updates?\b",
        "Updates are waiting to be installed",
        "{n} hosts have updates waiting to be installed",
        "Until they are installed, the problems they fix stay open on the host.",
        "Debian and Ubuntu: sudo apt update && sudo apt upgrade. Fedora: sudo dnf upgrade.",
    ),
    _Known(
        "disk",
        r"^Disk \S+ \d+% full",
        "A disk is almost full",
        "{n} hosts have a disk that is almost full",
        "When a disk fills up, programs can no longer save data and may stop.",
        "See what takes the space: sudo du -xh --max-depth=2 / | sort -h | tail -20",
    ),
    _Known(
        "services",
        r"^\d+ failed service",
        "A system service has failed",
        "{n} hosts have a failed system service",
        "It stopped with an error and is not doing its job.",
        "See why with systemctl status NAME and journalctl -u NAME, where NAME is the service shown here.",
    ),
    _Known(
        "reboot",
        r"^Reboot pending",
        "A restart is needed",
        "{n} hosts need a restart",
        "Installed updates only take effect after the host restarts.",
        "Restart the host when it suits you: sudo reboot",
    ),
    _Known(
        "load",
        r"^High load",
        "A host is overloaded",
        "{n} hosts are overloaded",
        "It has more work than its processors can do, so everything on it is slow.",
        "See what is using the processor: top",
    ),
    _Known(
        "memory",
        r"^Low memory",
        "A host is almost out of memory",
        "{n} hosts are almost out of memory",
        "When memory runs out, the system stops programs to free some.",
        "See what uses it: ps aux --sort=-%mem | head",
    ),
    _Known(
        "root-login",
        f"^{ROOT_LOGIN}",
        "Root can log in with just a password",
        "On {n} hosts root can log in with just a password",
        "Anyone who guesses or steals that password controls the whole host.",
        "First make sure an SSH key works. Then set PermitRootLogin prohibit-password in "
        "/etc/ssh/sshd_config and restart the SSH service.",
    ),
)


def _known(kind: str, title: str) -> _Known | None:
    if repeats_root_login(kind, title):  # agents word this one in many ways
        title = ROOT_LOGIN
    return next((k for k in _KNOWN if re.match(k.pattern, title)), None)


def group_problems(devices: list[dict[str, Any]], run_id: int | None = None) -> list[dict[str, Any]]:
    """`devices` as in a report snapshot, each with its `findings`; with `run_id`, only that run's. Worst
    level first, then the problem on most hosts."""
    problems: dict[str, dict[str, Any]] = {}
    for device in devices:
        for finding in device["findings"]:
            level = _LEVEL_OF.get(finding["severity"])
            if level is None or (run_id is not None and finding["run_id"] != run_id):
                continue
            kind, title = finding["kind"], finding["title"]
            known = _known(kind, title)
            key = known.key if known else f"{kind}:{title.lower()}"
            problem = problems.setdefault(
                key,
                {
                    "key": key,
                    "level": level,
                    "title": title,
                    "why": known.why if known else "",
                    "fix": known.fix if known else "",
                    "found_by": [],
                    "evidence": [],
                    "_known": known,
                },
            )
            problem["level"] = min(problem["level"], level, key=LEVELS.index)
            if finding["source"] and finding["source"] not in problem["found_by"]:
                problem["found_by"].append(finding["source"])
            problem["evidence"].append(
                {
                    "host": device["name"],
                    "ip": device["ip"],
                    "device_id": device.get("id"),
                    "proof": f"{title}. {finding['detail']}".rstrip(". ") if finding["detail"] else title,
                    "short": title,
                    "run_id": finding["run_id"],
                }
            )
    for problem in problems.values():
        known = problem.pop("_known")
        hosts = len(problem_hosts(problem))
        if known:
            problem["title"] = known.one if hosts == 1 else known.many.format(n=hosts)
    return sort_problems(list(problems.values()))


def problem_hosts(problem: dict[str, Any]) -> list[str]:
    """Each host once, in order. Two hosts may share a name, so the address is part of it."""
    return list(
        dict.fromkeys(
            f"{e['host']} ({e['ip']})" if e["ip"] and e["ip"] != e["host"] else e["host"]
            for e in problem["evidence"]
        )
    )


def sort_problems(problems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(problems, key=lambda p: (LEVELS.index(p["level"]), -len(problem_hosts(p)), p["title"]))


def host_list(problem: dict[str, Any], limit: int = 10) -> str:
    hosts = problem_hosts(problem)
    more = f" and {len(hosts) - limit} more" if len(hosts) > limit else ""
    return ", ".join(hosts[:limit]) + more


def problems_title(problems: list[dict[str, Any]], where: str) -> str:
    """A report's title: how bad it is, so a list of reports can be read at a glance."""
    if not problems:
        return f"No problems recorded on {where}"
    urgent = sum(p["level"] == URGENT for p in problems)
    count = f"{len(problems)} problem{'' if len(problems) == 1 else 's'}"
    return f"{count} on {where}" + (f", {urgent} urgent" if urgent else "")


def problems_markdown(problems: list[dict[str, Any]]) -> list[str]:
    """The "Main problems" section, written by code: one line per problem with its hosts and the fix."""
    lines = ["", "## Main problems", ""]
    if not problems:
        return [*lines, "No problems recorded. Hosts nobody could assess may still have some."]
    for p in problems:
        more = "".join(f" {text}" for text in (p["why"], p["fix"] and f"To fix it: {p['fix']}") if text)
        lines.append(f"- **{p['level'].capitalize()}**: **{p['title']}.** Found on: {host_list(p)}.{more}")
    return lines
