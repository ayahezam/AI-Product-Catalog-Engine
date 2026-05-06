import sys
import traceback

with open("backend_error.log", "w") as f:
    f.write("Starting test...\n")
    try:
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).parent / "modules" / "catalogue"))
        import main
        f.write("Imported main successfully!\n")
    except Exception as e:
        f.write("ERROR IMPORTING MAIN:\n")
        f.write(traceback.format_exc())
