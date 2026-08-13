from __future__ import annotations

import asyncio
import json

from enterprise_sales_ai_lab.resilience import CircuitBreaker, retry_async


async def main():
    attempts = 0

    async def flaky():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ConnectionError('synthetic_dependency_failure')
        return {'status': 'recovered'}

    value, retries = await retry_async(flaky, attempts=3, base_delay=0.01, timeout=1)
    breaker = CircuitBreaker(threshold=2, reset_seconds=0.01)
    breaker.failure(); breaker.failure()
    report = {
        'disclaimer': 'Deterministic resilience drill, not a production incident.',
        'retry_result': value,
        'retries': retries,
        'circuit_open_after_threshold': not breaker.allow(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
