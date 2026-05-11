import re
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from data import CATEGORIES
from parser import parse_file, parse_catalog, extract_title

app = FastAPI(title="AI Teaching Project")

BASE_DIR = Path(__file__).parent.resolve()
CONTENT_DIR = (BASE_DIR / "content").resolve()

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

_article_cache = {}


def _is_safe_path(base: Path, target: Path) -> bool:
    """Ensure target path stays within base directory (path traversal protection)."""
    try:
        resolved = target.resolve()
        return str(resolved).startswith(str(base))
    except (ValueError, OSError):
        return False


def _sanitize_file_num(file_num: str) -> str:
    """Reject file_num values that attempt path traversal."""
    if not file_num:
        return ""
    # Only allow digits (00-99) - reject anything with path separators or dots
    if not re.match(r"^\d{1,4}$", file_num):
        return ""
    return file_num


def _get_sorted_files(cat_path: Path) -> list:
    """Get .txt files sorted by numeric prefix."""
    if not cat_path.is_dir():
        return []
    files = []
    for f in cat_path.glob("*.txt"):
        match = re.match(r"^(\d+)", f.stem)
        num = int(match.group(1)) if match else 9999
        files.append((num, f))
    files.sort(key=lambda x: x[0])
    return files


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    cards = []
    for slug, meta in CATEGORIES.items():
        cat_path = CONTENT_DIR / meta.get("path", "")
        if meta.get("path") == "":
            # Root guide - look in content root
            file_count = len(list(CONTENT_DIR.glob("00-*.txt")))
        else:
            file_count = len(list(cat_path.glob("*.txt"))) if cat_path.is_dir() else 0
        cards.append({**meta, "slug": slug, "file_count": file_count})
    cards.sort(key=lambda c: c.get("order", 99))
    return templates.TemplateResponse("home.html", {"request": request, "cards": cards})


@app.get("/category/{slug}", response_class=HTMLResponse)
async def category(request: Request, slug: str):
    if slug not in CATEGORIES:
        return HTMLResponse("Category not found", status_code=404)

    meta = CATEGORIES[slug]
    cat_path = (CONTENT_DIR / meta.get("path", "")).resolve()

    if meta.get("path") == "":
        cat_path = CONTENT_DIR

    # Ensure we stay within content directory
    if not _is_safe_path(CONTENT_DIR, cat_path):
        return HTMLResponse("Access denied", status_code=403)

    # Parse catalog file
    catalog_file = (cat_path / "00-目录.txt").resolve()
    if not _is_safe_path(CONTENT_DIR, catalog_file):
        return HTMLResponse("Access denied", status_code=403)
    if catalog_file.exists():
        files = parse_catalog(catalog_file)
    else:
        # Fallback: list files with extracted titles
        files = []
        for num, f in _get_sorted_files(cat_path):
            if f.stem.startswith("00-") and "目录" in f.stem:
                continue
            files.append({
                "num": str(num).zfill(2),
                "title": extract_title(f),
                "description": "",
            })

    return templates.TemplateResponse("category.html", {
        "request": request,
        "category": meta,
        "slug": slug,
        "files": files,
    })


@app.get("/category/{slug}/{file_num}", response_class=HTMLResponse)
async def article(request: Request, slug: str, file_num: str):
    if slug not in CATEGORIES:
        return HTMLResponse("Category not found", status_code=404)

    # Reject path traversal attempts
    file_num = _sanitize_file_num(file_num)
    if not file_num:
        return HTMLResponse("Invalid file number", status_code=400)

    meta = CATEGORIES[slug]
    cat_path = (CONTENT_DIR / meta.get("path", "")).resolve()

    if meta.get("path") == "":
        cat_path = CONTENT_DIR

    # Find the file matching the file_num prefix
    matches = list(cat_path.glob(f"{file_num}-*.txt"))
    if not matches:
        return HTMLResponse("Not found", status_code=404)

    filepath = matches[0].resolve()
    # Double-check resolved path is within content directory
    if not _is_safe_path(CONTENT_DIR, filepath):
        return HTMLResponse("Access denied", status_code=403)

    cache_key = str(filepath)

    # Parse content with caching
    if cache_key not in _article_cache:
        _article_cache[cache_key] = parse_file(filepath)

    # Get all files in this category for prev/next navigation
    all_files = _get_sorted_files(cat_path)
    file_indices = {f.stem.split("-", 1)[0]: (i, f) for i, (n, f) in enumerate(all_files)}

    current_idx = file_indices.get(file_num, (0, filepath))[0]
    prev_url = None
    next_url = None
    prev_title = ""
    next_title = ""

    if current_idx > 0:
        _, prev_file = all_files[current_idx - 1]
        prev_num = prev_file.stem.split("-", 1)[0]
        prev_url = f"/category/{slug}/{prev_num}"
        prev_title = extract_title(prev_file)

    if current_idx < len(all_files) - 1:
        _, next_file = all_files[current_idx + 1]
        next_num = next_file.stem.split("-", 1)[0]
        next_url = f"/category/{slug}/{next_num}"
        next_title = extract_title(next_file)

    return templates.TemplateResponse("article.html", {
        "request": request,
        "content": _article_cache[cache_key],
        "title": extract_title(filepath),
        "category_slug": slug,
        "category_title": meta["title"],
        "prev_url": prev_url,
        "next_url": next_url,
        "prev_title": prev_title,
        "next_title": next_title,
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
