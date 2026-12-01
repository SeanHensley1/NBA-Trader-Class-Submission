"""Compatibility launcher for the standalone authorization diagnostic."""
from scripts.diagnostics.verify_openai_auth import main

if __name__ == '__main__':
    raise SystemExit(main())
