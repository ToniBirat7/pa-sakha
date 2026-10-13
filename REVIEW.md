# Masker review

## Verification

The project source paths were exported in `PYTHONPATH` as shown in the second-assistant
worktree setup instructions.

`.venv/bin/python -m pytest -q packages/core-py/tests/test_masking.py`

```text
265 passed in 0.21s
```

`.venv/bin/python -m ruff check packages/core-py/src/pa_sakha_core/masking.py packages/core-py/tests/test_masking.py`

```text
All checks passed!
```

`.venv/bin/python -m ruff format --check packages/core-py/src/pa_sakha_core/masking.py packages/core-py/tests/test_masking.py`

```text
2 files already formatted
```

`.venv/bin/python -m pyright packages/core-py/src/pa_sakha_core/masking.py`

```text
0 errors, 0 warnings, 0 informations
```

## Timing

Median mask time was 2.378 ms for a 4,000-character prompt over 200 runs.
Each sample used a new `Vault` and `time.perf_counter`.

## Known misses

- Figures written as words are not recognized, for example "one hundred twenty rupees".
- Amounts without a listed currency marker are not masked, for example "I paid 500".
- Phone formats outside the listed Nepal mobile, Nepal landline, and +91 forms can be missed,
  for example an unprefixed Indian mobile number.
- Account, citizenship, passport, and Nepal tax numbers need their supported nearby label;
  a bare `123456789` is left alone to protect dates and counts.
- Health readings need the supported label or unit, except plausible standalone blood pressure;
  for example "my fasting level was 120" is not recognized.
- Labels and number words beyond the implemented English, romanised Nepali, Hindi, and
  Devanagari spellings are not recognized, for example a Bengali currency label.
- Currency symbols and words not in the accepted list are missed, for example `€50`.
