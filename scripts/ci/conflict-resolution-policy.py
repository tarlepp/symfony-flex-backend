#!/usr/bin/env python3
"""Combine mechanically compatible additions to anchored documentation."""

#
# Details:
#   Import-only, side-effect-free helper. merge_document returns the exact
#   combined document, or None when preservation cannot be established.
#   None means a decision is needed, not success or a processing error.
#   Only supported anchored H2 sections and additive navigation are combined.
#   Documents and navigation are size-limited; unsupported input returns None.
#
# Callers:
#   Scripts:
#     - `scripts/ci/ai-conflict-proposals.py` independently recomputes policy.

from dataclasses import dataclass
from difflib import SequenceMatcher
import re


HEADING = re.compile(r"## (.+) \[ᐞ\]\(#table-of-contents\)\n")
ANCHOR = re.compile(r'<a id="([a-z0-9][a-z0-9-]*)"></a>\n')
ENTRY = re.compile(r"    \* \[([^\]\n]+)\]\(#([a-z0-9][a-z0-9-]*)\)\n")
TOC_ENTRY = re.compile(r"(?:  )*\* \[([^\]\n]+)\]\(#([a-z0-9][a-z0-9-]*)\)\n")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})([^\n]*)\n")
MAX_DOCUMENT_LENGTH = 262_144
MAX_DOCUMENT_LINES = 10_000
MAX_TOC_LINES = 1_024


@dataclass(frozen=True)
class Section:
    anchor: str
    title: str
    text: str


@dataclass(frozen=True)
class Document:
    prefix: str
    sections: tuple[Section, ...]
    anchors: frozenset[str]


def parse_document(text: str) -> Document | None:
    if len(text) > MAX_DOCUMENT_LENGTH or "\r" in text or not text.endswith("\n"):
        return None

    lines = text.splitlines(keepends=True)

    if len(lines) > MAX_DOCUMENT_LINES:
        return None

    starts: list[tuple[int, str, str]] = []
    anchors: set[str] = set()
    fence_char = ""
    fence_length = 0

    for index, line in enumerate(lines):
        fence = FENCE.fullmatch(line)

        if fence_char:
            if fence and fence.group(1)[0] == fence_char and len(fence.group(1)) >= fence_length and not fence.group(2).strip():
                fence_char = ""

            continue

        if fence:
            marker, info = fence.groups()

            if marker[0] == "`" and "`" in info:
                return None

            fence_char, fence_length = marker[0], len(marker)
            continue

        if "<!--" in line or "-->" in line:
            return None

        anchor = ANCHOR.fullmatch(line)

        if anchor:
            if anchor.group(1) in anchors:
                return None

            anchors.add(anchor.group(1))
        elif re.search(r"</?[A-Za-z][^>]*>", line):
            return None

        if index and lines[index - 1].strip() and re.fullmatch(r" {0,3}(?:-+|=+)[ \t]*\n", line):
            return None

        if starts and re.match(r" {0,3}#(?:[ \t]|\n)", line):
            return None

        if re.match(r" {0,3}##(?:[ \t]|\n)", line):
            heading = HEADING.fullmatch(line)

            if heading is None or index + 2 >= len(lines) or lines[index + 1] != "\n":
                return None

            heading_anchor = ANCHOR.fullmatch(lines[index + 2])

            if heading_anchor is None:
                return None

            starts.append((index, heading_anchor.group(1), heading.group(1)))

    if fence_char or not starts:
        return None

    sections = tuple(
        Section(anchor, title, "".join(lines[start : starts[i + 1][0] if i + 1 < len(starts) else len(lines)]))
        for i, (start, anchor, title) in enumerate(starts)
    )

    if len({section.title for section in sections}) != len(sections):
        return None

    if sum(section.anchor == "table-of-contents" for section in sections) != 1:
        return None

    return Document("".join(lines[: starts[0][0]]), sections, frozenset(anchors))


def additions_by_gap(base: Document, side: Document) -> list[list[Section]] | None:
    if side.prefix != base.prefix:
        return None

    base_ids = [section.anchor for section in base.sections]
    base_set = set(base_ids)
    additions: list[list[Section]] = [[] for _ in range(len(base_ids) + 1)]
    index = 0

    for section in side.sections:
        if section.anchor in base_set:
            if index >= len(base_ids) or section.anchor != base_ids[index]:
                return None

            index += 1
        else:
            additions[index].append(section)

    return additions if index == len(base_ids) else None


