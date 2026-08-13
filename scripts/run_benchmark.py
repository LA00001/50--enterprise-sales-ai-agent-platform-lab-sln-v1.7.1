from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='reports/latest_benchmark_v1.6.8.json')
    args = parser.parse_args()
    app = EnterpriseSalesApplication()
    try:
        report = app.benchmark()
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        app.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
