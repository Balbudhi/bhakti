#!/usr/bin/env python3
"""Check tracked paths and the assembled site. Never print the matched contents."""
import os
import re
import subprocess
import sys
from pathlib import Path

from song import AUDIO, ROOT

PRIVATE = {".transcription", ".ssh", ".aws", ".env", "id_rsa", "id_ed25519", "credentials.json"}
SENSITIVE = re.compile(
    rb"/(?<![a-zA-Z0-9.-]/)(?:Users|home)/[\w.-]+/|/(?:private/tmp|var/folders)/|[A-Za-z]:\\Users\\"
    rb"""|(?:~|\$HOME|\$\{HOME\})/(?:Dev|Desktop|Downloads|Documents)/|Path\.home\(\)\s*/\s*["']Dev(?:/|["'])"""
    rb"|(?i:\bowner(?:'s)? \(iOS \d+\.|\$\d+\.\d+ (?:remaining|available)\b)"
    rb"|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"
    rb"|sk-or-v1-[a-fA-F0-9]{48,}|(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{32,}"
    rb"|[?&](?:X-Amz-Signature|X-Goog-Signature)=[a-fA-F0-9]{32,}"
)


def findings(root: Path):
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    paths = {root / os.fsdecode(name) for name in names.split(b"\0") if name}
    paths.update(path for path in (root / "_site").rglob("*") if path.is_file())
    for path in sorted(paths):
        relative = path.relative_to(root)
        if path.is_symlink() or (path.is_file() and (
                PRIVATE.intersection(relative.parts)
                or path.name.startswith(".env.") and path.name != ".env.example"
                or path.suffix.lower() in (*AUDIO, ".pem", ".key", ".pfx", ".p12")
                or SENSITIVE.search(path.read_bytes()))):
            yield relative.as_posix()


if __name__ == "__main__":
    if not (ROOT / "_site/index.html").is_file():
        sys.exit("Assemble the site before checking public files.")
    problems = list(findings(ROOT))
    if problems:
        sys.exit("Review possible private material in:\n" + "\n".join(problems))
    print("Checked tracked files and assembled site for private material.")
