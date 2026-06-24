"""
core.py
-------
Backend logic for the PDF -> SMILES builder.

Two independent jobs live here:

1. PDF utilities (render a page to an image, pull out its text layer)
   using PyMuPDF -- a pure-wheel dependency, so no apt packages are
   needed on Streamlit Cloud.

2. Molecule assembly: take a "scaffold" SMILES containing dummy
   attachment atoms ([*:1], [*:2], [*:3], ...) and "fragment" SMILES
   (written attachment-atom-first, e.g. para-hydroxyphenyl = "c1ccc(O)cc1")
   and zip them together into a validated molecule with RDKit's
   `molzip`. This sidesteps all manual SMILES ring-closure bookkeeping
   (no clashing digits, no %nn tricks) regardless of how complex the
   fragments are (fused ring systems, heterocycles, etc.).
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Optional

import fitz  # PyMuPDF
import pandas as pd
from PIL import Image
from rdkit import Chem
from rdkit.Chem import Draw, Descriptors, rdMolDescriptors

# --------------------------------------------------------------------------
# PDF utilities
# --------------------------------------------------------------------------


def get_pdf_page_count(pdf_bytes: bytes) -> int:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return doc.page_count


def render_pdf_page(pdf_bytes: bytes, page_num: int, dpi: int = 200) -> Image.Image:
    """page_num is 1-indexed."""
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        page = doc[page_num - 1]
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        return Image.open(io.BytesIO(pix.tobytes("png")))


def extract_pdf_text(pdf_bytes: bytes, page_num: int) -> str:
    """page_num is 1-indexed. Returns '' if no extractable text layer."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        page = doc[page_num - 1]
        return page.get_text("text").strip()


# --------------------------------------------------------------------------
# Fragment resolution
# --------------------------------------------------------------------------


def resolve_fragment(value: Optional[str], library: dict[str, str]) -> Optional[str]:
    """Look a value up in the fragment library by name; otherwise treat it
    as a literal attachment-first SMILES. Blank/None -> None (slot unused)."""
    if value is None:
        return None
    value = str(value).strip()
    if not value:
        return None
    return library.get(value, value)


# --------------------------------------------------------------------------
# Molecule assembly via RDKit molzip
# --------------------------------------------------------------------------


@dataclass
class BuildResult:
    compound_id: str
    smiles: Optional[str] = None
    formula: Optional[str] = None
    mw: Optional[float] = None
    mol: object = None
    status: str = "OK"
    error: str = ""


def build_molecule(scaffold_smiles: str, slot_fragments: dict[int, str]):
    """
    scaffold_smiles: SMILES with dummy attachment atoms, e.g.
        "Cc1nc([*:1])[nH]c1[*:2]"
    slot_fragments: {1: "c1ccccc1", 2: "c1cc(OC)c(O)c(OC)c1", ...}
        Each value is an attachment-first SMILES fragment (no [*:n] needed
        -- it is added automatically for the matching slot number).

    Returns (mol, error_message). mol is None on failure.
    """
    core = Chem.MolFromSmiles(scaffold_smiles)
    if core is None:
        return None, f"Could not parse scaffold SMILES: {scaffold_smiles!r}"

    combined = core
    for slot, frag_smiles in slot_fragments.items():
        if frag_smiles is None:
            continue
        tagged = f"[*:{slot}]{frag_smiles}"
        frag_mol = Chem.MolFromSmiles(tagged)
        if frag_mol is None:
            return None, f"Could not parse fragment for [*:{slot}]: {frag_smiles!r}"
        combined = Chem.CombineMols(combined, frag_mol)

    try:
        zipped = Chem.molzip(combined)
        Chem.SanitizeMol(zipped)
    except Exception as exc:  # noqa: BLE001 - surface any RDKit error to the UI
        return None, f"molzip/sanitize failed: {exc}"

    # If any [*:n] dummy atoms remain unconsumed, the scaffold referenced a
    # slot that wasn't supplied (or vice versa) -- catch that early.
    remaining = sum(1 for a in zipped.GetAtoms() if a.GetSymbol() == "*")
    if remaining:
        return None, (
            f"{remaining} unfilled attachment point(s) remain "
            "-- check that every [*:n] in the scaffold has a matching slot."
        )

    return zipped, ""


def describe_mol(mol) -> dict:
    return {
        "smiles": Chem.MolToSmiles(mol),
        "formula": rdMolDescriptors.CalcMolFormula(mol),
        "mw": round(Descriptors.MolWt(mol), 2),
    }


# --------------------------------------------------------------------------
# Batch build over a compound table
# --------------------------------------------------------------------------


def build_all(
    compounds_df: pd.DataFrame,
    templates: dict[str, str],
    library: dict[str, str],
) -> pd.DataFrame:
    """
    compounds_df columns expected: Compound_ID, Template, R1, R2, AR
    (R2 may be blank for scaffolds that don't use a third slot)

    templates: {template_name: scaffold_smiles_with_dummy_atoms}
    library:   {fragment_name: attachment_first_smiles}
    """
    rows = []
    mols_for_grid = []
    legends_for_grid = []

    for _, row in compounds_df.iterrows():
        cid = str(row.get("Compound_ID", "")).strip()
        tmpl_name = str(row.get("Template", "")).strip()
        if not cid:
            continue

        scaffold = templates.get(tmpl_name)
        if scaffold is None:
            rows.append(
                dict(
                    Compound_ID=cid, SMILES=None, Formula=None, MW=None,
                    Status="FAILED", Error=f"Unknown template name: {tmpl_name!r}",
                )
            )
            continue

        slot_fragments = {
            1: resolve_fragment(row.get("R1"), library),
            2: resolve_fragment(row.get("AR"), library),
            3: resolve_fragment(row.get("R2"), library),
        }
        # drop unused slots entirely (None) so molzip isn't asked to fill
        # a slot the scaffold doesn't actually have
        slot_fragments = {k: v for k, v in slot_fragments.items() if v is not None}

        mol, err = build_molecule(scaffold, slot_fragments)
        if mol is None:
            rows.append(
                dict(Compound_ID=cid, SMILES=None, Formula=None, MW=None,
                     Status="FAILED", Error=err)
            )
            continue

        desc = describe_mol(mol)
        rows.append(
            dict(
                Compound_ID=cid,
                SMILES=desc["smiles"],
                Formula=desc["formula"],
                MW=desc["mw"],
                Status="OK",
                Error="",
            )
        )
        mols_for_grid.append(mol)
        legends_for_grid.append(cid)

    result_df = pd.DataFrame(rows)
    return result_df, mols_for_grid, legends_for_grid


# --------------------------------------------------------------------------
# Exports
# --------------------------------------------------------------------------


def make_grid_image(mols, legends, mols_per_row: int = 5, sub_size=(220, 200)):
    if not mols:
        return None
    return Draw.MolsToGridImage(
        mols, molsPerRow=mols_per_row, subImgSize=sub_size, legends=legends,
    )


def to_smi_bytes(result_df: pd.DataFrame) -> bytes:
    lines = []
    for _, r in result_df.iterrows():
        if r.get("Status") == "OK" and r.get("SMILES"):
            lines.append(f"{r['SMILES']}\t{r['Compound_ID']}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def to_csv_bytes(result_df: pd.DataFrame) -> bytes:
    return result_df.to_csv(index=False).encode("utf-8")
