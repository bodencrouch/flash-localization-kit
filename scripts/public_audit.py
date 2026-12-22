#!/usr/bin/env python3
"""Fail closed if public source contains common private game artifacts or paths."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_SUFFIXES = {".swf", ".spl", ".sol", ".fla", ".xfl", ".png", ".jpg", ".jpeg", ".wav", ".mp3", ".mp4", ".flv", ".vtt", ".srt"}
def tracked(ref=None):
    command = ["git", "ls-tree", "-r", "--name-only", ref or "HEAD"]
    return subprocess.check_output(command, cwd=ROOT, text=True).splitlines()

def history():
    commits = subprocess.check_output(["git", "rev-list", "--all"], cwd=ROOT, text=True).splitlines()
    return commits

def main():
    problems = []
    markers = ("/" + "run/media/", "Mi" + "yui", "Ro" + "ndo", "Ka" + "ren", "Touch" + " the Girl", "Moody" + " Niece")
    marker_pattern = "(" + "|".join(re.escape(marker) for marker in markers) + ")"
    for name in tracked():
        if Path(name).suffix.lower() in FORBIDDEN_SUFFIXES:
            problems.append(f"tracked media artifact: {name}")
    for commit in history():
        for name in tracked(commit):
            if Path(name).suffix.lower() in FORBIDDEN_SUFFIXES:
                problems.append(f"historical media artifact: {commit[:12]}:{name}")
        result = subprocess.run(["git", "grep", "-I", "-n", "-E", marker_pattern, commit, "--"], cwd=ROOT, text=True, capture_output=True, check=False)
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr)
        if result.stdout:
            problems.extend(f"private marker: {line}" for line in result.stdout.splitlines())
    if problems:
        print("public audit failed:")
        print("\n".join(problems))
        return 1
    print(f"public audit passed: {len(history())} commit(s), no private markers or media artifacts")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
