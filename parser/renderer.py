"""Converts blocks to HTML with inline transformations."""

import re
from pathlib import Path
from typing import List
from html import escape
from parser.tokenizer import tokenize_lines
from parser.assembler import assemble_blocks, Block


# ── Inline Transformations ──

def _apply_inline(text: str) -> str:
    """Apply all inline transformations to text within a block."""
    # Bold patterns: 【text】 as inline tags
    text = re.sub(
        r"【(.+?)】",
        r'<span class="bracket-tag">【\1】</span>',
        text
    )

    # Star highlights
    text = re.sub(
        r"★★(.+?)★★",
        r'<span class="star-double">★★\1★★</span>',
        text
    )
    text = re.sub(
        r"(?<!★)★(?!★)(.+?)(?<!★)★(?!★)",
        r'<span class="star-single">★\1★</span>',
        text
    )
    # Lone ★ at line start
    if text.strip().startswith("★ "):
        text = f'<span class="star-highlight">{text}</span>'

    # Narrative labels
    labels = {
        "类比：": "analogy",
        "比喻：": "metaphor",
        "你说：": "dialogue",
        "效果：": "effect",
        "注意：": "note",
        "前置知识：": "prereq",
        "提示：": "hint",
    }
    for label, cls in labels.items():
        if label in text:
            text = text.replace(label, f'<strong class="label-{cls}">{label}</strong>')

    # Step labels
    text = re.sub(
        r"(Step\s*\d+[：:])",
        r'<strong class="label-step">\1</strong>',
        text
    )

    # Numbered section markers (一、二、三、)
    cn_nums = "一二三四五六七八九十"
    for cn in cn_nums:
        marker = cn + "、"
        if marker in text and not text.strip().startswith("//"):
            pass  # Keep as-is, they're already in header blocks

    # ✅ ❌ color wrapping
    text = text.replace("✅", '<span class="check-mark">✅</span>')
    text = text.replace("❌", '<span class="cross-mark">❌</span>')

    return text


def _render_title_block(block: Block) -> str:
    """Render a title block: === title ===."""
    title = escape(block.metadata.get("title", ""))
    # Try to split on Chinese dash ——
    if "——" in title:
        parts = title.split("——", 1)
        subtitle = escape(parts[1]) if len(parts) > 1 else ""
        title = escape(parts[0])
        return (
            f'<div class="section-title-wrapper">\n'
            f'  <h1 class="section-title">{title}<br><span class="section-subtitle">{subtitle}</span></h1>\n'
            f'</div>'
        )
    else:
        return (
            f'<div class="section-title-wrapper">\n'
            f'  <h1 class="section-title">{title}</h1>\n'
            f'</div>'
        )


def _render_separator(block: Block) -> str:
    """Render separator lines."""
    style = block.metadata.get("style", "single")
    return f'<hr class="sep-{style}">'


def _render_header(block: Block) -> str:
    """Render a Chinese-numeral header."""
    text = escape(block.lines[0].strip())
    # Check if it's a chapter header like "一、xxx"
    if re.match(r"[一二三四五六七八九十]、", text):
        return f'<h2 class="section-header">{_apply_inline(text)}</h2>'
    return f'<h3 class="sub-header">{_apply_inline(text)}</h3>'


def _clean_panel_line(line: str) -> str:
    """Extract text from a box-drawing panel line."""
    s = line.lstrip()
    # Remove left border elements
    for ch in "┌└├┐┘┤":
        s = s.replace(ch, "")
    if s.startswith("─") or s.startswith("│"):
        s = s[1:]
    if s.endswith("│"):
        s = s[:-1]
    # Remove standalone vertical bars
    s = s.replace("│", "")
    return s.strip()


def _render_panel(block: Block) -> str:
    """Render a box-drawing callout panel."""
    content_lines = []
    for line in block.lines:
        cleaned = _clean_panel_line(line)
        if cleaned:  # Skip empty decorative rows
            content_lines.append(escape(cleaned))

    if not content_lines:
        return ""

    # Detect if this is an error panel (has ❌) or info panel
    inner = ""
    for cl in content_lines:
        if cl.strip():
            inner += f'<p>{_apply_inline(cl)}</p>\n'
        else:
            inner += '<br>\n'

    panel_class = "callout-panel"
    return f'<div class="{panel_class}">\n{inner}</div>'


def _render_tree(block: Block) -> str:
    """Render a directory tree block."""
    tree_text = "\n".join(line.rstrip() for line in block.lines)
    return f'<pre class="tree-view"><code>{escape(tree_text)}</code></pre>'


def _render_code(block: Block) -> str:
    """Render a fenced code block."""
    lang = block.metadata.get("language", "")
    # Skip first and last line (fences)
    code_lines = block.lines[1:-1] if len(block.lines) >= 2 else block.lines
    code_text = "\n".join(line.rstrip() for line in code_lines)
    lang_attr = f' class="language-{lang}"' if lang else ""
    return f'<pre><code{lang_attr}>{escape(code_text)}</code></pre>'


def _render_indented_code(block: Block) -> str:
    """Render an indented code block."""
    code_text = "\n".join(line.rstrip() for line in block.lines)
    # Auto-detect language
    lang = ""
    if any("def " in l or "import " in l for l in block.lines):
        lang = "python"
    elif any("#!/" in l or "echo " in l or "npm " in l for l in block.lines):
        lang = "bash"
    elif any("{" in l or '"' in l for l in block.lines):
        lang = "json"
    lang_attr = f' class="language-{lang}"' if lang else ""
    return f'<pre><code{lang_attr}>{escape(code_text)}</code></pre>'


