from __future__ import annotations

import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest


PRODUCT = (
    Path(__file__).resolve().parents[1]
    / "products"
    / "csv-schema-guard"
)


def test_customer_starter_kit_includes_intake_and_delivery_documents(tmp_path):
    wheel = tmp_path / "csv_schema_guard-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"synthetic package-builder fixture")
    output = tmp_path / "csv-schema-guard-customer-kit.zip"

    completed = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_customer_kit.py"),
            "--product-dir",
            str(PRODUCT),
            "--wheel",
            str(wheel),
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert output.is_file()

    repeated_output = tmp_path / "csv-schema-guard-customer-kit-repeat.zip"
    repeated = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_customer_kit.py"),
            "--product-dir",
            str(PRODUCT),
            "--wheel",
            str(wheel),
            "--output",
            str(repeated_output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert repeated.returncode == 0, repeated.stderr
    assert output.read_bytes() == repeated_output.read_bytes()

    expected = {
        "README.md",
        "PRIVACY_AND_LIMITS.md",
        "ACCEPTANCE_CHECKLIST.md",
        "BUYER_INTAKE_TEMPLATE.md",
        "DELIVERY_HANDOFF_TEMPLATE.md",
        "scripts/install_windows.ps1",
        "scripts/install_posix.sh",
        "scripts/run_csv_schema_guard.sh",
        "scripts/smoke_test.py",
        "scripts/verify_wheel.py",
        "samples/sample_baseline.csv",
        "samples/sample_baseline.schema.json",
        "samples/sample_changed.csv",
        "samples/sample_drift_report.json",
        f"wheel/{wheel.name}",
        "BUILD_MANIFEST.txt",
    }
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert expected.issubset(set(archive.namelist()))
        assert all(
            item.date_time == (2020, 1, 1, 0, 0, 0)
            and item.create_system == 3
            and item.external_attr == (0o100644 << 16)
            for item in archive.infolist()
        )
        readme = archive.read("README.md").decode("utf-8")
        intake = archive.read("BUYER_INTAKE_TEMPLATE.md").decode("utf-8")
        handoff = archive.read("DELIVERY_HANDOFF_TEMPLATE.md").decode("utf-8")
        manifest = archive.read("BUILD_MANIFEST.txt").decode("utf-8")
        packaged_wheel = archive.read(f"wheel/{wheel.name}")

    assert "15 7 * * 1-5 /bin/bash" in readme
    assert "15 7 * * 1-5 /usr/bin/bash" not in readme
    product_readme = (PRODUCT / "README.md").read_text(encoding="utf-8")
    assert "15 7 * * 1-5 /bin/bash" in product_readme
    assert "15 7 * * 1-5 /usr/bin/bash" not in product_readme
    assert "Do not attach the buyer's real CSV" in intake
    assert "source file will stay on the buyer's device" in intake
    assert "the real file and generated baseline remain under the buyer's control" in intake.lower()
    assert "The buyer selects a known-good export" in handoff
    assert "Windows Task Scheduler automation is not included" in handoff
    assert packaged_wheel == wheel.read_bytes()
    expected_wheel_digest = hashlib.sha256(packaged_wheel).hexdigest()
    assert f"Wheel SHA-256: {expected_wheel_digest}" in manifest
    assert "Network/API use: none" in manifest
    assert "Windows Task Scheduler: not supported by this kit; manual CLI use only" in manifest


def test_source_bundle_is_recursive_deterministic_and_excludes_generated_files(tmp_path):
    product = tmp_path / "product"
    (product / "customer-kit" / "scripts").mkdir(parents=True)
    (product / "customer-kit" / "scripts" / "verify_wheel.py").write_text(
        "print('verify')\n",
        encoding="utf-8",
    )
    (product / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    (product / ".venv" / "lib").mkdir(parents=True)
    (product / ".venv" / "lib" / "private.py").write_text("SECRET = True\n", encoding="utf-8")
    (product / "__pycache__").mkdir()
    (product / "__pycache__" / "module.cpython-311.pyc").write_bytes(b"cache")
    (product / "sample.egg-info").mkdir()
    (product / "sample.egg-info" / "PKG-INFO").write_text("generated\n", encoding="utf-8")
    (product / ".DS_Store").write_bytes(b"metadata")
    (product / ".DS_STORE").write_bytes(b"uppercase metadata")
    (product / "Thumbs.db").write_bytes(b"thumbnail metadata")
    (product / "THUMBS.DB").write_bytes(b"uppercase thumbnail metadata")
    (product / ".env").write_text("TOKEN=do-not-archive\n", encoding="utf-8")
    (product / ".ENV").write_text("TOKEN=uppercase-do-not-archive\n", encoding="utf-8")
    (product / "config").mkdir()
    (product / "config" / ".env.local").write_text("PASSWORD=do-not-archive\n", encoding="utf-8")
    (product / "config" / ".ENV.production").write_text("PASSWORD=uppercase-do-not-archive\n", encoding="utf-8")
    (product / "config" / "credentials.json").write_text("{}", encoding="utf-8")
    (product / "config" / "CREDENTIALS.JSON").write_text("{}", encoding="utf-8")
    (product / "config" / "private-key.pem").write_text("PRIVATE KEY", encoding="utf-8")
    (product / "config" / "private-key.PEM").write_text("PRIVATE KEY", encoding="utf-8")

    builder = PRODUCT / "package_source_bundle.py"
    first = tmp_path / "source-one.zip"
    second = tmp_path / "source-two.zip"
    for output in (first, second):
        completed = subprocess.run(
            [
                sys.executable,
                str(builder),
                "--product-dir",
                str(product),
                "--output",
                str(output),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr

    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as archive:
        assert archive.testzip() is None
        names = set(archive.namelist())
        assert "customer-kit/scripts/verify_wheel.py" in names
        assert "module.py" in names
        assert "SOURCE_MANIFEST.txt" in names
        assert not any(".venv/" in name for name in names)
        assert not any("__pycache__/" in name for name in names)
        assert not any(".egg-info/" in name for name in names)
        assert ".DS_Store" not in names
        assert ".DS_STORE" not in names
        assert "Thumbs.db" not in names
        assert "THUMBS.DB" not in names
        assert ".env" not in names
        assert ".ENV" not in names
        assert "config/.env.local" not in names
        assert "config/.ENV.production" not in names
        assert "config/credentials.json" not in names
        assert "config/CREDENTIALS.JSON" not in names
        assert "config/private-key.pem" not in names
        assert "config/private-key.PEM" not in names
        manifest = archive.read("SOURCE_MANIFEST.txt").decode("utf-8")
        expected_digest = hashlib.sha256(
            (product / "customer-kit" / "scripts" / "verify_wheel.py").read_bytes()
        ).hexdigest()
        assert f"{expected_digest}  customer-kit/scripts/verify_wheel.py" in manifest



def test_source_bundle_excludes_symlinked_files(tmp_path):
    product = tmp_path / "product"
    product.mkdir()
    (product / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    outside_secret = tmp_path / "outside-secret.txt"
    outside_secret.write_text("DO-NOT-ARCHIVE", encoding="utf-8")
    linked_secret = product / "linked-secret.txt"
    try:
        linked_secret.symlink_to(outside_secret)
    except (OSError, NotImplementedError):
        pytest.skip("The current platform does not permit creating a symlink.")

    output = tmp_path / "source.zip"
    completed = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_source_bundle.py"),
            "--product-dir",
            str(product),
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    with ZipFile(output) as archive:
        assert "module.py" in archive.namelist()
        assert "linked-secret.txt" not in archive.namelist()


def test_distribution_workflow_uses_recursive_source_bundle_builder():

    workflow = (
        Path(__file__).resolve().parents[1]
        / ".github"
        / "workflows"
        / "build-csv-schema-guard.yml"
    ).read_text(encoding="utf-8")
    assert "package_source_bundle.py" in workflow
    assert "--output dist/csv-schema-guard-source.zip" in workflow


def test_source_bundle_builder_rejects_output_inside_source_tree(tmp_path):
    product = tmp_path / "product"
    product.mkdir()
    (product / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    output = product / "source.zip"
    completed = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_source_bundle.py"),
            "--product-dir",
            str(product),
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
    assert "Output archive must be outside the product source directory." in completed.stderr
    assert not output.exists()


def test_customer_kit_wheel_verifier_rejects_tampering(tmp_path):
    wheel = tmp_path / "csv_schema_guard-0.1.0-py3-none-any.whl"
    original_wheel = b"synthetic package-builder fixture"
    wheel.write_bytes(original_wheel)
    manifest = tmp_path / "BUILD_MANIFEST.txt"
    digest = hashlib.sha256(original_wheel).hexdigest()
    manifest.write_text(
        f"Wheel: {wheel.name}\nWheel SHA-256: {digest}\n",
        encoding="utf-8",
    )
    verifier = PRODUCT / "customer-kit" / "scripts" / "verify_wheel.py"

    valid = subprocess.run(
        [sys.executable, str(verifier), str(manifest), str(wheel)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert valid.returncode == 0, valid.stderr
    assert "Verified bundled wheel SHA-256" in valid.stdout

    wheel.write_bytes(b"tampered wheel contents")
    tampered = subprocess.run(
        [sys.executable, str(verifier), str(manifest), str(wheel)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert tampered.returncode == 2
    assert "SHA-256 does not match" in tampered.stderr

    wheel.write_bytes(original_wheel)
    manifest.write_text(
        f"Wheel: {wheel.name}\nWheel SHA-256: {digest}\n"
        f"Wheel SHA-256: {digest}\n",
        encoding="utf-8",
    )
    duplicate_digest = subprocess.run(
        [sys.executable, str(verifier), str(manifest), str(wheel)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert duplicate_digest.returncode == 2
    assert "exactly one valid Wheel SHA-256" in duplicate_digest.stderr

    manifest.write_text(
        f"Wheel: another-wheel.whl\nWheel SHA-256: {digest}\n",
        encoding="utf-8",
    )
    mismatched_name = subprocess.run(
        [sys.executable, str(verifier), str(manifest), str(wheel)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert mismatched_name.returncode == 2
    assert "filename does not match" in mismatched_name.stderr


def test_customer_distribution_workflow_verifies_wheel_before_install():
    workflow = (
        Path(__file__).resolve().parents[1]
        / ".github"
        / "workflows"
        / "build-csv-schema-guard.yml"
    ).read_text(encoding="utf-8")
    verify_command = "python dist/customer-kit-check/scripts/verify_wheel.py"
    install_command = 'python -m pip install --no-index "$BUNDLED_WHEEL"'

    assert verify_command in workflow
    assert install_command in workflow
    assert workflow.index(verify_command) < workflow.index(install_command)


def test_customer_installers_verify_wheel_before_creating_venv_or_installing():
    scripts = PRODUCT / "customer-kit" / "scripts"
    windows = (scripts / "install_windows.ps1").read_text(encoding="utf-8")
    posix = (scripts / "install_posix.sh").read_text(encoding="utf-8")

    windows_verify = "& $pythonExe @pythonArgs $verifier $manifest $wheel.FullName"
    assert windows_verify in windows
    assert windows.index(windows_verify) < windows.index("-m venv")
    assert windows.index(windows_verify) < windows.index("-m pip install")

    posix_verify = 'python3 "$ROOT/scripts/verify_wheel.py"'
    assert posix_verify in posix
    assert posix.index(posix_verify) < posix.index("python3 -m venv")
    assert posix.index(posix_verify) < posix.index("-m pip install")


def test_failed_rebuild_preserves_previous_customer_kit(tmp_path, monkeypatch):
    wheel = tmp_path / "csv_schema_guard-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"synthetic package-builder fixture")
    output = tmp_path / "csv-schema-guard-customer-kit.zip"
    previous_artifact = b"previous-known-good-artifact"
    output.write_bytes(previous_artifact)

    monkeypatch.syspath_prepend(str(PRODUCT))
    spec = importlib.util.spec_from_file_location(
        "csv_schema_guard_customer_package",
        PRODUCT / "package_customer_kit.py",
    )
    assert spec is not None and spec.loader is not None
    package_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package_module)

    real_write = package_module.write_archive_entry
    write_count = 0

    def interrupt_archive_write(bundle, arcname, data):
        nonlocal write_count
        write_count += 1
        if write_count == 2:
            raise OSError("simulated interrupted archive write")
        real_write(bundle, arcname, data)

    monkeypatch.setattr(package_module, "write_archive_entry", interrupt_archive_write)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "package_customer_kit.py",
            "--product-dir",
            str(PRODUCT),
            "--wheel",
            str(wheel),
            "--output",
            str(output),
        ],
    )

    with pytest.raises(OSError, match="simulated interrupted archive write"):
        package_module.main()

    assert output.read_bytes() == previous_artifact
    assert list(tmp_path.glob(f".{output.name}.*.tmp")) == []


@pytest.mark.parametrize("protected_kind", ["source-document", "wheel"])
def test_customer_kit_builder_refuses_to_replace_an_input_file(tmp_path, protected_kind):
    wheel = tmp_path / "csv_schema_guard-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"synthetic package-builder fixture")
    protected_source = (
        PRODUCT / "customer-kit" / "README.md"
        if protected_kind == "source-document"
        else wheel
    )
    original_content = protected_source.read_bytes()

    completed = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_customer_kit.py"),
            "--product-dir",
            str(PRODUCT),
            "--wheel",
            str(wheel),
            "--output",
            str(protected_source),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode != 0
    assert "Output path must not replace a customer-kit source file or wheel." in completed.stderr
    assert protected_source.read_bytes() == original_content


def test_distribution_workflow_requires_windows_installer_and_smoke_validation():
    workflow = (
        Path(__file__).resolve().parents[1]
        / ".github"
        / "workflows"
        / "build-csv-schema-guard.yml"
    ).read_text(encoding="utf-8")

    assert "windows-validate:" in workflow
    assert "needs: build" in workflow
    assert "runs-on: windows-latest" in workflow
    assert "actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333" in workflow
    assert "scripts\\install_windows.ps1" in workflow
    assert "scripts\\smoke_test.py" in workflow
    assert "csv-schema-guard-candidate-0.1.0" in workflow
    candidate_upload = workflow.index("Upload candidate for Windows validation")
    windows_validation = workflow.index("windows-validate:")
    final_upload = workflow.index("Publish validated private distribution artifact")
    assert candidate_upload < windows_validation < final_upload
    assert "retention-days: 1" in workflow[candidate_upload:windows_validation]
    assert "name: csv-schema-guard-0.1.0" in workflow[final_upload:]
    assert "retention-days: 14" in workflow[final_upload:]

def test_source_bundle_excludes_case_variants_of_generated_directories(tmp_path):
    product = tmp_path / "product"
    generated_paths = [
        ".GIT/config",
        ".VENV/lib/site-packages/private.py",
        "BUILD/generated.txt",
        "DIST/wheel.txt",
        "VENV/bin/python",
        "__PYCACHE__/generated.txt",
        ".PYTEST_CACHE/v/cache/nodeids",
        ".RUFF_CACHE/0.1/cache.txt",
        ".MYPY_CACHE/3.11/cache.json",
        "artifact.EGG-INFO/PKG-INFO",
    ]
    for relative in generated_paths:
        path = product / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("generated content\n", encoding="utf-8")
    (product / "keep.py").write_text("VALUE = 1\n", encoding="utf-8")

    output = tmp_path / "source.zip"
    completed = subprocess.run(
        [
            sys.executable,
            str(PRODUCT / "package_source_bundle.py"),
            "--product-dir",
            str(product),
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    with ZipFile(output) as archive:
        names = set(archive.namelist())
        assert "keep.py" in names
        for relative in generated_paths:
            assert relative not in names

@pytest.mark.parametrize("mutate_sample", [False, True])
def test_packaged_smoke_test_checks_sample_and_baseline_immutability(
    tmp_path,
    monkeypatch,
    capsys,
    mutate_sample,
):
    from types import SimpleNamespace

    smoke_path = PRODUCT / "customer-kit" / "scripts" / "smoke_test.py"
    spec = importlib.util.spec_from_file_location("csv_schema_guard_customer_smoke", smoke_path)
    assert spec is not None and spec.loader is not None
    smoke_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke_module)

    samples = tmp_path / "samples"
    samples.mkdir()
    baseline_csv = samples / "sample_baseline.csv"
    changed_csv = samples / "sample_changed.csv"
    baseline_json = samples / "sample_baseline.schema.json"
    baseline_csv.write_text("id\\n1\\n", encoding="utf-8")
    changed_csv.write_text("id\\n2\\n", encoding="utf-8")
    baseline_json.write_text('{"format":"csv-schema-guard/v1"}\\n', encoding="utf-8")
    fake_cli = tmp_path / "fake-cli"
    fake_cli.write_text("fixture", encoding="utf-8")

    monkeypatch.setattr(smoke_module, "SAMPLES", samples)
    monkeypatch.setattr(smoke_module, "CLI", fake_cli)
    mutated = False

    def fake_run(command, **kwargs):
        nonlocal mutated
        args = command[1:]
        report_path = Path(args[args.index("--report") + 1])
        if report_path.name == "clean.json":
            report_path.write_text("clean report\\n", encoding="utf-8")
            result = 0
        elif report_path.name == "drift.json":
            report_path.write_text("drift report\\n", encoding="utf-8")
            result = 1
        elif report_path.name == "invalid.json":
            result = 2
        else:
            result = 2

        if mutate_sample and not mutated:
            changed_csv.write_text("id\\nTAMPERED\\n", encoding="utf-8")
            mutated = True
        return SimpleNamespace(returncode=result, stdout="", stderr="")

    monkeypatch.setattr(smoke_module.subprocess, "run", fake_run)

    if mutate_sample:
        with pytest.raises(SystemExit, match="Smoke test modified sample inputs"):
            smoke_module.main()
    else:
        assert smoke_module.main() == 0
        assert "sample inputs/baseline are unchanged" in capsys.readouterr().out
        assert baseline_csv.read_text(encoding="utf-8") == "id\\n1\\n"
        assert changed_csv.read_text(encoding="utf-8") == "id\\n2\\n"
        assert baseline_json.read_text(encoding="utf-8") == '{"format":"csv-schema-guard/v1"}\\n'
