"""Run every dashboard test against simulated DataForSEO and Teamwork data. No credit is used.

    py tests/run_all.py

Each test runs in its own temporary data folder, so real saved reports are never touched.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ORDER = ["test_rules.py", "test_v2_full.py", "test_audits.py", "test_teamwork.py", "test_tw_owner.py", "test_lg.py",
         "test_lg2.py", "test_lists_and_credit.py", "test_gbp.py", "test_rank.py", "test_schema.py", "test_projects.py",
         "test_competitors.py", "test_demo.py", "test_pdf_reports.py", "test_pdf_gbp_rank.py", "test_pdf_research.py",
         "test_lg_layout.py", "test_schema_site.py", "test_google.py", "test_prospect.py"]


def main():
    failed = []
    for name in ORDER:
        env = dict(os.environ, INTRYCKS_DATA_DIR=tempfile.mkdtemp(prefix="intrycks-test-"), RICH="1")
        proc = subprocess.run([sys.executable, str(TESTS / name)], cwd=str(TESTS.parent), env=env,
                              capture_output=True, text=True, timeout=900)
        output = proc.stdout + proc.stderr
        ok = proc.returncode == 0 and "Traceback" not in output
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        if not ok:
            failed.append(name)
            print("\n".join("      " + line for line in output.strip().splitlines()[-25:]))
    print(f"\n{len(ORDER) - len(failed)} of {len(ORDER)} test files passed.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
