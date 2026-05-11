"""Line classifier: identifies what type each line is."""

import re
from typing import List, Tuple, Optional

# Token types
SEP_EQUALS = "SEP_EQUALS"
SEP_DOUBLE = "SEP_DOUBLE"
SEP_SINGLE = "SEP_SINGLE"
HEADER_CN = "HEADER_CN"
PANEL = "PANEL"
TREE = "TREE"
CODE_FENCE = "CODE_FENCE"
TABLE_ROW = "TABLE_ROW"
LIST_NUM = "LIST_NUM"
LIST_BULLET = "LIST_BULLET"
EMPTY = "EMPTY"
TEXT = "TEXT"

CN_NUMERALS = "一二三四五六七八九十"

BOX_CORNERS = set("┌┐└┘")  # ┌┐└┘
BOX_T_JUNCTIONS = set("├┤┬┴")  # ├┤┬┴
BOX_BORDERS = set("│─")  # │─
BOX_TREE = set("├└│")  # ├└│


def _has_box_corners(line: str) -> bool:
    return any(c in BOX_CORNERS for c in line)


def _has_panel_chars(line: str) -> bool:
    """Panel has corners or T-junctions (in middle of box)."""
    return any(c in (BOX_CORNERS | BOX_T_JUNCTIONS) for c in line)


def _has_tree_chars(line: str) -> bool:
    """Tree-only characters without panel corners."""
    tree_only = set("├└│─")  # ├└│─
    return any(c in tree_only for c in line) and not _has_panel_chars(line)


def classify_line(line: str) -> str:
    """Classify a single line into one of the token types."""
    stripped = line.rstrip("\n\r")

    # Empty line
    if not stripped.strip():
        return EMPTY

    # Separators
    if re.match(r"^\s*={5,}\s*$", stripped):
        return SEP_EQUALS
    if re.match(r"^\s*═{5,}\s*$", stripped):
        return SEP_DOUBLE
    if re.match(r"^\s*─{3,}\s*$", stripped):
        return SEP_SINGLE

    # Code fences
    if stripped.strip().startswith("```"):
        return CODE_FENCE

    # Box-drawing panels (has corner or T-junction chars)
    if _has_panel_chars(stripped):
        return PANEL

    # Directory trees (tree chars but no panel chars)
    if _has_tree_chars(stripped):
        return TREE

    # Chinese numeral headers
    content = stripped.lstrip()
    for cn in CN_NUMERALS:
        if content.startswith(cn + "、"):
            return HEADER_CN
    # Also match "十" followed by a digit pattern like "十一、"
    if len(content) >= 2 and content[0] in CN_NUMERALS and content[1] == "、":
        return HEADER_CN

    # Numbered lists: "1. ", "1) ", "1、"
    if re.match(r"^\s*\d+[\.\)、]\s", stripped):
        return LIST_NUM

    # Bulleted lists
    if re.match(r"^\s*[-•·]\s", stripped):
        return LIST_BULLET

    return TEXT


def tokenize_lines(text: str) -> List[Tuple[int, str, str]]:
    """Break text into (line_number, token, content) tuples."""
    lines = text.splitlines()
    result = []
    for i, line in enumerate(lines):
        token = classify_line(line)
        result.append((i + 1, token, line))
    return result
