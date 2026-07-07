from pathlib import Path

input_dir = Path("./bulletins")
output_dir = Path("./out/MD")
i =0

for doc in sorted(input_dir.iterdir()):
    if not doc.is_file():
        continue
    
    

    stem = doc.stem.replace("Weekly_Report", "Week")
    expected = output_dir / f"{stem}.md"
    

    if not expected.exists():
        i+=1
        print(doc)
        print(i)
        
