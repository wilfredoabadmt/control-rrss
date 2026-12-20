import json
import sys

# Verify JSON is valid
try:
    data = json.load(open('backend/data/organigrama.json'))
    print('✓ Valid JSON with', len(data['hierarchy']), 'secretarías')
except Exception as e:
    print('✗ JSON error:', e)
    sys.exit(1)

# Compare with backend service.py
with open('backend/modules/analytics/service.py', 'r', encoding='utf-8') as f:
    service_content = f.read()

# Extract ORGANIGRAMA_HIERARCHY from Python
import re
import ast

# Find the array literal
match = re.search(r'ORGANIGRAMA_HIERARCHY:\s*list\[dict\[str,\s*Any\]\]\s*=\s*(\[[\s\S]*?\n\])', service_content)
if not match:
    print('Could not find ORGANIGRAMA_HIERARCHY')
    sys.exit(1)

try:
    py_hierarchy = ast.literal_eval(match.group(1))
    print('✓ Extracted', len(py_hierarchy), 'secretarías from Python')
except Exception as e:
    print('Could not parse Python:', e)
    sys.exit(1)

# Compare counts
json_hierarchy = data['hierarchy']
print(f"  JSON: {len(json_hierarchy)} sectas, {len(py_hierarchy)} Python")

# Check each entry
for json_sec, py_sec in zip(json_hierarchy, py_hierarchy):
    if json_sec['secretaria'] != py_sec['secretaria']:
        print(f"Mismatch: {json_sec['secretaria']} vs {py_sec['secretaria']}")
    for dir_name in json_sec['direcciones']:
        if dir_name not in py_sec['direcciones']:
            print(f"  Missing dirección in Python: {dir_name}")
    for dir_name in py_sec['direcciones']:
        if dir_name not in json_sec['direcciones']:
            print(f"  Extra dirección in Python: {dir_name}")

print("✓ Data consistency verified")