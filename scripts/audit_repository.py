"""Read-only Git/optional public GitHub audit. Never print secret values or read local .env."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

RULES = {
    "telegram-token": rb"\b[0-9]{5,16}:[A-Za-z0-9_-]{20,}\b",
    "github-token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})\b",
    "aws-access-key": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "private-key": rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----",
    "credential-url": rb"https?://[^\s/:@]+:[^\s/@]+@",
    "assigned-secret": (
        rb"(?i)(?:api[_-]?key|secret|password|(?:access[_-]?)?token)"
        rb"\s*[=:]\s*[\"']([A-Za-z0-9_./+:-]{24,})[\"']"
    ),
    "openai-api-key": rb"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}\b",
}


def scan(data: bytes) -> list[str]:
    """Return rule names only. Matching material must never leave this function."""
    return [name for name, pattern in RULES.items() if re.search(pattern, data)]


def git(*args: str, data: bytes | None = None) -> bytes:
    result = subprocess.run(
        ["git", *args], input=data, capture_output=True, check=False, timeout=60
    )
    if result.returncode:
        raise RuntimeError("Git inspection failed; raw stderr intentionally suppressed.")
    return result.stdout


def sensitive_path(path: str) -> bool:
    p = Path(path)
    name = p.name.lower()
    return (
        (name.startswith(".env") and name != ".env.example")
        or "data" in p.parts
        or name.endswith((".db", ".sqlite", ".sqlite3", ".bak", ".pem", ".key", ".p12", ".pfx"))
        or ".db." in name
        or ".db-" in name
    )


def public_github_refs(url: str) -> tuple[str, list[str]]:
    # Strip credentials/query from consideration; never use authenticated URLs.
    match = re.fullmatch(r"git@github\.com:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?", url)
    parsed = urlsplit(url)
    repo = match[1] if match else parsed.path.strip("/").removesuffix(".git")
    if not match and (
        parsed.hostname != "github.com"
        or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
    ):
        return "unsupported-remote", []
    refs = []
    for kind in ("heads", "tags"):
        request = Request(
            f"https://api.github.com/repos/{repo}/git/matching-refs/{kind}/",
            headers={
                "User-Agent": "KurTakip-ReadOnlyAudit",
                "Accept": "application/vnd.github+json",
            },
        )
        with urlopen(request, timeout=20) as response:
            rows = json.load(response)
        if not isinstance(rows, list):
            return "unverified-response", []
        for row in rows:
            oid = row["object"]["sha"]
            if not re.fullmatch(r"[0-9a-f]{40,64}", oid):
                return "unverified-response", []
            refs.append(oid)
    return "public-github", refs


def ignore_checks(probes: list[str]) -> dict[str, bool]:
    # NUL framing avoids Windows text-mode CRLF conversion and Git path quoting.
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin", "-z"],
        input=b"\0".join(name.encode() for name in probes) + b"\0",
        capture_output=True,
        check=False,
        timeout=15,
    )
    if result.returncode not in {0, 1}:
        raise RuntimeError("Ignore inspection failed.")
    ignored = {name.decode() for name in result.stdout.split(b"\0") if name}
    return {name: name in ignored for name in probes}


def audit(check_remote: bool = False) -> dict:
    git("fsck", "--full")
    head = git("rev-parse", "HEAD").decode().strip()
    paths: dict[str, list[str]] = {}
    historic_paths = set()
    for line in (
        git("rev-list", "--objects", "--all", "--reflog").decode(errors="replace").splitlines()
    ):
        oid, _, path = line.partition(" ")
        if path:
            paths.setdefault(oid, []).append(path)
            historic_paths.add(path)
    objects = git("cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype)")
    ids = [
        line.split()[0]
        for line in objects.splitlines()
        if line.split()[1] in {b"blob", b"commit", b"tag"}
    ]
    findings = []
    # Includes unreachable objects and reflog-only history, not just the current checkout.
    raw = git("cat-file", "--batch", data=b"\n".join(ids) + b"\n")
    cursor = 0
    for oid in ids:
        end = raw.index(b"\n", cursor)
        size = int(raw[cursor:end].split()[2])
        content = raw[end + 1 : end + 1 + size]
        cursor = end + 1 + size + 1
        for rule in scan(content):
            findings.append(
                {
                    "area": "git-object",
                    "rule": rule,
                    "object": oid.decode()[:12],
                    "paths": paths.get(oid.decode(), []),
                }
            )
    for path in sorted(historic_paths):
        if sensitive_path(path):
            findings.append({"area": "git-history-path", "rule": "sensitive-file", "path": path})
    files = git("ls-files", "-z").split(b"\0") + git(
        "ls-files", "--others", "--exclude-standard", "-z"
    ).split(b"\0")
    working_count = 0
    for name in set(files) - {b""}:
        path = name.decode(errors="replace")
        if sensitive_path(path):
            findings.append({"area": "working-path", "rule": "sensitive-file", "path": path})
            continue  # In particular: never open local .env or a production database.
        file = Path(path)
        if file.is_file() and not file.is_symlink():
            working_count += 1
            for rule in scan(file.read_bytes()):
                findings.append({"area": "working-file", "rule": rule, "path": path})
    remotes = []
    for name in git("remote").decode().splitlines():
        url = git("remote", "get-url", name).decode().strip()
        for rule in scan(url.encode()):
            findings.append({"area": "remote-config", "rule": rule, "remote": name})
        item = {"name": name, "status": "not-checked"}
        if check_remote:
            try:
                status, refs = public_github_refs(url)
                missing = []
                for ref in refs:
                    try:
                        git("cat-file", "-e", ref)
                    except RuntimeError:
                        missing.append(ref[:12])
                item.update(status=status, refs=len(refs), missing_local_objects=missing)
                if not refs or missing:
                    item["status"] = "incomplete-remote-coverage"
            except Exception as exc:
                # An HTTP error can contain URL/credentials: output only its type.
                item["status"] = "unverified-" + type(exc).__name__
        remotes.append(item)
    probes = [
        ".env",
        ".env.local",
        ".env.example",
        "data/alerts.db",
        "custom.db.pre-v2-20261207.bak",
        "artifacts/preview.png",
        "private.key",
    ]
    ignore_result = ignore_checks(probes)
    for name, ignored in ignore_result.items():
        if ignored != (name != ".env.example"):
            findings.append({"area": "ignore-policy", "rule": "ignore-gap", "path": name})
    return {
        "head": head,
        "git_objects_scanned": len(ids),
        "working_files_scanned": working_count,
        "historical_paths": len(historic_paths),
        "remotes": remotes,
        "findings": findings,
        "values_redacted": True,
        "git_integrity": "passed",
        "ignore_checks": ignore_result,
        "limits": "Pattern scan, not proof of absence. No local .env/database/log reading; "
        "no remote changes, fetch, commit or push. Private GitHub/PR/fork/CI secrets not audited.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--remote", action="store_true", help="Check public GitHub branch/tag refs anonymously"
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.remote)
        rendered = json.dumps(report, ensure_ascii=False, indent=2)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        if report["findings"]:
            return 1
        if args.remote and (
            not report["remotes"]
            or any(remote["status"] != "public-github" for remote in report["remotes"])
        ):
            return 2
        return 0
    except Exception as exc:
        print(json.dumps({"audit": "incomplete", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
