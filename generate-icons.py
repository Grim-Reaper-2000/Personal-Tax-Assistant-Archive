"""
Generate Agent Josh extension icons (16, 48, 128px PNGs) from the 256px PNG source.
Requires Pillow (already installed in the backend venv).
"""
from PIL import Image
import os

BASE   = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(BASE, "board taxpack design", "Agent Josh Logo Pack", "agent-josh-256.png")
ICONS  = os.path.join(BASE, "extension", "icons")

os.makedirs(ICONS, exist_ok=True)

src = Image.open(SOURCE).convert("RGBA")
print(f"Source: {SOURCE}  ({src.width}×{src.height})")

for size in [16, 48, 128]:
    out_path = os.path.join(ICONS, f"icon{size}.png")
    resized = src.resize((size, size), Image.LANCZOS)
    resized.save(out_path, "PNG")
    print(f"  Written: icon{size}.png  ({size}×{size}px)")

print("\nDone. Reload the extension in chrome://extensions to see the new logo.")
