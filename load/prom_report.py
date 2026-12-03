"""Cross-check a Locust run against Prometheus over the same window.

    python load/prom_report.py load/.result.week3.json

Phase boundaries are taken from the recorded phase config, so the numbers
always line up with the run they claim to describe.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import urlopen

PROM = 'http://127.0.0.1:9090/api/v1/'
SERVICES = '(auth|catalog|booking|notification)_service_http_requests_total'

P95 = ('histogram_quantile(0.95, sum by (job, le) '
       '(rate({__name__=~"(auth|catalog|booking|notification)_service_http_request_duration_seconds_bucket"}[1m])))')
ERRORS = (f'(sum by (job) (rate({{__name__=~"{SERVICES}",status=~"5.."}}[1m])) '
          f'/ sum by (job) (rate({{__name__=~"{SERVICES}"}}[1m])) * 100)')
FRESHNESS = 'histogram_quantile(0.95, sum by (le) (rate(notification_freshness_seconds_bucket[2m])))'


def range_query(expr: str, start: int, end: int, step: str = '30s') -> list[dict]:
    with urlopen(PROM + 'query_range?' + urlencode({
        'query': expr, 'start': start, 'end': end, 'step': step,
    }), timeout=20) as response:
        return json.load(response)['data']['result']


def instant(expr: str) -> list[dict]:
    with urlopen(PROM + 'query?' + urlencode({'query': expr}), timeout=20) as response:
        return json.load(response)['data']['result']


def peak(rows: list[dict]) -> float | None:
    values = [float(value) for row in rows for _, value in row['values'] if value == value]
    return max(values) if values else None


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else 'load/.result.week3.json'
    with open(path, encoding='utf-8') as source:
        result = json.load(source)
    config = result['config']
    end = int(datetime.fromisoformat(result['finished_at']).timestamp())
    start = end - config['ramp_seconds'] - config['hold_seconds'] - config['ramp2_seconds']
    ramp1_end = start + config['ramp_seconds']
    hold_end = ramp1_end + config['hold_seconds']

    phases = {
        'ramp1': (start, ramp1_end),
        'hold': (ramp1_end, hold_end),
        'ramp2': (hold_end, end),
    }

    headline = result['summary']
    print(f"Locust: {headline['rps']:.1f} rps, p95 {headline['p95']:.0f} ms, "
          f"{headline['fail_ratio']:.2%} failed, {config['base_users']}->{config['peak_users']} users")

    for label, (begin, finish) in phases.items():
        print(f'\n== {label} ({finish - begin}s) ==')
        for row in range_query(P95, begin, finish):
            value = peak([row])
            if value is not None:
                print(f"   {row['metric']['job']:14} p95 peak {value * 1000:7.0f} ms")
        for row in range_query(ERRORS, begin, finish):
            value = peak([row])
            if value:
                print(f"   {row['metric']['job']:14} 5xx peak {value:6.2f}%")
        value = peak(range_query(FRESHNESS, begin, finish))
        print(f"   notification   freshness p95 peak {value:.1f} s" if value is not None else '   notification   no samples')

    print('\n== Whole run ==')
    for name, expr in (
        ('queue length max', 'max_over_time(redis_queue_length[20m])'),
        ('events sent', 'sum(increase(notification_events_total{outcome="sent"}[20m]))'),
        ('events dead letter', 'sum(increase(notification_events_total{outcome="dead_letter"}[20m]))'),
    ):
        rows = instant(expr)
        print(f"   {name:22} {[round(float(r['value'][1]), 1) for r in rows]}")

    print('\n== Peak CPU cores / memory MiB per service ==')
    cpu = instant('max_over_time(sum by (container_label_com_docker_compose_service) '
                  '(rate(container_cpu_usage_seconds_total{name=~".+"}[2m]))[20m:30s])')
    memory = instant('max_over_time(sum by (container_label_com_docker_compose_service) '
                     '(container_memory_working_set_bytes{name=~".+"})[20m:30s])')
    cpu_map = {row['metric'].get('container_label_com_docker_compose_service'): float(row['value'][1]) for row in cpu}
    mem_map = {row['metric'].get('container_label_com_docker_compose_service'): float(row['value'][1]) for row in memory}
    for name in sorted(cpu_map, key=lambda key: cpu_map[key] or 0, reverse=True):
        print(f"   {str(name):24} {cpu_map[name]:5.2f} cores  {mem_map.get(name, 0) / 1048576:6.1f} MiB")
    return 0


if __name__ == '__main__':
    sys.exit(main())
