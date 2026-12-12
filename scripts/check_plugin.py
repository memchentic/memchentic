#!/usr/bin/env python3
"""Validate the in-repo agent plugin: manifests, catalogs, hooks, rules, skills.

Run from the repository root:

    python3 scripts/check_plugin.py            # all checks
    python3 scripts/check_plugin.py urls size  # named checks only

Standard library only. Exit status 1 when any check fails.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

PLUGIN = "marketplace/plugins/memchentic"
REPO_URL = "https://github.com/memchentic/memchentic"
MANIFESTS = {
    "claude": f"{PLUGIN}/.claude-plugin/plugin.json",
    "cursor": f"{PLUGIN}/.cursor-plugin/plugin.json",
}
CATALOGS = [
    ".cursor-plugin/marketplace.json",
    ".claude-plugin/marketplace.json",
]
ENTITIES = "application/api/src/memchentic/models/entities.py"
CAPTURE_RULE = f"{PLUGIN}/rules/memchentic-capture.mdc"
CAPTURE_SKILL = f"{PLUGIN}/skills/memchentic-capture/SKILL.md"
HOOK_SCRIPT = f"{PLUGIN}/hooks/session-start.sh"
CURSOR_HOOKS = f"{PLUGIN}/hooks/hooks.json"
CLAUDE_HOOKS = f"{PLUGIN}/hooks/claude.json"
OPENCODE_PACKAGE = f"{PLUGIN}/package.json"
OPENCODE_TEXT = f"{PLUGIN}/src/text.ts"
OPENCODE_INDEX = f"{PLUGIN}/src/index.ts"
ALWAYS_ON_BUDGET_BYTES = 8400
HOOK_CONTEXT_MAX_CHARS = 4000

Files = dict[str, str]


def load(root: Path) -> Files:
    """Read every plugin file, catalog and the entry-type enum into memory."""
    paths = [p for p in (root / "marketplace").rglob("*") if p.is_file()]
    paths += [root / name for name in (*CATALOGS, ENTITIES)]
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8", errors="replace")
        for p in paths
        if p.is_file()
    }


def exists(files: Files, path: str) -> bool:
    """True when ``path`` is a loaded file or a directory that holds one."""
    path = posixpath.normpath(path)
    return path in files or any(name.startswith(path + "/") for name in files)


def parse(files: Files, path: str, errors: list[str]) -> dict:
    """Return the JSON object in ``path``; record an error and return {} if bad."""
    if path not in files:
        errors.append(f"{path}: file is missing")
        return {}
    try:
        data = json.loads(files[path])
    except json.JSONDecodeError as exc:
        errors.append(f"{path}: invalid JSON ({exc})")
        return {}
    if not isinstance(data, dict):
        errors.append(f"{path}: top level is not an object")
        return {}
    return data


def catalog_entries(files: Files, errors: list[str]) -> list[tuple[str, dict, dict]]:
    """Return (catalog path, memchentic plugin entry, whole catalog) triples."""
    found = []
    for path in CATALOGS:
        catalog = parse(files, path, errors)
        entries = [e for e in catalog.get("plugins", []) if e.get("name") == "memchentic"]
        if len(entries) != 1:
            errors.append(f"{path}: expected one plugin entry named memchentic")
        found += [(path, entry, catalog) for entry in entries]
    return found


def hook_json_files(files: Files) -> list[str]:
    """Return the paths of the JSON files under the plugin's hooks directory."""
    prefix = f"{PLUGIN}/hooks/"
    return sorted(p for p in files if p.startswith(prefix) and p.endswith(".json"))


def section(text: str, heading: str) -> str | None:
    """Return the body under the level-2 heading that starts with ``heading``."""
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return match.group(1).strip() if match else None


def check_json(files: Files) -> list[str]:
    """Every manifest, catalog and hook file parses as a JSON object."""
    errors: list[str] = []
    for path in (*MANIFESTS.values(), OPENCODE_PACKAGE, *CATALOGS, *hook_json_files(files)):
        parse(files, path, errors)
    return errors


def check_versions(files: Files) -> list[str]:
    """All versioned files carry the same MAJOR.MINOR.PATCH plugin version."""
    errors: list[str] = []
    seen = {path: parse(files, path, errors).get("version") for path in MANIFESTS.values()}
    seen[OPENCODE_PACKAGE] = parse(files, OPENCODE_PACKAGE, errors).get("version")
    seen.update({path: entry.get("version") for path, entry, _ in catalog_entries(files, errors)})
    for path, version in seen.items():
        if not re.fullmatch(r"\d+\.\d+\.\d+", str(version)):
            errors.append(f"{path}: plugin version {version!r} is not MAJOR.MINOR.PATCH")
    if len(set(seen.values())) > 1:
        errors.append(f"plugin versions differ: {seen}")
    return errors


