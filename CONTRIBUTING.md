# Contributing

Contributions are welcome.

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
ruff check .
```

## Receiver backends

Receiver-specific logic belongs under:

```text
src/rtkcaster/receivers/
```

New receiver support should implement the `ReceiverBackend` interface rather
than adding receiver-specific code to the NTRIP or web layers.

Please include tests for host-independent logic and document any hardware
assumptions.
