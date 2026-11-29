"""Eigenvalues and eigenvectors of real symmetric matrices (cyclic Jacobi rotations): principal stresses /
moments of inertia of any symmetric tensor, normal modes of K x = lambda x, covariance principal axes."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._linalg import as_matrix
from ._refs import NR3

C_GVL = cite("G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., Johns Hopkins University Press (2013)",
             "Sec. 8.5 (Jacobi methods for the symmetric eigenvalue problem)")
C_NR3_JACOBI = cite(NR3, "Sec. 11.1 (Jacobi transformations of a symmetric matrix)")


def jacobi_eigen(a: list[list[float]], max_sweeps: int = 100) -> tuple[list[float], list[list[float]]]:
    n = len(a)
    A = [row[:] for row in a]
    V = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    norm = math.sqrt(sum(v * v for row in A for v in row)) or 1.0
    for _ in range(max_sweeps):
        off = math.sqrt(sum(A[i][j] ** 2 for i in range(n) for j in range(n) if i != j))
        if off <= 1e-15 * norm:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                apq = A[p][q]
                if abs(apq) <= 1e-300:
                    continue
                theta = (A[q][q] - A[p][p]) / (2.0 * apq)
                t = math.copysign(1.0, theta) / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                for k in range(n):
                    akp, akq = A[k][p], A[k][q]
                    A[k][p], A[k][q] = c * akp - s * akq, s * akp + c * akq
                for k in range(n):
                    apk, aqk = A[p][k], A[q][k]
                    A[p][k], A[q][k] = c * apk - s * aqk, s * apk + c * aqk
                for k in range(n):
                    vkp, vkq = V[k][p], V[k][q]
                    V[k][p], V[k][q] = c * vkp - s * vkq, s * vkp + c * vkq
    else:
        raise RangeError("Jacobi iteration did not converge", fix="check the matrix")
    vals = [A[i][i] for i in range(n)]
    order = sorted(range(n), key=lambda i: vals[i])
    vecs = []
    for i in order:
        v = [V[k][i] for k in range(n)]
        first = next((x for x in v if abs(x) > 1e-12), 1.0)
        if first < 0:
            v = [-x for x in v]
        vecs.append(v)
    return [vals[i] for i in order], vecs


@calculator(
    id="eigen_symmetric",
    title="Eigenvalues and eigenvectors of a symmetric matrix (Jacobi method)",
    description="All eigenvalues (ascending) and unit eigenvectors of a real symmetric n x n matrix (n <= 30), "
                "given row by row: principal values of stress / strain / inertia tensors, principal axes of a "
                "covariance matrix, normal modes of a symmetric stiffness matrix with unit masses.",
    inputs=[Input("matrix", "1", "symmetric matrix row by row (n^2 numbers)", many=True, min_items=1, max_items=900,
                  aliases=("a", "A"))],
    outputs=[Output("eigenvalues", "1", "eigenvalues in ascending order", many=True, sig=12),
             Output("eigenvectors", "1", "unit eigenvectors, one after another in the order of the eigenvalues "
                                         "(n components each; first non-zero component positive)", many=True, sig=10),
             Output("n", "1", "matrix size", integer=True),
             Output("trace_check", "1", "sum of eigenvalues - trace (should be ~0)", sig=3)],
    formula=[("A <- J^T A J with plane rotations chosen to zero a_pq: cot 2phi = (a_qq - a_pp)/(2 a_pq), "
              "t = sgn/(|cot 2phi| + sqrt(cot^2 2phi + 1)); repeat sweeps until off(A) ~ 0", C_GVL)],
    assumptions=["real symmetric matrix (refused otherwise)"],
    citations=[C_GVL, C_NR3_JACOBI],
    confidence="high",
    constraints=[Constraint("the number of entries is a perfect square <= 900",
                            lambda v: math.isqrt(len(v["matrix"])) ** 2 == len(v["matrix"]),
                            fix="give n*n entries row by row")],
    tags=["eigenvalues", "eigenvectors", "principal values", "principal stresses", "symmetric matrix",
          "Jacobi", "modes", "tensor", "principal axes", "covariance"],
    golden=[
        Golden({"matrix": [2, 1, 1, 2]}, {"eigenvalues": [1.0, 3.0],
                                          "eigenvectors": [0.7071067812, -0.7071067812, 0.7071067812, 0.7071067812]},
               rel_tol=1e-9, source="hand: det([[2-l, 1], [1, 2-l]]) = (2 - l)^2 - 1 = 0 -> l = 1, 3; vectors "
                                    "(1, -1)/sqrt 2 and (1, 1)/sqrt 2", kind="hand"),
        Golden({"matrix": [2, -1, 0, -1, 2, -1, 0, -1, 2]},
               {"eigenvalues": [0.5857864376, 2.0, 3.414213562]}, rel_tol=1e-9,
               source="hand: tridiagonal (2, -1): l_k = 2 - 2 cos(k pi/4), k = 1..3 = 2 - sqrt 2, 2, 2 + sqrt 2",
               kind="hand"),
        Golden({"matrix": [1, 2, 3, 4]}, raises="RangeError", source="a non-symmetric matrix is refused", kind="hand"),
    ],
)
def eigen_symmetric(matrix):
    n = math.isqrt(len(matrix))
    a = as_matrix(matrix, n, n)
    scale = max(abs(v) for v in matrix) or 1.0
    for i in range(n):
        for j in range(i + 1, n):
            if abs(a[i][j] - a[j][i]) > 1e-12 * scale:
                raise RangeError(f"the matrix is not symmetric (a[{i}][{j}] = {a[i][j]:g} vs a[{j}][{i}] = "
                                 f"{a[j][i]:g})", fix="give a symmetric matrix (a_ij = a_ji)")
    vals, vecs = jacobi_eigen(a)
    return {"eigenvalues": vals, "eigenvectors": [x for v in vecs for x in v], "n": n,
            "trace_check": sum(vals) - sum(a[i][i] for i in range(n))}
