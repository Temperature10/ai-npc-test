"""Unpack 建模.zip into frontend-3d/public/assets/models/ with the names the client expects.

* scene/starsea_island_environment.glb + scene/<landmark_id>.glb are copied verbatim;
  scene/landmark_calibration.json is rewritten so every entry points at <id>.glb.
* characters/<id>.glb are the five Meshy rigs, renamed and re-encoded with 1024px WebP
  textures through @gltf-transform/cli (the raw rigs carry 4096px PNGs, ~40 MB each).

Usage: python scripts/build_assets.py [--force] [--no-compress]
       python scripts/build_assets.py --character-pack "Bangboo Waving Customer Action.zip"
The second form imports only the three additional rigs, without needing the original island archive.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = ROOT / "建模.zip"
RAW_DIR = ROOT / "_assets_raw"
MODELS_DIR = ROOT / "frontend-3d" / "public" / "assets" / "models"
GLTF_TRANSFORM = "@gltf-transform/cli@4.5.1"

CHARACTER_SOURCES = {
    "zhongli": "Meshy_AI_Zhongli_Chibi_Color_Rigged_20261210_animate.glb",
    "hutao": "Meshy_AI_Chibi_Hu_Tao_Rigged_20261210_animate.glb",
    "herta": "Meshy_AI_Chibi_Herta_Rigged_20261209_animate.glb",
    "nicole": "Meshy_AI_Chibi_Nicole_Rigged_20261210_animate.glb",
    "aventurine": "Meshy_AI_Chibi_Aventurine_Rigged_20261210_animate.glb",
}
ADDITIONAL_CHARACTERS = {
    "bangboo": "Bangboo Waving Customer Action.glb",
    "pompom": "Meshy_AI_Pom_Pom_Rigged_Model_20261210_animate.glb",
    "player": "Meshy_AI_Chibi_Caelus_Rig_20261211_animate.glb",
}
LANDMARK_IDS = ["agency", "fountain", "cafe", "shop", "workshop", "bench"]


def decode_name(info: zipfile.ZipInfo) -> str:
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("gbk")
    except UnicodeError:
        return info.filename


def extract_zip(force: bool) -> Path:
    base = RAW_DIR / "建模"
    if base.exists() and not force:
        return base
    with zipfile.ZipFile(ZIP_PATH) as archive:
        for info in archive.infolist():
            target = RAW_DIR / decode_name(info)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1 << 20)
    return base


def run_gltf_transform(*args: str) -> None:
    npx = "npx.cmd" if sys.platform == "win32" else "npx"
    subprocess.run([npx, "--yes", GLTF_TRANSFORM, *args], check=True, cwd=ROOT)


def encode_character(source: Path, target: Path, compress: bool) -> None:
    if not compress:
        shutil.copyfile(source, target)
        return
    resized = target.with_suffix(".resized.glb")
    run_gltf_transform("resize", str(source), str(resized), "--width", "1024", "--height", "1024")
    run_gltf_transform("webp", str(resized), str(target), "--quality", "86")
    resized.unlink()


def import_character_pack(path: Path, compress: bool) -> None:
    char_dst = MODELS_DIR / "characters"
    char_dst.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RAW_DIR) as tmp, zipfile.ZipFile(path) as archive:
        staging = Path(tmp)
        for character, member in ADDITIONAL_CHARACTERS.items():
            source = staging / member
            with archive.open(member) as src, source.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            encode_character(source, staging / f"{character}.glb", compress)
        for character in ADDITIONAL_CHARACTERS:
            name = f"{character}.glb"
            (staging / name).replace(char_dst / name)
    write_manifest(char_dst)


def write_manifest(char_dst: Path) -> None:
    available = sorted(path.stem for path in char_dst.glob("*.glb") if not path.name.endswith(".resized.glb"))
    (char_dst / "manifest.json").write_text(
        json.dumps({"characters": available}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"manifest: {available}")


def build(force: bool, compress: bool) -> None:
    base = extract_zip(force)
    scene_src = base / "场景拆分件"
    scene_dst = MODELS_DIR / "scene"
    char_dst = MODELS_DIR / "characters"
    scene_dst.mkdir(parents=True, exist_ok=True)
    char_dst.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(scene_src / "starsea_island_environment.glb", scene_dst / "starsea_island_environment.glb")
    for landmark_id in LANDMARK_IDS:
        shutil.copyfile(scene_src / f"{landmark_id}.glb", scene_dst / f"{landmark_id}.glb")

    calibration = json.loads((scene_src / "landmark_calibration.json").read_text(encoding="utf-8"))
    for landmark_id, entry in calibration["landmarks"].items():
        entry["file"] = f"{landmark_id}.glb"
    (scene_dst / "landmark_calibration.json").write_text(
        json.dumps(calibration, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for character_id, source_name in CHARACTER_SOURCES.items():
        source = base / source_name
        target = char_dst / f"{character_id}.glb"
        if target.exists() and not force:
            continue
        encode_character(source, target, compress)
    write_manifest(char_dst)

    for path in sorted(MODELS_DIR.rglob("*.glb")):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="re-extract and re-encode everything")
    parser.add_argument("--no-compress", action="store_true", help="copy raw character rigs without re-encoding")
    parser.add_argument("--character-pack", type=Path, help="import the Bangboo, Pom-Pom and Caelus archive only")
    options = parser.parse_args()
    if options.character_pack:
        import_character_pack(options.character_pack, compress=not options.no_compress)
    else:
        build(force=options.force, compress=not options.no_compress)
