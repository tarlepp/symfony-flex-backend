#!/usr/bin/env python3
"""Test conservative documentation conflict resolution offline."""

#
# Usage:
#   From the repository root on the Docker host with PHP development running:
#     docker compose exec -T php python3 scripts/tests/run-workflow-tests.py scripts/ci/tests/conflict-resolution-policy-test.py
#
# Callers:
#   Scripts:
#     - `scripts/tests/run-workflow-tests.py` loads this suite.

import importlib.util
from pathlib import Path
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "conflict-resolution-policy.py"
SPEC = importlib.util.spec_from_file_location("conflict_resolution_policy", SCRIPT)

if SPEC is None or SPEC.loader is None:
    raise ImportError("Cannot load conflict resolution policy")

POLICY = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = POLICY
SPEC.loader.exec_module(POLICY)

INTRO = "# Introduction\n\n<a id=\"introduction\"></a>\n\nIntroduction.\n\n"
TOC = "## Table of Contents [ᐞ](#table-of-contents)\n\n<a id=\"table-of-contents\"></a>\n\n"
A = "## Alpha [ᐞ](#table-of-contents)\n\n<a id=\"alpha\"></a>\n\nAlpha text.\n\n"
B = "## Beta [ᐞ](#table-of-contents)\n\n<a id=\"beta\"></a>\n\nBeta text.\n"
X = "## Extra [ᐞ](#table-of-contents)\n\n<a id=\"extra\"></a>\n\nExtra text.\n\n"
Y = "## New [ᐞ](#table-of-contents)\n\n<a id=\"new\"></a>\n\nNew text.\n\n"
NA = "    * [Alpha](#alpha)\n"
NB = "    * [Beta](#beta)\n"
NX = "    * [Extra](#extra)\n"
NY = "    * [New](#new)\n"


def document(navigation: str, sections: str) -> str:
    return INTRO + TOC + navigation + "\n" + sections


BASE = document(NA + NB, A + B)


