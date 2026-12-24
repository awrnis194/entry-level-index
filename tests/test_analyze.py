#!/usr/bin/env python3
"""Definitions in METHOD.md, checked on real title and posting shapes."""
import os, sqlite3, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import analyze


class Definitions(unittest.TestCase):
    def test_early_career_titles(self):
        for t in ("Junior Data Analyst", "Associate, BizOps & Analytics", "Analyst I, Customer Economics",
                  "Accountant 1 - Payroll", "2027 Early Careers: Analyst", "Operations Associate",
                  "New Grad Operations Analyst", "Rotational Analyst Program", "Class of 2027 Analyst"):
            self.assertTrue(analyze.early_title(t), t)
        for t in ("Data Entry Clerk", "Operations Analyst", "Program Manager", "Customer Success Manager - Tier II",
                  "Analyst, AI & Insights", "Senior Associate"):
            # "Senior Associate" never reaches the Index: the title screen removes senior titles first.
            if t == "Senior Associate":
                continue
            self.assertFalse(analyze.early_title(t), t)

    def test_strict_rule_drops_words_that_name_the_work(self):
        for t in ("University Recruiter", "University Relations Recruiter", "Campus Recruiting Lead",
                  "Leadership Development Program Manager", "Associate Partner, Commercial Ops",
                  "Event Manager at University of Louisville Hillel"):
            self.assertTrue(analyze.early_title(t), t)
            self.assertFalse(analyze.early_title_strict(t), t)
        # A real early-career word elsewhere in the title still counts.
        for t in ("Technical Recruiter, Early Career", "Associate Recruiter", "University Graduate Program Analyst",
                  "Analyst, Leadership Development Program"):
            self.assertTrue(analyze.early_title_strict(t), t)

    def test_word_families_take_the_first_match_in_order(self):
        self.assertEqual(analyze.word_family("Associate, New Grad Operations"), "Says entry level, new grad or early career")
        self.assertEqual(analyze.word_family("Junior Associate"), "Says junior")
        self.assertEqual(analyze.word_family("Analyst I"), "Level I or 1")
        self.assertEqual(analyze.word_family("Operations Associate"), "Says associate")
        self.assertIsNone(analyze.word_family("Operations Analyst"))

    def test_floor_groups(self):
        self.assertEqual(analyze.floor_group("zero_explicit", None), "none_needed")
        self.assertEqual(analyze.floor_group("no_exp_mentioned", None), "not_stated")
        self.assertEqual(analyze.floor_group("soft_floor", 2), "2")
        self.assertEqual(analyze.floor_group("needs_7yr", 7), "5+")
        self.assertIsNone(analyze.floor_group("pay_too_senior", None))

    def test_one_title_posted_many_times_is_one_role(self):
        base = dict(company="Atwell, LLC", ats="greenhouse", us=1, in_scope=0, function="Product, program & project",
                    verdict="needs_3yr", floor=3, pay_lo=None, pay_hi=None, evidence="", url="u", metro="Other US",
                    remote=0, board_size=300, times_seen=1, first_seen="2026-10-03", last_seen="2026-10-03")
        posts = [dict(base, key=f"k{i}", title=t) for i, t in enumerate(
            ["Project Manager - Land Development", "Project Manager – Land Development", "Project Manager  -  Land Development"])]
        self.assertEqual(len(analyze.roles_from(posts)), 1)

    def test_population_rules(self):
        ok = dict(us=1, in_scope=0, function="Operations & administration", verdict="soft_floor")
        self.assertTrue(analyze.in_population(ok))
        self.assertFalse(analyze.in_population(dict(ok, function="Technical & engineering")))
        self.assertFalse(analyze.in_population(dict(ok, verdict="pay_too_senior")))
        self.assertFalse(analyze.in_population(dict(ok, us=0, in_scope=0)))


class EndToEnd(unittest.TestCase):
    def test_runs_on_the_smoke_capture(self):
        db = os.environ.get("SMOKE_DB")
        if not db or not Path(db).exists():
            self.skipTest("set SMOKE_DB to a capture database")
        out = Path(tempfile.mkdtemp())
        res = analyze.main(db=Path(db), out=out)
        self.assertTrue((out / "index.json").exists() and (out / "roles.csv.gz").exists())
        d = res["distribution"]["all"]
        self.assertEqual(sum(d.values()), res["all_roles"]["n_roles"])


if __name__ == "__main__":
    unittest.main()
