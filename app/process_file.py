from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.estimator import estimate_cad_file
from app.main import resolve_cad_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate manufacturing cost for a local CAD mesh file.")
    parser.add_argument("filename", help="CAD mesh filename or relative path inside the project directory.")
    parser.add_argument("--material", default="Aluminum 6061")
    parser.add_argument("--quantity", type=int, default=1)
    parser.add_argument("--currency", default="USD")
    parser.add_argument("--no-llm", action="store_true", help="Use the local heuristic estimator.")
    args = parser.parse_args()

    file_path = resolve_cad_file(args.filename)
    result = estimate_cad_file(
        file_path=Path(file_path),
        material=args.material,
        quantity=args.quantity,
        currency=args.currency,
        use_llm=not args.no_llm,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
