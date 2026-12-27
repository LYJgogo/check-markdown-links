"""Exercise the public CLI in disposable repositories."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
CHECKER = PROJECT / ".agents/skills/check-markdown-links/scripts/check_links.py"


class CheckLinksTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, content=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def run_checker(self, *args, status=0, cwd=None, python_args=()):
        result = subprocess.run(
            [sys.executable, *python_args, str(CHECKER), *args],
            cwd=cwd or self.root,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def scan(self, *args, status=0, cwd=None):
        result = self.run_checker("--json", *args, status=status, cwd=cwd)
        report = json.loads(result.stdout)
        if status != 2:
            self.assertEqual(report["errors"], [])
        if status == 0:
            self.assertEqual(report["issues"], [])
        return report

    def test_relative_and_root_paths(self):
        self.write("docs/快速 入门.md")
        self.write("assets/chart(1).png")
        self.write(
            "docs/start.md",
            '[开始](快速%20入门.md?lang=zh#install "Guide")\n'
            "![chart](../assets/chart(1).png)\n"
            "![same chart](/assets/chart%281%29.png)\n",
        )
        report = self.scan("--root", "..", "start.md", cwd=self.root / "docs")
        self.assertEqual(report["files"], 1)
        self.assertEqual(report["checked"], 3)
        self.assertEqual(report["skipped"], [])

    def test_inline_and_reference_failures_point_to_usage_lines(self):
        self.write(
            "docs/guide.md",
            "Introduction\n"
            "Read [the manual](manual.md).\n"
            "See ![screenshot][shot] and [notes][release].\n"
            "\n"
            "[shot]: missing.png\n"
            "[release]: notes.md\n",
        )
        report = self.scan(status=1)
        self.assertEqual(report["checked"], 3)
        self.assertCountEqual(
            [(i["file"], i["line"], i["target"]) for i in report["issues"]],
            [
                ("docs/guide.md", 2, "manual.md"),
                ("docs/guide.md", 3, "missing.png"),
                ("docs/guide.md", 3, "notes.md"),
            ],
        )
        for issue in report["issues"]:
            self.assertTrue(issue["reason"])

    def test_examples_external_links_and_fragments_are_ignored(self):
        self.write(
            "README.md",
            "`[example](missing.md)`\n\n"
            "```md\n![example](missing.png)\n```\n\n"
            "    [example](missing.md)\n\n"
            "[web](https://example.org) ![cdn](//example.org/x.png)\n"
            "[mail](mailto:dev@example.org) [section](#api)\n",
        )
        report = self.scan()
        self.assertEqual(report["files"], 1)
        self.assertEqual(report["checked"], 0)
        self.assertEqual(report["skipped"], [])

    def test_empty_image_paths_are_reported_at_each_use(self):
        self.write(
            "README.md",
            "[]() ![icon](#icon) `![example]()`\n"
            "![logo]()\n"
            "![logo](<>)\n"
            "![logo][empty]\n\n"
            "[empty]: <>\n",
        )
        report = self.scan(status=1)
        self.assertEqual(report["checked"], 3)
        self.assertCountEqual([issue["line"] for issue in report["issues"]], [2, 3, 4])
        for issue in report["issues"]:
            self.assertEqual(issue["kind"], "image")
            self.assertEqual(issue["reason"], "empty-image-path")
            self.assertEqual(issue["target"], "")

    def test_outside_root_is_reported_separately(self):
        self.write("docs/index.md", "[outside](../../elsewhere.md)\n")
        report = self.scan()
        self.assertEqual(report["checked"], 0)
        self.assertEqual(len(report["skipped"]), 1)

    def test_linked_image_and_case_in_a_table(self):
        self.write("assets/Cover.png")
        self.write(
            "intro.md",
            "| Preview |\n| --- |\n| [![cover](assets/cover.png)](intro.md) |\n",
        )
        report = self.scan(status=1)
        self.assertEqual(report["checked"], 2)
        issue, = report["issues"]
        self.assertEqual((issue["line"], issue["reason"]), (3, "case-mismatch"))

    def test_directory_is_valid_for_links_only(self):
        self.write("docs/page.md", "[docs](./) ![docs](./) [page](page.md/)")
        report = self.scan(status=1)
        self.assertEqual(report["checked"], 3)
        self.assertEqual(
            [issue["reason"] for issue in report["issues"]],
            ["image-not-file", "not-directory"],
        )

    def test_encoded_delimiters_and_multiline_link(self):
        self.write("a #1.md")
        self.write(
            "a.markdown",
            "See [first\npart](a%20%231.md)\nand [next](<下一 篇.md>).\n",
        )
        report = self.scan("a.markdown", status=1)
        self.assertEqual(report["checked"], 2)
        issue, = report["issues"]
        self.assertEqual((issue["line"], issue["target"]), (3, "下一 篇.md"))

    def test_scan_ignores_dependencies_and_deduplicates_inputs(self):
        self.write("node_modules/dependency/about.md", "[missing](bad.md)")
        self.write(".venv/doc.md", "[missing](bad.md)")
        self.write("README.MD", "[self](README.MD)")
        report = self.scan(".", "README.MD")
        self.assertEqual((report["files"], report["checked"]), (1, 1))

    def test_keeps_findings_when_another_file_cannot_be_read(self):
        self.write("one.md", "![image](missing.png)")
        (self.root / "two.md").write_bytes(b"\xff\xfe")
        report = self.scan(status=2)
        self.assertEqual(report["files"], 1)
        self.assertEqual(len(report["errors"]), 1)
        self.assertEqual(report["issues"][0]["target"], "missing.png")

    def test_only_requested_files_and_directories_are_scanned(self):
        self.write("docs/sub/one.md", "[two](/two.md)")
        self.write("two.md", "[one](docs/sub/one.md)")
        self.write("other.md", "[broken](missing.md)")
        report = self.scan("docs", "two.md")
        self.assertEqual(report["files"], 2)
        self.assertEqual(report["checked"], 2)

    def test_missing_input_is_a_scan_error(self):
        report = self.scan("not-here.md", status=2)
        self.assertTrue(report["errors"])

    def test_missing_parser_gives_install_hint_in_both_formats(self):
        for args in (("--json",), ()):
            with self.subTest(args=args):
                result = self.run_checker(*args, status=2, python_args=("-I", "-S"))
                self.assertNotIn("Traceback", result.stdout + result.stderr)
                if args:
                    report = json.loads(result.stdout)
                    self.assertEqual((report["files"], report["checked"]), (0, 0))
                    self.assertEqual((report["issues"], report["skipped"]), ([], []))
                    message = "\n".join(report["errors"])
                else:
                    message = result.stderr
                self.assertIn("pip", message)
                self.assertIn("markdown-it-py", message)


if __name__ == "__main__":
    unittest.main()
