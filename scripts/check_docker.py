"""Build and verify a disposable offline Docker container; never load .env or production storage."""

import argparse
import subprocess

IMAGE = "kur-takip-bot:product-check"


def run(command: list[str], timeout: int) -> None:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"Docker check failed (exit {result.returncode}).")
    if result.stdout:
        print(result.stdout.strip())


def main(skip_build: bool = False) -> None:
    if not skip_build:
        run(["docker", "build", "--tag", IMAGE, "."], 300)
    run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--security-opt",
            "no-new-privileges",
            "--cap-drop",
            "ALL",
            IMAGE,
            "python",
            "-m",
            "scripts.check_container",
        ],
        60,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-build", action="store_true")
    main(parser.parse_args().skip_build)
