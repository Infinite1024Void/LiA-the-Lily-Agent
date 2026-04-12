#!/usr/bin/env python3
"""lia_learn_util.py — Section-based line insertion for system-info.md.

Usage: python3 lia_learn_util.py insert "## Section" "line content" "/config/system-info.md"
"""
import sys
import os


def insert_line(header: str, line: str, content: str) -> str:
    """Insert line into the correct section of a markdown document.

    - If section exists: insert at end of section (before next ## or EOF)
    - If section doesn't exist: append new section at end
    """
    idx = content.find(header + "\n")
    if idx == -1:
        content = content.rstrip() + "\n\n" + header + "\n" + line + "\n"
    else:
        after_header = idx + len(header) + 1
        rest = content[after_header:]
        next_sec = rest.find("\n## ")
        if next_sec == -1:
            insert_at = after_header + len(rest.rstrip())
        else:
            insert_at = after_header + len(rest[:next_sec].rstrip())
        content = content[:insert_at] + "\n" + line + content[insert_at:]
    return content


if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[1] != "insert":
        print("Usage: python3 lia_learn_util.py insert HEADER LINE FILE", file=sys.stderr)
        sys.exit(1)

    header = sys.argv[2]
    line = sys.argv[3]
    path = sys.argv[4]

    with open(path, "r") as f:
        content = f.read()

    content = insert_line(header, line, content)

    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(content)
    os.replace(tmp, path)
