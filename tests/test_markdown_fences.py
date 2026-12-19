"""Regression tests for conservative top-level Markdown fence handling."""
import unittest

from skillpack import checks


def skill(body):
    return (
        "---\nname: fence-audit\ndescription: Synthetic fence test.\nversion: 1.0.0\n---\n"
        + body
    ).encode()


class MarkdownFenceTests(unittest.TestCase):
    def assert_links_ok(self, body):
        checks.links("SKILL.md", skill(body), {"SKILL.md": skill(body)})

    def assert_link_error(self, body, line=None):
        with self.assertRaises(checks.MarkdownReferenceError) as raised:
            checks.links("SKILL.md", skill(body), {"SKILL.md": skill(body)})
        if line is not None:
            self.assertEqual(raised.exception.line, line)

    def test_backtick_fenced_example_is_ignored(self):
        self.assert_links_ok("```markdown\n[example](missing.md)\n```\n")

    def test_tilde_fenced_example_is_ignored(self):
        self.assert_links_ok("~~~md\n[example](missing.md)\n~~~\n")

    def test_short_inner_fence_does_not_close_long_fence(self):
        self.assert_links_ok("`````md\n```\n[example](missing.md)\n`````\n")

    def test_longer_same_character_fence_closes(self):
        self.assert_links_ok("```md\n[example](missing.md)\n````\n")

    def test_real_links_before_and_after_fence_still_checked(self):
        body = "[before](missing-before.md)\n```md\n[ignored](missing-inside.md)\n```\n[after](missing-after.md)\n"
        self.assert_link_error(body, line=6)

    def test_unclosed_fence_is_conservative_and_still_checked(self):
        self.assert_link_error("```md\n[not-silently-ignored](missing.md)\n", line=7)

    def test_malformed_backtick_info_is_not_silently_ignored(self):
        self.assert_link_error("```bad`info\n[not-silently-ignored](missing.md)\n```\n", line=7)

    def test_more_than_three_indent_is_not_a_top_level_fence(self):
        self.assert_link_error("    ```md\n[not-silently-ignored](missing.md)\n    ```\n", line=7)

    def test_reference_definition_inside_fence_is_ignored(self):
        self.assert_links_ok("```md\n[example]: missing.md\n```\n")

    def test_real_reference_definition_outside_fence_is_checked(self):
        self.assert_link_error("```md\n[ignored]: missing-inside.md\n```\n\n[real]: missing-outside.md\n", line=10)


if __name__ == "__main__":
    unittest.main()

    def test_unclosed_with_inner_example_remains_visible(self):
        self.assert_link_error("````md\n~~~\n[real](missing.md)\n~~~\n", line=8)

    def test_windows_newlines_and_three_space_indent(self):
        self.assert_link_error(
            "   ~~~md\r\n[fake](ignore.md)\r\n   ~~~~\t\r\n[out](bad.md)\r\n", line=9
        )

    def test_independent_blocks_and_closing_line_with_text(self):
        self.assert_link_error(
            "```\n``` more\n[a](inside.md)\n```\n~~~\n[b](ignore.md)\n~~~\n"
            "[real](outside.md)\n", line=13
        )
