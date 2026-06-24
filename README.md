# PDF → SMILES Builder

Turn a scaffold + R-group table from a paper/SI page into a validated,
exportable SMILES set, with a clean Streamlit UI.

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit UI (upload/inspect PDF, edit scaffold + fragment tables, build, export) |
| `core.py` | PDF rendering/text extraction (PyMuPDF) + molecule assembly/validation (RDKit `molzip`) |
| `requirements.txt` | Python (pip) dependencies |
| `packages.txt` | Apt/system dependencies for Streamlit Cloud — `libxrender1` + `libxext6`, required by RDKit's `Chem.Draw` (2D rendering) module |

## Deploy on Streamlit Community Cloud

1. Push this folder to a GitHub repo (these 4 files at the repo root, or
   point Streamlit Cloud's "main file path" at wherever `app.py` lives).
2. On [share.streamlit.io](https://share.streamlit.io), **New app** →
   pick the repo/branch → main file path `app.py` → Deploy.
3. `requirements.txt` and `packages.txt` are picked up automatically by
   their exact filenames (`packages.txt`, **not** `package.txt`).
   **Note:** Streamlit Cloud's apt step does not strip `#` comments from
   `packages.txt` — every line must be a bare package name, nothing else.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## How it works

1. **Inspect PDF** — upload the page, render it, optionally cross-check
   against any extractable text layer.
2. **Build & Export** — describe the scaffold(s) as SMILES with dummy
   attachment atoms (`[*:1]`, `[*:2]`, `[*:3]`), list named R-group
   fragments once in a small library, then assemble compounds by
   pointing each row at a scaffold + fragment names (or raw SMILES).
   RDKit's `molzip` joins everything — no manual ring-closure-digit
   bookkeeping required, even for fused-ring R-groups.
3. Validated results display inline (formula, MW, structure grid) and
   export as `.smi` / `.csv`.

The scaffold-reading step is intentionally manual — there's no reliable
way to OCR a drawn bond structure into a SMILES, so a person looks at
the rendered page once per new scaffold and encodes it as SMILES.
