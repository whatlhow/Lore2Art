from pathlib import Path
import json
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
manifest_path = Path(".codex-plugin/plugin.json")
manifest = json.loads((root / manifest_path).read_text(encoding="utf-8"))
icon_paths = {Path(manifest["interface"][key]) for key in ("logo", "composerIcon")}
skill = root / "skills/lore2art"
files = {manifest_path, *icon_paths}
for directory in ("references", "scripts"):
    files.update(
        path.relative_to(root)
        for path in (skill / directory).rglob("*")
        if path.is_file()
        and not any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(skill).parts)
        and path.suffix != ".pyc"
    )
files.update(Path("skills/lore2art") / name for name in ("SKILL.md", "LOCAL-START.md", "start-ui.py"))

output = root / "dist" / f"lore2art-plugin-v{manifest['version']}.zip"
output.parent.mkdir(exist_ok=True)
with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
    for path in sorted(files):
        archive.write(root / path, f"lore2art/{path.as_posix()}")
print(output)