def navigation_insertions(base: str, side: str) -> list[list[str]] | None:
    base_lines = base.splitlines(keepends=True)
    side_lines = side.splitlines(keepends=True)

    if len(base_lines) > MAX_TOC_LINES or len(side_lines) > MAX_TOC_LINES:
        return None

    insertions: list[list[str]] = [[] for _ in range(len(base_lines) + 1)]
    matcher = SequenceMatcher(a=base_lines, b=side_lines, autojunk=False)

    for tag, start, end, side_start, side_end in matcher.get_opcodes():
        if tag == "equal":
            continue

        if tag != "insert" or start != end:
            return None

        inserted = side_lines[side_start:side_end]

        if any(ENTRY.fullmatch(line) is None for line in inserted):
            return None

        insertions[start].extend(inserted)

    return insertions


def merge_navigation(base: str, ours: str, theirs: str) -> str | None:
    left = navigation_insertions(base, ours)
    right = navigation_insertions(base, theirs)

    if left is None or right is None:
        return None

    result: list[str] = []
    base_lines = base.splitlines(keepends=True)

    for index, (left_lines, right_lines) in enumerate(zip(left, right, strict=True)):
        combined = left_lines + [line for line in right_lines if line not in left_lines]

        if [line for line in combined if line in right_lines] != right_lines:
            return None

        result.extend(combined)

        if index < len(base_lines):
            result.append(base_lines[index])

    return "".join(result)


def navigation_matches(document: Document, new_ids: set[str]) -> bool:
    toc = next(section for section in document.sections if section.anchor == "table-of-contents")
    sections = {section.anchor: section for section in document.sections}
    seen: list[str] = []
    seen_targets: set[str] = set()

    for line in toc.text.splitlines(keepends=True)[3:]:
        if line == "\n":
            continue

        entry = TOC_ENTRY.fullmatch(line)

        if entry is None:
            return False

        title, anchor = entry.groups()

        if anchor in seen_targets or anchor not in document.anchors:
            return False

        seen_targets.add(anchor)

        if anchor in sections:
            if anchor in new_ids and (title != sections[anchor].title or ENTRY.fullmatch(line) is None):
                return False

            seen.append(anchor)

    expected = [section.anchor for section in document.sections if section.anchor in seen]
    return seen == expected and new_ids.issubset(seen)


def navigation_additions_match(base: Document, side: Document, new_ids: set[str]) -> bool:
    original = next(section.text for section in base.sections if section.anchor == "table-of-contents")
    changed = next(section.text for section in side.sections if section.anchor == "table-of-contents")
    insertions = navigation_insertions(original, changed)

    if insertions is None:
        return False

    ids: list[str] = []

    for line in (line for group in insertions for line in group):
        entry = ENTRY.fullmatch(line)

        if entry is None:
            return False

        ids.append(entry.group(2))

    return len(ids) == len(new_ids) and set(ids) == new_ids


def merge_document(base: str, ours: str, theirs: str) -> str | None:
    """Return a literal-preserving merge, or None if a decision is needed."""

    documents = [parse_document(text) for text in (base, ours, theirs)]

    if any(document is None for document in documents):
        return None

    base_doc, our_doc, their_doc = documents

    if base_doc is None or our_doc is None or their_doc is None:
        return None

    our_additions = additions_by_gap(base_doc, our_doc)
    their_additions = additions_by_gap(base_doc, their_doc)

    if our_additions is None or their_additions is None:
        return None

    base_ids = {section.anchor for section in base_doc.sections}
    our_new = {section.anchor for section in our_doc.sections} - base_ids
    their_new = {section.anchor for section in their_doc.sections} - base_ids

    if not all(
        navigation_matches(document, new_ids)
        for document, new_ids in ((base_doc, set()), (our_doc, our_new), (their_doc, their_new))
    ):
        return None

    if not navigation_additions_match(base_doc, our_doc, our_new) or not navigation_additions_match(
        base_doc, their_doc, their_new
    ):
        return None

    our_sections = {section.anchor: section for section in our_doc.sections}
    their_sections = {section.anchor: section for section in their_doc.sections}
    merged: list[str] = [base_doc.prefix]
    added: dict[str, tuple[int, Section]] = {}

    for index, (left, right) in enumerate(zip(our_additions, their_additions, strict=True)):
        for section in left + right:
            previous = added.get(section.anchor)

            if previous is not None:
                if previous != (index, section):
                    return None

                continue

            added[section.anchor] = (index, section)
            merged.append(section.text)

        if index == len(base_doc.sections):
            break

        original = base_doc.sections[index]
        left_section = our_sections[original.anchor]
        right_section = their_sections[original.anchor]

        if original.anchor == "table-of-contents":
            combined = merge_navigation(original.text, left_section.text, right_section.text)

            if combined is None:
                return None

            merged.append(combined)
        elif left_section.text == right_section.text or right_section.text == original.text:
            merged.append(left_section.text)
        elif left_section.text == original.text:
            merged.append(right_section.text)
        else:
            return None

    result = "".join(merged)
    parsed = parse_document(result)

    if parsed is None or not navigation_matches(parsed, our_new | their_new):
        return None

    return result
