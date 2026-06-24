"""
app.py
------
Streamlit front-end for the PDF -> SMILES builder.

Workflow:
  1) Upload a PDF page that shows a scaffold + R-group legend/table.
  2) Render it to look at the structure(s) (no OCR of drawn bonds --
     that part stays human-in-the-loop, on purpose).
  3) Describe the scaffold(s) and substituents as SMILES once, in the
     editable tables below.
  4) Build -> validate with RDKit -> preview -> download .smi / .csv.
"""

import pandas as pd
import streamlit as st

import core

st.set_page_config(
    page_title="PDF \u2192 SMILES Builder",
    page_icon="\u2b2c",
    layout="wide",
)

# --------------------------------------------------------------------------
# Style
# --------------------------------------------------------------------------

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"]  { font-family: 'Inter', sans-serif; }

    .block-container { padding-top: 2.2rem; max-width: 1180px; }

    h1, h2, h3 { font-weight: 600; letter-spacing: -0.01em; }

    .app-header {
        display: flex; align-items: baseline; gap: 0.6rem;
        margin-bottom: 0.1rem;
    }
    .app-header .mark { font-size: 1.7rem; color: #2563eb; }
    .app-subtitle { color: #6b7280; font-size: 0.97rem; margin-bottom: 1.6rem; }

    .step-pill {
        display: inline-block; font-size: 0.72rem; font-weight: 600;
        letter-spacing: 0.04em; text-transform: uppercase;
        color: #2563eb; background: #eff6ff; border: 1px solid #dbeafe;
        border-radius: 999px; padding: 0.18rem 0.65rem; margin-bottom: 0.5rem;
    }

    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 14px !important;
        border: 1px solid #e7e9ee !important;
    }

    div[data-testid="stMetric"] {
        background: #fafafa; border: 1px solid #eee; border-radius: 10px;
        padding: 0.6rem 0.8rem;
    }

    .stTabs [data-baseweb="tab-list"] { gap: 6px; }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px 8px 0 0; padding: 0.4rem 1rem; font-weight: 500;
    }

    button[kind="primary"] {
        border-radius: 8px; font-weight: 600;
    }

    footer, #MainMenu { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="app-header"><span class="mark">\u2b2c</span>
    <h1 style="margin:0;">PDF &rarr; SMILES Builder</h1></div>
    <div class="app-subtitle">
        Turn a scaffold + R-group table from a paper or SI page into a
        validated, exportable SMILES set.
    </div>
    """,
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------
# Example data (lignin-derived imidazole fluorophore series) -- lets the
# app demonstrate itself immediately, and doubles as a template for new
# scaffolds.
# --------------------------------------------------------------------------

EXAMPLE_TEMPLATES = pd.DataFrame(
    [
        {"Template": "core_2", "Scaffold_SMILES": "Cc1nc([*:1])[nH]c1[*:2]"},
        {"Template": "core_3", "Scaffold_SMILES": "Cc1nc([*:1])n([*:3])c1[*:2]"},
    ]
)

EXAMPLE_LIBRARY = pd.DataFrame(
    [
        {"Name": "Ph", "SMILES": "c1ccccc1"},
        {"Name": "4-NMe2Ph", "SMILES": "c1ccc(N(C)C)cc1"},
        {"Name": "4-OHPh", "SMILES": "c1ccc(O)cc1"},
        {"Name": "2-OHPh", "SMILES": "c1ccccc1O"},
        {"Name": "4-ClPh", "SMILES": "c1ccc(Cl)cc1"},
        {"Name": "4-NO2Ph", "SMILES": "c1ccc([N+](=O)[O-])cc1"},
        {"Name": "2-NO2Ph", "SMILES": "c1ccccc1[N+](=O)[O-]"},
        {"Name": "4-Py", "SMILES": "c1ccncc1"},
        {"Name": "2-Py", "SMILES": "c1ccccn1"},
        {"Name": "2-thienyl", "SMILES": "c1cccs1"},
        {"Name": "2-furyl", "SMILES": "c1ccco1"},
        {"Name": "guaiacyl", "SMILES": "c1ccc(O)c(OC)c1"},
        {"Name": "syringyl", "SMILES": "c1cc(OC)c(O)c(OC)c1"},
        {"Name": "1-pyrenyl", "SMILES": "c1ccc2ccc3cccc4ccc1c2c34"},
        {"Name": "cyclohexyl", "SMILES": "C1CCCCC1"},
        {"Name": "1-heptyl", "SMILES": "CCCCCCC"},
        {"Name": "4-MeOPh", "SMILES": "c1ccc(OC)cc1"},
        {"Name": "4-BrPh", "SMILES": "c1ccc(Br)cc1"},
    ]
)

EXAMPLE_COMPOUNDS = pd.DataFrame(
    [
        {"Compound_ID": "2a", "Template": "core_2", "R1": "Ph", "R2": "", "AR": "syringyl"},
        {"Compound_ID": "2b", "Template": "core_2", "R1": "4-NMe2Ph", "R2": "", "AR": "syringyl"},
        {"Compound_ID": "2c", "Template": "core_2", "R1": "4-OHPh", "R2": "", "AR": "syringyl"},
        {"Compound_ID": "2m", "Template": "core_2", "R1": "1-pyrenyl", "R2": "", "AR": "syringyl"},
        {"Compound_ID": "2n", "Template": "core_2", "R1": "cyclohexyl", "R2": "", "AR": "syringyl"},
        {"Compound_ID": "3a", "Template": "core_3", "R1": "Ph", "R2": "4-BrPh", "AR": "syringyl"},
        {"Compound_ID": "3b", "Template": "core_3", "R1": "4-MeOPh", "R2": "Ph", "AR": "syringyl"},
        {"Compound_ID": "4a", "Template": "core_2", "R1": "Ph", "R2": "", "AR": "guaiacyl"},
    ]
)

if "templates_df" not in st.session_state:
    st.session_state.templates_df = EXAMPLE_TEMPLATES.copy()
if "library_df" not in st.session_state:
    st.session_state.library_df = EXAMPLE_LIBRARY.copy()
if "compounds_df" not in st.session_state:
    st.session_state.compounds_df = EXAMPLE_COMPOUNDS.copy()
if "pdf_bytes" not in st.session_state:
    st.session_state.pdf_bytes = None

# --------------------------------------------------------------------------
# Tabs
# --------------------------------------------------------------------------

tab_pdf, tab_build, tab_help = st.tabs(["\U0001F4C4  Inspect PDF", "\U0001F9EA  Build & Export", "\u2139\uFE0F  How this works"])

# ---- Tab 1: PDF inspection ----------------------------------------------
with tab_pdf:
    st.markdown('<span class="step-pill">Step 1</span>', unsafe_allow_html=True)
    st.markdown("#### Upload the PDF page with your scaffold + R-group table")

    uploaded = st.file_uploader("PDF file", type=["pdf"], label_visibility="collapsed")
    if uploaded is not None:
        st.session_state.pdf_bytes = uploaded.getvalue()

    if st.session_state.pdf_bytes:
        n_pages = core.get_pdf_page_count(st.session_state.pdf_bytes)
        col_a, col_b = st.columns([1, 3])
        with col_a:
            page_num = st.number_input(
                "Page", min_value=1, max_value=max(n_pages, 1), value=1, step=1
            )
            dpi = st.slider("Render DPI", 100, 400, 200, step=50)
            st.caption(f"{n_pages} page(s) in this PDF.")

        with st.container(border=True):
            img = core.render_pdf_page(st.session_state.pdf_bytes, int(page_num), dpi)
            st.image(img, width="stretch")

        with st.expander("Extracted text layer (cross-check the R-group names/IDs)"):
            text = core.extract_pdf_text(st.session_state.pdf_bytes, int(page_num))
            if text:
                st.code(text, language=None)
            else:
                st.info(
                    "No extractable text on this page \u2014 it's likely a "
                    "flattened/outlined export. Read the compound IDs and "
                    "R-group names visually from the image above instead."
                )
    else:
        st.info("Upload a PDF to render it here. This step is just for your own visual reference \u2014 nothing here feeds the molecule builder automatically.")

# ---- Tab 2: Build -------------------------------------------------------
with tab_build:
    st.markdown('<span class="step-pill">Step 2</span>', unsafe_allow_html=True)
    st.markdown("#### Describe the scaffold(s)")
    st.caption(
        "Use dummy attachment atoms `[*:1]`, `[*:2]`, `[*:3]` for where R1, "
        "the fixed aryl/heteroaryl group, and R2 attach. Leave `[*:3]` out "
        "of a scaffold entirely if that series has no R2."
    )
    st.session_state.templates_df = st.data_editor(
        st.session_state.templates_df,
        num_rows="dynamic",
        width="stretch",
        key="templates_editor",
        column_config={
            "Template": st.column_config.TextColumn(required=True),
            "Scaffold_SMILES": st.column_config.TextColumn(required=True, width="large"),
        },
    )

    st.markdown('<span class="step-pill">Step 3</span>', unsafe_allow_html=True)
    st.markdown("#### Fragment library (named, reusable R-groups)")
    st.caption(
        "Each SMILES is written **attachment-atom first** "
        "(e.g. para-hydroxyphenyl = `c1ccc(O)cc1`, not `Oc1ccccc1`)."
    )
    st.session_state.library_df = st.data_editor(
        st.session_state.library_df,
        num_rows="dynamic",
        width="stretch",
        key="library_editor",
        column_config={
            "Name": st.column_config.TextColumn(required=True),
            "SMILES": st.column_config.TextColumn(required=True),
        },
    )

    st.markdown('<span class="step-pill">Step 4</span>', unsafe_allow_html=True)
    st.markdown("#### Compounds")
    st.caption(
        "R1 / R2 / AR cells accept a name from the fragment library above, "
        "*or* a raw SMILES typed directly. Leave R2 blank for scaffolds "
        "that don't use it."
    )
    st.session_state.compounds_df = st.data_editor(
        st.session_state.compounds_df,
        num_rows="dynamic",
        width="stretch",
        key="compounds_editor",
        column_config={
            "Compound_ID": st.column_config.TextColumn(required=True),
            "Template": st.column_config.TextColumn(required=True),
            "R1": st.column_config.TextColumn(),
            "R2": st.column_config.TextColumn(),
            "AR": st.column_config.TextColumn(),
        },
    )

    build_col, reset_col = st.columns([1, 1])
    build_clicked = build_col.button("\u2728 Build & validate", type="primary", width="stretch")
    if reset_col.button("Reset to example", width="stretch"):
        st.session_state.templates_df = EXAMPLE_TEMPLATES.copy()
        st.session_state.library_df = EXAMPLE_LIBRARY.copy()
        st.session_state.compounds_df = EXAMPLE_COMPOUNDS.copy()
        st.rerun()

    if build_clicked:
        templates = dict(
            zip(st.session_state.templates_df["Template"], st.session_state.templates_df["Scaffold_SMILES"])
        )
        library = dict(
            zip(st.session_state.library_df["Name"], st.session_state.library_df["SMILES"])
        )
        result_df, mols, legends = core.build_all(st.session_state.compounds_df, templates, library)
        st.session_state.result_df = result_df
        st.session_state.result_mols = mols
        st.session_state.result_legends = legends

    if "result_df" in st.session_state:
        result_df = st.session_state.result_df
        n_ok = int((result_df["Status"] == "OK").sum())
        n_fail = len(result_df) - n_ok

        m1, m2, m3 = st.columns(3)
        m1.metric("Compounds", len(result_df))
        m2.metric("Validated OK", n_ok)
        m3.metric("Failed", n_fail, delta=None if n_fail == 0 else f"{n_fail} \u26a0\ufe0f")

        st.dataframe(result_df, width="stretch", hide_index=True)

        if n_fail:
            st.warning("Some rows failed to build \u2014 check the Error column above.")

        if st.session_state.result_mols:
            with st.expander("Structure grid preview", expanded=True):
                grid = core.make_grid_image(st.session_state.result_mols, st.session_state.result_legends)
                st.image(grid)

        dl1, dl2 = st.columns(2)
        dl1.download_button(
            "\u2b07\ufe0f Download .smi",
            data=core.to_smi_bytes(result_df),
            file_name="compounds.smi",
            mime="text/plain",
            width="stretch",
        )
        dl2.download_button(
            "\u2b07\ufe0f Download .csv",
            data=core.to_csv_bytes(result_df),
            file_name="compounds.csv",
            mime="text/csv",
            width="stretch",
        )

# ---- Tab 3: Help ---------------------------------------------------------
with tab_help:
    st.markdown(
        """
