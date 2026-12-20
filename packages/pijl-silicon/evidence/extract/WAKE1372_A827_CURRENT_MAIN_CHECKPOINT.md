# Wake1372 a827 current-main extraction checkpoint

Status: **WIP; no correction or physical/stage claim.** Bound base main
`fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`.

From `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy --with pytest --with scipy \
python -m pytest -q -p no:cacheprovider -m 'not slow' tests/test_extract.py \
--tb=short --junitxml=$XDG_CACHE_HOME/extract-a827-baseline.junit.xml
```

Result: **57 passed, 28 deselected in 34.50 s**. The complete `BRIEF.md`
was read before this run. No Magic or netgen process was launched. The bounded
candidate is one real sky130 routed inverter extraction control; no GF180
`inv_1` output-slew/OQ-017 reproduction is involved.
