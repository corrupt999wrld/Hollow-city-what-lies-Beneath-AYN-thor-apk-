#!/usr/bin/env python3
"""Print the notes for a new release: what is in it.

The top section of CHANGELOG.md (skipped if the last release already had it),
then every commit since that release, so nothing is ever left off.

usage: python3 release_notes.py [previous_tag]     (run in the repository)
"""
import subprocess
import sys


def top_section(text):
    parts = ("\n" + text).split("\n## ")
    return "## " + parts[1].strip() if len(parts) > 1 else ""


def git(*args):
    r = subprocess.run(["git"] + list(args), capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


last = sys.argv[1] if len(sys.argv) > 1 else ""
with open("CHANGELOG.md", encoding="utf-8") as f:
    new = top_section(f.read())

print("Download HollowCity-Thor.apk on the Thor and open it to install. "
      "Installing over an older one keeps your save.\n")
if new and (not last or new != top_section(git("show", last + ":CHANGELOG.md"))):
    print("# What's in this release\n")
    print(new + "\n")
commits = git("log", "--pretty=- %s", last + "..HEAD" if last else "-10").strip()
if commits:
    print("# Changes since " + (last or "the start") + "\n")
    print(commits)
