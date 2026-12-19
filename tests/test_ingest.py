import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.ingest import publish, read_snapshot, validate
from app.sources.motives import expand


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = read_snapshot("2026-12-19")

    def test_rex(self):
        node = next(p for p in self.tables["psyche"] if p.id == "rex.psyche.2")
        self.assertEqual(node.name, "Naval Governance")
        self.assertIn("10s", node.note)
        rex = next(c for c in self.tables["characters"] if c.id == "rex")
        choices = [m for m in self.tables["motives"]
                   if m.rarity == 4 and m.character_class == rex.character_class]
        self.assertEqual(len(choices), 6)

    def test_ultimate_is_complete(self):
        skill = next(s for s in self.tables["skills"] if s.id == "cinderella.ultimate")
        self.assertIn("Quenched State for 12s", skill.note)
        self.assertIn("Quenched State ends after the attack", skill.note)

    def test_attunement(self):
        values = expand("Gain 2/3/4/5/6% ATK and 1/1.5/2/2.5/3% DMG for 10s.")
        self.assertEqual(values[1], "Gain 3% ATK and 1.5% DMG for 10s.")
        with self.assertRaises(ValueError):
            expand("Gain 2/3% ATK")

    def test_incomplete_catalog(self):
        with self.assertRaises(ValueError):
            validate({**self.tables, "psyche": self.tables["psyche"][1:]})

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            validate({**self.tables, "skills": self.tables["skills"] * 2})

    def test_snapshot_protection(self):
        with TemporaryDirectory() as tmp, patch("app.ingest.ROOT", Path(tmp)):
            folder = Path(tmp) / "data" / "2026-12-19"
            publish(self.tables, folder)
            publish(self.tables, folder)
            with self.assertRaises(FileExistsError):
                publish({**self.tables, "motives": self.tables["motives"][1:]}, folder)
            self.assertEqual(read_snapshot(folder.name), self.tables)
            (folder / "skills.jsonl").write_bytes(b"")
            with self.assertRaises(ValueError):
                read_snapshot(folder.name)
