import difflib
import shlex
from typing import Any


def _split_command(raw_command: str) -> list[str]:
    try:
        return shlex.split(raw_command)
    except ValueError:
        return raw_command.split()


def simulate_terminal_command(
    raw_command: str,
    *,
    files: dict[str, str],
    initial_files: dict[str, str],
    logs: list[dict[str, Any]],
    sla_remaining_seconds: int,
    burn_cost_accrued: float,
    simulated_cli: dict[str, str] | None = None,
) -> dict[str, Any]:
    command = raw_command.strip()
    if not command:
        return {"command": "", "output": "", "exit_code": 0}

    parts = _split_command(command)
    cmd = parts[0].lower()
    args = parts[1:]

    if cmd == "help":
        extra_cmds = ""
        if simulated_cli:
            extra_list = "\n".join(f"  {key}" for key in sorted(simulated_cli.keys()))
            extra_cmds = f"\n\nScenario simulated CLI commands (isolated/read-only):\n{extra_list}"
        return {
            "command": command,
            "output": (
                "Simulated workspace commands (read-only preview):\n"
                "  help              Show available commands\n"
                "  ls                List workspace files\n"
                "  cat <path>        Print current draft contents of a file\n"
                "  logs [LEVEL]      Show scenario logs (optional: INFO, WARN, ERROR)\n"
                "  grep <term>       Search logs and files for a substring\n"
                "  diff              Show diff between initial files and current draft\n"
                "  status            Show server SLA remaining and burn cost\n"
                "  pytest            Check authoritative verification policy\n"
                "  clear             Clear terminal output history"
                f"{extra_cmds}"
            ),
            "exit_code": 0,
        }

    if simulated_cli:
        normalized_cmd = " ".join(command.split()).lower()
        for key, out in simulated_cli.items():
            if normalized_cmd == str(key).strip().lower():
                return {"command": command, "output": str(out), "exit_code": 0}

    if cmd == "clear":
        return {"command": command, "output": "__CLEAR__", "exit_code": 0}

    if cmd == "ls":
        listing = "\n".join(sorted(files.keys())) if files else "(no files)"
        return {"command": command, "output": listing, "exit_code": 0}

    if cmd == "cat":
        if not args:
            return {"command": command, "output": "Usage: cat <path>", "exit_code": 2}
        target = args[0]
        if target not in files:
            return {"command": command, "output": f"cat: {target}: No such file in workspace", "exit_code": 1}
        return {"command": command, "output": files[target], "exit_code": 0}

    if cmd == "logs":
        level_filter = args[0].upper() if args else None
        matched = [
            f"[{entry.get('timestamp', '')}] {entry.get('level', 'INFO')} "
            f"{entry.get('service', 'svc')}: {entry.get('message', '')}"
            for entry in logs
            if not level_filter or str(entry.get("level", "")).upper() == level_filter
        ]
        output = "\n".join(matched) if matched else "(no matching log entries)"
        return {"command": command, "output": output, "exit_code": 0}

    if cmd == "grep":
        if not args:
            return {"command": command, "output": "Usage: grep <term>", "exit_code": 2}
        term = args[0].lower()
        hits: list[str] = []
        for entry in logs:
            line = (
                f"logs: [{entry.get('level', '')}] {entry.get('service', '')}: "
                f"{entry.get('message', '')}"
            )
            if term in line.lower():
                hits.append(line)
        for path, content in sorted(files.items()):
            for idx, line in enumerate(content.splitlines(), start=1):
                if term in line.lower():
                    hits.append(f"{path}:{idx}: {line}")
        return {
            "command": command,
            "output": "\n".join(hits) if hits else f"No matches for '{args[0]}'.",
            "exit_code": 0 if hits else 1,
        }

    if cmd == "diff" or (cmd == "git" and args and args[0].lower() == "diff"):
        diffs: list[str] = []
        for path in sorted(set(initial_files.keys()) | set(files.keys())):
            before = initial_files.get(path, "").splitlines(keepends=True)
            after = files.get(path, "").splitlines(keepends=True)
            patch = list(difflib.unified_diff(before, after, fromfile=f"a/{path}", tofile=f"b/{path}"))
            if patch:
                diffs.append("".join(patch).rstrip())
        return {
            "command": command,
            "output": "\n\n".join(diffs) if diffs else "No local draft changes yet.",
            "exit_code": 0,
        }

    if cmd == "status":
        mins, secs = divmod(sla_remaining_seconds, 60)
        return {
            "command": command,
            "output": f"SLA remaining: {mins:02d}:{secs:02d} | Burn accrued: ${burn_cost_accrued:.2f}",
            "exit_code": 0,
        }

    if cmd in {"pytest", "test", "python"}:
        return {
            "command": command,
            "output": (
                "Simulated terminal preview only — arbitrary code does not execute in the API process.\n"
                "Submit your work when ready for deterministic & isolated sandbox verification (Part C)."
            ),
            "exit_code": 0,
        }

    return {
        "command": command,
        "output": (
            f"Unsupported simulated command '{cmd}'. Type 'help' for available workspace commands "
            "(this terminal is a safe simulator, not a live OS shell)."
        ),
        "exit_code": 127,
    }
