#!/usr/bin/env python3
"""LLM_Simple v3.0 — Unified test runner.

Usage:
    python tests/run_tests.py                 # All unit + integration tests
    python tests/run_tests.py --level unit     # Unit tests only
    python tests/run_tests.py --level integration  # Integration tests only
    python tests/run_tests.py --file test_api_client  # Single test file
    python tests/run_tests.py -v              # Verbose output
    python tests/run_tests.py --level e2e     # End-to-end (requires API)

Levels:
    unit    — L0: No external dependencies, < 1s (default + integration)
    integration — L1: Cross-module workflows, < 5s
    all     — L0 + L1 (default behavior)
    e2e     — L2: Requires API access, ~30-120s
"""
from __future__ import annotations

import argparse
import importlib
import sys
import time
import traceback
from pathlib import Path

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ── Test registry ─────────────────────────────────────────

UNIT_TESTS = [
    "tests.test_config",
    "tests.test_context_manager",
    "tests.test_tool_manager",
    "tests.test_marketplace",
    "tests.test_tool_registry",
    "tests.test_tool_chain_tracker",
    "tests.test_api_client",
    "tests.test_history_manager",
]

INTEGRATION_TESTS = [
    "tests.test_integration",
]

# These require API access
E2E_TESTS: list[str] = []


# ── Test discovery ────────────────────────────────────────

def _is_test_class(obj) -> bool:
    return isinstance(obj, type) and obj.__name__.startswith("Test")


def _is_test_method(name: str) -> bool:
    return name.startswith("test_")


def discover_tests(module) -> list[tuple]:
    """Discover all test classes and methods in a module.

    Returns list of (class, method_name, method).
    """
    tests = []
    for attr_name in dir(module):
        obj = getattr(module, attr_name)
        if _is_test_class(obj):
            for method_name in dir(obj):
                if _is_test_method(method_name):
                    method = getattr(obj, method_name)
                    if callable(method):
                        tests.append((obj, method_name, method))
    return tests


def _run_single_test(class_obj, method_name, method) -> tuple[bool, str]:
    """Run one test method. Returns (passed, error_message)."""
    try:
        instance = class_obj()
        # Call setup_method if it exists
        setup = getattr(instance, "setup_method", None)
        if setup:
            setup()
        try:
            method(instance)
        finally:
            teardown = getattr(instance, "teardown_method", None)
            if teardown:
                teardown()
        return True, ""
    except AssertionError as e:
        return False, f"Assertion failed: {e}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def run_module(module_name: str, verbose: bool = False) -> tuple[int, int, list[str]]:
    """Run all tests in a module. Returns (passed, failed, failures_detail)."""
    try:
        module = importlib.import_module(module_name)
    except ImportError as e:
        return 0, 1, [f"Import error: {e}"]

    tests = discover_tests(module)
    if not tests:
        return 0, 0, []

    passed = 0
    failed = 0
    failures: list[str] = []

    module_short = module_name.replace("tests.", "")
    print(f"\n  {module_short} ({len(tests)} tests)")

    for class_obj, method_name, method in tests:
        full_name = f"{class_obj.__name__}.{method_name}"
        ok, error = _run_single_test(class_obj, method_name, method)

        if ok:
            passed += 1
            if verbose:
                print(f"    ✅ {method_name}")
        else:
            failed += 1
            failures.append(f"{module_short}::{full_name} — {error}")
            print(f"    ❌ {method_name}")
            if verbose:
                print(f"       {error}")

    if not verbose:
        summary = f"    {passed}✅ {failed}❌" if failed else f"    {passed}✅ all passed"
        print(summary)

    return passed, failed, failures


# ── Main runner ────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="LLM_Simple v3.0 Test Runner"
    )
    parser.add_argument(
        "--level", type=str, default="all",
        choices=["unit", "integration", "all", "e2e"],
        help="Test level (default: all = unit + integration)",
    )
    parser.add_argument(
        "--file", type=str, default="",
        help="Run a single test file (e.g., test_api_client)",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true",
        help="Verbose output (show every test method)",
    )
    args = parser.parse_args()

    # Determine which modules to run
    if args.file:
        if not args.file.startswith("tests."):
            module_name = f"tests.{args.file.replace('.py', '')}"
        else:
            module_name = args.file
        modules = [module_name]
    elif args.level == "unit":
        modules = UNIT_TESTS
    elif args.level == "integration":
        modules = INTEGRATION_TESTS
    elif args.level == "e2e":
        modules = E2E_TESTS
    else:  # all
        modules = UNIT_TESTS + INTEGRATION_TESTS

    if not modules:
        print("No tests to run.")
        if args.level == "e2e":
            print("E2E tests require API access. Use an external test harness.")
            print("Run: python tests/run_tests.py --level all  (for unit+integration)")
        return

    print("=" * 60)
    print(f"  LLM_Simple v3.0 — Test Suite")
    print(f"  Level: {args.level}  |  Modules: {len(modules)}")
    print("=" * 60)

    start = time.time()
    total_passed = 0
    total_failed = 0
    all_failures: list[str] = []

    for module_name in modules:
        p, f, failures = run_module(module_name, verbose=args.verbose)
        total_passed += p
        total_failed += f
        all_failures.extend(failures)

    duration = time.time() - start

    # ── Summary ──────────────────────────────────────
    print(f"\n{'=' * 60}")
    total = total_passed + total_failed
    if total == 0:
        print("  No tests found.")
    elif total_failed == 0:
        print(f"  ✅ ALL {total} tests passed in {duration:.1f}s")
    else:
        print(f"  Results: {total_passed} passed, {total_failed} failed "
              f"({total_failed * 100 // total}% fail) in {duration:.1f}s")
        print(f"\n  Failures:")
        for failure in all_failures:
            print(f"    → {failure}")
    print(f"{'=' * 60}")

    return 0 if total_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
