"""More statistics for comparing test results: F-test for two variances, one-way ANOVA (several settings /
batches), paired t-test (before/after on the same parts) and the inverse-variance weighted mean of results
with different uncertainties."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._refs import C_EH_CI, C_EH_TTABLE, NIST_EH, NIST_EH_URL
from ._special import chi2_cdf, f_cdf, f_ppf, t_cdf, t_ppf

C_EH_FTEST = cite(NIST_EH, "Sec. 1.3.5.9 (F-test for equality of two variances)",
                  url=NIST_EH_URL + "eda/section3/eda359.htm")
C_EH_ANOVA = cite(NIST_EH, "Sec. 7.4.3.3 (the ANOVA table and tests of hypotheses about means) and Sec. 7.4.3.4 "
                           "(1-way ANOVA calculations)", url=NIST_EH_URL + "prc/section4/prc433.htm")
C_AS_F = cite("M. Abramowitz, I. A. Stegun (eds.), Handbook of Mathematical Functions, NBS Applied Mathematics "
              "Series 55 (1964)", "Sec. 26.6 (F distribution: Q(F|v1,v2) = I_x(v2/2, v1/2), x = v2/(v2 + v1 F))")
C_BEVINGTON = cite("P. R. Bevington, D. K. Robinson, Data Reduction and Error Analysis for the Physical Sciences, "
                   "3rd ed., McGraw-Hill (2003)", "Ch. 4 (weighted mean of data with non-uniform uncertainties: "
                   "mu = sum(x/s^2)/sum(1/s^2), s_mu^2 = 1/sum(1/s^2))")
C_BIRGE = cite("R. T. Birge, The calculation of errors by the method of least squares, Physical Review 40, 207-227 "
               "(1932)", "internal vs external consistency (Birge ratio sqrt(chi^2/(n - 1)))")


def _mean_sd(x):
    n = len(x)
    m = math.fsum(x) / n
    return m, math.sqrt(math.fsum((v - m) ** 2 for v in x) / (n - 1))


@calculator(
    id="f_test_variances",
    title="F-test: are two variances (scatters) different?",
    description="Compares the standard deviations of two independent samples (e.g. dimensional scatter of two "
                "printers, two suppliers): F = s1^2 / s2^2, its two-sided p-value, the lower/upper critical values "
                "and the decision at significance alpha.",
    inputs=[Input("std1", "1", "standard deviation of sample 1", gt=0), Input("n1", "1", "size of sample 1",
                                                                             integer=True, min=2),
            Input("std2", "1", "standard deviation of sample 2", gt=0), Input("n2", "1", "size of sample 2",
                                                                             integer=True, min=2),
            Input("alpha", "1", "significance level", default=0.05, default_note="5 % (NIST e-Handbook 1.3.5.9)",
                  gt=0, lt=0.5)],
    outputs=[Output("f_statistic", "1", "s1^2 / s2^2", sig=8),
             Output("f_critical_lower", "1", "F(alpha/2; n1-1, n2-1)", sig=6),
             Output("f_critical_upper", "1", "F(1 - alpha/2; n1-1, n2-1)", sig=6),
             Output("p_value", "1", "two-sided p-value", sig=6),
             Output("variances_differ", "bool", "true if F is outside the critical values")],
    formula=["F = s1^2 / s2^2 with (n1 - 1, n2 - 1) degrees of freedom",
             ("P(F <= x) = I_z(v1/2, v2/2), z = v1 x / (v1 x + v2)", C_AS_F)],
    assumptions=["independent samples from normal populations (the F-test is sensitive to non-normality)"],
    citations=[C_EH_FTEST, C_AS_F],
    confidence="high",
    tags=["F test", "variance test", "compare variances", "compare standard deviations", "precision", "scatter",
          "repeatability", "F distribution"],
    golden=[
        Golden({"std1": 65.54909, "n1": 240, "std2": 61.85425, "n2": 240},
               {"f_statistic": 1.123037, "f_critical_lower": 0.7756, "f_critical_upper": 1.2894,
                "variances_differ": False}, rel_tol=1e-5, tol={"f_critical_lower": 1e-4, "f_critical_upper": 1e-4},
               source="NIST e-Handbook 1.3.5.9 (JAHANMI2.DAT ceramic strength): F = 1.123037, critical values 0.7756 "
                      "and 1.2894, H0 not rejected", kind="published"),
        Golden({"std1": 2, "n1": 11, "std2": 1, "n2": 11}, {"f_statistic": 4.0}, rel_tol=1e-12,
               source="hand: F = 2^2/1^2 = 4", kind="hand"),
    ],
)
def f_test_variances(std1, n1, std2, n2, alpha):
    d1, d2 = n1 - 1, n2 - 1
    f = std1 ** 2 / std2 ** 2
    lo, hi = f_ppf(alpha / 2, d1, d2), f_ppf(1 - alpha / 2, d1, d2)
    c = f_cdf(f, d1, d2)
    return {"f_statistic": f, "f_critical_lower": lo, "f_critical_upper": hi, "p_value": min(1.0, 2 * min(c, 1 - c)),
            "variances_differ": f < lo or f > hi}


@calculator(
    id="one_way_anova",
    title="One-way ANOVA: do several groups (settings, batches) have the same mean?",
    description="Analysis of variance for k groups of measurements (e.g. part strength at three print temperatures): "
                "treatment and error sums of squares, mean squares, F statistic, p-value, critical F and the group "
                "means. Give all values in one list and the size of each group in order.",
    inputs=[Input("values", "1", "all observations, group after group", many=True, min_items=3, max_items=100000),
            Input("group_sizes", "1", "number of observations in each group, in order", many=True, min_items=2,
                  max_items=1000, integer=True, min=1),
            Input("alpha", "1", "significance level", default=0.05, default_note="5 %", gt=0, lt=0.5)],
    outputs=[Output("f_statistic", "1", "MST / MSE", sig=6), Output("p_value", "1", "P(F > f_statistic)", sig=6),
             Output("f_critical", "1", "F(1 - alpha; k - 1, N - k)", sig=5),
             Output("ss_treatment", "1", "sum of squares between groups SST", sig=8),
             Output("ss_error", "1", "sum of squares within groups SSE", sig=8),
             Output("ms_treatment", "1", "SST / (k - 1)", sig=8), Output("ms_error", "1", "SSE / (N - k)", sig=8),
             Output("df_treatment", "1", "k - 1", integer=True), Output("df_error", "1", "N - k", integer=True),
             Output("group_means", "1", "mean of each group", many=True, sig=8),
             Output("means_differ", "bool", "true if F > F_critical")],
    formula=["SST = sum n_i (ybar_i - ybar)^2, SSE = sum sum (y_ij - ybar_i)^2",
             "MST = SST/(k - 1), MSE = SSE/(N - k), F = MST/MSE with (k - 1, N - k) degrees of freedom"],
    assumptions=["independent, normally distributed observations with equal variances in all groups"],
    citations=[C_EH_ANOVA, C_AS_F],
    confidence="high",
    constraints=[Constraint("sum(group_sizes) = number of values",
                            lambda v: sum(v["group_sizes"]) == len(v["values"]),
                            fix="the group sizes must add up to the number of values")],
    tags=["ANOVA", "analysis of variance", "compare means", "several groups", "F test", "design of experiments",
          "DOE", "factor", "treatment"],
    golden=[
        Golden({"values": [6.9, 5.4, 5.8, 4.6, 4.0, 8.3, 6.8, 7.8, 9.2, 6.5, 8.0, 10.5, 8.1, 6.9, 9.3],
                "group_sizes": [5, 5, 5]},
               {"ss_treatment": 27.897, "ss_error": 17.452, "ms_treatment": 13.949, "ms_error": 1.454,
                "f_statistic": 9.59, "f_critical": 3.89, "group_means": [5.34, 7.72, 8.56], "means_differ": True},
               rel_tol=1e-4, tol={"ms_error": 4e-4, "f_statistic": 1e-3, "f_critical": 2e-3},
               source="NIST e-Handbook 7.4.3.3 / 7.4.3.4 (three temperatures, 5 replicates): SST 27.897, SSE 17.452, "
                      "MST 13.949, MSE 1.454, F = 9.59, F(0.05; 2, 12) = 3.89, means 5.34, 7.72, 8.56",
               kind="published"),
        Golden({"values": [1, 2, 3, 1, 2, 3], "group_sizes": [3, 3]}, {"f_statistic": 0.0, "ss_error": 4.0},
               rel_tol=1e-12, abs_tol=1e-12,
               source="hand: identical groups -> SST = 0, F = 0; SSE = 2*(1 + 0 + 1) = 4", kind="hand"),
    ],
)
def one_way_anova(values, group_sizes, alpha):
    k, n = len(group_sizes), len(values)
    if n - k < 1:
        raise RangeError("not enough observations: N - k must be at least 1", fix="replicate the measurements")
    groups, i = [], 0
    for sz in group_sizes:
        groups.append(values[i:i + sz])
        i += sz
    gm = math.fsum(values) / n
    means = [math.fsum(g) / len(g) for g in groups]
    sst = math.fsum(len(g) * (m - gm) ** 2 for g, m in zip(groups, means))
    sse = math.fsum((v - m) ** 2 for g, m in zip(groups, means) for v in g)
    dft, dfe = k - 1, n - k
    mst, mse = sst / dft, sse / dfe
    if mse == 0:
        raise RangeError("there is no scatter within the groups (SSE = 0): F is undefined",
                         fix="the observations within each group must vary")
    f = mst / mse
    fc = f_ppf(1 - alpha, dft, dfe)
    return {"f_statistic": f, "p_value": 1 - f_cdf(f, dft, dfe), "f_critical": fc, "ss_treatment": sst,
            "ss_error": sse, "ms_treatment": mst, "ms_error": mse, "df_treatment": dft, "df_error": dfe,
            "group_means": means, "means_differ": f > fc}


@calculator(
    id="paired_t_test",
    title="Paired t-test: before/after or two methods on the same parts",
    description="Tests whether the mean difference between paired measurements (same specimens measured before and "
                "after a treatment, or by two gauges) is zero: mean difference, its confidence interval, t, p-value.",
    inputs=[Input("before", "1", "first measurement of each pair", many=True, min_items=2, max_items=100000,
                  aliases=("x1", "a")),
            Input("after", "1", "second measurement of each pair (same order)", many=True, min_items=2,
                  max_items=100000, aliases=("x2", "b")),
            Input("confidence", "%", "confidence level", default="95 %", default_note="95 %", min=50, lt=100, range_note="confidence levels are 50 to 99.99 %", fix="write the level in percent, e.g. '95 %' (a bare 0.95 means 0.95 %)")],
    outputs=[Output("mean_difference", "1", "mean of (after - before)", sig=10),
             Output("std_difference", "1", "standard deviation of the differences", sig=8),
             Output("t_statistic", "1", "mean_difference / (s_d / sqrt(n))", sig=8),
             Output("df", "1", "n - 1", integer=True), Output("p_value", "1", "two-sided p-value", sig=6),
             Output("ci_lower", "1", "lower confidence limit of the mean difference", sig=8),
             Output("ci_upper", "1", "upper confidence limit of the mean difference", sig=8),
             Output("significant", "bool", "true if the interval excludes 0")],
    formula=["d_i = after_i - before_i", "t = dbar / (s_d / sqrt(n)), df = n - 1",
             "CI: dbar +- t(1 - alpha/2, n - 1) s_d / sqrt(n)"],
    assumptions=["differences approximately normal and independent between pairs"],
    citations=[C_EH_CI, C_EH_TTABLE],
    confidence="high",
    constraints=[Constraint("before and after have the same length", lambda v: len(v["before"]) == len(v["after"]),
                            fix="give one 'after' value for every 'before' value")],
    tags=["paired t test", "before after", "matched pairs", "gauge comparison", "difference", "hypothesis test"],
    golden=[
        Golden({"before": [10, 12, 9, 11], "after": [11, 14, 10, 13]},
               {"mean_difference": 1.5, "std_difference": 0.5773502692, "t_statistic": 5.196152423, "df": 3},
               rel_tol=1e-9, source="hand: d = 1, 2, 1, 2; mean 1.5; s = sqrt(4*0.25/3) = 0.57735; t = 1.5/(0.57735/"
                                    "2) = 5.19615", kind="hand"),
        Golden({"before": [5, 5, 5], "after": [6, 7, 8]}, {"mean_difference": 2.0, "t_statistic": 3.464101615},
               rel_tol=1e-9, source="hand: d = 1, 2, 3: mean 2, s = 1, t = 2/(1/sqrt(3)) = 3.4641", kind="hand"),
    ],
)
def paired_t_test(before, after, confidence):
    d = [b - a for a, b in zip(before, after)]
    n = len(d)
    m, s = _mean_sd(d)
    if s == 0:
        raise RangeError("all differences are identical (s_d = 0): the t statistic is undefined",
                         fix="the test needs scatter in the differences")
    se = s / math.sqrt(n)
    t = m / se
    tc = t_ppf(1 - (1 - confidence / 100) / 2, n - 1)
    lo, hi = m - tc * se, m + tc * se
    return {"mean_difference": m, "std_difference": s, "t_statistic": t, "df": n - 1,
            "p_value": min(1.0, 2 * t_cdf(-abs(t), n - 1)), "ci_lower": lo, "ci_upper": hi,
            "significant": lo > 0 or hi < 0}


@calculator(
    id="weighted_mean",
    title="Weighted mean of results with different uncertainties (inverse-variance) + consistency",
    description="Combines several measurements of the same quantity, each with its own standard uncertainty: the "
                "inverse-variance weighted mean, its uncertainty, chi-square and Birge ratio (are the results "
                "consistent with their stated uncertainties?).",
    inputs=[Input("values", "1", "the individual results", many=True, min_items=2, max_items=10000),
            Input("uncertainties", "1", "standard uncertainty of each result (same unit)", many=True, min_items=2,
                  max_items=10000, gt=0)],
    outputs=[Output("weighted_mean", "1", "sum(x/u^2) / sum(1/u^2)", sig=10),
             Output("uncertainty", "1", "1 / sqrt(sum(1/u^2)) (internal)", sig=6),
             Output("chi_square", "1", "sum((x - mean)^2 / u^2)", sig=6),
             Output("birge_ratio", "1", "sqrt(chi^2 / (n - 1)); > 1 means scatter larger than the uncertainties",
                    sig=5),
             Output("p_consistent", "1", "P(chi^2 >= observed) for n - 1 dof", sig=5),
             Output("weights_percent", "%", "relative weight of each result", many=True, sig=4)],
    formula=[("mu = sum(x_i / u_i^2) / sum(1/u_i^2), u_mu = (sum 1/u_i^2)^(-1/2)", C_BEVINGTON),
             ("Birge ratio R_B = sqrt(chi^2/(n - 1))", C_BIRGE)],
    assumptions=["independent results of the same quantity with correctly stated (Gaussian) standard uncertainties"],
    citations=[C_BEVINGTON, C_BIRGE],
    confidence="high",
    constraints=[Constraint("values and uncertainties have the same length",
                            lambda v: len(v["values"]) == len(v["uncertainties"]), fix="one uncertainty per value")],
    tags=["weighted mean", "weighted average", "inverse variance", "combine measurements", "Birge ratio",
          "consistency", "chi-square"],
    golden=[
        Golden({"values": [10, 12], "uncertainties": [1, 2]},
               {"weighted_mean": 10.4, "uncertainty": 0.894427191, "chi_square": 0.8, "birge_ratio": 0.894427191,
                "weights_percent": [80.0, 20.0]}, rel_tol=1e-9,
               source="hand: w = 1, 0.25: mean = (10 + 3)/1.25 = 10.4; u = 1/sqrt(1.25) = 0.894427; chi2 = 0.4^2/1 + "
                      "1.6^2/4 = 0.8; R_B = sqrt(0.8/1)", kind="hand"),
        Golden({"values": [5, 5, 5], "uncertainties": [3, 3, 3]}, {"weighted_mean": 5.0, "uncertainty": 1.732050808,
                                                                   "chi_square": 0.0},
               rel_tol=1e-9, abs_tol=1e-12, source="hand: equal weights: mean 5, u = 3/sqrt(3) = 1.7320508", kind="hand"),
    ],
)
def weighted_mean(values, uncertainties):
    w = [1.0 / u ** 2 for u in uncertainties]
    sw = math.fsum(w)
    m = math.fsum(wi * x for wi, x in zip(w, values)) / sw
    chi2 = math.fsum(wi * (x - m) ** 2 for wi, x in zip(w, values))
    n = len(values)
    return {"weighted_mean": m, "uncertainty": 1.0 / math.sqrt(sw), "chi_square": chi2,
            "birge_ratio": math.sqrt(chi2 / (n - 1)), "p_consistent": 1.0 - chi2_cdf(chi2, n - 1) if chi2 > 0 else 1.0,
            "weights_percent": [wi / sw * 100.0 for wi in w]}
