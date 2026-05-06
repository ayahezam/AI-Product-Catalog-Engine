import sys
import os
import traceback

print("Starting debug script")
try:
    print("Importing main...")
    import main
    print("Imported main successfully!")
except Exception as e:
    print(f"Error importing main: {e}")
    traceback.print_exc()

print("Finished debug script")
