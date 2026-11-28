from pathlib import Path


def test_standalone_bank_ledger_module_matches_application_module():
    root = Path(__file__).resolve().parents[1]
    app = root / "src" / "ai_company" / "bank_ledger_reconcile.py"
    product = root / "products" / "bank-ledger-reconciliation" / "bank_ledger_reconcile.py"
    assert app.read_bytes() == product.read_bytes()
