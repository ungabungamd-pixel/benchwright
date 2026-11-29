"""Small dense linear algebra (standard library only; no calculators here).

* Gaussian elimination with scaled partial pivoting, determinant, inverse (Burden & Faires 9e Sec. 6.1-6.4)
* least squares by Householder QR (NR3 Sec. 15.4 recommends an orthogonal decomposition over the normal
  equations; Golub & Van Loan style Householder reflections)
"""
from __future__ import annotations

import math

from engcalc.core import CalculationError, RangeError


def as_matrix(flat: list[float], n_rows: int, n_cols: int) -> list[list[float]]:
    if len(flat) != n_rows * n_cols:
        raise RangeError(f"expected {n_rows} x {n_cols} = {n_rows * n_cols} matrix entries, got {len(flat)}",
                         fix="give the matrix row by row as one flat list (row-major order)")
    return [list(map(float, flat[i * n_cols:(i + 1) * n_cols])) for i in range(n_rows)]


def lu_solve(a: list[list[float]], bs: list[list[float]]) -> tuple[list[list[float]], float, float]:
    """Solve A X = B for several right-hand sides (columns of bs given as lists). Returns (solutions, det,
    pivot ratio = min|pivot| / max|pivot| as a cheap conditioning indicator)."""
    n = len(a)
    m = [row[:] for row in a]
    rhs = [b[:] for b in bs]
    scale = [max(abs(v) for v in row) for row in m]
    if any(s == 0.0 for s in scale):
        raise RangeError("the matrix has a row of zeros, so it is singular",
                         fix="check the matrix entries; every equation needs at least one non-zero coefficient")
    det = 1.0
    pivots = []
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(m[i][k]) / scale[i])
        if abs(m[p][k]) <= 1e-300:
            raise RangeError("the matrix is singular (no non-zero pivot): the equations are linearly dependent",
                             fix="remove a redundant equation or correct a coefficient")
        if p != k:
            m[k], m[p] = m[p], m[k]
            scale[k], scale[p] = scale[p], scale[k]
            for r in rhs:
                r[k], r[p] = r[p], r[k]
            det = -det
        piv = m[k][k]
        pivots.append(abs(piv))
        det *= piv
        for i in range(k + 1, n):
            f = m[i][k] / piv
            if f != 0.0:
                row_i, row_k = m[i], m[k]
                for j in range(k, n):
                    row_i[j] -= f * row_k[j]
                for r in rhs:
                    r[i] -= f * r[k]
    sols = []
    for r in rhs:
        x = [0.0] * n
        for i in range(n - 1, -1, -1):
            s = r[i] - sum(m[i][j] * x[j] for j in range(i + 1, n))
            x[i] = s / m[i][i]
        sols.append(x)
    ratio = min(pivots) / max(pivots)
    return sols, det, ratio


def solve(a: list[list[float]], b: list[float]) -> tuple[list[float], float, float]:
    sols, det, ratio = lu_solve(a, [b])
    return sols[0], det, ratio


def inverse(a: list[list[float]]) -> tuple[list[list[float]], float, float]:
    n = len(a)
    eye = [[1.0 if i == j else 0.0 for i in range(n)] for j in range(n)]
    cols, det, ratio = lu_solve(a, eye)
    inv = [[cols[j][i] for j in range(n)] for i in range(n)]
    return inv, det, ratio


def matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def lstsq(x_cols: list[list[float]], y: list[float]) -> tuple[list[float], list[list[float]], float]:
    """Least squares y ~ sum_j beta_j * x_cols[j] by Householder QR.
    Returns (beta, (X^T X)^-1, residual sum of squares)."""
    n = len(y)
    p = len(x_cols)
    if n < p:
        raise RangeError(f"{p} parameters need at least {p} data points, got {n}", fix="give more data points")
    a = [[x_cols[j][i] for j in range(p)] for i in range(n)]
    b = list(y)
    r_diag = []
    for k in range(p):
        norm = math.sqrt(sum(a[i][k] ** 2 for i in range(k, n)))
        if norm == 0.0:
            raise RangeError("the fit is singular: a model column is all zeros or a linear combination of others",
                             fix="use fewer parameters, a lower polynomial degree, or more distinct x values")
        alpha = -norm if a[k][k] > 0 else norm
        v = [0.0] * n
        v[k] = a[k][k] - alpha
        for i in range(k + 1, n):
            v[i] = a[i][k]
        vnorm2 = sum(v[i] ** 2 for i in range(k, n))
        if vnorm2 > 0.0:
            for j in range(k, p):
                s = sum(v[i] * a[i][j] for i in range(k, n))
                f = 2.0 * s / vnorm2
                for i in range(k, n):
                    a[i][j] -= f * v[i]
            s = sum(v[i] * b[i] for i in range(k, n))
            f = 2.0 * s / vnorm2
            for i in range(k, n):
                b[i] -= f * v[i]
        r_diag.append(abs(a[k][k]))
    if min(r_diag) <= max(r_diag) * 1e-13:
        raise RangeError("the fit is numerically singular (columns nearly dependent)",
                         fix="use a lower polynomial degree, centre/scale x, or give more distinct x values")
    beta = [0.0] * p
    for i in range(p - 1, -1, -1):
        s = b[i] - sum(a[i][j] * beta[j] for j in range(i + 1, p))
        beta[i] = s / a[i][i]
    rss = sum(b[i] ** 2 for i in range(p, n))
    # (X^T X)^-1 = R^-1 R^-T
    rinv = [[0.0] * p for _ in range(p)]
    for j in range(p):
        rinv[j][j] = 1.0 / a[j][j]
        for i in range(j - 1, -1, -1):
            rinv[i][j] = -sum(a[i][k] * rinv[k][j] for k in range(i + 1, j + 1)) / a[i][i]
    cov = [[sum(rinv[i][k] * rinv[j][k] for k in range(p)) for j in range(p)] for i in range(p)]
    if not all(math.isfinite(v) for v in beta):
        raise CalculationError("least-squares solution is not finite")
    return beta, cov, rss