class ConflictResolutionPolicyTest(unittest.TestCase):
    def test_distinct_additions_at_same_location_preserve_exact_output(self) -> None:
        ours = document(NA + NX + NB, A + X + B)
        theirs = document(NA + NY + NB, A + Y + B)

        self.assertEqual(POLICY.merge_document(BASE, ours, theirs), document(NA + NX + NY + NB, A + X + Y + B))

    def test_one_sided_existing_change_with_other_addition(self) -> None:
        changed = A.replace("Alpha text.", "Revised alpha text.")
        ours = document(NA + NB, changed + B)
        theirs = document(NA + NX + NB, A + X + B)

        self.assertEqual(POLICY.merge_document(BASE, ours, theirs), document(NA + NX + NB, changed + X + B))

    def test_identical_additions_are_deduplicated(self) -> None:
        addition = document(NA + NX + NB, A + X + B)

        self.assertEqual(POLICY.merge_document(BASE, addition, addition), addition)

    def test_divergent_existing_modifications_need_decision(self) -> None:
        ours = BASE.replace("Alpha text.", "First version.")
        theirs = BASE.replace("Alpha text.", "Second version.")

        self.assertIsNone(POLICY.merge_document(BASE, ours, theirs))

    def test_duplicate_anchors_and_divergent_new_section_need_decision(self) -> None:
        ours = document(NA + NX + NB, A + X + B)
        divergent = ours.replace("Extra text.", "Other text.")
        duplicate = document(NA + NX + NB, A + X.replace('id="extra"', 'id="alpha"') + B)

        self.assertIsNone(POLICY.merge_document(BASE, ours, divergent))
        self.assertIsNone(POLICY.merge_document(BASE, duplicate, BASE))

    def test_reordered_or_deleted_sections_need_decision(self) -> None:
        reordered = document(NB + NA, B + "\n" + A)
        deleted = document(NA, A)

        self.assertIsNone(POLICY.merge_document(BASE, reordered, BASE))
        self.assertIsNone(POLICY.merge_document(BASE, deleted, BASE))

    def test_h2_inside_fence_is_literal_and_unclosed_fence_rejected(self) -> None:
        fenced = A.replace("Alpha text.\n", "```markdown\n## Not a section\n```\n")
        base = document(NA + NB, fenced + B)
        ours = document(NA + NX + NB, fenced + X + B)
        theirs = document(NA + NY + NB, fenced + Y + B)

        self.assertEqual(POLICY.merge_document(base, ours, theirs), document(NA + NX + NY + NB, fenced + X + Y + B))
        self.assertIsNone(POLICY.merge_document(BASE, BASE.replace("Alpha text.", "```\nAlpha text."), BASE))

    def test_incompatible_navigation_needs_decision(self) -> None:
        ours = document(NA + NX + NB, A + X + B)
        wrong_position = document(NA + NB + NY, A + Y + B)
        divergent_entry = document(NA + NX.replace("Extra", "Different") + NB, A + X + B)
        missing_entry = document(NA + NB, A + X + B)
        unrelated_entry = document(NA + NX + "    * [Ghost](#ghost)\n" + NB, A + X + B)
        duplicate_entry = document(NA + NX + "  * [Extra](#extra)\n" + NB, A + X + B)

        self.assertIsNone(POLICY.merge_document(BASE, ours, wrong_position))
        self.assertIsNone(POLICY.merge_document(BASE, ours, divergent_entry))
        self.assertIsNone(POLICY.merge_document(BASE, missing_entry, BASE))
        self.assertIsNone(POLICY.merge_document(BASE, unrelated_entry, BASE))
        self.assertIsNone(POLICY.merge_document(BASE, duplicate_entry, BASE))

    def test_conflicting_shared_insertions_and_new_headings_need_decision(self) -> None:
        ours = document(NA + NX + NB, A + X + B)
        other_title = Y.replace("## New ", "## Extra ")
        duplicate_heading = document(NA + NY + NB, A + other_title + B)
        moved = document(NA + NB + NX, A + B + "\n" + X)

        self.assertIsNone(POLICY.merge_document(BASE, ours, duplicate_heading))
        self.assertIsNone(POLICY.merge_document(BASE, ours, moved))

    def test_existing_repository_document_with_additions(self) -> None:
        base = (SCRIPT.parents[2] / "doc/AI_AGENTS_AND_SKILLS.md").read_text(encoding="utf-8")
        nav_marker = "    * [When a CVE blocks CI](#when-a-cve-blocks-ci)\n"
        section_marker = "## When a CVE blocks CI [ᐞ](#table-of-contents)\n"
        ours = base.replace(nav_marker, NX + nav_marker).replace(section_marker, X + section_marker)
        theirs = base.replace(nav_marker, NY + nav_marker).replace(section_marker, Y + section_marker)
        expected = base.replace(nav_marker, NX + NY + nav_marker).replace(section_marker, X + Y + section_marker)

        self.assertNotEqual(base, ours)
        self.assertEqual(POLICY.merge_document(base, ours, theirs), expected)

    def test_unsupported_html_block_needs_decision(self) -> None:
        html = BASE.replace("Alpha text.", "<div>\nAlpha text.\n</div>")
        setext = BASE.replace("Alpha text.", "Hidden heading\n---")
        extra_h1 = BASE.replace("Alpha text.", "# Another top-level heading")
        ambiguous_navigation = BASE.replace(NA, NA + "Unexpected navigation text.\n")

        self.assertIsNone(POLICY.merge_document(BASE, html, BASE))
        self.assertIsNone(POLICY.merge_document(BASE, setext, BASE))
        self.assertIsNone(POLICY.merge_document(BASE, extra_h1, BASE))
        self.assertIsNone(POLICY.merge_document(BASE, ambiguous_navigation, BASE))

    def test_oversized_input_needs_decision(self) -> None:
        oversized = BASE + ("x" * 262_144) + "\n"

        self.assertIsNone(POLICY.merge_document(BASE, oversized, BASE))


if __name__ == "__main__":
    unittest.main()
