"""Offline engineering replay. No API calls, new training, annotations or clinical scoring."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import subprocess

import numpy as np

from ..scanner import Visit, pool, checked_plan, solve_arrays

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
OUTPUT = ROOT / 'results' / 'agent_views'
SEED = 13322026


def replays():
    raw = subprocess.run(['node', str(HERE / 'recommend.cjs'),
                          str(HERE / 'results/views_01.jsonl'), '--plans'],
                         capture_output=True, encoding='utf-8')
    if raw.returncode:
        raise RuntimeError(raw.stderr)
    answers = [json.loads(line) for line in raw.stdout.splitlines()]
    by_id = {(row['result']['model'], row['case']): row for row in answers}
    assert len(by_id) == len(answers)
    return by_id


def check_case(index, source, cases):
    visit = Visit(source, np.random.default_rng([SEED, index]))
    scout = visit.localize()
    assert len(scout['images']) == 3
    assert np.allclose(scout['frames'] @ [80, 80, 0, 1], [0, 0, 0, 1])
    for case, plan in cases.items():
        # Without the volume attached, only the three localizers and frozen model are available.
        scanner, visit.scanner = visit.scanner, None
        try:
            result = visit.prescribe(plan)
        finally:
            visit.scanner = scanner
        stack = result['stack']
        assert (stack['registration'], stack['strategy']) == ('B', 'C')
        assert (stack['plane'], stack['basis']) == (plan['plane'], plan['basis'])
        assert stack['target']['key'] == plan['target']['key']
        assert stack['target']['side'] == plan['target']['side']
        assert stack['count'] == plan['count'] and stack['thickness'] == plan['thickness']
        assert 1 <= stack['preview'] <= stack['count']
        normal = np.asarray(stack['atlasToScannerRAS'])[:3, :3] @ np.asarray(plan['sliceDirection'])
        assert np.allclose(stack['sliceDirection'], normal, atol=2e-6)
        voxels = visit.scan(result['ticket'])
        nx, ny, nz = stack['matrixColumnsRowsSlices']
        assert len(voxels) == nx * ny * nz and np.isfinite(visit.signal).all()
        assert visit.signal.std() > 0
        layer = stack['preview'] - 1
        center = stack['slices'][layer]['centerRAS']
        from_voxel = visit.affine @ [(nx-1)/2, (ny-1)/2, layer, 1]
        np.testing.assert_allclose(from_voxel[:3], center, atol=1e-4)
        yield dict(input_index=index, case=case, target=plan['target']['key'],
                   plane=stack['plane'], basis=stack['basis'], atlas_layer=plan['preview'],
                   scanner_layer=stack['preview'], count=nz, review=int(stack['review']),
                   search=stack['search'], R_mm=round(center[0], 5), A_mm=round(center[1], 5),
                   S_mm=round(center[2], 5))


def review_checks(inputs):
    """Replay registration only and account for the warning reported for every saved stack."""
    with (OUTPUT / 'stack_checks.csv').open(encoding='utf-8') as f:
        stacks = list(csv.DictReader(f))
    assert len(stacks) == 4*len(inputs)
    flags = Counter()
    out = OUTPUT / 'registration_checks.csv'
    with out.with_suffix('.partial').open('w', encoding='utf-8', newline='') as f:
        writer = None
        for index, source in enumerate(inputs, 1):
            visit = Visit(source, np.random.default_rng([SEED, index]))
            visit.localize()
            v = visit.scouts
            visit.scanner = None
            d = solve_arrays(v['images'], v['pixel_to_scanner'], 'B', prior_weight=1.)['diagnostics']
            checks = [int(r['review']) for r in stacks if int(r['input_index']) == index]
            assert checks == [int(d['review'])]*4
            flags.update(d['flags'])
            row = dict(input_index=index, review=int(d['review']), flags='|'.join(d['flags']),
                       score=round(d['score'], 6), lowest_score=round(min(d['per_plane']), 6),
                       delta_deg=round(d['cnn_delta_deg'], 5), delta_mm=round(d['cnn_delta_mm'], 5),
                       multistart_deg=round(d['multistart_deg'], 5),
                       multistart_mm=round(d['multistart_shift_mm'], 5),
                       contrast_max=round(max(d['probability']), 6))
            if writer is None:
                writer = csv.DictWriter(f, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            if index % 10 == 0 or index == len(inputs):
                print(index, '/', len(inputs), flags, flush=True)
    out.with_suffix('.partial').replace(out)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--all', action='store_true', help='Reconstruct four stacks for each local test input')
    cli.add_argument('--diagnostics', action='store_true', help='Audit the B review flags after an --all run')
    args = cli.parse_args()
    if args.diagnostics:
        return review_checks(pool())
    answers = replays()
    # Same subject & pose, across a named structure and contextual requests.
    cases = {n: answers['gpt-6.2-sol', n]['outcome']['template'] for n in (1, 3, 4, 5)}
    for plan in cases.values():
        checked_plan(plan)
    assert [p['plane'] for p in cases.values()] == ['coronal', 'sagittal', 'axial', 'coronal']
    inputs = pool()
    full = inputs if args.all else inputs[:1]
    print(len(answers), 'replayed API completions.', len(full), 'local scans.', flush=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    groups = Counter()
    out = OUTPUT / ('stack_checks.csv' if args.all else 'sample_checks.csv')
    with out.with_suffix('.partial').open('w', encoding='utf-8', newline='') as f:
        writer = None
        for index, source in enumerate(full, 1):
            for row in check_case(index, source, cases):
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                groups[row['case'], row['review'], row['search']] += 1
            f.flush()
            if index == 1 or index % 10 == 0 or index == len(full):
                print('Verified', index, '/', len(full), flush=True)
    out.with_suffix('.partial').replace(out)
    print('Stacks', sum(groups.values()), groups)


if __name__ == '__main__':
    main()
