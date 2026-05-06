import yaml

path = "modules/catalogue/knowledge_base/documents/hs_codes/HS_2022_OVERVIEW_01.txt"
with open(path, "r", encoding="utf-8") as f:
    raw = f.read()

print("=== RAW FILE CONTENT ===")
print(raw)

parts = raw.split("---")
frontmatter = parts[1]

print("=== YAML PARSE TEST ===")
try:
    parsed = yaml.safe_load(frontmatter)
    vr = parsed.get("validation_rules", "MISSING")
    print("validation_rules:", vr)
    if isinstance(vr, list) and len(vr) > 0:
        first_rule = vr[0]
        print("severity:", first_rule.get("severity", "MISSING"))
        print("score_impact:", first_rule.get("score_impact", "MISSING"))
        print("message:", first_rule.get("message", "MISSING"))
    else:
        print("ERROR: validation_rules is not a valid list")
except yaml.YAMLError as e:
    print("YAML PARSE ERROR:", e)
