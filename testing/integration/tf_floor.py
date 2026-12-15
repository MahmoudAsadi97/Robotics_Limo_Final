"""Diagnostic floor estimate in the registered camera's optical frame.

Optical axes are right, down, forward. Fit n·p + d = 0 with n pointing up.
For a level floor below the camera, d is the optical centre's height. A single
plane cannot establish yaw, horizontal translation, or the identity of a broad
flat surface. Check the scene and compare independent frames before using it.
"""
import numpy as np


def _seed(points):
    """Deterministic three-point RANSAC with a bounded scoring workload."""
    rng = np.random.RandomState(0)
    a, b, c = points[rng.randint(len(points), size=(3, 1536))]
    normals = np.cross(b - a, c - a)
    length = np.linalg.norm(normals, axis=1)
    # A forward-looking camera sees the floor approximately below it.
    # Exclude tiny triangles and wall hypotheses without prescribing height.
    use = (length > 1e-4) & (np.abs(normals[:, 1]) > .70 * length)
    normals = normals[use] / length[use, None]
    normals[normals[:, 1] > 0] *= -1
    offsets = -np.einsum('ij,ij->i', normals, a[use])
    normals = normals[offsets > 0]
    offsets = offsets[offsets > 0]
    if not len(offsets):
        raise ValueError('No upward-facing floor plane below the camera')

    sample = points[rng.choice(len(points), min(2048, len(points)), replace=False)]
    scores = np.empty(len(offsets))
    for i in range(0, len(offsets), 64):
        block = slice(i, i + 64)
        err = np.einsum('ij,kj->ik', normals[block], sample) + offsets[block, None]
        # Prefer narrow support and penalize points well below a proposed floor.
        scores[block] = (np.maximum(0., .018 - np.abs(err)).sum(axis=1)
                         - .018 * (err < -.04).sum(axis=1))
    best = int(scores.argmax())
    return normals[best], offsets[best]


def fit_floor(z, k):
    """Estimate height in metres and the up vector from one optical Z image.

    Uses the lower two thirds, sampled every fourth pixel. Coverage is the
    fraction of valid sampled points inside the final 12 mm residual band.
    Reject insufficient, narrowly concentrated or inconsistent support.
    """
    z = np.asarray(z)
    k = np.asarray(k, dtype=float)
    if z.shape != (480, 640) or z.dtype.kind not in 'fiu':
        raise ValueError('Expected a 480×640 optical depth array in metres')
    if (k.shape != (4,) or not np.isfinite(k).all() or min(k[:2]) <= 0
            or not 0 <= k[2] < 640 or not 0 <= k[3] < 480):
        raise ValueError('Invalid registered camera intrinsics')
    fx, fy, cx, cy = k
    v, u = np.mgrid[162:480:4, 2:640:4]
    d = z[v, u].astype(float)
    # Limit far-field depth noise. This bound applies to forward depth only.
    valid = np.isfinite(d) & (d > 0) & (d <= 5.)
    v, u, d = v[valid], u[valid], d[valid]
    if d.size < 500:
        raise ValueError('Too few valid depth pixels for floor estimation')
    p = np.column_stack(((u - cx) * d / fx, (v - cy) * d / fy, d))
    if not np.isfinite(p).all():
        raise ValueError('Invalid back-projection')
    normal, height = _seed(p)
    for band in (.024, .016, .012, .012):
        keep = np.abs(np.einsum('ij,j->i', p, normal) + height) <= band
        q = p[keep]
        if len(q) < max(250, .08 * len(p)):
            raise ValueError('Insufficient floor consensus')
        centre = q.mean(axis=0)
        delta = q - centre
        eigenvalues, vectors = np.linalg.eigh(delta.T @ delta / len(q))
        if eigenvalues[1] < .05**2:
            raise ValueError('Floor support is too narrow to estimate tilt')
        normal = vectors[:, 0]
        if normal[1] > 0:
            normal = -normal
        height = -float(normal @ centre)
        if normal[1] > -.70 or height <= 0:
            raise ValueError('Plane is inconsistent with a floor below the camera')

    residual = np.einsum('ij,j->i', p, normal) + height
    keep = np.abs(residual) <= band
    count = int(keep.sum())
    if count < max(250, .08 * len(p)):
        raise ValueError('Insufficient refined floor consensus')
    below = float(np.mean(residual < -.04))
    if below > .05:
        raise ValueError('Too many points below the fitted plane to identify the floor')
    pixels = np.column_stack((u[keep], v[keep]))
    width, rows = np.diff(np.percentile(pixels, [5, 95], axis=0), axis=0)[0]
    if width < 192 or rows < 40:
        raise ValueError('Floor support is too localized in the image')
    errors = residual[keep]
    rms = float(np.sqrt(np.mean(errors**2)))
    if rms > .006:
        raise ValueError('Floor residuals too large for a reliable estimate')
    return dict(height_m=height, up_optical=normal.tolist(),
                inliers=count, valid_samples=int(len(p)), coverage=count / len(p),
                rms_m=rms, p95_abs_m=float(np.percentile(np.abs(errors), 95)),
                inlier_band_m=band, below_fraction=below,
                width_px=float(width), vertical_span_px=float(rows))
