"""Arranque: python -m dockdash [--host 127.0.0.1] [--port 8080]"""
from __future__ import annotations

import argparse
import os
import sys

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dockdash", description="Panel web para administrar contenedores Docker.")
    parser.add_argument("--host", default="127.0.0.1", help="interfaz de escucha (def. 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)
    if args.host not in LOOPBACK and not os.environ.get("DOCKDASH_TOKEN"):
        print("Error: para escuchar fuera de localhost define DOCKDASH_TOKEN. "
              "Quien accede a este panel controla Docker en el equipo.", file=sys.stderr)
        return 2
    import uvicorn
    uvicorn.run("dockdash.main:app", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
