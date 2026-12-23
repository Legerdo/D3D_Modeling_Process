"""좌우가 분리된 표준 사지에서만 반대편의 영향이 남는지 본다."""
import numpy as np

from scripts.base import need


ROOTS = ("calf", "lowerarm")


def descendants(parents, root):
    group = {root}
    while True:
        more = {name for name, parent in parents.items() if parent in group} - group
        if not more:
            return group
        group.update(more)


def supports(xyz, bones, rows):
    """쌍을 이루는 말단의 계보, 근위 본, 관절 중심을 모두 확인한다."""
    parents = {k: v[0] for k, v in bones.items()}
    for stem in ROOTS:
        for suffix, other in (("_l", "_r"), ("_r", "_l")):
            fixed, moving = stem + suffix, stem + other
            if fixed not in bones or moving not in bones:
                continue
            own, far = descendants(parents, fixed), descendants(parents, moving)
            need(own.isdisjoint(far), "분리 관절의 상하 관계 오류")
            a, b = bones[fixed][1], bones[moving][1]
            delta = np.asarray(a) - b
            need(delta @ delta > 1e-10, "좌우 관절 중심이 겹칩니다.")
            own_side = (xyz - (a + b) / 2) @ delta > .1 * (delta @ delta)
            distal = np.array([sum(w for n, w in row if n in own) for row in rows])
            support = distal + np.array([sum(w for n, w in row if n == parents[fixed]) for row in rows])
            mask = own_side & (distal > .03) & (support >= .85)
            yield fixed, moving, far, mask, support


def clean_weights(data):
    """공용 소체 생성 전용. 관절 양쪽 이음부와 상체의 정상 혼합은 유지한다."""
    original = list(data.weights)
    # 면에서 공유하는 실제 이웃을 쓴다. 공간상 가까운 다른 사지와 혼동하지 않는다.
    a = data.faces.ravel()
    b = np.roll(data.faces, -1, axis=1).ravel()
    src, dst = np.r_[a, b], np.r_[b, a]
    degree = np.bincount(src, minlength=len(original))
    edits = []
    for fixed, moving, far, mask, support in supports(data.xyz, data.bones, original):
        nearby = np.bincount(src, weights=mask[dst], minlength=len(original))
        for i in np.flatnonzero(mask & (support >= .98) & (nearby > degree / 2)):
            row = original[i]
            wrong = sum(w for n, w in row if n in far)
            if not 0 < wrong <= .02:
                continue
            keep = [(n, w) for n, w in row if n not in far]
            total = sum(w for n, w in keep)
            need(total > 0 and data.weights[i] is row, "좌우 가중치 충돌")
            data.weights[i] = [(n, w / total) for n, w in keep]
            edits.append({"vertex": int(i), "side": fixed, "opposite": moving, "removed": float(wrong)})
    return edits
