"""Everything read from the examined repository goes through git, always at a named commit, never from the work tree."""

import re
import subprocess
from pathlib import Path


class Repo:
    def __init__(self, path: Path, folder: str):
        self.path, self.folder = path, folder

    @classmethod
    def download(cls, url: str, path: Path, folder: str) -> "Repo":
        if not (path / ".git").exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "clone", "--quiet", url, str(path)], check=True)
        return cls(path, folder)

    def _git(self, *args: str, **kwargs) -> str:
        done = subprocess.run(["git", "-C", str(self.path), *args], capture_output=True, check=True, **kwargs)
        return done.stdout.decode("utf-8", errors="replace")

    def commit(self, name: str) -> str:
        return self._git("rev-parse", "--verify", f"{name}^{{commit}}").strip()

    def files(self, commit: str) -> dict[str, str]:
        """Python files and the hash of their content; two equal hashes mean an unchanged file."""
        found = {}
        for line in self._git("ls-tree", "-r", commit, "--", self.folder).splitlines():
            details, path = line.split("\t")
            if path.endswith(".py"):
                found[path] = details.split()[2]
        return found

    def read(self, commit: str, path: str) -> str:
        return self._git("show", f"{commit}:{path}")

    def blame(self, commit: str, path: str) -> list[tuple[int, str]]:
        """For every line: when it was last changed, and by which commit."""
        times, lines, current = {}, [], ""
        for line in self._git("blame", "--porcelain", commit, "--", path).splitlines():
            if match := re.match(r"([0-9a-f]{40}) \d+ \d+", line):
                current = match[1]
            elif line.startswith("committer-time "):
                times[current] = int(line.split()[1])
            elif line.startswith("\t"):
                lines.append((times[current], current))
        return lines

    def history(self, commit: str) -> list[dict]:
        """Commits that touched the folder, newest first."""
        text = self._git("log", "--format=%x1e%H%x1f%cs%x1f%s", "--name-only", commit, "--", self.folder)
        entries = []
        for block in text.split("\x1e")[1:]:
            head, *files = block.strip().split("\n")
            sha, date, subject = head.split("\x1f")
            entries.append({"commit": sha, "date": date, "subject": subject, "files": [f for f in files if f]})
        return entries