def _render_table(block: Block) -> str:
    """Render a space-aligned ASCII table."""
    lines = block.lines
    positions = block.metadata.get("positions", [])

    # First line is header, second is separator, rest are data
    if len(lines) < 3:
        return f'<pre>{escape("\n".join(lines))}</pre>'

    header_cells = _split_by_positions(lines[0], positions)
    data_lines = lines[2:]  # skip header and separator

    html = '<div class="table-wrapper"><table>\n<thead>\n<tr>\n'
    for cell in header_cells:
        html += f'<th>{escape(cell)}</th>\n'
    html += '</tr>\n</thead>\n<tbody>\n'

    for row in data_lines:
        cells = _split_by_positions(row, positions)
        html += '<tr>\n'
        for cell in cells:
            html += f'<td>{escape(cell)}</td>\n'
        html += '</tr>\n'

    html += '</tbody>\n</table></div>'
    return html


def _split_by_positions(row: str, positions: List[int]) -> List[str]:
    """Split a row into cells at the given positions."""
    if not positions:
        # Fallback: split by 3+ spaces
        return [c.strip() for c in re.split(r"\s{3,}", row.strip())]

    cells = []
    prev = 0
    for pos in positions:
        cells.append(row[prev:pos].strip())
        prev = pos
    cells.append(row[prev:].strip())
    # Remove empty trailing cells
    while cells and not cells[-1]:
        cells.pop()
    return cells


def _render_list(block: Block, ordered: bool = False) -> str:
    """Render a bulleted or numbered list."""
    tag = "ol" if ordered else "ul"
    html = f'<{tag}>\n'
    for line in block.lines:
        # Remove the bullet/number prefix
        if ordered:
            content = re.sub(r"^\s*\d+[\.\)、]\s*", "", line).strip()
        else:
            content = re.sub(r"^\s*[-•·]\s*", "", line).strip()
        if content:
            html += f'<li>{_apply_inline(escape(content))}</li>\n'
    html += f'</{tag}>'
    return html


def _render_text(block: Block) -> str:
    """Render paragraph text."""
    paragraphs = []
    current = []

    for line in block.lines:
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append("<br>".join(current))
                current = []
        else:
            current.append(_apply_inline(escape(stripped)))

    if current:
        paragraphs.append("<br>".join(current))

    return "\n".join(f'<p class="text-paragraph">{p}</p>' for p in paragraphs if p)


def render_blocks_to_html(blocks: List[Block]) -> str:
    """Convert a list of blocks into an HTML string."""
    html_parts = []

    for block in blocks:
        if block.type == "TITLE_BLOCK":
            html_parts.append(_render_title_block(block))
        elif block.type == "SEPARATOR":
            html_parts.append(_render_separator(block))
        elif block.type == "HEADER":
            html_parts.append(_render_header(block))
        elif block.type == "PANEL":
            html_parts.append(_render_panel(block))
        elif block.type == "TREE":
            html_parts.append(_render_tree(block))
        elif block.type == "CODE":
            html_parts.append(_render_code(block))
        elif block.type == "INDENTED_CODE":
            html_parts.append(_render_indented_code(block))
        elif block.type == "TABLE":
            html_parts.append(_render_table(block))
        elif block.type == "LIST_NUM":
            html_parts.append(_render_list(block, ordered=True))
        elif block.type == "LIST_BULLET":
            html_parts.append(_render_list(block, ordered=False))
        elif block.type == "TEXT":
            html_parts.append(_render_text(block))
        elif block.type == "EMPTY":
            html_parts.append("<br>")
        # Unknown types are skipped

    return "\n".join(html_parts)


# ── Public API ──

def parse_file(filepath: Path) -> str:
    """Parse a .txt file and return HTML content."""
    with open(filepath, "r", encoding="utf-8") as f:
        text = f.read()

    # Skip empty files
    if not text.strip():
        return "<p class='empty-notice'>（文件为空）</p>"

    tokens = tokenize_lines(text)
    blocks = assemble_blocks(tokens)
    html = render_blocks_to_html(blocks)

    if not html.strip():
        # Fallback: render as plain text wrapped in <pre>
        return f'<pre class="plain-text"><code>{escape(text)}</code></pre>'

    return html


def extract_title(filepath: Path) -> str:
    """Extract a human-readable title from a .txt filename."""
    name = filepath.stem  # without extension
    # Remove numeric prefix like "01-", "02-"
    name = re.sub(r"^\d+[-_]?", "", name)
    # Replace hyphens/underscores with spaces
    name = name.replace("-", " ").replace("_", " ")
    return name.strip()


def parse_catalog(filepath: Path) -> list:
    """Parse a 00-目录.txt file to extract file list with descriptions."""
    if not filepath.exists():
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()

    files = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Match pattern: "01-xxx.txt" or "01-xxx" with description after "——" or spaces
        match = re.match(r"^(\d+)[-_.]\s*(.+?)(?:\s*——\s*(.*))?$", stripped)
        if match:
            num = match.group(1)
            name = match.group(2).strip()
            desc = match.group(3).strip() if match.group(3) else ""
            # Clean up .txt suffix
            name = re.sub(r"\.txt$", "", name)
            files.append({
                "num": num,
                "title": name,
                "description": desc,
            })

    return files
