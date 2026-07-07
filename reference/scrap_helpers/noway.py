from pathlib import Path
import shutil

failed_files = [
    "Weekly Report-45-2023.pdf",
    "Weekly Report-46-2023.pdf",
    "Weekly Report-46-2025.pdf",
    "Weekly Report-48-2023.pdf",
    "Weekly Report-49-2023.pdf",
    "Weekly Report-50-2023.pdf",
    "Weekly Report-51-2023.pdf",
    "Weekly_Report-01-2025.pdf",
    "Weekly_Report-02-2025.pdf",
    "Weekly_Report-04-2025.pdf",
    "Weekly_Report-05-2025.pdf",
    "Weekly_Report-07-2025.pdf",
    "Weekly_Report-08-2025.pdf",
    "Weekly_Report-10-2024.pdf",
    "Weekly_Report-10-2025.pdf",
    "Weekly_Report-12-2025.pdf",
    "Weekly_Report-17-2025.pdf",
    "Weekly_Report-19-2025.pdf",
    "Weekly_Report-20-2025.pdf",
    "Weekly_Report-22-2025.pdf",
    "Weekly_Report-23-2025.pdf",
    "Weekly_Report-25-2025.pdf",
    "Weekly_Report-27-2025.pdf",
    "Weekly_Report-29-2025.pdf",
    "Weekly_Report-30-2025.pdf",
    "Weekly_Report-33-2024.pdf",
    "Weekly_Report-33-2025.pdf",
    "Weekly_Report-34-2025.pdf",
    "Weekly_Report-35-2024.pdf",
    "Weekly_Report-36-2025.pdf",
    "Weekly_Report-37-2024.pdf",
    "Weekly_Report-38-2024.pdf",
    "Weekly_Report-38-2025.pdf",
    "Weekly_Report-44-2024.pdf",
    "Weekly_Report-46-2024.pdf",
    "Weekly_Report-48-2025.pdf",
]

src_dir = Path("bulletins")
dst_dir = Path("retry")
dst_dir.mkdir(exist_ok=True)

copied = 0
missing = []

for filename in failed_files:
    src = src_dir / filename
    if src.exists():
        shutil.copy2(src, dst_dir / filename)
        copied += 1
    else:
        missing.append(filename)

print(f"Copied {copied} files to '{dst_dir}'.")

if missing:
    print("\nMissing files:")
    for f in missing:
        print(f" - {f}")