import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "extensive-research"
    / "scripts"
    / "consolidar.py"
)
SPEC = importlib.util.spec_from_file_location("consolidar", SCRIPT)
consolidar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(consolidar)


class ConsolidarTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.run_dir = Path(self.temp_dir.name)
        (self.run_dir / "brutos").mkdir()

    def write_raw(self, name, *items):
        payload = {
            "familia": "fixture",
            "angulo": name,
            "itens": [
                {"afirmacao": claim, "fontes": [{"url": url} for url in urls]}
                for claim, urls in items
            ],
        }
        (self.run_dir / "brutos" / name).write_text(
            json.dumps(payload), encoding="utf-8"
        )

    def run_juntar(self, round_number, batch_size):
        result = subprocess.run(
            [
                sys.executable, str(SCRIPT), "juntar", "--dir", str(self.run_dir),
                "--rodada", str(round_number), "--modo", "relatorio",
                "--lote", str(batch_size),
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        return json.loads(result.stdout)

    def read_result(self, name):
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))

    def test_same_claim_merges_sources_and_preserves_stable_ids(self):
        original = "https://example.test/birds"
        additional = "https://other.example.test/field-notes"
        self.write_raw(
            "r1-a.json",
            ("Swallows gather in spring", [original]),
            ("Ponds freeze in winter", ["https://example.test/ponds"]),
        )
        self.write_raw(
            "r1-b.json",
            ("Swallows  gather in spring", [original + "/?utm_source=fixture", additional]),
        )

        result = self.run_juntar(round_number=1, batch_size=1)
        self.assertEqual(result["invalidos"], [])
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["novidade"], 1.0)
        self.assertEqual(result["lotes"], [["c0001"], ["c0002"]])
        self.assertEqual(self.read_result("lotes-r1.json"), result["lotes"])

        records = self.read_result("candidatos.json")
        self.assertEqual([record["id"] for record in records], ["c0001", "c0002"])
        self.assertEqual(
            [source["url"] for source in records[0]["fontes"]],
            [original, additional],
        )
        self.assertEqual(
            [origin["arquivo"] for origin in records[0]["origens"]],
            ["r1-a.json", "r1-b.json"],
        )
        self.assertEqual(self.run_juntar(round_number=1, batch_size=1), result)
        self.assertEqual(self.read_result("candidatos.json"), records)

    def test_second_round_novelty_counts_normalized_urls_not_claims(self):
        self.write_raw("r1-a.json", ("Old claim", ["https://example.test/old"]))
        self.run_juntar(round_number=1, batch_size=2)
        self.write_raw(
            "r2-a.json",
            (
                "New claim with two sources",
                ["https://www.example.test/old/?utm_medium=fixture",
                 "https://example.test/new"],
            ),
        )

        result = self.run_juntar(round_number=2, batch_size=2)
        self.assertEqual(result["invalidos"], [])
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["novidade"], 0.5)
        self.assertEqual(result["lotes"], [["c0002"]])
        self.assertEqual(
            self.read_result("estado.json")["vistos_por_rodada"]["2"]["urls"],
            ["example.test/new", "example.test/old"],
        )

    def parse_seen(self, content):
        path = self.run_dir / "seen.txt"
        path.write_text(content, encoding="utf-8")
        return consolidar.ler_ja_vistos(path)

    def test_seen_sections_keep_domain_like_names_as_keys(self):
        seen = self.parse_seen(
            "# Example list\n\n## URLS\nhttps://www.example.test/source/?utm_source=fixture\n"
            "## IDS\n123456\n## CHAVES\nnode.js\n"
        )
        self.assertEqual(seen, ({"example.test/source"}, {"123456"}, {"node.js"}))

        for item in (
            {"fontes": [{"url": "http://example.test/source"}]},
            {"fontes": [{"url": "https://archive.test/records/123456"}]},
            {"nome": " Node.JS "},
        ):
            with self.subTest(item=item):
                self.assertTrue(consolidar.bate_ja_visto(item, *seen))

        for url in (
            "https://archive.test/records/1234567",
            "https://archive.test/search?id=123456",
            "https://node.js/",
        ):
            with self.subTest(url=url):
                self.assertFalse(
                    consolidar.bate_ja_visto({"fontes": [{"url": url}]}, *seen)
                )

    def test_seen_headerless_list_infers_urls_ids_and_keys(self):
        seen = self.parse_seen(
            "https://www.example.test/source/\n"
            "archive.test/records\n654321\n Red  Fox \n"
        )
        self.assertEqual(
            seen, ({"archive.test/records", "example.test/source"}, {"654321"}, {"red fox"})
        )
        self.assertTrue(consolidar.bate_ja_visto({"chave": "RED FOX"}, *seen))
        self.assertFalse(consolidar.bate_ja_visto({"nome": "Gray Fox"}, *seen))