#### Why this needs a quick manual step

Vector-drawn chemical structures in a PDF can't be reliably OCR'd into
bond connectivity — there's no automatic step that turns a drawing into
a SMILES. What *can* be automated:

- rendering the page so you can look at the scaffold (**Inspect PDF** tab)
- pulling out the plain-text R-group legend / table, when the PDF has a
  real text layer
- assembling, validating, and exporting SMILES once you've described the
  scaffold and substituents (**Build & Export** tab)

#### How the assembly works

Each scaffold is a SMILES string with dummy attachment atoms:

```
Cc1nc([*:1])[nH]c1[*:2]
```

`[*:1]` is where R1 attaches, `[*:2]` is where the fixed aryl/heteroaryl
group attaches. A third slot `[*:3]` is available for an R2 group (e.g.
an N-substituent), used by scaffolds that need it.

Fragments in the library are written **attachment-atom first** — e.g.
`c1ccc(O)cc1` for para-hydroxyphenyl. The app tags each fragment with the
matching `[*:n]` automatically and joins everything with RDKit's
`molzip`, so there's no manual ring-closure-digit bookkeeping, even for
fused/complex R-groups (e.g. a pyrenyl group).

#### Tips

- A cell in the **Compounds** table can be either a name from the
  **Fragment library** or a raw SMILES typed directly — both work.
- Leave **R2** blank for rows whose scaffold has no `[*:3]`.
- Mixed series in one sheet are fine — just point different rows at
  different **Template** names.
        """
    )
