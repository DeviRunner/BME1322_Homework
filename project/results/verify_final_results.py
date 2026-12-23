"""Convenience entry point. The implementation lives with the source code."""
from pathlib import Path
from runpy import run_path


if __name__ == "__main__":
    run_path(str(Path(__file__).resolve().parents[1] / "src" / "verify_final_results.py"),
             run_name="__main__")
