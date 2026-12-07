"""Checks the generated FR layers against their English targets (read only)."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sh5_fr_pack as p

T = os.environ["TWOS"]  # English TWoS 2.2.27 Full folder
LAYERS = {"TWoS 2.2.27 FR": T, "TWoS  Real Navigation FR": T + "/TWoS_Parts/TWoS  Real Navigation",
          "TWoS  Encrypted BdU Orders FR": T + "/TWoS_Parts/TWoS  Encrypted BdU Orders"}
# Human translations reused whole from the 2.2.12 French pack (they add comments or re-wrap lines).
REUSED = {"data/Automation/Basic_sub_handling-depth_control.SHA", "data/Automation/Trevally Harbour & Kiel.SHA"}
EN_WORDS = re.compile(r"\b(the|and|of|to|is|are|with|your|you|for|from|have|has|will|this|that)\b")
problems = 0; english = []
for layer, target in LAYERS.items():
    out = os.path.join(os.environ["OUT"], layer)
    for dp, dn, fn in os.walk(out):
        for f in fn:
            o = os.path.join(dp, f); rel = os.path.relpath(o, out).replace("\\", "/")
            e = os.path.join(target, rel)
            kind = p.kind_of(rel.lower())
            if kind not in ("keyed", "radio", "keys", "script"):
                continue
            if kind == "script":
                ot = p.read_text(__import__("pathlib").Path(o)); et = p.read_text(__import__("pathlib").Path(e))
                ol, el = p.split_lines(ot), p.split_lines(et)
                ospans, espans = p.script_texts(ot), p.script_texts(et)
                if len(ol) != len(el):
                    continue  # a reused human translation (whole file) may re-wrap text lines
                def skeleton(lines, spans):
                    lines = list(lines)
                    for t in reversed(spans):
                        lines[t.line] = lines[t.line][:t.start] + "\x00" + lines[t.line][t.end:]
                    for n in range(len(lines) - 1):  # retargeted on purpose to the translated mission title
                        if lines[n].strip().lower() == "[historicmission]":
                            lines[n + 1] = "\x00"
                    return lines
                if rel in REUSED:
                    continue
                if [t.ident for t in ospans] != [t.ident for t in espans] or skeleton(ol, ospans) != skeleton(el, espans):
                    problems += 1; print("SCRIPT", layer, rel)
                for t in ospans:
                    v = ol[t.line][t.start:t.end]
                    if len(EN_WORDS.findall(v)) >= 2: english.append((rel, t.ident, v))
                continue
            ot, et = p.read_text(__import__("pathlib").Path(o)), p.read_text(__import__("pathlib").Path(e))
            ol, el = p.split_lines(ot), p.split_lines(et)
            if kind != "keys" and len(ol) != len(el):
                problems += 1; print("LINES", layer, rel, len(ol), len(el)); continue
            if kind == "keys":
                continue
            if kind == "keyed":
                if [k for k in p.parse_keyed(ot)] != [k for k in p.parse_keyed(et)]:
                    problems += 1; print("KEYS", layer, rel)
                for k, v in p.parse_keyed(ot).items():
                    if len(EN_WORDS.findall(v)) >= 2: english.append((rel, k[1], v))
            if kind == "radio":
                for a, b in zip(ol, el):
                    fa, fb = a.rstrip("\r").split("\t"), b.rstrip("\r").split("\t")
                    idx = set(p.text_field_indexes(fb))
                    if len(fa) != len(fb) or any(fa[i] != fb[i] for i in range(len(fb)) if i not in idx):
                        problems += 1; print("RADIO", layer, rel, b[:60]); break
                    for i in idx:
                        if len(EN_WORDS.findall(fa[i])) >= 2: english.append((rel, "row", fa[i]))
print("structure problems:", problems)
print("strings still looking English:", len(english))
for r in english[:15]: print("  ", r[0], r[1], r[2][:110])
with open(os.path.join(os.environ.get("WORK", "."), "english_todo.tsv"), "w", encoding="utf-8") as f:
    f.write("\t".join(["path", "id", "english", "french_candidate", "reason"]) + "\n")
    for rel, k, v in english:
        f.write("\t".join([rel.lower(), k, v, "", "still-english"]) + "\n")
