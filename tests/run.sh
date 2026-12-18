#!/bin/sh
# Runs the suite as five independent groups at once. Each has its own port and data folder.
cd "$(dirname "$0")/.."
logs=$(mktemp -d); pids=""; code=0
group() { name=$1; shift; .venv/bin/pytest -q "$@" >"$logs/$name" 2>&1 & pids="$pids $!"; }
group shop1 tests/test_tasks.py -k "repair and shop and (order or two or coupon)"
group shop2 tests/test_tasks.py -k "repair and shop and not (order or two or coupon)"
group invoices tests/test_tasks.py -k "repair and inv"
group crm tests/test_tasks.py -k "repair and crm"
group rest tests/test_resolver.py tests/test_llm_and_web.py tests/test_public.py tests/test_tasks.py -k "not test_learn"
for p in $pids; do wait "$p" || code=1; done
cat "$logs"/*
exit $code
