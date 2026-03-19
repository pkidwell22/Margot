"""Certification harness for model-agnostic coordinator (Phase 4).

Offline tool that drives the real adapter with mock tools, simulates the
ReAct loop, and scores each model against C001-C018 certification criteria.

Usage:
    ./venv/bin/python -m certification run --model x-ai/grok-4.1-fast --runs 3
    ./venv/bin/python -m certification run --all-candidates --runs 3
    ./venv/bin/python -m certification estimate --all-candidates --runs 3
    ./venv/bin/python -m certification promote --scorecard reports/model_*.json
"""
