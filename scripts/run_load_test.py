from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import time
import urllib.request
import uuid
from pathlib import Path


def request_json(url: str, payload: dict | None = None, timeout: float = 30.0):
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(
        url,
        data=data,
        headers={'Content-Type': 'application/json'},
        method='GET' if payload is None else 'POST',
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode('utf-8'))


def submit_and_wait(base: str, index: int, deadline_seconds: float):
    payload = {
        'account_id': f'acc-00{1 + index % 4}',
        'goal': 'Подготовить brief и план пилота с подтверждёнными evidence',
        'strategy': 'parallel_reflection',
        'runtime': 'custom_async',
        'idempotency_key': f'load-{uuid.uuid4()}',
    }
    started = time.perf_counter()
    status, accepted = request_json(base + '/api/runs', payload)
    run_id = accepted['run_id']
    deadline = time.monotonic() + deadline_seconds
    row = accepted
    while time.monotonic() < deadline:
        _, row = request_json(base + f'/api/runs/{run_id}')
        if row['status'] in {'completed', 'failed'}:
            break
        time.sleep(0.05)
    latency_ms = (time.perf_counter() - started) * 1000
    return {
        'http_status': status,
        'run_id': run_id,
        'terminal_status': row.get('status'),
        'latency_ms': latency_ms,
        'error': row.get('error'),
        'tool_calls': row.get('metrics', {}).get('tool_calls', 0),
    }


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        raise ValueError("percentile_requires_values")
    if len(ordered) == 1:
        return ordered[0]
    fraction = max(0.0, min(1.0, float(fraction)))
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8144')
    parser.add_argument('--requests', type=int, default=60)
    parser.add_argument('--concurrency', type=int, default=12)
    parser.add_argument('--deadline', type=float, default=30.0)
    parser.add_argument('--output', default='reports/latest_load_completion_v1.6.8.json')
    args = parser.parse_args()
    wall_started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(args.concurrency) as executor:
        rows = list(executor.map(lambda i: submit_and_wait(args.url, i, args.deadline), range(args.requests)))
    wall_seconds = time.perf_counter() - wall_started
    latencies = [row['latency_ms'] for row in rows]
    completed = sum(row['terminal_status'] == 'completed' for row in rows)
    failed = [row for row in rows if row['terminal_status'] != 'completed']
    report = {
        'disclaimer': 'Synthetic local end-to-end workflow test; not a production SLA or multi-region benchmark.',
        'requests': len(rows),
        'concurrency': args.concurrency,
        'completed': completed,
        'failed': len(failed),
        'completion_rate': completed / max(1, len(rows)),
        'wall_seconds': round(wall_seconds, 3),
        'throughput_workflows_per_second': round(len(rows) / max(wall_seconds, 1e-9), 3),
        'latency_ms': {
            'mean': round(statistics.fmean(latencies), 3),
            'median': round(statistics.median(latencies), 3),
            'p95': round(percentile(latencies, 0.95), 3),
            'p99': round(percentile(latencies, 0.99), 3),
            'max': round(max(latencies), 3),
        },
        'failed_samples': failed[:5],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == '__main__':
    raise SystemExit(main())
