from pathlib import Path
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
manifest_path = Path(".codex-plugin/plugin.json")
manifest = json.loads((root / manifest_path).read_text(encoding="utf-8"))
icon_paths = {Path(manifest["interface"][key]) for key in ("logo", "composerIcon")}
skill = root / "skills/lore2art"
files = {
    Path("LICENSE"),
    Path("启动Lore2Art.bat"),
    Path("停止Lore2Art.bat"),
    Path("scripts/stop-lore2art.ps1"),
    manifest_path,
    *icon_paths,
}
for directory in ("references", "scripts"):
    files.update(
        path.relative_to(root)
        for path in (skill / directory).rglob("*")
        if path.is_file()
        and not any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(skill).parts)
        and path.suffix != ".pyc"
    )
files.update(Path("skills/lore2art") / name for name in ("SKILL.md", "LOCAL-START.md", "start-ui.py"))

dist = root / "dist"
dist.mkdir(exist_ok=True)
version = manifest["version"]
examples = Path("skills/lore2art/scripts/examples")
example_files = {path for path in files if path.is_relative_to(examples)}

for suffix, members in (("", files), ("-pure", files - example_files)):
    output = dist / f"lore2art-plugin-v{version}{suffix}.zip"
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(members):
            archive.write(root / path, f"lore2art/{path.as_posix()}")
    print(output)

output = dist / f"lore2art-examples-v{version}.zip"
with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
    for folder in sorted({path.relative_to(examples).parts[0] for path in example_files}):
        base = examples / folder
        data = io.BytesIO()
        with ZipFile(data, "w") as pack:
            for path in sorted(path for path in example_files if path.is_relative_to(base)):
                pack.writestr(ZipInfo(path.relative_to(base).as_posix()), (root / path).read_bytes())
        archive.writestr(f"{folder}.zip", data.getvalue())
print(output)
