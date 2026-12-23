"""Import the competition ZIP without extracting arbitrary paths."""
import argparse,zipfile,shutil
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("zipfile",type=Path)
p.add_argument("--output",type=Path,default=Path("data/official"))
a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(a.zipfile) as z:
    for item in z.infolist():
        name=Path(item.filename).name
        if item.is_dir() or not name or name.startswith(".") or Path(name).suffix.lower() not in {".json",".csv",".md",".txt"}:continue
        if item.file_size>30_000_000:raise ValueError(f"File too large: {name}")
        path=a.output/name
        if path.exists():raise ValueError(f"Duplicate or existing file: {name}")
        with z.open(item) as source,path.open("wb") as target:shutil.copyfileobj(source,target)
        print("Imported",path)
from catalog import SOURCE,RESTAURANTS,DISHES
print(SOURCE,len(RESTAURANTS),len(DISHES))
if SOURCE!="official-import":raise SystemExit("Import could not find restaurants and dishes.")
