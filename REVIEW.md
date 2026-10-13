# Masker review

## Verification

The project source paths were exported in `PYTHONPATH` as shown in the second-assistant
worktree setup instructions.

`.venv/bin/python -m pytest -q packages/core-py/tests/test_masking.py`

```text
223 passed in 0.57s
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

Median mask time was 3.457 ms for a 4,000-character prompt over 200 runs.
It is under the 5 ms target.
Each run used a new `Vault` and `time.perf_counter`.

## Known misses

- Amounts spelled entirely as words are not recognized, for example "five hundred rupees".
- An amount with neither a recognized currency nor a nearby money label is left alone, for
  example "I paid 500".
- Indian mobile numbers without the `+91` prefix and outside Nepal's `98` and `97` prefixes are
  not masked, for example "9123456789".
- Nepal landlines outside the configured zero-prefixed area code and hyphen form can be missed,
  for example "01 4412345".
- Unlabelled health figures without a supported unit are left alone, for example "my level was
  110".
- Blood pressure separators beyond slash, over, upon, by, bai, and बाई are not recognized,
  for example "150 on 95".
- Money context labels allow up to three short intervening words, so a longer phrase can miss,
  for example "salary for the last two months 85000".
- Spellings and languages outside the implemented set are not recognized, for example a Bengali
  currency label or `€50`.
