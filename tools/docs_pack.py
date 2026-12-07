"""Builds the documentation layer of the FR pack (helper, not part of the repo).

Reads the French documentation in docs/ (same relative paths as the TWoS
layer), and writes the JSGME layer "TWoS 2.2.27 FR - Documentation":
- .txt / .jsgme: UTF-8 in docs/ -> cp1252 with CRLF, like the English files;
- .html / .rtf: ASCII already (entities / escapes), copied with CRLF;
- the changelog is joined from its two translated halves;
- the second copy of TDW_Automation.txt is filled from data/Automation.

usage: python docs_pack.py <TWoS layer> <docs dir> <out layer dir>
"""
import pathlib
import sys

CHANGELOG = "The Wolves of Steel - Documentation/The Wolves of Steel - Changelogs/The Wolves of Steel Changelog.txt"
AUTOMATION = "data/Automation/TDW_Automation.txt"
AUTOMATION_COPY = ("The Wolves of Steel - Documentation/Other Readme Files and Docs/"
                   "autoscripts1.0_WOS_tuned/TDW_Automation.txt")


def lines_of(path):
    return path.read_text(encoding="utf-8").splitlines()


def main(src, docs, out):
    src, docs, out = pathlib.Path(src), pathlib.Path(docs), pathlib.Path(out)
    files = {}
    for p in docs.rglob("*"):
        rel = p.relative_to(docs).as_posix()
        if p.is_file() and not rel.startswith("work_"):
            files[rel] = lines_of(p)
    parts = [docs / "work_changelog_part1.txt", docs / "work_changelog_part2.txt"]
    if all(p.exists() for p in parts):
        files[CHANGELOG] = lines_of(parts[0]) + lines_of(parts[1])
    if AUTOMATION in files:
        files[AUTOMATION_COPY] = files[AUTOMATION]
    problems = 0
    for rel, lines in sorted(files.items()):
        english = src / rel
        if not english.exists():
            print(f"no English source: {rel}"); problems += 1; continue
        n_en = len(english.read_bytes().decode("cp1252", "replace").splitlines())
        if abs(n_en - len(lines)) > max(2, n_en // 50):
            print(f"line count {n_en} -> {len(lines)}: {rel}"); problems += 1
        text = "\r\n".join(lines) + "\r\n"
        ext = english.suffix.lower()
        if ext in (".html", ".rtf"):
            try:
                data = text.encode("ascii")
            except UnicodeEncodeError as e:
                print(f"non-ASCII in {rel}: {e}"); problems += 1; continue
            if ext == ".rtf" and text.count("{") - text.count("\\{") != text.count("}") - text.count("\\}"):
                print(f"unbalanced braces: {rel}"); problems += 1
        else:
            try:
                data = text.encode("cp1252")
            except UnicodeEncodeError as e:
                print(f"not cp1252 in {rel}: {e}"); problems += 1; continue
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"{len(files)} documentation files, {problems} problems")
    return problems


if __name__ == "__main__":
    sys.exit(1 if main(*sys.argv[1:4]) else 0)
