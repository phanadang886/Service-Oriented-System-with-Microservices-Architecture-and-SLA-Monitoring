"""Print a Locust result JSON as a table (wraps load/report summary)."""
import json
import sys


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else 'load/.result.week3.json'
    with open(path, encoding='utf-8') as source:
        data = json.load(source)
    config = data['config']
    print('config', config)
    print('finished', data['finished_at'])
    summary = data['summary']
    print('rps', round(summary['rps'], 1), 'p95', summary['p95'], 'fail', round(summary['fail_ratio'], 4))
    print()
    print(f"{'endpoint':45} {'req':>7} {'fail':>6} {'p95 ms':>7}")
    for row in summary['rows']:
        print(f"{row['name']:45} {row['requests']:7} {row['failures']:6} {row['p95']:7}")
    print()
    print('samples', len(data['samples']))
    print(f"{'t s':>5} {'users':>6} {'rps':>7} {'p95':>6} {'fail':>6}")
    for sample in data['samples']:
        print(f"{sample['second']:5} {sample['users'] or 0:6} {sample['rps']:7.1f} {sample['p95']:6} {sample['fail_ratio']:6.3f}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
