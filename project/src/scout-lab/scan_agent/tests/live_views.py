"""Explicit, paid smoke check of the two models, only synthetic text, no images or user data."""
import argparse
import json
from pathlib import Path

from .. import openai_intent as ai


# Expected outputs are app design checks for these examples, not expert ground truth.
CASES = [
    ('我想看海马', 'hippocampus', 'coronal', 'both'),
    ('我需要左侧丘脑的冠状位信息，层厚两毫米', 'thalamus', 'coronal', 'left'),
    ('只看脑干', 'brainstem', 'sagittal', 'none'),
    ('双侧丘脑', 'thalamus', 'axial', 'both'),
    ('希望一张图里能比较两侧丘脑各自的上缘和下缘', 'thalamus', 'coronal', 'both'),
    ('想了解分泌褪黑素的部位', 'pineal', 'sagittal', 'none'),
    ('我想要冠状位的信息', None, 'coronal', 'none'),
    ('先别扫描，我没有确定要看什么', None, 'none', 'none'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int, choices=range(1, len(CASES)+1), default=len(CASES))
    parser.add_argument('--resume', action='store_true', help='Only request previously missing examples')
    opts = parser.parse_args()
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if opts.resume:
        for raw in opts.output.read_text(encoding='utf-8').splitlines():
            row = json.loads(raw)
            assert row['prompt'] == CASES[row['case']-1][0]
            done.add((row['result']['model'], row['case']))
    with opts.output.open('a' if opts.resume else 'x', encoding='utf-8') as f:
        for model in ai.MODELS:
            for i, (q, key, plane, side) in enumerate(CASES[:opts.limit], 1):
                if (model, i) in done:
                    continue
                expected = dict(target=key, plane=plane, side=side)
                try:
                    result = ai.infer(q, model)
                except ValueError as error:
                    print(model, i, str(error), flush=True)
                    if str(error) == ai.INVALID:
                        continue
                    break
                print(model, i, result, flush=True)
                print(json.dumps(dict(case=i, prompt=q, expected=expected, result=result),
                                 ensure_ascii=False), file=f, flush=True)


if __name__ == '__main__':
    main()