def check_urls(files: Files) -> list[str]:
    """Every homepage, repository and websiteURL equals ``REPO_URL``."""
    errors: list[str] = []
    found: list[tuple[str, str, object]] = []
    for path in MANIFESTS.values():
        data = parse(files, path, errors)
        found += [(path, key, data.get(key)) for key in ("homepage", "repository")]
        if "interface" in data:
            found.append((path, "interface.websiteURL", data["interface"].get("websiteURL")))
    for path, entry, _ in catalog_entries(files, errors):
        found += [(path, key, entry[key]) for key in ("homepage", "repository") if key in entry]
    for path, key, value in found:
        if value != REPO_URL:
            errors.append(f"{path}: {key} is {value!r}, expected {REPO_URL!r}")
    return errors


def check_paths(files: Files) -> list[str]:
    """Manifest path keys and catalog sources resolve to existing plugin paths."""
    errors: list[str] = []
    for path in MANIFESTS.values():
        data = parse(files, path, errors)
        keys = ("rules", "skills", "commands", "hooks", "logo")
        refs = {key: data[key] for key in keys if key in data}
        if "logo" in data.get("interface", {}):
            refs["interface.logo"] = data["interface"]["logo"]
        for key, ref in refs.items():
            if not exists(files, posixpath.join(PLUGIN, ref)):
                errors.append(f"{path}: {key} -> {ref!r} does not exist")
    for path, entry, catalog in catalog_entries(files, errors):
        source = entry.get("source")
        ref = source.get("path", "") if isinstance(source, dict) else str(source)
        root = catalog.get("metadata", {}).get("pluginRoot", "")
        # "./x" is read from the repository root; a bare name is joined to pluginRoot.
        target = ref if ref.startswith("./") or not root else posixpath.join(root, ref)
        resolved = posixpath.normpath(target)
        if resolved != PLUGIN:
            errors.append(f"{path}: source {ref!r} resolves to {resolved!r}, expected {PLUGIN!r}")
    return errors


def check_hooks(files: Files) -> list[str]:
    """Each host manifest names its own hook file with only its own event schema."""
    errors: list[str] = []
    expected = {
        "claude": (CLAUDE_HOOKS, None, ["PostToolUse", "SessionStart", "Stop", "UserPromptSubmit"]),
        "cursor": (CURSOR_HOOKS, 1, ["postToolUse", "sessionStart", "stop"]),
    }
    for host, (want, version, events) in expected.items():
        ref = parse(files, MANIFESTS[host], errors).get("hooks", "")
        path = posixpath.normpath(posixpath.join(PLUGIN, ref)) if ref else ""
        if path != want:
            errors.append(f"{MANIFESTS[host]}: hooks must name {want}, got {ref!r}")
            continue
        data = parse(files, path, errors)
        got = sorted(data.get("hooks", {}))
        if data.get("version") != version or got != events:
            errors.append(f"{path}: expected version {version} and events {events}, got {got}")
    for path in hook_json_files(files):
        if "/hooks/session-start.sh" not in files[path]:
            errors.append(f"{path}: does not run hooks/session-start.sh")
    return errors


def check_refs(files: Files) -> list[str]:
    """Rule and skill names in the texts resolve on the hosts that read them."""
    errors: list[str] = []
    rules = {
        posixpath.basename(p)[:-4]
        for p in files
        if p.startswith(f"{PLUGIN}/rules/") and p.endswith(".mdc")
    }
    skills = {
        p.split("/")[-2]
        for p in files
        if p.startswith(f"{PLUGIN}/skills/") and p.endswith("/SKILL.md")
    }
    for path, text in sorted(files.items()):
        if not path.startswith(f"{PLUGIN}/") or not path.endswith((".md", ".mdc")):
            continue
        # Skills and commands load on hosts that do not load rules.
        portable = "/skills/" in path or "/commands/" in path
        for kind, name in re.findall(r"\b(rule|skill)\s+`(memchentic[a-z-]*)`", text):
            if kind == "rule" and portable:
                errors.append(f"{path}: points at rule `{name}`, but rules load only in Cursor")
            elif kind == "rule" and name not in rules:
                errors.append(f"{path}: rule `{name}` does not exist")
            elif kind == "skill" and name not in skills:
                errors.append(f"{path}: skill `{name}` does not exist")
    for name in sorted(set(re.findall(r"memchentic-[a-z]+", files.get(HOOK_SCRIPT, "")))):
        if name not in skills:
            errors.append(f"{HOOK_SCRIPT}: names `{name}`, which is not a skill")
    return errors


