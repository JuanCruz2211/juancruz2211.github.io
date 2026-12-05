"""PreToolUse safety guard for Antigravity hooks.json.

Reads camelCase Antigravity hook JSON from stdin and prints a decision JSON
object to stdout. Requires explicit confirmation (force_ask) for destructive
commands, external deploys, credential/.env access, and edits to hook or
verifier files.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any

PROTECTED_CONFIG_PATHS: tuple[str, ...] = (
    ".agents/hooks.json",
    ".agents/scripts/pre_tool_guard.py",
    ".agents/agents/verifier.md",
    ".agents/agents/security-audit.md",
    ".agents/plugins/integrations-template/plugin.json",
    ".agents/plugins/integrations-template/mcp_config.json",
    "scripts/verify.py",
)

SAFE_ENV_FILES: frozenset[str] = frozenset({
    ".env.example",
    ".env.sample",
    ".env.template",
})

SENSITIVE_FILENAMES: frozenset[str] = frozenset({
    "credentials.json",
    ".npmrc",
    ".pypirc",
    ".netrc",
})

SENSITIVE_EXTENSIONS: tuple[str, ...] = (".pem", ".key", ".p12", ".pfx")

DESTRUCTIVE_CMD_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\brm\s+-[a-z]*r[a-z]*f", re.IGNORECASE),
    re.compile(r"\brm\s+-[a-z]*f[a-z]*r", re.IGNORECASE),
    re.compile(
        r"\brm\b[^\n]*(?:-[a-z]*r[a-z]*\s+-[a-z]*f|-[a-z]*f[a-z]*\s+-[a-z]*r"
        r"|--recursive[^\n]*--force|--force[^\n]*--recursive)",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:remove-item|ri)\b[^\n]*-recurse", re.IGNORECASE),
    re.compile(r"\bdel\s+/[sqf]", re.IGNORECASE),
    re.compile(r"\brmdir\s+/s\b", re.IGNORECASE),
    re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE),
    re.compile(r"\bgit\s+clean\s+-[a-z]*f", re.IGNORECASE),
    re.compile(r"\bgit\s+push\b[^\n]*(?:--force|-f\b)", re.IGNORECASE),
    re.compile(r"\bdrop\s+(?:table|database|schema)\b", re.IGNORECASE),
    re.compile(r"\btruncate\s+table\b", re.IGNORECASE),
    re.compile(r"\bdocker\s+system\s+prune\b", re.IGNORECASE),
    re.compile(r"\bdocker\s+volume\s+rm\b", re.IGNORECASE),
)

EXTERNAL_DEPLOY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:kubectl|helm)\s+(?:apply|delete|upgrade|install|uninstall)\b", re.IGNORECASE),
    re.compile(r"\bterraform\s+(?:apply|destroy)\b", re.IGNORECASE),
    re.compile(r"\bgcloud\b[^\n]*\b(?:deploy|delete)\b", re.IGNORECASE),
    re.compile(r"\baws\b[^\n]*\b(?:deploy|delete-stack|terminate-instances)\b", re.IGNORECASE),
    re.compile(r"\b(?:npm|pnpm)\s+publish\b", re.IGNORECASE),
    re.compile(r"\btwine\s+upload\b", re.IGNORECASE),
    re.compile(r"\bdocker\s+push\b", re.IGNORECASE),
    re.compile(r"\bgh\s+release\s+create\b", re.IGNORECASE),
    re.compile(r"\bfly\s+deploy\b", re.IGNORECASE),
    re.compile(r"\bvercel\b[^\n]*--prod\b", re.IGNORECASE),
)

SHELL_MUTATION_PATTERN = re.compile(
    r"(?:>>?|\btee\b|\bsed\s+-i\b|\bset-content\b|\badd-content\b|\bout-file\b"
    r"|\brm\b|\bdel\b|\bmv\b|\bmove-item\b|\bcopy-item\b|\bwrite_text\b|\bwritefile\b)",
    re.IGNORECASE,
)

ENV_FILE_TOKEN_PATTERN = re.compile(
    r"(?<![.\w-])(\.env(?:\.[a-z0-9_-]+)?)(?![a-z0-9_.-])",
    re.IGNORECASE,
)

ENV_DUMP_PATTERN = re.compile(
    r"(?:\bprintenv\b|\b(?:get-childitem|gci|dir|ls|get-item|gi)\s+env:"
    r"|\$env:|(?:^|[;|&])\s*env(?:\s*$|\s*[|;>&]))",
    re.IGNORECASE,
)

SENSITIVE_EXTENSION_CMD_PATTERN = re.compile(
    r"(?<![.\w-])[^\s'\"`]+(?:\.pem|\.key|\.p12|\.pfx)(?=$|[\s'\"`;|>&])",
    re.IGNORECASE,
)

FILE_WRITE_TOOLS: frozenset[str] = frozenset({
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
})

FILE_READ_TOOLS: frozenset[str] = frozenset({
    "read_file",
    "view_file",
    "view_file_outline",
    "read_resource",
})


def _normalize_path(raw_path: str) -> str:
    return raw_path.strip().replace("\\", "/").lower()


def _extract_path(args: dict[str, Any]) -> str:
    for key in ("Path", "path", "TargetFile", "target_file", "AbsolutePath", "file_path", "Uri"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return _normalize_path(value)
    return ""


def _extract_command(args: dict[str, Any]) -> str:
    for key in ("CommandLine", "commandLine", "command", "cmd"):
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _is_protected_config_path(norm_path: str) -> bool:
    return any(
        norm_path == protected or norm_path.endswith("/" + protected)
        for protected in PROTECTED_CONFIG_PATHS
    )


def _is_sensitive_path(norm_path: str) -> bool:
    if not norm_path:
        return False
    basename = norm_path.rsplit("/", 1)[-1]
    if basename in SAFE_ENV_FILES:
        return False
    if basename == ".env" or basename.startswith(".env."):
        return True
    if basename in SENSITIVE_FILENAMES:
        return True
    if basename.startswith(("id_rsa", "id_ed25519")):
        return True
    return basename.endswith(SENSITIVE_EXTENSIONS)


def _command_accesses_sensitive_file(command: str) -> bool:
    if ENV_DUMP_PATTERN.search(command):
        return True
    for match in ENV_FILE_TOKEN_PATTERN.finditer(command):
        token = match.group(1).lower()
        if token not in SAFE_ENV_FILES:
            return True
    if SENSITIVE_EXTENSION_CMD_PATTERN.search(command):
        return True
    lowered = command.lower()
    for fname in (*SENSITIVE_FILENAMES, "id_rsa", "id_ed25519"):
        if fname in lowered:
            return True
    return False


def _command_mutates_protected_path(command: str) -> bool:
    lowered = command.replace("\\", "/").lower()
    mentions_protected = any(path in lowered for path in PROTECTED_CONFIG_PATHS)
    return mentions_protected and bool(SHELL_MUTATION_PATTERN.search(lowered))


def evaluate_tool_call(payload: dict[str, Any]) -> dict[str, str]:
    """Evaluate a PreToolUse hook payload and return an Antigravity decision."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return {
            "decision": "force_ask",
            "reason": (
                "Missing or invalid toolCall in PreToolUse payload; "
                "manual confirmation required."
            ),
        }

    tool_name = str(tool_call.get("name", "")).lower()
    raw_args = tool_call.get("args")
    args = raw_args if isinstance(raw_args, dict) else {}

    if tool_name in FILE_WRITE_TOOLS:
        target = _extract_path(args)
        if _is_protected_config_path(target):
            return {
                "decision": "force_ask",
                "reason": (
                    "Modifying safety hooks or verifier files "
                    "requires explicit confirmation."
                ),
            }
        if _is_sensitive_path(target):
            return {
                "decision": "force_ask",
                "reason": "Modifying .env or credential files requires explicit confirmation.",
            }
        return {"decision": "allow"}

    if tool_name in FILE_READ_TOOLS:
        target = _extract_path(args)
        if _is_sensitive_path(target):
            return {
                "decision": "force_ask",
                "reason": "Accessing .env or credential files requires explicit confirmation.",
            }
        return {"decision": "allow"}

    if tool_name == "run_command":
        command = _extract_command(args)
        if any(pattern.search(command) for pattern in DESTRUCTIVE_CMD_PATTERNS):
            return {
                "decision": "force_ask",
                "reason": "Destructive shell command requires explicit user confirmation.",
            }
        if any(pattern.search(command) for pattern in EXTERNAL_DEPLOY_PATTERNS):
            return {
                "decision": "force_ask",
                "reason": (
                    "External deployment or publish command "
                    "requires explicit user confirmation."
                ),
            }
        if _command_mutates_protected_path(command):
            return {
                "decision": "force_ask",
                "reason": (
                    "Shell mutation of hooks or verifier files "
                    "requires explicit confirmation."
                ),
            }
        if _command_accesses_sensitive_file(command):
            return {
                "decision": "force_ask",
                "reason": (
                    "Shell access to .env, env dumps, or credentials "
                    "requires explicit confirmation."
                ),
            }
        return {"decision": "allow"}

    return {"decision": "allow"}


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        print(json.dumps({"decision": "allow"}))
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        print(
            json.dumps({
                "decision": "force_ask",
                "reason": (
                    "Unable to parse PreToolUse hook payload; "
                    "manual confirmation required."
                ),
            })
        )
        return 0

    if not isinstance(payload, dict):
        print(
            json.dumps({
                "decision": "force_ask",
                "reason": "Unexpected PreToolUse payload type; manual confirmation required.",
            })
        )
        return 0

    print(json.dumps(evaluate_tool_call(payload)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
