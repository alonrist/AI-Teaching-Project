import shutil
from pathlib import Path

SOURCE = Path("D:/AI-Teaching")
DEST = Path(__file__).parent / "content"

def copy_teaching_files():
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)

    for item in SOURCE.iterdir():
        if item.is_dir():
            # Copy teaching subdirectories
            dest_sub = DEST / item.name
            for txt_file in item.glob("*.txt"):
                dest_sub.mkdir(parents=True, exist_ok=True)
                shutil.copy2(txt_file, dest_sub / txt_file.name)
                print(f"  Copied: {txt_file.name} → {dest_sub.name}/")
        elif item.is_file() and item.suffix == ".txt":
            shutil.copy2(item, DEST / item.name)
            print(f"  Copied: {item.name}")

    # Count total
    total = sum(1 for _ in DEST.rglob("*.txt"))
    print(f"\nDone. {total} .txt files copied to {DEST}")

if __name__ == "__main__":
    copy_teaching_files()