def check_types(files: Files) -> list[str]:
    """The entry-type table has one home and matches the ``EntryType`` enum."""
    errors: list[str] = []
    block = re.search(r'class EntryType\(.*?\):\n(?:    """.*?"""\n\n)?((?:    \w+ = "\w+"\n)+)', files.get(ENTITIES, ""))
    enum = set(re.findall(r'= "(\w+)"', block.group(1))) if block else set()
    if not enum:
        return [f"{ENTITIES}: EntryType enum not found"]
    types_section = section(files.get(CAPTURE_SKILL, ""), "Entry types") or ""
    table = set(re.findall(r"^\| `(\w+)` \|", types_section, re.M))
    if table != enum:
        errors.append(
            f"{CAPTURE_SKILL}: entry-type table {sorted(table)} "
            f"differs from EntryType {sorted(enum)}"
        )
    for path in (CAPTURE_RULE, HOOK_SCRIPT):
        absent = sorted(v for v in enum if not re.search(rf"\b{v}\b", files.get(path, "")))
        if absent:
            errors.append(f"{path}: does not name entry type(s) {absent}")
    homes = sorted(
        p
        for p, text in files.items()
        if p.startswith(f"{PLUGIN}/") and "| Type | Use when |" in text
    )
    if homes != [CAPTURE_SKILL]:
        errors.append(f"the entry-type table must exist only in {CAPTURE_SKILL}; found in {homes}")
    return errors


def check_sync(files: Files) -> list[str]:
    """The Refuse section is identical in the capture rule and capture skill."""
    rule = section(files.get(CAPTURE_RULE, ""), "Refuse")
    skill = section(files.get(CAPTURE_SKILL, ""), "Refuse")
    if rule is None or skill is None:
        return ["Refuse section missing from the capture rule or the capture skill"]
    if rule != skill:
        return [f"Refuse section differs between {CAPTURE_RULE} and {CAPTURE_SKILL}"]
    return []


def check_size(files: Files) -> list[str]:
    """The always-applied rules stay within ``ALWAYS_ON_BUDGET_BYTES``."""
    sizes = {
        path: len(text.encode("utf-8"))
        for path, text in sorted(files.items())
        if path.startswith(f"{PLUGIN}/rules/") and re.search(r"^alwaysApply: true$", text, re.M)
    }
    total = sum(sizes.values())
    if total > ALWAYS_ON_BUDGET_BYTES:
        budget = ALWAYS_ON_BUDGET_BYTES
        return [f"always-applied rules total {total} bytes (budget {budget}): {sizes}"]
    return []


def check_script(files: Files) -> list[str]:
    """The hook script prints the session-start context for each host and nothing else."""
    errors: list[str] = []
    text = files.get(HOOK_SCRIPT)
    if text is None:
        return [f"{HOOK_SCRIPT}: file is missing"]
    quoted = re.search(r"^CONTEXT='(.*?)'$", text, re.S | re.M)
    if quoted is None or "'" in quoted.group(1):
        errors.append(
            f"{HOOK_SCRIPT}: CONTEXT must be one single-quoted string without apostrophes"
        )
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "hook.sh"
        script.write_text(text)
        env = {**os.environ, "TMPDIR": tmp, "HOME": tmp, "XDG_DATA_HOME": tmp}

        def run(args: list[str], payload: dict) -> dict | None:
            label = f"{HOOK_SCRIPT} {' '.join(args)}".strip()
            proc = subprocess.run(
                ["bash", str(script), *args],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=10,
                env=env,
                check=False,
            )
            try:
                out = json.loads(proc.stdout)
            except json.JSONDecodeError:
                detail = proc.stderr.strip()[:200]
                errors.append(f"{label}: exit {proc.returncode}, output is not JSON: {detail}")
                return None
            return out if isinstance(out, dict) else None

        def context(out: dict | None) -> str:
            if not out:
                return ""
            nested = out.get("hookSpecificOutput")
            ctx = nested if isinstance(nested, dict) else out
            return str(
                ctx.get("additionalContext")
                or ctx.get("additional_context")
                or ctx.get("followup_message")
                or ctx.get("reason")
                or ""
            )

        for args, key in (([], "hookSpecificOutput"), (["cursor"], "additional_context")):
            out = run(args, {})
            label = f"{HOOK_SCRIPT} {' '.join(args)}".strip()
            if out is not None and list(out) != [key]:
                errors.append(f"{label}: top-level keys {list(out)}, expected [{key!r}]")
            if out is not None and not 0 < len(context(out)) <= HOOK_CONTEXT_MAX_CHARS:
                errors.append(f"{label}: context length is not within 1..{HOOK_CONTEXT_MAX_CHARS}")

        if run(["legacy"], {"tool_name": "Shell"}) != {}:
            errors.append(f"{HOOK_SCRIPT} legacy: a stale hook entry must print {{}}")
    return errors


