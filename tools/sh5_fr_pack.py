#!/usr/bin/env python3
"""Build a French localization layer for SH5 + TWoS from English target files.

The target (for example the TWoS 2.2.27 layer, or one TWoS add-on) gives the
structure and every gameplay value: keys, line order, radio message timings,
key codes. Only text comes from French sources:

  * French mod folders (--fr, later ones win), such as Choum's 2.2.12 packs;
  * an optional English baseline (--baseline-dir + --baseline-suffix): the
    English files the French mod was laid over, as kept by JSGME in !BACKUP
    under "<file>.<mod name>". A French text is reused only when its English
    source did not change between the baseline and the target;
  * extra French mods read only for .upc/.upcge display texts (--upc-fr,
    later ones win, after --fr), such as Choum's R.S.D and Equipment
    translations, whose other values are outdated gameplay;
  * an optional keyboard mod (--keyboard): its key bindings that differ from the
    baseline are ported onto the target Commands.cfg;
  * optional manual translation tables (--manual, UTF-8 TSV: path, id, text;
    path '*' applies to that exact English text in any file), which win over
    everything else.

Formats handled:

  keyed   .tsr, menu.txt, names.cfg, soannames.cfg   [section] key=value
  radio   RadioMessages/**/*.txt                     tab-separated rows
  keys    Commands.cfg                               [CmdN] Name= KeyN=
  script  .sha, .sht, .shn (TDW automation, tutorials, navigation): titles,
          descriptions, DisplayText-like commands and waypoint messages;
          [HISTORICMISSION] follows the translated mission titles
  options TheDarkWraithUserOptions.py: #DESCRIPTION comments
          (written in ASCII) and A/Q, W/Z hotkeys swapped with --keyboard
  upc     .upc, .upcge: only the display text fields (UPC_TEXT_FIELDS) of
          sections matched by their ID= path; every other line is the
          target's. Fields whose value is a UPCLocalization label key are
          left alone (translated through UPCLocalization.tsr)
  whole   other French files (textures, charts...) reused as is when the
          English file is unchanged since the baseline

Keyed and radio files with no French source (except names.cfg, crew names;
radio messages are translated '|' segment by segment) and scripts
with no reusable French file are translated text by text from the manual
tables and the translation memory. The OptionsFileEditorViewer "Francais"
language pack, an English copy in TWoS, is translated this way and written as
UTF-8 with BOM.

Gameplay files (.cfg, .sim, .upc/.upcge values...) are never copied. In
.upc/.upcge files only the display text fields are replaced; the pairs are also
read to map renumbered label keys through their ID= values.

Each file is decoded with its own encoding (UTF-8 with BOM, UTF-8, else
Windows-1252, undefined bytes preserved). Output keeps the English file's
encoding, except radio messages, which are written as UTF-8 with BOM like the
French packs and most TWoS radio files. Nothing is written outside --out. Outputs:

  <out>/...                  translated files, with the target's path spelling
  <report>                   JSON summary
  <todo>                     TSV of strings left in English, with the reason
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

GAMEPLAY_EXT = {".upc", ".upcge", ".cfg", ".eqp", ".sim", ".zon", ".dat", ".dsd", ".val", ".sns",
                ".mis", ".aix", ".ini", ".cam", ".prt", ".fx", ".gr2", ".shp", ".bak"}
KEYED_CFG = {"names.cfg", "soannames.cfg"}
LABEL_FIELDS = ("NameDisplayable", "Info", "Notes", "Name", "DisplayName", "Description")
UPC_EXT = (".upc", ".upcge")
# Free text shown in game (equipment, compartments, crew ranks). Info/Notes
# hold label keys only; DamageDescriptionN rows mix text with gameplay values.
UPC_TEXT_FIELDS = ("NameDisplayable", "ShortNameDisplayable", "TechnicalDescription", "GeneralDescription",
                   "DescriptionWhenPlayerHasTheRank", "DescriptionWhenPlayerDoesntHaveTheRank")


# --------------------------------------------------------------------------- io

BOM = b"\xef\xbb\xbf"


def decode(data: bytes) -> tuple[str, str]:
    """Text and encoding: 'utf-8-sig' (BOM), 'utf-8' (valid, non-ASCII) or
    'cp1252'. Undefined cp1252 bytes survive as surrogates."""
    if data.startswith(BOM):
        return data[3:].decode("utf-8", "surrogateescape"), "utf-8-sig"
    if any(b >= 0x80 for b in data):
        try:
            return data.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            pass
    return data.decode("cp1252", "surrogateescape"), "cp1252"


def encode(text: str, encoding: str) -> bytes:
    if encoding == "utf-8-sig":
        return BOM + text.encode("utf-8", "surrogateescape")
    return text.encode(encoding, "surrogateescape")


def read_text(path: Path) -> str:
    return decode(path.read_bytes())[0]


def write_text(path: Path, text: str, encoding: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode(text, encoding))


def split_lines(text: str) -> list[str]:
    """Split on '\\n' only (cp1252 0x85 decodes to U+2026, never a break)."""
    return text.split("\n")


def index_tree(root: Path, exclude_top: set[str] = frozenset()) -> dict[str, Path]:
    """Lower-case '/' relative path -> file path."""
    out: dict[str, Path] = {}
    if not root.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        if Path(dirpath) == root:
            dirnames[:] = [d for d in dirnames if d.lower() not in exclude_top]
        for name in filenames:
            p = Path(dirpath) / name
            out[p.relative_to(root).as_posix().lower()] = p
    return out


def display(text: str) -> str:
    return text.encode("utf-8", "replace").decode("utf-8")


NUMBER = re.compile(r"\d+")


EN_MONTHS = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|"
                       r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\b")
FR_MONTHS = re.compile(r"\b(janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|"
                       r"novembre|d[ée]cembre)\b", re.IGNORECASE)
MONTH_NUMBER = {name: i + 1 for i, names in enumerate([
    ("january", "jan", "janvier"), ("february", "feb", "février", "fevrier"), ("march", "mar", "mars"),
    ("april", "apr", "avril"), ("may", "mai"), ("june", "jun", "juin"), ("july", "jul", "juillet"),
    ("august", "aug", "août", "aout"), ("september", "sep", "sept", "septembre"),
    ("october", "oct", "octobre"), ("november", "nov", "novembre"), ("december", "dec", "décembre",
                                                                     "decembre")]) for name in names}


def number_tokens(text: str) -> list[int]:
    """Numbers of a text, with dates normalized: 19391016, 1939/10/16 and
    "16 October 1939" / "16 octobre 1939" give the same tokens."""
    tokens = []
    for run in NUMBER.findall(text):
        if len(run) == 8 and run.startswith("19"):
            tokens += [int(run[:4]), int(run[4:6]), int(run[6:])]
        else:
            tokens.append(int(run))
    for pattern in (EN_MONTHS, FR_MONTHS):
        tokens += [MONTH_NUMBER[m.lower()] for m in pattern.findall(text)]
    return sorted(tokens)


def numbers_match(en: str, fr: str) -> bool:
    return number_tokens(en) == number_tokens(fr)


def has_letters(text: str) -> bool:
    return any(c.isalpha() for c in text)


# ---------------------------------------------------------------------- report

@dataclass
class Report:
    files: collections.Counter = field(default_factory=collections.Counter)
    strings: collections.Counter = field(default_factory=collections.Counter)
    todo: list[tuple[str, str, str, str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def left_english(self, path: str, ident: str, en: str, candidate: str, reason: str) -> None:
        self.strings["english:" + reason] += 1
        self.todo.append((path, ident, display(en), display(candidate), reason))


# ------------------------------------------------------------------ translator

class Memory:
    """English text -> French text pairs observed in aligned sources."""

    def __init__(self) -> None:
        self.pairs: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)

    def add(self, en: str, fr: str) -> None:
        if en.strip() and fr.strip() and en != fr and has_letters(en):
            self.pairs[en][fr] += 1

    def lookup(self, en: str) -> str | None:
        found = self.pairs.get(en)
        if not found or len(found) != 1:
            return None
        return next(iter(found))


@dataclass
class Choice:
    text: str
    source: str  # manual | fr | memory | english


BDU_CIPHER = re.compile(r"^\s*BDU\b[^_]*_\|\|[A-Z ]*$")


def decide_segments(path: str, ident: str, en: str, memory: Memory, manual: dict, report: Report,
                    reason: str) -> Choice:
    """Translates each '|' segment through the global manual entries (exact
    text, else stripped text with the English edges kept) and the memory.
    Untranslated segments are reported one by one, the whole text stays
    English until every segment is translated."""
    out, missing = [], []
    for n, segment in enumerate(en.split("|")):
        core = segment.strip()
        lead, trail = segment[: len(segment) - len(segment.lstrip())], segment[len(segment.rstrip()):]
        if ("*", segment) in manual:
            out.append(manual[("*", segment)])
        elif not core or not has_letters(core):
            out.append(segment)
        elif ("*", core) in manual:
            out.append(lead + manual[("*", core)] + trail)
        elif memory.lookup(core) is not None and numbers_match(core, memory.lookup(core)):
            out.append(lead + memory.lookup(core) + trail)
        else:
            out.append(segment)
            missing.append((n, core))
    if not missing:
        return Choice("|".join(out), "manual")
    for n, core in missing:
        report.left_english(path, f"{ident}|{n}", core, "", reason)
    return Choice(en, "english")


def decide(path: str, ident: str, en: str, fr: str | None, baseline: str | None,
           has_baseline_file: bool, memory: Memory, manual: dict, report: Report,
           missing_reason: str = "no-french", segments: bool = False) -> Choice:
    """Pick the French text for one English string. With segments, a text
    with no French source is translated piece by piece between '|' line
    breaks (radio messages), so repeated lines are translated once."""
    if (path, ident) in manual:
        return Choice(manual[(path, ident)], "manual")
    if ("*", en) in manual:  # global entry: this English text anywhere
        return Choice(manual[("*", en)], "manual")
    if not en.strip() or not has_letters(en):
        return Choice(en, "english")
    if BDU_CIPHER.match(en):  # Enigma cipher groups, decoded in game: never translated
        return Choice(en, "same-as-english")
    reason = missing_reason
    if fr is not None:
        if has_baseline_file and baseline is not None and baseline != en:
            reason = "english-changed"
        elif not numbers_match(en, fr):
            reason = "numbers-differ"
        elif fr == en:
            # Names, identifiers, ciphers... A final English detector catches
            # real sentences left untranslated.
            return Choice(fr, "same-as-english")
        else:
            return Choice(fr, "fr")
    remembered = memory.lookup(en)
    if remembered is not None and numbers_match(en, remembered):
        return Choice(remembered, "memory")
    if segments and fr is None:
        return decide_segments(path, ident, en, memory, manual, report, reason)
    report.left_english(path, ident, en, fr or "", reason)
    return Choice(en, "english")


# ----------------------------------------------------------------------- keyed

KEYED_LINE = re.compile(r"^([^=;\[\r]+?)\s*=(.*?)(\r?)$")


def parse_keyed(text: str) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    section = ""
    for line in split_lines(text):
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            section = stripped[1:stripped.index("]")].strip().lower()
            continue
        m = KEYED_LINE.match(line)
        if m:
            out.setdefault((section, m.group(1).strip()), m.group(2))
    return out


def translate_keyed(path: str, en_text: str, fr_text: str | None, base_text: str | None,
                    labels: LabelMap | None, memory: Memory, manual: dict, report: Report) -> str:
    fr = parse_keyed(fr_text) if fr_text is not None else {}
    base = parse_keyed(base_text) if base_text is not None else {}
    fr_by_key = {k: v for (_, k), v in fr.items()}
    out = []
    section = ""
    for line in split_lines(en_text):
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            section = stripped[1:stripped.index("]")].strip().lower()
            out.append(line)
            continue
        m = KEYED_LINE.match(line)
        if not m:
            out.append(line)
            continue
        key, en = m.group(1).strip(), m.group(2)
        missing = "no-french"
        check_baseline = base_text is not None
        if labels is not None and key in labels.verified:
            candidate = fr_by_key.get(labels.verified[key])
            base_value, check_baseline = None, False  # IDs already account for renumbering
        elif labels is not None and key_family(key) in labels.suspicious:
            # Renumbered key family: a same-key French text may describe
            # another item. Only ID-verified keys are trusted.
            candidate, base_value, missing = None, None, "label-key-unverified"
        else:
            candidate = fr.get((section, key))
            base_value = base.get((section, key))
        choice = decide(path, f"[{section}]{key}" if section else key, en, candidate, base_value,
                        check_baseline, memory, manual, report, missing)
        report.strings[choice.source] += 1
        out.append(line[: m.start(2)] + choice.text + m.group(3))
    return "\n".join(out)


def learn_keyed(memory: Memory, en_text: str, fr_text: str) -> None:
    en, fr = parse_keyed(en_text), parse_keyed(fr_text)
    for k, v in en.items():
        if k in fr and numbers_match(v, fr[k]):
            memory.add(v, fr[k])


# ----------------------------------------------------------------------- radio

def radio_rows(text: str) -> list[tuple[tuple, int, list[str], str]]:
    """(timing key, occurrence, fields, line ending) for rows with >= 5 fields."""
    rows = []
    seen: collections.Counter = collections.Counter()
    for line in split_lines(text):
        ending = "\r" if line.endswith("\r") else ""
        fields = line[: len(line) - len(ending)].split("\t")
        if len(fields) < 5:
            rows.append((None, 0, fields, ending))
            continue
        key = tuple(fields[:4])
        rows.append((key, seen[key], fields, ending))
        seen[key] += 1
    return rows


RADIO_IDENTIFIER = re.compile(r"^(?:[a-z_]+|ALL)$")


def text_field_indexes(fields: list[str]) -> list[int]:
    """Translatable fields: after the 4 timing fields, with letters, and not a
    recipient identifier read by the game ('player', 'all', 'ALL'), which the
    French packs also leave untouched."""
    return [i for i, f in enumerate(fields)
            if i >= 4 and has_letters(f) and not RADIO_IDENTIFIER.match(f.strip())]


def aligned(rows: list) -> dict[tuple, list[str]]:
    return {(k, n): f for k, n, f, _ in rows if k is not None}


def learn_radio(memory: Memory, en_text: str, fr_text: str) -> None:
    fr = aligned(radio_rows(fr_text))
    for k, n, fields, _ in radio_rows(en_text):
        other = fr.get((k, n))
        if k is None or other is None or len(other) != len(fields):
            continue
        for i in text_field_indexes(fields):
            if numbers_match(fields[i], other[i]):
                memory.add(fields[i], other[i])


def translate_radio(path: str, en_text: str, fr_text: str | None, base_text: str | None,
                    memory: Memory, manual: dict, report: Report) -> str:
    fr = aligned(radio_rows(fr_text)) if fr_text is not None else {}
    base = aligned(radio_rows(base_text)) if base_text is not None else {}
    out = []
    for k, n, fields, ending in radio_rows(en_text):
        if k is None:
            out.append("\t".join(fields) + ending)
            continue
        fr_fields = fr.get((k, n))
        base_fields = base.get((k, n))
        if fr_fields is not None and len(fr_fields) != len(fields):
            fr_fields = None
        new = list(fields)
        for i in text_field_indexes(fields):
            ident = "row:" + "/".join(k) + f"#{n}:{i}"
            candidate = fr_fields[i] if fr_fields is not None else None
            base_value = base_fields[i] if base_fields is not None and len(base_fields) > i else None
            choice = decide(path, ident, fields[i], candidate, base_value, base_text is not None,
                            memory, manual, report, segments=True)
            report.strings[choice.source] += 1
            new[i] = choice.text
        out.append("\t".join(new) + ending)
    return "\n".join(out)


# ------------------------------------------------------- automation scripts

# TDW automation (.sha), tutorial (.sht) and navigation (.shn) scripts mix
# display text with commands and identifiers. Only these parts are text:
# lines of the TEXT_SECTIONS blocks, one pipe field of the TEXT_COMMANDS, a
# string operand of 'Operation|mov' / 'Operation|+', and the message field of
# a navigation waypoint ('x,y,...,message,[flags]').
SCRIPT_EXT = {".sha", ".sht", ".shn"}
TEXT_SECTIONS = {"title", "description", "as", "category", "subcategory"}
TEXT_COMMANDS = {"displaytext": 1, "adddisplaytext": 1, "displayhotkey": 2}
SCRIPT_VARIABLE = re.compile(r"^(?:<<?[^<>]*>>?|-?[\d.]+[fi]?)$")  # variable or typed number
INLINE_VARIABLE = re.compile(r"<<?[A-Za-z0-9_]+>>?")
WAYPOINT = re.compile(r"^(-?[\d.]+,-?[\d.]+(?:,[^,]*){5},)([^,\[]*)(.*)$")


@dataclass
class ScriptText:
    line: int
    start: int
    end: int
    ident: str


def script_texts(text: str) -> list[ScriptText]:
    """Translatable spans of an automation/tutorial/navigation script, with
    an id made of the section or command name and its occurrence number."""
    found = []
    seen: collections.Counter = collections.Counter()
    section = ""

    def add(n: int, start: int, end: int, tag: str) -> None:
        if has_letters(INLINE_VARIABLE.sub("", line[start:end])):  # not just '<g_TR1>' and the like
            found.append(ScriptText(n, start, end, f"{tag}#{seen[tag]}"))
            seen[tag] += 1

    for n, raw in enumerate(split_lines(text)):
        line = raw[:-1] if raw.endswith("\r") else raw
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            continue
        if stripped.startswith("["):
            tag = stripped[1:stripped.index("]")].lower() if "]" in stripped else ""
            section = "" if tag.endswith("_end") else tag
            continue
        if section in TEXT_SECTIONS:
            add(n, len(line) - len(line.lstrip()), len(line.rstrip()), section)
            continue
        fields = line.split("|")
        command = fields[0].strip().lower()
        index = TEXT_COMMANDS.get(command)
        if command == "operation" and len(fields) > 3 and fields[1].strip() in ("mov", "+") \
                and not SCRIPT_VARIABLE.match(fields[3].strip()):
            index = 3
        if index is not None and len(fields) > index:
            start = sum(len(f) + 1 for f in fields[:index])
            add(n, start, start + len(fields[index]), command)
            continue
        m = WAYPOINT.match(line)
        if m and m.group(2).strip() != "None":
            add(n, m.start(2), m.end(2), "waypoint")
    return found


def learn_script(memory: Memory, en_text: str, fr_text: str) -> None:
    """Pairs texts with the same id when both files have as many of that tag."""
    en_lines, fr_lines = split_lines(en_text), split_lines(fr_text)
    fr = {t.ident: fr_lines[t.line][t.start:t.end] for t in script_texts(fr_text)}
    en_tags = collections.Counter(t.ident.split("#")[0] for t in script_texts(en_text))
    fr_tags = collections.Counter(i.split("#")[0] for i in fr)
    for t in script_texts(en_text):
        if en_tags[t.ident.split("#")[0]] == fr_tags[t.ident.split("#")[0]] and t.ident in fr:
            en = en_lines[t.line][t.start:t.end]
            if numbers_match(en, fr[t.ident]):
                memory.add(en, fr[t.ident])


def retarget_historic_mission(text: str, titles: dict[str, str]) -> str:
    """TDW's tutorial menu compares [HISTORICMISSION] with the MissionTitle
    of the .tsr files on disk: follow the translated titles."""
    lines = split_lines(text)
    for n in range(len(lines) - 1):
        if lines[n].strip().lower() == "[historicmission]":
            value = lines[n + 1].rstrip("\r")
            if value.strip() in titles:
                lines[n + 1] = lines[n + 1].replace(value.strip(), titles[value.strip()], 1)
    return "\n".join(lines)


def translate_script(path: str, en_text: str, memory: Memory, manual: dict, report: Report) -> str:
    lines = split_lines(en_text)
    for t in reversed(script_texts(en_text)):  # right to left keeps offsets valid
        line = lines[t.line]
        en = line[t.start:t.end]
        choice = decide(path, t.ident, en, None, None, False, memory, manual, report)
        separators = "|," if t.ident.startswith("waypoint#") else "|"
        if any(choice.text.count(c) != en.count(c) for c in separators):
            raise SystemExit(f"{path} {t.ident}: the translation adds or drops a field separator: {choice.text!r}")
        report.strings[choice.source] += 1
        lines[t.line] = line[:t.start] + choice.text + line[t.end:]
    return "\n".join(lines)


# ------------------------------------------------------ TDW user options

# TheDarkWraithUserOptions.py is live Python run by IronPython 1.1 and read by
# the OptionsFileEditorViewer, which shows the '#DESCRIPTION=' comments
# (translated) and groups options by '#CATEGORY=' (kept: the viewer may rely
# on these names). No game script holds a non-ASCII byte, so the translated
# comments are written in ASCII. Option values stay English (2.2.27), except
# hotkey letters: with a keyboard mod, every TDW hotkey on A/Q/W/Z gets the
# same AZERTY swap as Commands.cfg (A<->Q, W<->Z). Porting only the hotkeys the
# old French mod moved missed ShipsJournalHotKey (added after 2.2.12): it stayed
# on Q, which the AZERTY Commands.cfg gives to Strafe_left.
USER_OPTIONS = "data/scripts/menu/thedarkwraithuseroptions.py"
OFEV_FRENCH = "data/applications/optionsfileeditorviewer/languagepacks/français/languagepack.txt"
NOT_TRANSLATED = {"data/names.cfg"}  # crew names
USER_OPTION_TEXT = re.compile(r"^#(DESCRIPTION)=(.*?)(\r?)$")
USER_OPTION_NAME = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=")
AZERTY_LETTERS = {"A": "Q", "Q": "A", "W": "Z", "Z": "W"}
USER_OPTION_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\[[^\]]*?MenuKeyManagerWrapper\.Keys\.(\w+)")
ASCII_PUNCTUATION = str.maketrans({"’": "'", "‘": "'", "“": "'", "”": "'",
                                   "…": "...", " ": " ", " ": " ", "–": "-",
                                   "œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE"})
FRENCH_QUOTES = re.compile(r"«[\s  ]*|[\s  ]*»")


def to_ascii(text: str) -> str:
    """French text for ASCII-only files: accents dropped, quotes as '...'."""
    text = FRENCH_QUOTES.sub("'", text)
    folded = unicodedata.normalize("NFKD", text.translate(ASCII_PUNCTUATION))
    return "".join(c for c in folded if not unicodedata.combining(c)).encode("ascii", "replace").decode("ascii")


def translate_user_options(path: str, en_text: str, key_swap: dict[str, str],
                           memory: Memory, manual: dict, report: Report) -> str:
    lines = split_lines(en_text)
    pending = []  # comment line indexes waiting for their option name
    for n, line in enumerate(lines):
        m = USER_OPTION_TEXT.match(line)
        if m:
            pending.append(n)
            continue
        named = USER_OPTION_NAME.match(line)
        if not named:
            continue
        name = named.group(1)
        for c in pending:
            tag, en, ending = USER_OPTION_TEXT.match(lines[c]).groups()
            choice = decide(path, f"{tag}:{name}", en, None, None, False, memory, manual, report)
            report.strings[choice.source] += 1
            lines[c] = f"#{tag}={to_ascii(choice.text)}{ending}"
        pending = []
        key = USER_OPTION_KEY.match(line)
        if key and key.group(2) in key_swap:
            lines[n] = line[:key.start(2)] + key_swap[key.group(2)] + line[key.end(2):]
            report.strings["keyboard-remapped"] += 1
    return "\n".join(lines)


# ------------------------------------------------------------------ keyboard

SECTION = re.compile(r"^\[(Cmd\d+)\]")
KEY_LINE = re.compile(r"^(Key\d+)=(.*)$")


def key_value(raw: str) -> str:
    """KeyN value without the trailing ';' comment (quotes respected)."""
    in_quotes = False
    for i, c in enumerate(raw):
        if c == '"':
            in_quotes = not in_quotes
        elif c == ";" and not in_quotes:
            return raw[:i].strip()
    return raw.strip()


@dataclass
class Command:
    name: str = ""
    contexts: str = ""
    keys: list[str] = field(default_factory=list)  # active key values
    key_lines: list[int] = field(default_factory=list)  # indexes into the file lines
    insert_at: int = -1


def parse_commands(lines: list[str]) -> dict[str, Command]:
    commands: dict[str, Command] = {}
    current: Command | None = None
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r")
        if SECTION.match(line):
            current = Command(insert_at=i + 1)
            continue
        if line.startswith("[") or current is None:
            if line.startswith("["):
                current = None
            continue
        if line.startswith("Name="):
            current.name = key_value(line[5:])
            commands.setdefault(current.name, current)
            current.insert_at = i + 1
        elif line.startswith("Contexts="):
            current.contexts = key_value(line[9:])
            current.insert_at = i + 1
        m = KEY_LINE.match(line)
        if m:
            current.keys.append(key_value(m.group(2)))
            current.key_lines.append(i)
    return commands


def key_identity(value: str) -> tuple[str, str]:
    parts = value.split(",")
    code = parts[0].strip().lower()
    flags = "".join(sorted(set(parts[1].strip()) - {"R", "C"})) if len(parts) > 1 else ""
    return code, flags


def collisions(commands: dict[str, Command]) -> set[tuple]:
    by_key: dict[tuple, list[Command]] = collections.defaultdict(list)
    for c in commands.values():
        for k in c.keys:
            by_key[key_identity(k)].append(c)
    found = set()
    for key, cs in by_key.items():
        for a in range(len(cs)):
            for b in range(a + 1, len(cs)):
                ca = set(cs[a].contexts.replace(" ", "").split(","))
                cb = set(cs[b].contexts.replace(" ", "").split(","))
                if ca & cb:
                    found.add((key, *sorted((cs[a].name, cs[b].name))))
    return found


def port_keyboard(path: str, en_text: str, kb_text: str, base_text: str, report: Report) -> str | None:
    en_lines = split_lines(en_text)
    en = parse_commands(en_lines)
    kb_lines = split_lines(kb_text)
    kb = parse_commands(kb_lines)
    base = parse_commands(split_lines(base_text))
    replacements: dict[str, list[str]] = {}
    for name, k in kb.items():
        b = base.get(name)
        if b is None or b.keys == k.keys:
            continue
        target = en.get(name)
        if target is None:
            report.notes.append(f"{path}: keyboard command {name} not in target")
            continue
        if target.keys != b.keys:
            report.notes.append(f"{path}: {name} changed upstream, keyboard remap skipped")
            continue
        replacements[name] = [kb_lines[i] for i in k.key_lines]
    if not replacements:
        return None
    drop = set()
    insert: dict[int, list[str]] = {}
    ending = "\r" if en_lines and en_lines[0].endswith("\r") else ""
    for name, new_lines in replacements.items():
        c = en[name]
        drop.update(c.key_lines)
        at = c.key_lines[0] if c.key_lines else c.insert_at
        insert[at] = [ln.rstrip("\r") + ending for ln in new_lines]
    out = []
    for i, line in enumerate(en_lines):
        out.extend(insert.get(i, []))
        if i not in drop:
            out.append(line)
    result = "\n".join(out)
    before = collisions(en)
    after = collisions(parse_commands(split_lines(result)))
    for key, a, b in sorted(after - before):
        report.notes.append(f"{path}: new key collision {key} between {a} and {b}")
    report.strings["keyboard-remapped"] += len(replacements)
    return result


# ------------------------------------------------------------- label key map

def upc_sections(text: str) -> dict[str, dict[str, str]]:
    """ID value -> {field: value} for INI sections that have an ID=."""
    out: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}

    def flush() -> None:
        if "ID" in current:
            out.setdefault(current["ID"].strip(), dict(current))

    for line in split_lines(text):
        line = line.rstrip("\r")
        if line.strip().startswith("["):
            flush()
            current = {}
            continue
        if "=" in line and not line.lstrip().startswith(";"):
            k, v = line.split("=", 1)
            current[k.strip()] = v.split(";")[0].strip()
    flush()
    return out


def key_family(key: str) -> str:
    """Leading letters/underscores of a label key: UpackCoating5B-Name -> UpackCoating."""
    m = re.match(r"[A-Za-z_]+", key)
    return m.group(0) if m else key


@dataclass
class LabelMap:
    verified: dict[str, str]  # English key -> French key, through section IDs
    suspicious: set[str]      # key families where renumbering or ambiguity was seen


def label_key_map(pairs: list[tuple[str, str]], en_keys: set[str], report: Report) -> LabelMap:
    """English label key -> French label key, matched through section IDs."""
    found: dict[str, set[str]] = collections.defaultdict(set)
    for en_text, fr_text in pairs:
        en, fr = upc_sections(en_text), upc_sections(fr_text)
        for ident, fields in en.items():
            other = fr.get(ident)
            if other is None:
                continue
            for f in LABEL_FIELDS:
                if f in fields and f in other and fields[f] in en_keys:
                    found[fields[f]].add(other[f])
    out: dict[str, str] = {}
    suspicious: set[str] = set()
    for en_key, fr_keys in found.items():
        if fr_keys != {en_key}:
            suspicious.update(key_family(k) for k in fr_keys | {en_key} if k)
        if len(fr_keys) == 1:
            out[en_key] = next(iter(fr_keys))
        else:
            report.notes.append(f"label key {en_key} maps to several French keys {sorted(fr_keys)}")
    return LabelMap(out, suspicious)


# --------------------------------------------------------------- upc texts

UPC_SECTION = re.compile(r"^\s*\[([^\]]+)\]")
UPC_FIELD = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*=\s*)([^;\r]*?)(\s*(?:;[^\r]*)?)(\r?)$")


def upc_section_paths(lines: list[str]) -> list[str | None]:
    """Per line, the ID= path of its section ("VIICTower1/VIICConn1Flak/...");
    a level of a nested header "A.B" with no ID= keeps its own name."""
    ids: dict[str, str] = {}
    header = None
    for line in lines:
        m = UPC_SECTION.match(line)
        if m:
            header = m.group(1).strip()
            continue
        f = UPC_FIELD.match(line)
        if header is not None and f and f.group(2) == "ID":
            ids.setdefault(header, f.group(4).strip())
    out: list[str | None] = []
    path = None
    for line in lines:
        m = UPC_SECTION.match(line)
        if m:
            parts = m.group(1).strip().split(".")
            path = "/".join(ids.get(".".join(parts[: i + 1]), parts[i]) for i in range(len(parts)))
        out.append(path)
    return out


def upc_texts(text: str) -> dict[tuple[str, str], str]:
    """(section ID path, field) -> value, for the display text fields."""
    lines = split_lines(text)
    out: dict[tuple[str, str], str] = {}
    for path, line in zip(upc_section_paths(lines), lines):
        f = UPC_FIELD.match(line)
        if path is not None and f and f.group(2) in UPC_TEXT_FIELDS:
            out.setdefault((path, f.group(2)), f.group(4))
    return out


def learn_upc(memory: Memory, en_text: str, fr_text: str, label_keys: set[str]) -> None:
    en, fr = upc_texts(en_text), upc_texts(fr_text)
    for k, v in en.items():
        if k in fr and v not in label_keys and fr[k] not in label_keys and numbers_match(v, fr[k]):
            memory.add(v, fr[k])


def translate_upc(path: str, en_text: str, fr_texts: list[str], base_text: str | None, label_keys: set[str],
                  memory: Memory, manual: dict, report: Report) -> str:
    """Replaces only the display text values. Later French sources win, but a
    source that kept the baseline English does not hide a translation."""
    base = upc_texts(base_text) if base_text is not None else {}
    sources = [upc_texts(t) for t in fr_texts]
    lines = split_lines(en_text)
    for n, (section, line) in enumerate(zip(upc_section_paths(lines), lines)):
        f = UPC_FIELD.match(line)
        if section is None or not f or f.group(2) not in UPC_TEXT_FIELDS:
            continue
        key, en = (section, f.group(2)), f.group(4)
        if en in label_keys:
            continue  # translated in UPCLocalization.tsr
        found = [s[key] for s in sources if key in s and s[key] not in label_keys]
        translated = [v for v in found if v != base.get(key, en)]
        candidate = translated[-1] if translated else (found[-1] if found else None)
        choice = decide(path, f"{section}#{f.group(2)}", en, candidate, base.get(key), base_text is not None,
                        memory, manual, report)
        report.strings[choice.source] += 1
        lines[n] = line[: f.start(4)] + choice.text + line[f.end(4):]
    return "\n".join(lines)


# ------------------------------------------------------------------- builder

def kind_of(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    ext = os.path.splitext(name)[1]
    if rel.endswith("/commands.cfg") or rel == "data/cfg/commands.cfg":
        return "keys"
    if ext in UPC_EXT:
        return "upc"
    if ext == ".tsr" or name == "menu.txt" or name in KEYED_CFG:
        return "keyed"
    if "/radiomessages/" in "/" + rel and ext == ".txt":
        return "radio"
    if ext in GAMEPLAY_EXT:
        return "gameplay"
    if ext in SCRIPT_EXT:
        return "script"
    if rel == USER_OPTIONS:
        return "options"
    if rel == OFEV_FRENCH:
        return "keyed"
    return "whole"


def load_manual(paths: list[Path]) -> dict[tuple[str, str], str]:
    """(path, id) -> text. Path '*' makes a global entry whose id is the
    exact English text. Later files win."""
    manual = {}
    for path in paths:
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 3:
                raise SystemExit(f"{path}:{n}: expected 3 tab-separated fields (path, id, text)")
            where = parts[0].strip().lower()
            manual[(where, parts[1] if where == "*" else parts[1].strip())] = parts[2]
    return manual


def build(target: Path, fr_dirs: list[Path], out: Path, baseline_dir: Path | None, baseline_suffix: str,
          keyboard: Path | None, manual_paths: list[Path], exclude: set[str],
          upc_fr_dirs: list[Path] = ()) -> Report:
    report = Report()
    manual = load_manual(manual_paths)
    en_files = index_tree(target, exclude)
    fr_files: dict[str, Path] = {}
    for d in fr_dirs:
        fr_files.update(index_tree(d))
    base_files: dict[str, Path] = {}
    if baseline_dir is not None:
        suffix = "." + baseline_suffix.lower()
        for k, p in index_tree(baseline_dir).items():
            if k.endswith(suffix):
                base_files[k[: -len(suffix)]] = p
    kb_files = index_tree(keyboard) if keyboard else {}
    upc_sources: dict[str, list[Path]] = collections.defaultdict(list)  # in priority order
    for d in [*fr_dirs, *upc_fr_dirs]:
        for k, p in index_tree(d).items():
            if k.endswith(UPC_EXT):
                upc_sources[k].append(p)
    key_swap = AZERTY_LETTERS if keyboard else {}

    def base_text(rel: str) -> str | None:
        return read_text(base_files[rel]) if rel in base_files else None

    loc = "data/upcdatage/upclocalization/upclocalization.tsr"

    # Translation memory from every aligned keyed / radio pair (not from the
    # renumbered label table).
    memory = Memory()
    for rel, fr_path in fr_files.items():
        if rel not in en_files or rel == loc:
            continue
        kind = kind_of(rel)
        source = base_files.get(rel) or (en_files[rel] if baseline_dir is None else None)
        learn = {"keyed": learn_keyed, "radio": learn_radio, "script": learn_script}.get(kind)
        if source is None or learn is None:
            continue
        learn(memory, read_text(source), read_text(fr_path))

    # Renumbered label keys, through .upc/.upcge section IDs.
    pairs = [(read_text(en_files[r]), read_text(p)) for r, p in fr_files.items()
             if r in en_files and r.endswith((".upc", ".upcge"))]
    en_label_keys = {k for (_, k) in parse_keyed(read_text(en_files[loc]))} if loc in en_files else set()
    labels = label_key_map(pairs, en_label_keys, report)
    for rel, paths in upc_sources.items():
        source = base_files.get(rel) or (en_files.get(rel) if baseline_dir is None else None)
        if rel in en_files and source is not None:
            for p in paths:
                learn_upc(memory, read_text(source), read_text(p), en_label_keys)
    if labels.verified:
        moved = sum(1 for k, v in labels.verified.items() if k != v)
        report.notes.append(f"{len(labels.verified)} label keys verified through section IDs, {moved} renumbered; "
                            f"distrusted families: {sorted(labels.suspicious)}")

    script_files: list[str] = []
    reused_scripts: list[Path] = []
    mission_titles: dict[str, str] = {}  # English MissionTitle -> translated one

    def review(rel: str, kind: str, why: str) -> None:
        if kind == "script":  # text by text instead of the stale French file
            script_files.append(rel)
            return
        report.files[f"whole, {why}: review"] += 1
        report.notes.append(f"review ({why}): {rel}")

    for rel in sorted(set(fr_files) | set(kb_files)):
        if rel.startswith("documentation/") or rel.endswith(".jsgme"):
            continue
        if rel not in en_files:
            report.files["french-only, ignored"] += 1
            report.notes.append(f"French file with no English target: {rel}")
            continue
        en_path = en_files[rel]
        dest = out / en_path.relative_to(target)
        kind = kind_of(rel)
        en_text, en_encoding = decode(en_path.read_bytes())
        fr_text = read_text(fr_files[rel]) if rel in fr_files else None
        if kind == "keys":
            if rel in kb_files and rel in base_files:
                result = port_keyboard(rel, en_text, read_text(kb_files[rel]), base_text(rel), report)
                if result is not None:
                    write_text(dest, result, en_encoding)
                    report.files["keyboard"] += 1
            else:
                report.notes.append(f"{rel}: no keyboard mod or baseline, left English")
            continue
        if rel not in fr_files:  # keyboard-mod file of another kind
            fr_text = None
            if kind == "whole" and rel in base_files and base_files[rel].read_bytes() == en_path.read_bytes():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(kb_files[rel].read_bytes())
                report.files["whole (keyboard)"] += 1
            continue
        if kind == "keyed":
            km = labels if rel == loc and labels.verified else None
            result = translate_keyed(rel, en_text, fr_text, base_text(rel), km, memory, manual, report)
            write_text(dest, result, en_encoding)
            report.files["keyed"] += 1
            en_title = parse_keyed(en_text).get(("text", "MissionTitle"))
            fr_title = parse_keyed(result).get(("text", "MissionTitle"))
            if en_title and fr_title and en_title.strip() != fr_title.strip():
                mission_titles[en_title.strip()] = fr_title.strip()
        elif kind == "radio":
            write_text(dest, translate_radio(rel, en_text, fr_text, base_text(rel), memory, manual, report),
                       "utf-8-sig")
            report.files["radio"] += 1
        elif kind == "options":
            write_text(dest, translate_user_options(rel, en_text, key_swap, memory, manual, report),
                       en_encoding)
            report.files["options"] += 1
        elif kind == "gameplay":
            report.files["gameplay, not copied"] += 1
        elif kind == "upc":
            pass  # below, with the upc files that have no French source
        else:
            fr_bytes = fr_files[rel].read_bytes()
            if fr_bytes == en_path.read_bytes():
                report.files["whole, same as English"] += 1
                if kind == "script":
                    script_files.append(rel)
            elif baseline_dir is not None and rel not in base_files:
                review(rel, kind, "no baseline")
            elif rel in base_files and base_files[rel].read_bytes() != en_path.read_bytes():
                review(rel, kind, "English changed")
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(fr_bytes)
                report.files["whole"] += 1
                if kind == "script":
                    reused_scripts.append(dest)

    # Scripts with no reusable French file: translated text by text.
    script_files += [r for r in en_files if kind_of(r) == "script" and r not in fr_files
                     and not r.startswith("documentation/")]
    for rel in sorted(script_files):
        en_path = en_files[rel]
        en_text, en_encoding = decode(en_path.read_bytes())
        result = retarget_historic_mission(translate_script(rel, en_text, memory, manual, report), mission_titles)
        if result != en_text:
            write_text(out / en_path.relative_to(target), result, en_encoding)
            report.files["script"] += 1
    # Keyed files with no French source: manual tables and memory only.
    for rel in sorted(r for r in en_files if kind_of(r) in ("keyed", "options", "radio") and r not in fr_files
                      and r not in NOT_TRANSLATED and not r.startswith("documentation/")):
        en_path = en_files[rel]
        en_text, en_encoding = decode(en_path.read_bytes())
        if kind_of(rel) == "options":
            result = translate_user_options(rel, en_text, key_swap, memory, manual, report)
        elif kind_of(rel) == "radio":
            result = translate_radio(rel, en_text, None, None, memory, manual, report)
            if result != en_text:
                write_text(out / en_path.relative_to(target), result, "utf-8-sig")
                report.files["radio, no French source"] += 1
            continue
        else:
            result = translate_keyed(rel, en_text, None, None, None, memory, manual, report)
        if result != en_text:
            write_text(out / en_path.relative_to(target), result, "utf-8-sig" if rel == OFEV_FRENCH else en_encoding)
            report.files["keyed, no French source"] += 1
    # .upc/.upcge display texts: French sources, then manual tables and memory.
    for rel in sorted(r for r in en_files if kind_of(r) == "upc" and not r.startswith("documentation/")):
        en_path = en_files[rel]
        en_text, en_encoding = decode(en_path.read_bytes())
        result = translate_upc(rel, en_text, [read_text(p) for p in upc_sources.get(rel, [])], base_text(rel),
                               en_label_keys, memory, manual, report)
        if result != en_text:
            write_text(out / en_path.relative_to(target), result, en_encoding)
            report.files["upc texts"] += 1
    for dest in reused_scripts:  # whole French files may still name an English mission
        text, encoding = decode(dest.read_bytes())
        retargeted = retarget_historic_mission(text, mission_titles)
        if retargeted != text:
            write_text(dest, retargeted, encoding)
            report.files["script, mission title retargeted"] += 1
    return report


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", type=Path, required=True, help="English layer or add-on folder")
    ap.add_argument("--fr", type=Path, action="append", default=[], help="French mod folder (repeatable)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--baseline-dir", type=Path, help="JSGME !BACKUP folder holding the English baseline")
    ap.add_argument("--baseline-suffix", default="", help="mod name suffix of the baseline files")
    ap.add_argument("--keyboard", type=Path, help="keyboard mod folder (Commands.cfg, key textures)")
    ap.add_argument("--upc-fr", type=Path, action="append", default=[],
                    help="French mod folder read only for .upc/.upcge display texts (repeatable, later wins)")
    ap.add_argument("--manual", type=Path, action="append", default=[],
                    help="UTF-8 TSV of manual translations: path, id, text (repeatable; "
                         "path '*' = that exact English text in any file)")
    ap.add_argument("--exclude", action="append", default=[], help="top-level folder of --target to skip")
    ap.add_argument("--report", type=Path, required=True)
    ap.add_argument("--todo", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.baseline_dir and not args.baseline_suffix:
        ap.error("--baseline-suffix is required with --baseline-dir")
    # A missing folder would silently drop every file that needs a baseline.
    for name in ("target", "baseline_dir", "keyboard"):
        folder = getattr(args, name)
        if folder is not None and not folder.is_dir():
            ap.error(f"--{name.replace('_', '-')} is not a folder: {folder}")
    for option, folders in (("--fr", args.fr), ("--upc-fr", args.upc_fr)):
        for folder in folders:
            if not folder.is_dir():
                ap.error(f"{option} is not a folder: {folder}")
    if args.out.exists() and any(args.out.iterdir()):
        ap.error(f"--out must be empty or missing: {args.out}")
    report = build(args.target, args.fr, args.out, args.baseline_dir, args.baseline_suffix,
                   args.keyboard, args.manual, {e.lower() for e in args.exclude}, args.upc_fr)
    args.todo.parent.mkdir(parents=True, exist_ok=True)
    with args.todo.open("w", encoding="utf-8", newline="\n") as f:
        f.write("path\tid\tenglish\tfrench_candidate\treason\n")
        for row in report.todo:
            f.write("\t".join(x.replace("\t", " ") for x in row) + "\n")
    summary = {"files": dict(report.files), "strings": dict(report.strings), "notes": report.notes}
    args.report.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="ascii")
    print(json.dumps({"files": summary["files"], "strings": summary["strings"],
                      "notes": len(report.notes)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
