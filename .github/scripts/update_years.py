#!/usr/bin/env python3
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

USERNAME = os.environ.get("USERNAME", "Simonwachira7318")
README_PATH = Path("README.md")
TOKEN = os.environ.get("GITHUB_TOKEN")

if not TOKEN:
    print("GITHUB_TOKEN is missing. Cannot update README.")
    sys.exit(1)

headers = {
    "Authorization": f"token {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

response = requests.get(f"https://api.github.com/users/{USERNAME}", headers=headers, timeout=20)
response.raise_for_status()
account = response.json()
created_at = account.get("created_at")
if not created_at:
    print("GitHub account created_at not found.")
    sys.exit(1)

created_dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
now = datetime.now(timezone.utc)
years = int((now - created_dt).days / 365.25)
updated_value = f"{years}+"

readme = README_PATH.read_text(encoding="utf-8")
pattern = re.compile(
    r"<!--\s*YEARS_EXPERIENCE_START\s*-->\s*\d+\+?\s*<!--\s*YEARS_EXPERIENCE_END\s*-->",
    re.IGNORECASE,
)
new_readme, count = pattern.subn(
    f"<!-- YEARS_EXPERIENCE_START -->{updated_value}<!-- YEARS_EXPERIENCE_END -->",
    readme,
    count=1,
)

if count == 0:
    fallback = re.compile(r"(<h4>)(\d+\+?)(</h4>)", re.IGNORECASE)
    new_readme, count = fallback.subn(r"\1" + updated_value + r"\3", readme, count=1)
    if count == 0:
        print("No experience counter found in README. Exiting without changes.")
        sys.exit(0)

if new_readme == readme:
    print("README already contains the correct years value.")
    sys.exit(0)

README_PATH.write_text(new_readme, encoding="utf-8")

subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
subprocess.run(["git", "add", str(README_PATH)], check=True)
result = subprocess.run([
    "git",
    "commit",
    "-m",
    f"chore: update years of experience to {updated_value}",
], capture_output=True, text=True)

if result.returncode == 0:
    subprocess.run(["git", "push"], check=True)
    print(f"README updated to {updated_value} and pushed.")
else:
    print("No changes to commit or commit failed:")
    print(result.stderr.strip() or result.stdout.strip())
