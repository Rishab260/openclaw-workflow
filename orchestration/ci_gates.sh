#!/usr/bin/env bash
# Deterministic gates; run before any model review. Usage: ci_gates.sh <checkout> [log]
# Invoke agents only if this exits non-zero or the diff is non-empty. A missing tool fails the gate.
cd "${1:?checkout}" || exit 2
log="${2:-/tmp/ci-gates.log}"; : >"$log"; rc=0

gate() { echo "== $1" >>"$log"; shift; if "$@" >>"$log" 2>&1; then echo "PASS $*"; else echo "FAIL $*"; rc=1; fi; }
skip() { echo "== $1 (SKIP: $2)" >>"$log"; echo "SKIP $1 ($2)"; }

has_py_files() {
    local root="${1:-.}"
    [[ -d "$root" ]] || return 1
    [[ -n "$(find "$root" \
        \( -name .git -o -name .venv -o -name venv -o -name node_modules -o -name __pycache__ \) -prune -o \
        -type f -name '*.py' -print -quit 2>/dev/null)" ]]
}

has_py_tests() {
    if [[ -f pytest.ini ]]; then
        return 0
    fi
    if [[ -f pyproject.toml ]] && grep -q '\[tool\.pytest' pyproject.toml; then
        return 0
    fi
    if [[ -d tests ]] && [[ -n "$(find tests \
        \( -name .git -o -name .venv -o -name venv -o -name node_modules -o -name __pycache__ \) -prune -o \
        -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print -quit 2>/dev/null)" ]]; then
        return 0
    fi
    return 1
}

has_real_npm_test() {
    [[ -f package.json ]] || return 1
    if command -v node >/dev/null 2>&1; then
        node -e '
            const fs = require("fs");
            const pkg = JSON.parse(fs.readFileSync("package.json", "utf8"));
            const t = pkg && pkg.scripts && typeof pkg.scripts.test === "string" ? pkg.scripts.test.trim() : "";
            const isDefault = /^echo\s+["\x27]Error:\s*no test specified["\x27]\s*&&\s*exit\s+1$/i.test(t);
            process.exit(t && !isDefault ? 0 : 1);
        ' 2>/dev/null
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c '
import json, re, sys
pkg = json.load(open("package.json", encoding="utf-8"))
t = (pkg.get("scripts") or {}).get("test")
if not isinstance(t, str):
    sys.exit(1)
t = t.strip()
is_default = bool(re.match(r"^echo\s+[\"\x27]Error:\s*no test specified[\"\x27]\s*&&\s*exit\s+1$", t, re.I))
sys.exit(0 if (t and not is_default) else 1)
' 2>/dev/null
    else
        return 1
    fi
}

# 1. ruff
if has_py_files .; then
    gate ruff uvx ruff check --no-cache .
else
    skip ruff "no Python files"
fi

# 2. types (mypy)
mypy_targets=()
for d in app portal src; do
    if [[ -d "$d" ]] && has_py_files "$d"; then
        mypy_targets+=("$d")
    fi
done
if (( ${#mypy_targets[@]} > 0 )); then
    gate types uvx mypy --no-incremental --ignore-missing-imports --explicit-package-bases "${mypy_targets[@]}"
else
    skip types "no Python files in app/portal/src"
fi

# 3. pytest
if [[ -f requirements.lock && -f requirements-dev.txt ]]; then
    gate pytest uv run --no-project --with-requirements requirements.lock --with-requirements requirements-dev.txt python -m pytest -q -p no:cacheprovider
elif has_py_tests; then
    gate pytest uv run pytest -q -p no:cacheprovider
else
    skip pytest "no Python tests configured"
fi

# 4. pip-audit
if [[ -f requirements.lock ]]; then
    gate pip-audit uvx pip-audit -r requirements.lock
elif [[ -f requirements.txt ]]; then
    gate pip-audit uvx pip-audit -r requirements.txt
else
    skip pip-audit "no requirements.lock or requirements.txt"
fi

# 5. jstest
shopt -s nullglob
js_tests=(tests/js/*.test.mjs)
shopt -u nullglob
if (( ${#js_tests[@]} > 0 )); then
    gate jstest node --test "${js_tests[@]}"
elif has_real_npm_test; then
    gate jstest npm test
else
    skip jstest "no tests/js/*.test.mjs or npm test script"
fi

echo "log: $log"; exit $rc
