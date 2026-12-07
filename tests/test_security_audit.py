import json
from types import SimpleNamespace

import pytest

from scripts.audit_repository import ignore_checks, scan, sensitive_path


@pytest.mark.parametrize(
    ("parts", "rule"),
    [
        (("123456:", "a" * 35), "telegram-token"),
        (("ghp", "_", "a" * 36), "github-token"),
        (("AKIA", "A" * 16), "aws-access-key"),
        (("-----BEGIN ", "PRIVATE KEY-----"), "private-key"),
        (("https://", "account:", "hidden", "@example.invalid"), "credential-url"),
        (('password="', "a" * 40, '"'), "assigned-secret"),
    ],
)
def test_secret_rules_never_return_the_value(parts, rule):
    candidate = "".join(parts)
    result = scan(candidate.encode())
    assert rule in result
    assert candidate not in json.dumps(result)


@pytest.mark.parametrize(
    "path", [".env", ".env.local", "data/alerts.db", "local.db.pre-v2-test.bak", "private.key"]
)
def test_sensitive_paths_are_identified_without_opening(path):
    assert sensitive_path(path)


def test_placeholder_and_code_are_not_secret_values():
    assert not sensitive_path(".env.example")
    assert scan(b"TELEGRAM_BOT_TOKEN=BOTFATHER_TOKENINIZ") == []
    assert scan(b'token = os.getenv("TELEGRAM_BOT_TOKEN")') == []


def test_ignore_probe_uses_binary_nul_framing_on_windows(monkeypatch):
    def run(args, *, input, **kwargs):
        assert "-z" in args
        assert input == b".env\0.env.example\0data/alerts.db\0"
        assert "text" not in kwargs
        return SimpleNamespace(returncode=0, stdout=b".env\0data/alerts.db\0")

    monkeypatch.setattr("scripts.audit_repository.subprocess.run", run)
    assert ignore_checks([".env", ".env.example", "data/alerts.db"]) == {
        ".env": True,
        ".env.example": False,
        "data/alerts.db": True,
    }
