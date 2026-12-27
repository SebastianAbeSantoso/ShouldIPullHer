"""python jalankan.py [port] [--share]   opens the page with v19."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pullapp.ui import launch

if __name__ == "__main__":
    ports = [int(a) for a in sys.argv[1:] if a.isdigit()]
    launch(ports[0] if ports else 7860, "--share" in sys.argv)
