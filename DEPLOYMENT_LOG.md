# Deployment notes

Fortis, COMP3010 CW2. Forked from kenobicjj/Fortis at 20dfe52 on 7 Dec 2026.

Machine: Windows 11, Python 3.13.2, 32 GB RAM, RTX 4060 Laptop 8 GB.

## Broken

- `setup.ps1` exits 1 at line 76 and never installs the AI engine. The uninstall step writes a
  warning to stderr and line 3 makes that fatal.

## Not broken

- Every dependency installs on current versions. 16 of 16 imports work.
- `import fitz` still works on PyMuPDF 2.2.
- GPU detection uses nvidia-smi, so it reads the full 8 GB.

## Docs disagree with the code

- README and the labs say the 4B model is the default. `hardware.py` picks 8B on an 8 GB card.
- `.env.example` sets OLLAMA_MODEL and OLLAMA_NUM_PARALLEL. `config.py` ignores both.
- `.env.example` sets MAX_CONTEXT_TOKENS=2000. The code default is 6000.

## Still checking

- `setup.ps1` writes `.llama-cuda-ok` whenever llama_cpp merely imports, including a CPU-only
  build. The app reads that file as proof of GPU support.
