#!/usr/bin/env python3
"""Keep the README's years-of-experience counter in step with the calendar.

Counts whole years since CAREER_START and writes them (as "N+") between the
<!-- YEARS_EXPERIENCE_START --> and <!-- YEARS_EXPERIENCE_END --> markers in
README.md.

    python .github/scripts/update_years.py                         # uses CAREER_START below
    CAREER_START=2020-09-01 python .github/scripts/update_years.py # one-off override

Run locally it only edits README.md. Inside GitHub Actions (GITHUB_ACTIONS=true)
it also commits and pushes that one file as github-actions[bot], without
changing the repository's git config.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

# The day you started building software professionally. Change this to your own date.
CAREER_START = "2021-01-01"

README_PATH = Path(__file__).resolve().parents[2] / "README.md"
MARKER = re.compile(
    r"(<!--\s*YEARS_EXPERIENCE_START\s*-->)\s*\d+\+?\s*(<!--\s*YEARS_EXPERIENCE_END\s*-->)",
    re.IGNORECASE,
)
BOT = ["-c", "user.name=github-actions[bot]",
       "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]


def full_years(start: date, today: date) -> int:
    """Completed years between two dates (birthday-style, not days / 365)."""
    return today.year - start.year - ((today.month, today.day) < (start.month, start.day))


def main() -> int:
    raw = os.environ.get("CAREER_START") or CAREER_START
    try:
        start = date.fromisoformat(raw)
    except ValueError:
        print(f"CAREER_START must be a date like 2021-01-01, got {raw!r}.")
        return 1
    today = date.today()
    if start > today:
        print(f"CAREER_START {start} is in the future.")
        return 1

    value = f"{full_years(start, today)}+"
    readme = README_PATH.read_bytes().decode("utf-8")  # bytes keep the file's line endings intact
    updated, count = MARKER.subn(rf"\g<1>{value}\g<2>", readme, count=1)
    if count == 0:
        print("No YEARS_EXPERIENCE_START/END markers in README.md; nothing changed.")
        return 1
    if updated == readme:
        print(f"README already shows {value} (counting from {start}).")
        return 0

    README_PATH.write_bytes(updated.encode("utf-8"))
    print(f"README updated to {value} (counting from {start}).")

    if os.environ.get("GITHUB_ACTIONS") == "true":
        message = f"chore: update years of experience to {value}"
        subprocess.run(["git", *BOT, "commit", "-m", message, "--", "README.md"], check=True,
                       cwd=README_PATH.parent)
        subprocess.run(["git", "push"], check=True, cwd=README_PATH.parent)
        print("Committed and pushed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
