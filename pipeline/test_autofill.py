"""
Simple test script to check if autofill_missing_fields works correctly
"""
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv(Path(__file__).parent / ".env", override=True)

from modules.ai_structurer import autofill_missing_fields, _collect_missing_fields
from modules.merger import _EMPTY_OUTPUT

# Create a test validated result with some missing fields
test_validated = _EMPTY_OUTPUT.copy()
test_validated["general_info"]["product_name"] = "Test Product"
test_validated["general_info"]["brand"] = "Test Brand"
# Leave other fields empty

print("=" * 60)
print("TEST: Detecting missing fields")
print("=" * 60)

missing = _collect_missing_fields(test_validated)
print(f"Missing fields detected: {missing}")
print(f"Number of missing fields: {len(missing)}")

print("\n" + "=" * 60)
print("TEST: autofill_missing_fields (without images)")
print("=" * 60)

suggestions = autofill_missing_fields(test_validated, image_bytes_list=None)
print(f"Autofill suggestions: {suggestions}")
print(f"Number of suggestions: {len(suggestions)}")

print("\n" + "=" * 60)
print("TEST COMPLETE")
print("=" * 60)
