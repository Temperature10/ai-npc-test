"""Optional local BGE encoder. Only scripts.harbor.setup_embedding accesses the network."""
from __future__ import annotations

import hashlib
import logging
from functools import cache
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[2] / ".venv" / "harbor-embedding"
REVISION = "75c43b069aac4d136ba6bc1122f995fedcfd2781"
FILES = {
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    "onnx/model_int8.onnx": "b9837c19ce154ff0726d398ee77abbc03a7faf0476c6f93016c84e531be7ebb5",
}
_load_lock = Lock()
_log = logging.getLogger(__name__)


def verified(path: Path, digest: str) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest


class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(MODEL_DIR / "onnx/model_int8.onnx"), sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.available = True

    def encode(self, texts: list[str]) -> np.ndarray | None:
        """One normalized CLS vector per row, or None to use lexical retrieval."""
        if not self.available:
            return None
        try:
            import numpy as np

            result = np.empty((len(texts), 512), dtype=np.float32)
            # INT8 activations use dynamic scales. Run rows separately so a cached
            # vector is independent of other queries and the order of cache misses.
            for row, text in enumerate(texts):
                tokens = self.tokenizer.encode(text)
                inputs = {
                    "input_ids": np.asarray([tokens.ids], dtype=np.int64),
                    "attention_mask": np.asarray([tokens.attention_mask], dtype=np.int64),
                    "token_type_ids": np.asarray([tokens.type_ids], dtype=np.int64),
                }
                hidden = self.session.run(["last_hidden_state"], inputs)[0]
                result[row] = hidden[0, 0]
            norms = np.linalg.norm(result, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or (norms == 0).any():
                raise ValueError("Invalid BGE output")
            return result / norms
        except Exception as exc:
            # A failed native runtime must not take down a conversation or log its text.
            self.available = False
            _log.warning("BGE disabled after inference error (%s)", type(exc).__name__)
            return None


@cache
def _load() -> Encoder | None:
    try:
        if all(verified(MODEL_DIR / name, digest) for name, digest in FILES.items()):
            return Encoder()
    except Exception as exc:
        _log.warning("BGE unavailable (%s)", type(exc).__name__)
    return None


def get_encoder() -> Encoder | None:
    """Load once per server process, caching both success and unavailability."""
    with _load_lock:
        encoder = _load()
    return encoder if encoder and encoder.available else None
