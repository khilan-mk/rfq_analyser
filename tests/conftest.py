import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SOURCE = (ROOT / "samples/rfq.txt").read_text(encoding="utf-8")

# What the agent returns for the handout RFQ.
ANSWER = {
    "name": "Hydraulic spares for mine stores",
    "description": "Hoses, bearings and grease for the mine stores.",
    "rfq_number": "RFQ-HP-2026-114",
    "items": [
        {"name": "Hydraulic hose assembly", "quotes": ["Hydraulic hose assembly, 1 inch bore, 2 metre length, with end fittings", "120 nos"],
         "quantity_text": "120 nos", "unit": "nos", "must_match": ["1 inch bore", "2 metre", "with end fittings"], "makes": []},
        {"name": "Spherical roller bearing", "quotes": ["Spherical roller bearing, designation 22320 EK (tapered bore). Approved makes: SKF, FAG, NSK, Timken", "40 nos"],
         "quantity_text": "40 nos", "unit": "nos", "must_match": ["22320 EK", "tapered bore"], "makes": ["SKF", "FAG", "NSK", "Timken"]},
        {"name": "Lithium complex EP grease", "quotes": ["Lithium complex EP grease, NLGI grade 2, 18 kg pail", "60 pails"],
         "quantity_text": "60 pails", "unit": "pails", "must_match": ["NLGI grade 2", "18 kg pail"], "makes": []},
    ],
    "delivery": {"limit": 21, "quote": "delivery to mine stores within 21 days of PO", "problem": "none"},
    "validity": {"limit": 30, "quote": "Price validity at least 30 days from quote date", "problem": "none"},
    "payment": {"limit": 30, "quote": "Payment: 30 days from receipt", "problem": "none"},
    "gst": {"limit": 18, "quote": "GST at 18% to be shown separately", "problem": "none"},
    "firm_price": {"stated": "yes", "quote": "Prices must be firm, in INR"},
    "currency": {"code": "INR", "quote": "Prices must be firm, in INR"},
    "specification": {"stated": "yes", "quote": "Quotes must be for the specification stated"},
    "freight": {"stated": "yes", "quote": "freight to site included (delivered basis)"},
    "split": {"stated": "yes", "quote": "Split award by item is permitted."},
    "other_terms": [],
}


@pytest.fixture
def answer():
    return copy.deepcopy(ANSWER)


@pytest.fixture
def source():
    return SOURCE


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RFQ_DATA", str(tmp_path / "rfqs"))
    return tmp_path / "rfqs"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """Puts a `claude` on PATH that runs the given Python lines."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))

    def write(body):
        path = folder / "claude"
        path.write_text(f"#!{sys.executable}\nimport json, os, subprocess, sys, time\nif '--version' in sys.argv: print('9.9.9 (fake)'); sys.exit()\ntext = sys.stdin.read()\n{body}\n")
        path.chmod(0o755)
    return write
