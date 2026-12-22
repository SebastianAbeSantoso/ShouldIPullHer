import hashlib
import os
import subprocess
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import requests
from tqdm.auto import tqdm

from app.llm import ChatClient

from .activity import emit, listener

work = Path("/content/shouldipullher")
servers = {}
server = work / "cuda-12.8/llama-b13504/llama-server"
release = "https://github.com/ggml-org/llama.cpp/releases/download/b13504/"
_downloads = ThreadPoolExecutor(max_workers=1)
_lock = Lock()
_job = None
_progress = "Waiting to prepare Gemma and Qwen"


def preparation_status():
    job = _job
    if job is None or not job.done():
        return _progress
    if job.exception():
        return f"Local preparation failed ({type(job.exception()).__name__}). Check the GPU and retry Prepare models."
    return "Gemma and Qwen verified. Models load on demand."


def start_preparation(retry=False):
    global _job

    def update(stage, message, *location):
        global _progress
        _progress = message

    def prepare():
        token = listener.set(update)
        try:
            return prepare_models()
        finally:
            listener.reset(token)

    with _lock:
        if _job is None or (retry and _job.done() and _job.exception()):
            update("Models", "Preparing Gemma and Qwen")
            _job = _downloads.submit(prepare)
        return _job


def stop_models():
    for proc in servers.values():
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    servers.clear()


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(name, url, checksum):
    emit("Models", f"Verifying {name}")
    target = work / name
    if target.exists() and sha256(target) == checksum:
        return target
    part = target.with_suffix(".part")
    with requests.get(url, stream=True, timeout=(30, 180)) as response:
        response.raise_for_status()
        size = int(response.headers.get("Content-Length", 0)) or None
        with part.open("wb") as f, tqdm(desc=name, total=size, unit="B", unit_scale=True) as bar:
            for block in response.iter_content(4 * 1024**2):
                bar.update(f.write(block))
                if bar.n == len(block) or bar.n // (128*1024**2) != (bar.n-len(block)) // (128*1024**2):
                    emit("Models", f"Downloading {name} ({bar.n/1024**2:.0f} MiB)")
    if sha256(part) != checksum:
        raise RuntimeError(f"Checksum mismatch for {name}. Retry the download.")
    part.replace(target)
    return target


def unpack(prefix, checksum):
    name = prefix + "llama-b13504-bin-ubuntu-cuda-12.8-x64.tar.gz"
    archive = fetch(name, release + name, checksum)
    with tarfile.open(archive) as files:
        files.extractall(work / "cuda-12.8", filter="data")
    server.chmod(0o755)


def gpu_ready():
    dirs = {str(p.parent) for p in (work / "cuda-12.8").rglob("*.so*")}
    dirs.update(filter(None, os.environ.get("LD_LIBRARY_PATH", "").split(":")))
    os.environ["LD_LIBRARY_PATH"] = ":".join(sorted(dirs))
    result = subprocess.run(
        [server, "--list-devices"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    print(result.stdout)
    return result.returncode == 0 and "CUDA0:" in result.stdout


def download(name, repo, revision, checksum):
    return fetch(name, f"https://huggingface.co/{repo}/resolve/{revision}/{name}", checksum)


def prepare_models():
    stop_models()
    work.mkdir(parents=True, exist_ok=True)
    if not server.exists():
        unpack("", "a44294dfa9f892180422f3c79809edf807c01fc5aaab0d0aa076420c74251273")
    if not gpu_ready():
        unpack("cudart-", "86ce5fa1c91863c29ff8f165cd4e039cc44c0921e788356e0083c4b46272cea6")
        if not gpu_ready():
            raise RuntimeError("CUDA unavailable. Select a GPU runtime.")
    generator_path = download(
        "Qwen3.5-9B-Q8_0.gguf",
        "unsloth/Qwen3.5-9B-GGUF",
        "3885219b6810b007914f3a7950a8d1b469d598a5",
        "809626574d0cb43d4becfa56169980da2bb448f2299270f7be443cb89d0a6ae4",
    )
    planner_path = download(
        "gemma-4-E4B-it-Q4_K_M.gguf",
        "unsloth/gemma-4-E4B-it-GGUF",
        "bfc15c382204943c3a8fff0c750b94ae2364d7a3",
        "85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87",
    )

    return planner_path, generator_path


def start_model(weights, port):
    name = weights.stem
    emit("Models", f"Starting {name} on the GPU")
    address = f"http://127.0.0.1:{port}"
    log = work / f"{name}.log"
    print("Loading", name, flush=True)

    with log.open("w") as f:
        proc = subprocess.Popen(
            [
                str(server),
                "-m",
                str(weights),
                "--alias",
                name,
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "-ngl",
                "99",
                "-np",
                "1",
                "-c",
                "8192",
                "--jinja",
                "--reasoning",
                "off",
            ],
            stdout=f,
            stderr=subprocess.STDOUT,
        )
    servers[name] = proc
    for _ in range(180):
        if proc.poll() is not None:
            break
        try:
            if requests.get(address + "/health", timeout=2).ok:
                models = requests.get(address + "/v1/models", timeout=3).json()["data"]
                if any(m["id"] == name for m in models) and proc.poll() is None:
                    return ChatClient(address + "/v1", name)
        except requests.RequestException:
            pass
        time.sleep(1)
    stop_models()
    raise RuntimeError(log.read_text(errors="replace")[-1800:])


class LocalClient:
    def __init__(self, path, port):
        self.path, self.port, self.model = path, port, path.stem

    def complete(self, *args, **kwargs):
        if (
            not hasattr(self, "client")
            or self.model not in servers
            or servers[self.model].poll() is not None
        ):
            stop_models()
            self.client = start_model(self.path, self.port)
        return self.client.complete(*args, **kwargs)
