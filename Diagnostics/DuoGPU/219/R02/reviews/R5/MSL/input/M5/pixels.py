"""Pure CPU comparison. All coordinates are zero-based, top left, x before y."""
from itertools import combinations
import numpy as np

RGBA = "RGBA"


def location(mask):
    if not mask.any():
        return None
    y, x = np.unravel_index(mask.argmax(), mask.shape)
    return [int(x), int(y)]


def bounds(mask):
    if not mask.any():
        return None
    xs = np.flatnonzero(mask.any(axis=0))
    ys = np.flatnonzero(mask.any(axis=1))
    return [int(xs[0]), int(ys[0]), int(xs[-1]), int(ys[-1])]


def stats(delta):
    mask = delta.any(axis=2)
    result = dict(pixels=int(mask.sum()), bbox_xyxy=bounds(mask),
                  channels=delta.max(axis=(0, 1)).tolist(), peak=int(delta.max()))
    if result['peak']:
        y, x, c = np.unravel_index(delta.argmax(), delta.shape)
        result.update(x=int(x), y=int(y), channel=RGBA[c])
    return result


def delta8(a, b):
    d = np.subtract(a, b, dtype=np.int16)
    np.abs(d, out=d)
    return d.astype(np.uint8)


def pair(a, b, ai, bi):
    if np.array_equal(a, b):
        return dict(left=ai, right=bi, pixels=0, bbox_xyxy=None,
                    channels=[0]*4, peak=0)
    row = stats(delta8(a, b))
    x, y = row['x'], row['y']
    return dict(left=ai, right=bi, rgba_left=a[y, x].tolist(),
                rgba_right=b[y, x].tolist(), **row)


def floor(images, labels):
    if len(images) != 5 or len(labels) != 5 or len(set(labels)) != 5:
        raise ValueError("five distinct repeats required")
    low, high = images[0].copy(), images[0].copy()
    for img in images[1:]:
        np.minimum(low, img, out=low)
        np.maximum(high, img, out=high)
    # Exact maximum of the ten same-code absolute deltas, separately for RGBA.
    noise = high - low
    rows = [pair(images[i], images[j], labels[i], labels[j])
            for i, j in combinations(range(5), 2)]
    return low, high, dict(**stats(noise), pairs=rows)


def cross(refs, labels, low, high, value, name):
    """Never widen A's envelope with B. A channel cannot mask another channel."""
    rows = [pair(img, value, label, name) for img, label in zip(refs, labels)]
    excess = delta8(value, np.clip(value, low, high))
    out = stats(excess)
    if out['pixels']:
        x, y = out['x'], out['y']
        out.update(lo=low[y, x].tolist(), hi=high[y, x].tolist(),
                   candidate=value[y, x].tolist())
    # An in-range but previously unseen RGBA tuple isn't evidence of equality.
    novel = np.ones(value.shape[:2], bool)
    different = np.zeros(value.shape[:2], np.uint8)
    for i, (row, img) in enumerate(zip(rows, refs)):
        if not row['pixels']:
            novel.fill(False)
        else:
            mask = (value != img).any(axis=2)
            novel &= mask
            different[mask] |= 1 << i
    detail = dict(run=name, pairs=rows, outside=out, novel=int(novel.sum()),
                  first_novel=location(novel), changed_any=int(np.count_nonzero(different)))
    return detail, dict(excess=excess, novel=novel, against_A=different)


def hits(left, right, fields, ai, bi, output_size):
    """Raw integers, including FP32 bit patterns. No delta threshold or RGB shortcut."""
    if left.shape != right.shape or left.shape[-1] != len(fields):
        raise ValueError("hit layout mismatch")
    h, w, _ = left.shape
    if len(fields) > 16:
        raise ValueError("field mask exceeds u16")
    flags = np.zeros((h, w), np.uint16)
    changed = {}
    for i, key in enumerate(fields):
        diff = left[..., i] != right[..., i]
        count = int(diff.sum())
        if count:
            changed[key] = count
            flags[diff] |= 1 << i
    mask = flags != 0
    row = dict(left=ai, right=bi, pixels=int(mask.sum()), fields=changed,
               bbox_xyxy=bounds(mask))
    if row["pixels"]:
        x, y = location(mask)
        ow, oh = output_size
        row.update(x=x, y=y, left_words=left[y, x].tolist(), right_words=right[y, x].tolist(),
                   approx_output_center=[(2*x+1)*ow//(2*w), (2*y+1)*oh//(2*h)])
    return row, flags
