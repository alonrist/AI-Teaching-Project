"""State machine: groups tokenized lines into logical blocks."""

from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from parser.tokenizer import (
    SEP_EQUALS, SEP_DOUBLE, SEP_SINGLE, HEADER_CN,
    PANEL, TREE, CODE_FENCE, LIST_NUM, LIST_BULLET, EMPTY, TEXT,
    tokenize_lines,
)


@dataclass
class Block:
    type: str
    lines: List[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


def _is_table_context(prev_line: str, next_line: str) -> bool:
    """Check if a SEP_SINGLE line is a table separator by examining context."""
    def column_count(s: str) -> int:
        parts = s.strip().split()
        # Count groups separated by 3+ spaces
        import re
        groups = re.split(r"\s{3,}", s.strip())
        return len(groups)

    prev_count = column_count(prev_line) if prev_line else 0
    next_count = column_count(next_line) if next_line else 0
    # Both sides need at least 2 columns
    return prev_count >= 2 and next_count >= 2


def _parse_column_positions(sep_line: str) -> List[int]:
    """Find column boundary positions from a separator line like '──  ──'."""
    positions = []
    in_gap = False
    for i, ch in enumerate(sep_line):
        if ch in (" ", "\t"):
            if not in_gap:
                positions.append(i)
                in_gap = True
        else:
            in_gap = False
    return positions


def _split_table_row(row: str, positions: List[int]) -> List[str]:
    """Split a table row at the given column boundary positions."""
    cells = []
    prev = 0
    for pos in positions:
        cells.append(row[prev:pos].strip())
        prev = pos
    cells.append(row[prev:].strip())
    return cells


def assemble_blocks(tokens: List[Tuple[int, str, str]]) -> List[Block]:
    """Convert tokenized lines into logical blocks."""
    blocks = []
    n = len(tokens)

    i = 0
    while i < n:
        idx, token, line = tokens[i]

        # Separator blocks - handle title extraction
        if token == SEP_EQUALS:
            # Check for sandwiched title: ===\n  title  \n===
            if i + 2 < n:
                _, tok1, line1 = tokens[i + 1]
                _, tok2, line2 = tokens[i + 2]
                if tok1 == TEXT and tok2 == SEP_EQUALS:
                    block = Block(type="TITLE_BLOCK", lines=[line, line1, line2])
                    block.metadata["title"] = line1.strip()
                    blocks.append(block)
                    i += 3
                    continue
            blocks.append(Block(type="SEPARATOR", lines=[line], metadata={"style": "equals"}))
            i += 1
            continue

        if token == SEP_DOUBLE:
            blocks.append(Block(type="SEPARATOR", lines=[line], metadata={"style": "double"}))
            i += 1
            continue

        if token == SEP_SINGLE:
            # Check if this is a table header separator
            prev_line = tokens[i - 1][2] if i > 0 else ""
            next_line = tokens[i + 1][2] if i + 1 < n else ""
            if _is_table_context(prev_line, next_line):
                # Start table: prev_line is header, this is separator, collect data rows
                positions = _parse_column_positions(line)
                header_cells = _split_table_row(prev_line, positions)
                # Remove the previously added text block for the header line
                if blocks and blocks[-1].type == "TEXT" and blocks[-1].lines[-1] == prev_line:
                    blocks[-1].lines.pop()
                    if not blocks[-1].lines:
                        blocks.pop()

                table_lines = [prev_line, line]  # header + separator
                j = i + 1
                while j < n:
                    _, t, l = tokens[j]
                    if t == EMPTY or t == SEP_EQUALS or t == HEADER_CN or t == SEP_SINGLE:
                        break
                    if t == TEXT or t == TABLE_ROW:
                        table_lines.append(l)
                        j += 1
                    else:
                        break
                block = Block(type="TABLE", lines=table_lines)
                block.metadata["positions"] = positions
                blocks.append(block)
                i = j
                continue
            else:
                blocks.append(Block(type="SEPARATOR", lines=[line], metadata={"style": "single"}))
                i += 1
                continue

        # Code blocks
        if token == CODE_FENCE:
            code_lines = [line]
            j = i + 1
            while j < n:
                _, t, l = tokens[j]
                code_lines.append(l)
                j += 1
                if t == CODE_FENCE:
                    break
            block = Block(type="CODE", lines=code_lines)
            # Extract language hint
            lang = line.strip().lstrip("`").strip()
            if lang:
                block.metadata["language"] = lang
            blocks.append(block)
            i = j
            continue

        # Panel blocks
        if token == PANEL:
            panel_lines = [line]
            j = i + 1
            while j < n:
                _, t, l = tokens[j]
                if t == PANEL or t == TEXT:
                    # Include text lines that look like they're inside a panel border
                    stripped = l.strip()
                    if t == PANEL or (stripped.startswith("│") and "│" in stripped):
                        panel_lines.append(l)
                        j += 1
                    elif t == TEXT and j == i + 1:
                        # Text right after panel start that also has │
                        panel_lines.append(l)
                        j += 1
                    else:
                        break
                else:
                    break
            blocks.append(Block(type="PANEL", lines=panel_lines))
            i = j
            continue

        # Tree blocks
        if token == TREE:
            tree_lines = [line]
            j = i + 1
            while j < n:
                _, t, l = tokens[j]
                if t == TREE:
                    tree_lines.append(l)
                    j += 1
                else:
                    break
            blocks.append(Block(type="TREE", lines=tree_lines))
            i = j
            continue

        # Indented code blocks (non-fenced)
        stripped = line
        if len(line) - len(line.lstrip()) >= 4:
            # Check if this looks like code
            content = line.strip()
            code_indicators = ["{", "[", "#!/", "def ", "import ", "class ", "const ", "let ", "var "]
            is_indented_code = content and not content.startswith("-") and not content.startswith("★")
            if is_indented_code:
                j = i
                code_lines = []
                while j < n:
                    _, t, l = tokens[j]
                    if t == EMPTY:
                        break
                    indent = len(l) - len(l.lstrip())
                    content = l.strip()
                    # Continue if indented or looks like code continuation
                    if indent >= 4 or content.startswith(("}", "]", ")", "export", "return", "async")):
                        code_lines.append(l)
                        j += 1
                    else:
                        break
                if len(code_lines) >= 2:
                    blocks.append(Block(type="INDENTED_CODE", lines=code_lines))
                    i = j
                    continue

        # Numbered lists
        if token == LIST_NUM:
            list_lines = [line]
            j = i + 1
            while j < n:
                _, t, l = tokens[j]
                if t == LIST_NUM or t == LIST_BULLET:
                    list_lines.append(l)
                    j += 1
                elif t == TEXT and l.startswith("     ") and not l.strip().startswith("//"):
                    # Continuation of list item (description on next line)
                    list_lines.append(l)
                    j += 1
                else:
                    break
            blocks.append(Block(type="LIST_NUM", lines=list_lines))
            i = j
            continue

        # Bulleted lists
        if token == LIST_BULLET:
            list_lines = [line]
            j = i + 1
            while j < n:
                _, t, l = tokens[j]
                if t == LIST_BULLET:
                    list_lines.append(l)
                    j += 1
                elif t == TEXT and l.startswith("     "):
                    list_lines.append(l)
                    j += 1
                else:
                    break
            blocks.append(Block(type="LIST_BULLET", lines=list_lines))
            i = j
            continue

        # Header blocks
        if token == HEADER_CN:
            blocks.append(Block(type="HEADER", lines=[line]))
            i += 1
            continue

        # Empty lines
        if token == EMPTY:
            blocks.append(Block(type="EMPTY", lines=[line]))
            i += 1
            continue

        # Text - collect into paragraphs
        text_lines = [line]
        j = i + 1
        while j < n:
            _, t, l = tokens[j]
            if t == TEXT:
                text_lines.append(l)
                j += 1
            elif t == EMPTY:
                # End paragraph at blank line
                break
            elif t in (LIST_NUM, LIST_BULLET, HEADER_CN, CODE_FENCE, PANEL, TREE,
                       SEP_EQUALS, SEP_DOUBLE, SEP_SINGLE):
                break
            else:
                break
        blocks.append(Block(type="TEXT", lines=text_lines))
        i = j

    return blocks
