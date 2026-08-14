"""
Restore emoji icons to file upload destination entries and suggestion items.
Uses a comprehensive mapping from id/label context to the correct emoji.
"""
import re, ast, pathlib

TARGET = pathlib.Path(r"C:\Users\6069991\OneDrive - Thomson Reuters Incorporated\Documents\Claude\tax-assistant\backend\main.py")
text = TARGET.read_text(encoding="utf-8")

# First, show what we're working with
lines = text.split("\n")
empty_icons = []
for i, ln in enumerate(lines):
    if '"icon": ""' in ln:
        id_m = re.search(r'"id":\s*"([^"]+)"', ln)
        label_m = re.search(r'"label":\s*"([^"]+)"', ln)
        empty_icons.append((i+1, id_m.group(1) if id_m else "", label_m.group(1)[:50] if label_m else ""))

print(f"Found {len(empty_icons)} empty icon fields:")
for lineno, id_, label in empty_icons:
    print(f"  Line {lineno}: id={id_!r}  label={label!r}")

# Icon mapping: id → emoji
ICON_BY_ID = {
    # File upload destinations
    "oct_ei_analyse":  "🔍",
    "oct_ei":          "📊",
    "oct_ei_analyse":  "🔍",
    "oct":             "📊",
    "osr":             "📋",
    "otp":             "💰",
    "datahub":         "🗄",
    "oct_fa_analyse":  "🔍",
    "oct_fa":          "📊",
    "oct_fa_disp":     "📊",
    "oct_lr_analyse":  "🔍",
    "oct_lr":          "📊",
    "oct_rdec":        "📊",
    "oct_car":         "📊",
    "oct_gr":          "📊",
    "oct_prov_analyse":"🔍",
    "oct_prov":        "📊",
    "osr_journal":     "📋",
    # Suggestion items (matched by label keyword)
}

# Label-based mapping for suggestion items that have no id
ICON_BY_LABEL_KEYWORD = {
    "analyse":          "🔍",
    "classify":         "🔍",
    "check what":       "📋",
    "e&i analysis":     "📊",
    "computation":      "🔍",
    "ct return":        "📋",
    "file ct":          "📋",
    "reconcile":        "⚖️",
    "financial period": "📅",
    "journals":         "📋",
    "year on year":     "📈",
    "compare":          "📈",
    "reporting entit":  "🏢",
    "overdue":          "⚠️",
    "deadlines":        "📅",
    "due dates":        "📅",
    "upcoming":         "📅",
    "provision dataset":"💰",
    "etr":              "📊",
    "deferred tax":     "📊",
    "health check":     "✅",
    "compliance":       "✅",
    "morning briefing": "🌅",
    "briefing":         "🌅",
    "set up":           "⚙️",
    "import":           "📥",
    "store":            "🗄",
    "analyse & class":  "🔍",
}

def get_icon(id_val, label_val):
    # Try exact id match first
    if id_val in ICON_BY_ID:
        return ICON_BY_ID[id_val]
    # Try label keyword match
    label_lower = label_val.lower()
    for keyword, icon in ICON_BY_LABEL_KEYWORD.items():
        if keyword in label_lower:
            return icon
    return "📋"  # default

# Apply the icons
fixed = 0
new_lines = lines[:]
for i, line in enumerate(lines):
    if '"icon": ""' not in line:
        continue
    id_m = re.search(r'"id":\s*"([^"]+)"', line)
    label_m = re.search(r'"label":\s*"([^"]+)"', line)
    id_val = id_m.group(1) if id_m else ""
    label_val = label_m.group(1) if label_m else ""
    icon = get_icon(id_val, label_val)
    new_line = line.replace('"icon": ""', f'"icon": "{icon}"', 1)
    if new_line != line:
        new_lines[i] = new_line
        fixed += 1
        print(f"  Line {i+1}: {id_val!r} / {label_val[:40]!r}  → {icon}")

text_out = "\n".join(new_lines)
TARGET.write_text(text_out, encoding="utf-8")
print(f"\nRestored {fixed} icons. Written.")

# Syntax check
try:
    ast.parse(text_out)
    print("✓ Syntax OK")
except SyntaxError as e:
    print(f"✗ Syntax error: {e}")