def _shell_string(files: Files, name: str) -> str | None:
    """Return the single-quoted ``name='...'`` value from the hook script."""
    match = re.search(rf"^{name}='(.*?)'$", files.get(HOOK_SCRIPT, ""), re.S | re.M)
    return match.group(1) if match else None


def _ts_string(text: str, name: str) -> str | None:
    """Return the JSON-string value of ``export const name = "...";``."""
    match = re.search(rf'export const {name}[^=]*= ("(?:[^"\\]|\\.)*");', text)
    if match is None:
        return None
    try:
        value = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, str) else None


def check_opencode(files: Files) -> list[str]:
    """The OpenCode package shape and its texts stay in sync with the hook script."""
    errors: list[str] = []
    package = parse(files, OPENCODE_PACKAGE, errors)
    if package:
        if package.get("type") != "module":
            errors.append(f"{OPENCODE_PACKAGE}: type must be \"module\"")
        exports = package.get("exports", {})
        if not isinstance(exports, dict) or exports.get(".") != "./src/index.ts":
            errors.append(f"{OPENCODE_PACKAGE}: exports[\".\"] must be ./src/index.ts")
        shipped = package.get("files", [])
        for needed in ("src", "skills"):
            if needed not in shipped:
                errors.append(f"{OPENCODE_PACKAGE}: files must cover {needed}/ (got {shipped!r})")
        if "@opencode/plugin" not in package.get("dependencies", {}):
            errors.append(f"{OPENCODE_PACKAGE}: dependencies must include @opencode/plugin")
    texts = files.get(OPENCODE_TEXT, "")
    if OPENCODE_TEXT not in files:
        errors.append(f"{OPENCODE_TEXT}: file is missing")
    for name in ("CONTEXT", "REMINDER"):
        if _ts_string(texts, name) != _shell_string(files, name):
            errors.append(
                f"{OPENCODE_TEXT}: {name} differs from {HOOK_SCRIPT}; keep the copies in sync"
            )
    shell = files.get(HOOK_SCRIPT, "")
    for name in ("RECALL_EVERY", "SAVE_EVERY", "STOP_MIN_TOOLS"):
        shell_value = re.search(rf"^{name}=(\d+)$", shell, re.M)
        ts_value = re.search(rf"export const {name}[^=]*= (\d+);", texts)
        if not shell_value or not ts_value or shell_value.group(1) != ts_value.group(1):
            errors.append(f"{OPENCODE_TEXT}: {name} differs from {HOOK_SCRIPT}")
    index = files.get(OPENCODE_INDEX, "")
    if 'id: "memchentic"' not in index:
        errors.append(f"{OPENCODE_INDEX}: Plugin.define id must be \"memchentic\"")
    if "server:" not in index and "serverV1" not in index:
        errors.append(f"{OPENCODE_INDEX}: default export must expose the V1 server() twin")
    return errors


CHECKS: dict[str, Callable[[Files], list[str]]] = {
    "json": check_json,
    "versions": check_versions,
    "urls": check_urls,
    "paths": check_paths,
    "hooks": check_hooks,
    "refs": check_refs,
    "types": check_types,
    "sync": check_sync,
    "size": check_size,
    "script": check_script,
    "opencode": check_opencode,
}


def main(argv: list[str]) -> int:
    """Run the named checks (default: all) and return the exit status."""
    names = argv or list(CHECKS)
    unknown = [name for name in names if name not in CHECKS]
    if unknown:
        print(f"unknown check(s) {unknown}; choose from {list(CHECKS)}")
        return 2
    files = load(Path.cwd())
    failed = 0
    for name in names:
        errors = CHECKS[name](files)
        print(f"{name}: {'ok' if not errors else f'{len(errors)} error(s)'}")
        for error in errors:
            print(f"  {error}")
        failed += bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
