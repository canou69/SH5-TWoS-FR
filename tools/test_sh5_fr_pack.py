"""Synthetic tests for sh5_fr_pack (no game data). Run: python tools/test_sh5_fr_pack.py"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sh5_fr_pack as p  # noqa: E402

SUFFIX = "A. FR"


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("cp1252"))


def read(root: Path, rel: str) -> str:
    return p.decode((root / rel).read_bytes())[0]


class PackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.en, self.fr, self.bak, self.kb, self.out = (t / n for n in ("en", "fr", "bak", "kb", "out"))
        for d in (self.en, self.fr, self.bak, self.kb):
            d.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def base(self, rel: str, text: str) -> None:
        write(self.bak, f"{rel}.{SUFFIX}", text)

    def run_build(self, manual: str | None = None, baseline: bool = True, upc_fr: tuple = ()):
        manual_path = None
        if manual is not None:
            manual_path = Path(self.tmp.name) / "manual.tsv"
            manual_path.write_text(manual, encoding="utf-8")
        return p.build(self.en, [self.fr], self.out, self.bak if baseline else None, SUFFIX,
                       self.kb, [manual_path] if manual_path else [], {"twos_parts"}, list(upc_fr))

    def test_keyed_reuses_french_only_when_english_is_unchanged(self):
        rel = "data/Campaigns/C1/Campaign.tsr"
        write(self.en, rel, "[Text]\r\nTitle=CONVOYS\r\nInfo=Do not dock until 7th June 1940.\r\n"
                            "New=Brand new line\r\nCode=1234\r\n")
        self.base(rel, "[Text]\r\nTitle=CONVOYS\r\nInfo=Do not dock before July.\r\n")
        write(self.fr, rel.lower(), "[Text]\r\nTitle=CONVOIS\r\nInfo=N'accostez pas avant juillet.\r\n"
                                    "Gone=Supprimé\r\n")
        report = self.run_build()
        out = read(self.out, rel)
        self.assertIn("Title=CONVOIS\r\n", out)
        self.assertIn("Info=Do not dock until 7th June 1940.\r\n", out)  # English changed
        self.assertIn("New=Brand new line\r\n", out)
        self.assertIn("Code=1234\r\n", out)  # nothing to translate
        self.assertNotIn("Gone", out)  # obsolete French keys are dropped
        reasons = {(row[1], row[4]) for row in report.todo}
        self.assertEqual(reasons, {("[text]Info", "english-changed"), ("[text]New", "no-french")})

    def test_numbers_must_match_and_manual_wins(self):
        rel = "data/x.tsr"
        write(self.en, rel, "[Text]\nA=Depart on 10 August 1942\nB=Sink 3 ships\n")
        write(self.fr, rel, "[Text]\nA=Départ le 7 août 1942\nB=Coulez 3 navires\n")
        report = self.run_build(manual="data/x.tsr\t[text]A\tDépart le 10 août 1942\n", baseline=False)
        out = read(self.out, rel)
        self.assertIn("A=Départ le 10 août 1942\n", out)
        self.assertIn("B=Coulez 3 navires\n", out)
        self.assertEqual(report.strings["manual"], 1)

    def test_global_manual_entries_match_exact_english(self):
        write(self.en, "data/y.tsr", "[Text]\nC=Stand by \nD=Stand by\n")
        write(self.fr, "data/y.tsr", "[Text]\n")
        self.run_build(manual="*\tStand by \tAttendez \n", baseline=False)
        out = read(self.out, "data/y.tsr")
        self.assertIn("C=Attendez \n", out)
        self.assertIn("D=Stand by\n", out)  # trailing space differs: no match

    def test_memory_translates_identical_english_elsewhere(self):
        write(self.en, "data/a.tsr", "[Text]\nK=Patrol grid AN\n")
        self.base("data/a.tsr", "[Text]\nK=Patrol grid AN\n")
        write(self.fr, "data/a.tsr", "[Text]\nK=Patrouillez le carré AN\n")
        write(self.en, "data/b.tsr", "[Text]\nOther=Patrol grid AN\n")
        write(self.fr, "data/b.tsr", "[Text]\n")
        self.run_build()
        self.assertIn("Other=Patrouillez le carré AN", read(self.out, "data/b.tsr"))

    def test_radio_keeps_english_timings_and_translates_text(self):
        rel = "data/RadioMessages/English/1940/06/Campaign_RadioMessages.txt"
        en = ("19400602\t1800\t19400603\t0600\t1\t20\t1\t0\t0\t-1\tplayer\tTransfer failed!\r\n"
              "19400603\t0600\t19400604\t1200\t1\t20\t1\t0\t0\t-1\tplayer\tHead home.\r\n")
        old = ("19400603\t1200\t19400604\t1200\t1\t20\t1\t0\t0\t-1\tplayer\tTransfer failed!\r\n"
               "19400603\t0600\t19400604\t1200\t1\t20\t1\t0\t0\t-1\tplayer\tHead home.\r\n")
        fr = ("19400603\t1200\t19400604\t1200\t1\t20\t1\t0\t0\t-1\tjoueur\tÉchec du transfert !\r\n"
              "19400603\t0600\t19400604\t1200\t1\t20\t1\t0\t0\t-1\tjoueur\tRentrez.\r\n")
        write(self.en, rel, en)
        self.base(rel, old)
        write(self.fr, rel.lower(), fr)
        self.run_build()
        self.assertTrue((self.out / rel).read_bytes().startswith(p.BOM))  # radio: UTF-8 + BOM
        out = read(self.out, rel).split("\r\n")
        # Timing of row 1 exists only in English: its text comes from memory.
        # 'player' is a recipient identifier read by the game: never translated.
        self.assertEqual(out[0], "19400602\t1800\t19400603\t0600\t1\t20\t1\t0\t0\t-1\tplayer\tÉchec du transfert !")
        self.assertEqual(out[1], "19400603\t0600\t19400604\t1200\t1\t20\t1\t0\t0\t-1\tplayer\tRentrez.")

    def test_label_keys_follow_section_ids(self):
        upc = "data/UPCDataGE/UPCUnitsData/UpgradePacks.upc"
        loc = "data/UPCDataGE/UPCLocalization/upclocalization.tsr"
        write(self.en, upc, "[UpgradePack 25]\nID= CoatDefault\nNameDisplayable=UpackCoating1-Name\n"
                            "[UpgradePack 30]\nID= CoatAlberich\nNameDisplayable=UpackCoating9-Name\n")
        write(self.fr, upc, "[UpgradePack 23]\nID= CoatAlberich\nNameDisplayable=UpackCoating1-Name\n")
        write(self.en, loc, "[Text]\nUpackCoating1-Name=Commissioning paint\nUpackCoating9-Name=Alberich\n"
                            "UpackCoating4-Name=Dazzle\nAbility1-Name=Gunner\n")
        write(self.fr, loc, "[Text]\nUpackCoating1-Name=Alberich FR\nUpackCoating4-Name=Autre\n"
                            "Ability1-Name=Canonnier\n")
        report = self.run_build(baseline=False)
        out = read(self.out, loc)
        self.assertIn("UpackCoating9-Name=Alberich FR\n", out)
        self.assertIn("UpackCoating1-Name=Commissioning paint\n", out)  # never the wrong item
        self.assertIn("UpackCoating4-Name=Dazzle\n", out)  # renumbered family, unverified key
        self.assertIn("Ability1-Name=Canonnier\n", out)  # family without renumbering
        self.assertFalse((self.out / upc).exists())  # gameplay file not copied
        self.assertIn("label-key-unverified", {row[4] for row in report.todo})

    def test_keyboard_remap_applies_where_target_matches_baseline(self):
        rel = "data/Cfg/Commands.cfg"
        en = ("[Cmd1]\r\nName=Move_forward\r\nContexts=1\r\nKey0=0x57,R,\"W\";SH5\r\n;Key1=0x26,Rc,\"\"\r\n"
              "[Cmd2]\r\nName=Silent\r\nContexts=1\r\nKey0=0x5A,,\"Z\"\r\n"
              "[Cmd3]\r\nName=Changed_upstream\r\nContexts=1\r\nKey0=0x42,,\"B\"\r\n"
              "[Cmd4]\r\nName=Help\r\nContexts=1\r\nKey0=0x51,,\"Q\"\r\n")
        old = en.replace('0x42,,"B"', '0x43,,"C"')
        kb = ("[Cmd1]\r\nName=Move_forward\r\nContexts=1\r\nKey0=0x5A,R,\"Z\";SH5; AZERTY\r\n"
              "[Cmd2]\r\nName=Silent\r\nContexts=1\r\nKey0=0x57,,\"W\"\r\nKey1=0xBE,,\";\"\r\n"
              "[Cmd3]\r\nName=Changed_upstream\r\nContexts=1\r\nKey0=0x44,,\"D\"\r\n"
              "[Cmd4]\r\nName=Help\r\nContexts=1\r\nKey0=0x51,,\"Q\"\r\n")
        write(self.en, rel, en)
        self.base(rel, old)
        write(self.kb, rel, kb)
        report = self.run_build()
        out = read(self.out, rel)
        self.assertIn('Key0=0x5A,R,"Z";SH5; AZERTY\r\n;Key1=0x26,Rc,""\r\n', out)
        self.assertIn('Key0=0x57,,"W"\r\nKey1=0xBE,,";"\r\n', out)
        self.assertIn('Key0=0x42,,"B"', out)  # upstream change wins, remap skipped
        self.assertEqual(report.strings["keyboard-remapped"], 2)
        self.assertTrue(any("Changed_upstream changed upstream" in n for n in report.notes))

    def test_keyboard_reports_new_collisions(self):
        rel = "data/Cfg/Commands.cfg"
        en = ("[Cmd1]\nName=A\nContexts=1,2\nKey0=0x41,,\"A\"\n[Cmd2]\nName=B\nContexts=2\nKey0=0x42,,\"B\"\n")
        write(self.en, rel, en)
        self.base(rel, en)
        write(self.kb, rel, en.replace('Key0=0x41,,"A"', 'Key0=0x42,R,"B"'))
        report = self.run_build()
        self.assertTrue(any("collision" in n and "'0x42'" in n for n in report.notes))

    def test_whole_files_only_when_english_unchanged(self):
        write(self.en, "data/Help/a.txt", "Title\nrun 1\n")
        self.base("data/Help/a.txt", "Title\nrun 1\n")
        write(self.fr, "data/Help/a.txt", "Titre\nrun 1\n")
        write(self.en, "data/Help/b.txt", "Title v2\nrun 2\n")
        self.base("data/Help/b.txt", "Title\nrun 1\n")
        write(self.fr, "data/Help/b.txt", "Titre\nrun 1\n")
        write(self.en, "data/Submarine/u.upcge", "x=1\n")
        write(self.fr, "data/Submarine/u.upcge", "x=2\n")
        write(self.fr, "data/only_fr.tsr", "[Text]\n")
        write(self.en, "TWoS_Parts/Addon/data/a.tsr", "[Text]\nA=B\n")
        write(self.fr, "TWoS_Parts/Addon/data/a.tsr", "[Text]\nA=C\n")
        report = self.run_build()
        self.assertEqual(read(self.out, "data/Help/a.txt"), "Titre\nrun 1\n")
        self.assertFalse((self.out / "data/Help/b.txt").exists())
        self.assertFalse((self.out / "data/Submarine/u.upcge").exists())
        self.assertFalse((self.out / "TWoS_Parts").exists())  # excluded top folder
        self.assertEqual(report.files["whole"], 1)
        self.assertEqual(report.files["whole, English changed: review"], 1)
        self.assertEqual(report.files["french-only, ignored"], 2)

    def test_bytes_survive_round_trip(self):
        # 0x85 (ellipsis in cp1252) must not be treated as a line break.
        rel = "data/t.tsr"
        (self.en / "data").mkdir(parents=True)
        (self.en / rel).write_bytes(b"[Text]\r\nA=Wait\x85\r\nB=\xe9t\xe9\r\n")
        (self.fr / "data").mkdir(parents=True)
        (self.fr / rel).write_bytes(b"[Text]\r\nA=Attendez\x85\r\n")
        self.run_build(baseline=False)
        self.assertEqual((self.out / rel).read_bytes(), b"[Text]\r\nA=Attendez\x85\r\nB=\xe9t\xe9\r\n")

    def test_encodings_follow_each_file(self):
        rel = "data/RadioMessages/English/1940/01/RadioMessages.txt"
        row = "19400101\t0000\t19400102\t0000\t1\t20\t4\t0.85\tBdU\tALL\t{}\r\n"
        (self.en / rel).parent.mkdir(parents=True)
        (self.en / rel).write_bytes(row.format("Deutsche Kräfte").encode("cp1252"))
        (self.fr / rel).parent.mkdir(parents=True)
        (self.fr / rel).write_bytes(p.BOM + row.format("Forces allemandes é").encode("utf-8"))
        self.run_build(baseline=False)
        self.assertEqual((self.out / rel).read_bytes(),
                         p.BOM + row.format("Forces allemandes é").encode("utf-8"))

    def test_script_texts_skip_commands_and_identifiers(self):
        text = ("; comment line\r\n[TITLE]\r\nHow to use it\r\n[TITLE_END]\r\n[UISTYLE]\r\nAny\r\n[UISTYLE_END]\r\n"
                "[COMMANDS]\r\nOperation|mov|<<waittime>>|15.0f|0|0|0\r\n"
                "DisplayText|Welcome aboard|0|0|0|0|0\r\nCommandsEnabled|0|0|0|0|0|0\r\n"
                "Operation|mov|<<s1>>|Excellent!|0|0|0\r\nOperation|+|None|<aob_max>|0|0|0\r\n"
                "DisplayText|<<contactstrings>> - <<g_TR1>>|0|0|0|0|0\r\n"
                "DisplayHotKey|AutomationScriptHotKey1|' on the keyboard|0|0|0|0\r\n"
                "Play_tutorial,0,0,Automation_hotkeys,0,0,0,0\r\n"
                "-1000,2000,-1,10,20,30,-1,Mind the buoys,[0|0]\r\n"
                "3000,9000,-1,1,0,15,-1,None\r\n[COMMANDS_END]\r\n")
        lines = p.split_lines(text)
        found = [(t.ident, lines[t.line][t.start:t.end]) for t in p.script_texts(text)]
        self.assertEqual(found, [("title#0", "How to use it"), ("displaytext#0", "Welcome aboard"),
                                 ("operation#0", "Excellent!"), ("displayhotkey#0", "' on the keyboard"),
                                 ("waypoint#0", "Mind the buoys")])

    def test_scripts_translate_from_memory_and_manual(self):
        sha = "[AS]\r\nAutomation hotkeys\r\n[CATEGORY]\r\nTutorials\r\n[COMMANDS]\r\nPlay,0\r\n[COMMANDS_END]\r\n"
        write(self.en, "data/Automation/a.SHA", sha)
        self.base("data/Automation/a.SHA", sha)
        write(self.fr, "data/Automation/a.SHA", sha.replace("Automation hotkeys", "Raccourcis")
              .replace("Tutorials", "Tutoriels"))
        write(self.en, "data/Automation/new.SHA", "[AS]\r\nNew one\r\n[CATEGORY]\r\nTutorials\r\n")
        write(self.en, "data/Tutorials/t.SHT", "[COMMANDS]\r\nDisplayText|Click next|0|0\r\n"
                                               "DisplayText|Untranslated|0|0\r\n")
        report = self.run_build(manual="*\tClick next\tCliquez sur suivant\n")
        self.assertIn("Raccourcis", read(self.out, "data/Automation/a.SHA"))  # whole file reused
        self.assertEqual(read(self.out, "data/Automation/new.SHA"), "[AS]\r\nNew one\r\n[CATEGORY]\r\nTutoriels\r\n")
        self.assertEqual(read(self.out, "data/Tutorials/t.SHT"),
                         "[COMMANDS]\r\nDisplayText|Cliquez sur suivant|0|0\r\nDisplayText|Untranslated|0|0\r\n")
        self.assertEqual({(r[0], r[1]) for r in report.todo},
                         {("data/automation/new.sha", "as#0"), ("data/tutorials/t.sht", "displaytext#1")})

    def test_tutorials_follow_translated_mission_titles(self):
        tsr = "data/SingleMissions/M/M.tsr"
        write(self.en, tsr, "[Text]\r\nMissionTitle=Tutorial TDC\r\n")
        self.base(tsr, "[Text]\r\nMissionTitle=Tutorial TDC\r\n")
        write(self.fr, tsr, "[Text]\r\nMissionTitle=Tutoriel TDC\r\n")
        sht = "[TITLE]\r\nA\r\n[TITLE_END]\r\n[HISTORICMISSION]\r\nTutorial TDC\r\n[HISTORICMISSION_END]\r\n"
        write(self.en, "data/Tutorials/new.SHT", sht)
        write(self.en, "data/Tutorials/old.SHT", sht)
        self.base("data/Tutorials/old.SHT", sht)
        write(self.fr, "data/Tutorials/old.SHT", sht.replace("\r\nA\r\n", "\r\nB\r\n"))
        self.run_build(manual="*\tA\tTitre\n")
        self.assertIn("[HISTORICMISSION]\r\nTutoriel TDC\r\n", read(self.out, "data/Tutorials/new.SHT"))
        self.assertIn("Titre", read(self.out, "data/Tutorials/new.SHT"))
        self.assertIn("[HISTORICMISSION]\r\nTutoriel TDC\r\n", read(self.out, "data/Tutorials/old.SHT"))

    def test_user_options_translate_comments_in_ascii_and_port_keys(self):
        rel = "data/Scripts/Menu/TheDarkWraithUserOptions.py"
        base = ("#[OPTION]\r\n#CATEGORY=Heading\r\n#DESCRIPTION=Old text\r\n"
                "HeadingBarDecreaseHeadingKey = [ True, MenuKeyManagerWrapper.Keys.Q, None, None, False, False ]\r\n"
                "Other=1\r\nJournalKey=[True,MenuKeyManagerWrapper.Keys.A,False,False,False,False]\r\n")
        en = base.replace("Old text", "Decrease heading key").replace("Other=1", "Other=2") \
                 .replace("Keys.A", "Keys.Q")
        self.base(rel, base)
        write(self.en, rel, en)
        write(self.fr, rel, base.replace("Keys.Q", "Keys.A").replace("Other=1", "Other=9"))
        report = self.run_build(manual="*\tDecrease heading key\tTouche de réduction du cap « œil »\n"
                                       "*\tHeading\tCap\n")
        out = read(self.out, rel)
        self.assertIn("#CATEGORY=Heading\r\n#DESCRIPTION=Touche de reduction du cap 'oeil'\r\n", out)
        self.assertIn("Keys.A, None", out)  # moved by the French mod
        self.assertIn("JournalKey=[True,MenuKeyManagerWrapper.Keys.A", out)  # swapped too (A<->Q)
        self.assertIn("Other=2", out)  # values stay English
        out.encode("ascii")
        self.assertEqual(report.strings["keyboard-remapped"], 2)

    def test_upc_replaces_only_display_texts_matched_by_section_ids(self):
        rel = "data/UPCDataGE/UPCUnitsData/UnitParts1VIIC.upc"
        write(self.en, "data/UPCDataGE/UPCLocalization/UPCLocalization.tsr", "[Labels]\r\nVIIC-Conning-Name=Tower\r\n")
        base = ("[UnitPart 1]\r\nID= VIICTower1\r\nNameDisplayable= VIIC-Conning-Name\r\n"
                "[UnitPart 1.Compartment 1]\r\nID= Flak\r\nNameDisplayable=VIIC Ext. Ausrüstung\r\n"
                "TechnicalDescription= AFT ROOM\t\t;comment\r\nUpgradeCost= 500\r\n"
                "[UnitPart 1.Compartment 2]\r\nID= Bow\r\nGeneralDescription= Old text\r\n")
        # 2.2.27: compartments renumbered, a gameplay value and one text changed
        en = (base.replace("Compartment 1]", "Compartment 9]").replace("UpgradeCost= 500", "UpgradeCost= 750")
                  .replace("Old text", "New text"))
        self.base(rel, base)
        write(self.en, rel, en)
        write(self.fr, rel, base.replace("VIIC Ext. Ausrüstung", "Equipement externe")
                                .replace("Old text", "Ancien texte").replace("VIIC-Conning-Name", "Kiosque"))
        rsd = Path(self.tmp.name) / "rsd"
        write(rsd, rel, base.replace("AFT ROOM", "SALLE AR").replace("UpgradeCost= 500", "UpgradeCost= 1000"))
        report = self.run_build(upc_fr=(rsd,))
        out = read(self.out, rel)
        self.assertIn("NameDisplayable= VIIC-Conning-Name\r\n", out)  # label key: through the .tsr
        self.assertIn("[UnitPart 1.Compartment 9]\r\nID= Flak\r\nNameDisplayable=Equipement externe\r\n", out)
        self.assertIn("TechnicalDescription= SALLE AR\t\t;comment\r\n", out)  # --upc-fr source, comment kept
        self.assertIn("UpgradeCost= 750", out)  # gameplay value stays 2.2.27
        self.assertIn("GeneralDescription= New text\r\n", out)  # English changed since the baseline
        self.assertEqual(report.strings["english:english-changed"], 1)
        self.assertEqual(len(p.split_lines(out)), len(p.split_lines(en)))

    def test_keyed_files_without_french_source_use_manual_entries(self):
        write(self.en, "data/Campaigns/P/patrol.tsr", "[Text]\nA=Patrol here\nB=Untranslated\n")
        write(self.en, "data/names.cfg", "[Names]\nN1=Hans\n")
        report = self.run_build(manual="*\tPatrol here\tPatrouillez ici\n*\tHans\tJean\n")
        self.assertIn("A=Patrouillez ici\n", read(self.out, "data/Campaigns/P/patrol.tsr"))
        self.assertFalse((self.out / "data/names.cfg").exists())  # crew names are never translated
        self.assertEqual({r[1] for r in report.todo}, {"[text]B"})

    def test_radio_without_french_source_translates_segments(self):
        rel = "data/RadioMessages/English/1941/01/RadioMessages.txt"
        rows = ("19410101\t0800\t19410102\t1100\t0\t20\t4\t0.85\tIntercept\tplayer\t Report:|Career 2 patrols||BdU\r\n"
                "19410103\t0800\t19410104\t1100\t0\t20\t4\t0.85\tIntercept\tall\tReport:|Unknown line\r\n")
        write(self.en, rel, rows)
        report = self.run_build(manual="*\tReport:\tRapport :\n*\tCareer 2 patrols\tCarrière : 2 patrouilles\n"
                                       "*\tIntercept\tInterception\n*\tBdU\tBdU\n")
        out = read(self.out, rel)
        self.assertIn("\tInterception\tplayer\t Rapport :|Carrière : 2 patrouilles||BdU\r\n", out)
        self.assertIn("\tInterception\tall\tReport:|Unknown line\r\n", out)  # all or nothing per message
        self.assertEqual([(r[1].rsplit("|", 1)[1], r[2]) for r in report.todo], [("1", "Unknown line")])

    def test_script_translation_keeps_field_separators(self):
        write(self.en, "data/Navigation/n.SHN", "1,2,-1,1,0,15,-1,Turn left,[0|0]\n")
        with self.assertRaises(SystemExit):
            self.run_build(manual="*\tTurn left\tÀ gauche, toute\n")

    def test_cli_writes_report_and_todo(self):
        write(self.en, "data/a.tsr", "[Text]\nA=Hello\n")
        rep, todo = Path(self.tmp.name) / "r.json", Path(self.tmp.name) / "todo.tsv"
        rc = p.main(["--target", str(self.en), "--fr", str(self.fr), "--out", str(self.out),
                     "--report", str(rep), "--todo", str(todo)])
        self.assertEqual(rc, 0)
        self.assertIn("files", json.loads(rep.read_text()))
        self.assertTrue(todo.read_text(encoding="utf-8").startswith("path\tid"))


if __name__ == "__main__":
    unittest.main()
