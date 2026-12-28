#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Retry upstream transport failures without changing the pinned source or patch.
for attempt in 1 2 3; do
    if git clone --quiet https://github.com/python-pillow/Pillow.git "$work/source"; then
        break
    fi
    rm -rf "$work/source"
    if [ "$attempt" -eq 3 ]; then
        echo "Pinned Pillow upstream retrieval failed after three attempts" >&2
        exit 1
    fi
    sleep "$((attempt * 10))"
done
cd "$work/source"
git checkout --quiet --detach 293218ad059d994baf1777d882911bed6a49704a
git show --format= f1d7ae17507a9131ee5f7599dd045a6ef4d40e08 -- src/_imagingmath.c Tests/test_imagemath_lambda_eval.py > "$work/security.patch"
test -s "$work/security.patch"
git apply --check "$work/security.patch"
git apply "$work/security.patch"
git diff --check
python -m pip wheel --no-deps . -w "$work/wheels"
python -m pip install --no-deps --force-reinstall "$work"/wheels/*.whl
python -m pip check
python -m pytest Tests/test_imagemath_lambda_eval.py -q
