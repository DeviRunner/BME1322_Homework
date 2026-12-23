"""Fetch just the published T1 used as the first example, verified against the archive and a fixed SHA."""
from concurrent.futures import ThreadPoolExecutor
from . import HERE
from .fetch_chu import get_member,directory
from .extension_fetch import files
from geometry import read_json
from fetch_data import digest
def run():
    path=files("chu-12","predict")[0]
    expected=read_json(HERE/"public_inputs.json")["sha256"]["chu/"+path.name]
    if not path.exists():
        rows=[m for m in directory("7T") if m.filename.endswith("/"+path.name)]
        if len(rows)!=1:raise ValueError("Check Figshare+ 7T version")
        with ThreadPoolExecutor(max_workers=4) as pool:
            get_member("7T",rows[0],path.name,pool)
    if digest(path)!=expected:raise ValueError("Input failed SHA-256 integrity check")
    print("Verified",path.name)
if __name__=="__main__":run()
