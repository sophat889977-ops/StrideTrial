# Contributing

Keep changes small and evidence-led. A behavior change should include a test that shows the intended verdict and at least one adversarial case that must be rejected or downgraded.

Run the local checks before opening a pull request.

```bash
ruff check .
mypy src/stridetrial
pytest
python -m build
```
