from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import requests

from .ingest import ROOT

MODEL = "Xenova/all-MiniLM-L6-v2"
REVISION = "751bff37182d3f1213fa05d7196b954e230abad9"
DIM = 384
LIMIT = 256
ASSETS = {
    "onnx/model_quantized.onnx": "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    "tokenizer.json": "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
}


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def asset(name, offline):
    path = ROOT / "models" / Path(name).name
    if path.is_file():
        if digest(path) != ASSETS[name]:
            raise ValueError(f"Checksum model tidak cocok: {path}")
        return path
    if offline:
        raise FileNotFoundError(f"Model belum tersedia: {path}. Jalankan build tanpa --offline.")
    path.parent.mkdir(exist_ok=True)
    url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
    with TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / path.name
        with requests.get(url, stream=True, timeout=120) as response:
            response.raise_for_status()
            with temp.open("wb") as stream:
                for block in response.iter_content(1024**2):
                    stream.write(block)
        if digest(temp) != ASSETS[name]:
            raise ValueError(f"Unduhan {name} tidak sesuai dengan versi model")
        temp.replace(path)
    return path


class MiniLM:
    def __init__(self, offline=False):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        if offline:
            ort.disable_telemetry_events()
        self.tokenizer = Tokenizer.from_file(str(asset("tokenizer.json", offline)))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.model = ort.InferenceSession(
            str(asset("onnx/model_quantized.onnx", offline)),
            options, providers=["CPUExecutionProvider"],
        )

    def encode(self, texts, batch_size=16):
        vectors = []
        for start in range(0, len(texts), batch_size):
            batch = self.tokenizer.encode_batch(texts[start:start + batch_size])
            width = max(len(item.ids) for item in batch)
            if width > LIMIT:
                raise ValueError(f"Teks melebihi batas MiniLM ({LIMIT} token)")
            ids = np.zeros((len(batch), width), dtype=np.int64)
            mask = np.zeros_like(ids)
            for i, item in enumerate(batch):
                ids[i, :len(item.ids)] = item.ids
                mask[i, :len(item.ids)] = 1
            hidden = self.model.run(None, {
                "input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids),
            })[0]
            pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            norms = np.linalg.norm(pooled, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or (norms == 0).any():
                raise ValueError("Vektor MiniLM tidak valid")
            vectors.append(pooled / norms)
        return np.ascontiguousarray(np.vstack(vectors), dtype=np.float32)
