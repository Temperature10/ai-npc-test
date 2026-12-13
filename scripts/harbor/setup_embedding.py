"""Download pinned Xenova/bge-small-zh-v1.5 assets once, then verify local inference."""
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from backend.harbor.embedding import FILES, MODEL_DIR, REVISION, get_encoder, verified


def main():
    for name, digest in FILES.items():
        target = MODEL_DIR / name
        if verified(target, digest):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/{REVISION}/{name}"
        with TemporaryDirectory(dir=MODEL_DIR) as temp:
            download = Path(temp) / target.name
            print(f"Downloading {name} ...", flush=True)
            with urlopen(url, timeout=60) as source, download.open("wb") as output:
                copyfileobj(source, output)
            if not verified(download, digest):
                raise SystemExit(f"SHA-256 mismatch for {name}")
            download.replace(target)

    encoder = get_encoder()
    if encoder is None or encoder.encode(["风帆港"]) is None:
        raise SystemExit("BGE unavailable. Install requirements-embedding.txt and retry.")
    print(f"BGE ready ({REVISION}). Restart the harbor server to enable it.")


if __name__ == "__main__":
    main()
