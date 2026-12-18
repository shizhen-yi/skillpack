import json
import unittest

from skillpack.redact import scan, transform

RULES = {
    "Fieldstone Labs": "Juniper Studio",
    "KT-928": "CW-321",
    "crew@fieldstone.invalid": "sample-contact",
    "http://10.23.4.5:8200": "https://example.org",
    "/" + "home/demo-work/review": "./review",
}


class RedactTests(unittest.TestCase):
    def test_structured_text_and_json(self):
        files = {
            "doc.md": b"Fieldstone Labs | KT-928\ncrew@fieldstone.invalid\n",
            "data.json": json.dumps(
                {"name": "Fieldstone Labs", "n": 3, "nested": ["KT-928"]}
            ).encode(),
        }
        out, report = transform(files, RULES)
        self.assertNotIn(b"Fieldstone Labs", out["doc.md"])
        value = json.loads(out["data.json"])
        self.assertEqual(value["name"], "Juniper Studio")
        self.assertEqual(value["n"], 3)
        self.assertEqual(value["nested"], ["CW-321"])
        self.assertEqual(report["replacement_count"], 5)
        self.assertEqual(scan(out, RULES), [])

    def test_csv_and_filename_guard(self):
        out, _ = transform({"x.csv": b"brand,code\nFieldstone Labs,KT-928\n"}, RULES)
        self.assertEqual(out["x.csv"].count(b"\n"), 2)
        with self.assertRaises(ValueError):
            transform({"Fieldstone Labs.txt": b"ok"}, RULES)

    def test_rejects_keys_overlap_and_unsafe_rules(self):
        with self.assertRaises(ValueError):
            transform({"x.json": b'{"Fieldstone Labs": "ok"}'}, RULES)
        with self.assertRaises(ValueError):
            transform({"x.txt": b"x"}, {"abc": "x", "bc": "y"})
        with self.assertRaises(ValueError):
            transform({"x.txt": b"x"}, {"abc": "abc-new"})

    def test_scan_is_non_disclosing_and_detects_categories(self):
        findings = scan(
            {
                "secret.txt": b"mail a@b.example; /"
                + b"home/alice/work; http://10.1.2.3:99\n-----BEGIN RSA PRIVATE KEY-----"
            },
            RULES,
        )
        self.assertTrue(
            {x["category"] for x in findings}
            >= {"email", "absolute_user_path", "internal_endpoint", "private_key"}
        )
        self.assertTrue(all(set(x) == {"file_id", "category", "count"} for x in findings))

    def test_json_bytes_csv_header_and_markdown_placeholders(self):
        original = b'{"title":"Stable","count":2}\n'
        output, _ = transform({"data.json": original}, RULES)
        self.assertEqual(output["data.json"], original)
        output, _ = transform({"table.csv": b"name,code\nFieldstone Labs,KT-928\n"}, RULES)
        self.assertTrue(output["table.csv"].startswith(b"name,code\n"))
        output, _ = transform({"template.md": b"{{FIELDSTONE_LABS}}\nFieldstone Labs\n"}, RULES)
        self.assertIn(b"{{FIELDSTONE_LABS}}", output["template.md"])

    def test_empty_rules_are_lossless(self):
        files = {"data.json": b'{"b":1,"a":"x"}\n', "note.md": b"hello\n"}
        output, report = transform(files, {})
        self.assertEqual(output, files)
        self.assertEqual(report["replacement_count"], 0)
        self.assertEqual(scan(files, {}), [])


if __name__ == "__main__":
    unittest.main()
