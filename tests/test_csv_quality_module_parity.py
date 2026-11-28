from pathlib import Path


def test_standalone_csv_quality_module_matches_application_module():
    root = Path(__file__).resolve().parents[1]
    app = root / "src" / "ai_company" / "csv_quality.py"
    product = root / "products" / "csv-quality-starter" / "csv_quality.py"
    assert app.read_bytes() == product.read_bytes()
