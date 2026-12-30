# Deployment notes

Fortis, COMP3010 CW2. Forked from kenobicjj/Fortis at 20dfe52 on 7 Dec 2026.

Machine: Windows 11, Python 3.13.2, 32 GB RAM, RTX 4060 Laptop 8 GB.

## Broken

- `setup.ps1` exits 1 at line 76 and never installs the AI engine. The uninstall step writes a
  warning to stderr and line 3 makes that fatal.

**2. The test suite passes only because of cross-test pollution.** 20 Dec.

`conftest.py` redirects the database, Chroma, uploads and reports to a temp directory, but not the
models directory. So `model_manager.set_selection()` writes `active_model.json` into the real
`%APPDATA%\Fortis\models`. `monkeypatch` undoes patched functions, not files on disk, so the
selection survives the test that made it.

Measured on unmodified upstream code:

    pytest desktop/tests/test_chat_report_export.py                        ->  7 failed, 6 passed
    pytest desktop/tests/test_tiers_roles.py test_chat_report_export.py    ->  44 passed

The report tests only pass when a different test file runs first and leaves a model selected. Run on
their own they fail the stub-mode placeholder gate. The suite's green result was not trustworthy, and
`setup.ps1` gates deployment on that result.

It also means running the tests changes the developer's own Fortis install.

Fix: set `FORTIS_MODELS_DIR` to the temp dir in conftest, and give the ten affected tests an explicit
`selected_model` fixture instead of relying on leftovers. After the fix the report tests pass alone
(13 passed), the full suite still passes (239), and nothing is written to the real data directory.

**3. Model size is picked from VRAM without checking the GPU is usable.** `suggest_tiers()` in
`engine/hardware.py` branches on `vram_gb` and never calls `can_use_cuda()`. On this laptop that
recommends the 8B model to a machine running every token on the CPU. Fix: `Hardware` gains a
`gpu_usable` field, `detect()` fills it in, and `suggest_tiers()` treats VRAM as zero when the
engine cannot reach the GPU. (First written as `cuda_usable`; renamed under finding 5, which showed
the question is not CUDA-specific.)

**4. The CUDA marker is written whenever llama_cpp merely imports.** Including a CPU-only build, and
including an already-installed build on a second run. The app reads `.llama-cuda-ok` as proof of GPU
support. Fix: ask the build itself with `llama_supports_gpu_offload()` and write the marker from that
answer, removing it when the answer is no.

**5. The whole GPU path is gated on CUDA, and the CUDA wheel cannot install here.** 21 Dec.

The installer only tries the CUDA wheel. It downloads 593 MB, then `llama.dll` fails to load because
cudart and cublas are missing: the driver is installed, the CUDA toolkit is not. `torch` in this venv
is `2.15.0+cpu`, so it ships no CUDA DLLs either, and no `nvidia-*` runtime packages are present.
So the engine falls back to CPU on a machine with a working 8 GB card.

The cu124 index has no cp313 wheel: its version-tagged Windows wheels stop at cp312. It does carry
`py3-none-win_amd64` wheels for 0.3.22 to 0.3.37, which do install on 3.13, so the installer's
unpinned call resolves to 0.3.37. That one needs AVX-512, which this CPU lacks, so even with the CUDA
runtime present it would fail. Two separate walls behind one error message.

Underneath that is a design problem rather than a packaging one. `can_use_cuda()` is
`_vram_gb() > 0 and cuda_marker_exists()`, and `llama_engine._auto_gpu_layers()` returns 0 when it is
false. That conflates two different questions: whether torch can use CUDA, and whether the llama.cpp
build can offload to any GPU. A Vulkan or ROCm build offloads fine and writes no CUDA marker, so the
marker answers a narrower question than the caller is asking. It is also why Fortis ignores AMD cards.

Fix: a separate `can_offload_llm()` that asks `llama_cpp.llama_supports_gpu_offload()` directly, used
by `_auto_gpu_layers()` and by the tier sizing. `can_use_cuda()` stays as it was for the torch
consumers in `embeddings.py` and `rerank.py`, which really do need CUDA. The installer now tries the
Vulkan wheel first, pinned to 0.3.31 because 0.3.32 and later need AVX-512 that this CPU lacks.

Measured on this machine, 8B model, Q3_K_M:

    before   n_gpu_layers=0     all CPU
    after    n_gpu_layers=999   95% GPU utilisation, 5,195 MiB of 8,188 MiB VRAM
    warm generation            2.2 s

Answer quality moved with it. Asked what an MZ header means, the 2B model said a Word document, then
a Macintosh signature. The 8B model says DOS header, DOS executable or Windows PE. The first is
wrong in a way that matters for the dataset, which asks that exact question.

## Not broken

- Every dependency installs on current versions. 16 of 16 imports work.
- `import fitz` still works on PyMuPDF 2.2.
- GPU detection uses nvidia-smi, so it reads the full 8 GB.

## Docs disagree with the code

- README and the labs say the 4B model is the default. `hardware.py` picks 8B on an 8 GB card.
- `.env.example` sets OLLAMA_MODEL and OLLAMA_NUM_PARALLEL. `config.py` ignores both.
- `.env.example` sets MAX_CONTEXT_TOKENS=2000. The code default is 6000.

## Measured: Q3 against Q4 on the 8B model

The 8B tier downloads Q3_K_M (3.74 GB) and is labelled "RTX 4050-class". This card has 8 GB, so
Q4_K_M (4.58 GB) also fits. Both were run against the 10-question Pushdo set, same corpus, same
questions, only the weights changed.

    quant     key-fact recall   citation precision   fabricated IDs   generation
    Q3_K_M          85%               100%                none           12.1 s
    Q4_K_M          90%                94%           A.16.1 A.12.1 A.13.1  14.8 s

Q4 reproduces more of the case facts and cites standards more loosely. All three of its fabricated
controls are ISO 27001:2013 numbering; the shipped corpus is the 2022 Annex A, which runs A.5.1 to
A.8.34 and has no A.12, A.13 or A.16. It mixed those with two genuine 2022 controls in one answer,
formatted identically.

So the bigger-is-better assumption does not hold here, and the tier table's single quantisation per
model is not obviously wrong. Left on Q3 for now. This is the measurement the citation guard was
built from.

Caveat: these are single runs. Citation recall measured 100% on an earlier run and 67% on both of
these, same model and questions, so the spread is real and the numbers should be repeated.

## CI

GitHub Actions runs the suite on every push (`.github/workflows/tests.yml`), on Windows and Python
3.13 to match the pins in `requirements.txt`.

Two things that look like the obvious setup and are not:

- Setting `FORTIS_LLM_BACKEND=stub`, which is how the README suggests running without a model, turns
  on the placeholder-report gate in `core/report_intent.py`. Ten report tests then get 409 instead of
  the status they assert. The variable has to be left unset.
- Installing llama-cpp-python is not needed. `conftest.py` selects a dummy model file and the chat
  call is patched per test, so no weights ever load. Checked by running the suite with the
  `llama_cpp` import blocked: 258 passed either way.

## Still checking

- The tier table advertised 2.7 GB for the 2B model; the file is 1.19 GB. Sizes corrected, but
  nothing checks them against the repos, so they can drift again.
- Vulkan sees the Intel iGPU as device 0 and the 4060 as device 1. llama.cpp picked the 4060 here,
  but nothing in Fortis chooses deliberately.
