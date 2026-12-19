# Contributing

Bug reports, questions and pull requests are all welcome.

Looking for somewhere to start? The issues marked
[good first issue](https://github.com/git-sagarsh/delta-exchange-scanner/labels/good%20first%20issue)
are small, self-contained, and say which file to look in. Comment on one before you start so two
people don't do the same work.

## Reporting a problem

Open an issue and include:

- the command you ran;
- what you saw, and what you expected;
- for a wrong number or a wrong signal, the `--json` output for that symbol. With `--time` the scan
  can be reproduced exactly, so a timestamp helps a lot.

## Making a change

```bash
git clone https://github.com/git-sagarsh/delta-exchange-scanner.git
cd delta-exchange-scanner
pip install -e ".[dev]"
pytest
ruff check .
```

- Tests don't touch the network. `tests/fakes.py` has a fake session to stand in for the API.
- A change to the rules in `signals.py` or `indicators.py` needs a test that fails without it.
- If a change alters what the scanner reports, say so in the pull request and add a line under
  "Changed signals" in `CHANGELOG.md`.
- Keep one pull request to one change. Small ones get reviewed quickly.

## New indicators and rules

I'm happy to look at these, but please say what evidence there is that the rule helps. "It looks
right on a chart" is how most of the existing ones got here, and the README is honest about how
that turned out.
