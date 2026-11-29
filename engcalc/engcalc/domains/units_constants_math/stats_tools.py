"""Statistics for test data: descriptive statistics, normal / t / chi-square distributions, confidence intervals,
t-tests, chi-square variance test, Grubbs outlier test, process capability, GUM measurement uncertainty, binomial
/ Poisson / Weibull probabilities and sample-size planning. Values are plain numbers in one consistent unit."""
from __future__ import annotations

import math
import statistics

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, fmt_number

from . import _datasets as D
from ._refs import (C_AS_BINOM, C_AS_CHI, C_AS_NORMAL, C_AS_T, C_DLMF_BETA, C_DLMF_GAMMA, C_DLMF_GAMMAFN,
                    C_EH_BINOM, C_EH_CAPABILITY, C_EH_CHI_VAR, C_EH_CHIDIST, C_EH_CHITABLE, C_EH_CI, C_EH_GRUBBS,
                    C_EH_LOCATION, C_EH_NORMAL, C_EH_POISSON, C_EH_SCALE, C_EH_SKEW, C_EH_T2, C_EH_TDIST,
                    C_EH_TTABLE, C_EH_WEIBULL, C_GUM_COMB, C_GUM_TYPEB, C_GUM_WS, C_NR3_SPECIAL, C_STRD_UNIV,
                    NIST_EH, NIST_EH_URL)
from ._special import (binom_cdf, binom_pmf, chi2_cdf, chi2_ppf, norm_cdf, norm_ppf, poisson_cdf, poisson_pmf,
                       t_cdf, t_ppf)

C_HYNDMAN = cite("R. J. Hyndman, Y. Fan, Sample quantiles in statistical packages, The American Statistician "
                 "50(4), 361-365 (1996)", "Definition 7 (linear interpolation between order statistics, "
                 "p(k) = (k - 1)/(n - 1))")
C_EH_SAMPLESIZE = cite(NIST_EH, "Sec. 7.2.2.2 (sample sizes required: N = (z_1-a/2 + z_1-b)^2 (sigma/delta)^2, "
                                "t-iteration when sigma is estimated)", url=NIST_EH_URL + "prc/section2/prc222.htm")
_INF_DOF = 1e6


def _mean(x: list[float]) -> float:
    return math.fsum(x) / len(x)


# ================================================================================================ descriptive
@calculator(
    id="descriptive_statistics",
    title="Descriptive statistics of a data set: mean, median, std dev, quartiles, skewness ...",
    description="Summary statistics of measured data (test results, print dimensions, sensor logs): count, mean, "
                "median, sample and population standard deviation, variance, min, max, range, quartiles, "
                "coefficient of variation, standard error of the mean, RMS, skewness, kurtosis and lag-1 "
                "autocorrelation. Accurate for data with a large common offset (two-pass, compensated sums).",
    inputs=[Input("data", "1", "the data values (plain numbers in one unit)", many=True, min_items=2,
                  max_items=100000, aliases=("values", "x"))],
    outputs=[Output("n", "1", "number of values", integer=True), Output("mean", "1", "arithmetic mean", sig=12),
             Output("median", "1", "median", sig=12),
             Output("std", "1", "sample standard deviation s (n - 1 denominator)", sig=12),
             Output("variance", "1", "sample variance s^2", sig=12),
             Output("std_population", "1", "population standard deviation (n denominator)", sig=12),
             Output("minimum", "1", "smallest value", sig=12), Output("maximum", "1", "largest value", sig=12),
             Output("range", "1", "max - min", sig=12), Output("sum", "1", "sum of the values", sig=12),
             Output("q1", "1", "first quartile (Hyndman-Fan type 7)", sig=12),
             Output("q3", "1", "third quartile (Hyndman-Fan type 7)", sig=12),
             Output("cv_percent", "%", "coefficient of variation s / |mean| * 100"),
             Output("sem", "1", "standard error of the mean s / sqrt(n)", sig=10),
             Output("rms", "1", "root mean square sqrt(sum x^2 / n)", sig=12),
             Output("skewness", "1", "Fisher-Pearson skewness g1 (s with n denominator)", sig=8),
             Output("skewness_adjusted", "1", "adjusted skewness G1 = sqrt(n(n-1))/(n-2) g1 (0 for n < 3)", sig=8),
             Output("kurtosis_excess", "1", "excess kurtosis m4 / m2^2 - 3 (normal distribution = 0)", sig=8),
             Output("autocorrelation_lag1", "1", "lag-1 autocorrelation sum (y_i - m)(y_i+1 - m) / sum (y_i - m)^2",
                    sig=10)],
    formula=["mean = sum y / n", "s^2 = sum (y - mean)^2 / (n - 1)", "g1 = [sum (y - mean)^3 / n] / s_n^3",
             "kurtosis = [sum (y - mean)^4 / n] / s_n^4", "r1 = sum_{i<n} (y_i - mean)(y_i+1 - mean) / sum (y - mean)^2"],
    assumptions=["all values in the same unit; order matters only for the autocorrelation"],
    citations=[C_EH_LOCATION, C_EH_SCALE, C_EH_SKEW, C_HYNDMAN, C_STRD_UNIV],
    confidence="high",
    tags=["statistics", "mean", "average", "median", "standard deviation", "variance", "quartile", "skewness",
          "kurtosis", "coefficient of variation", "standard error", "summary statistics", "test data", "RMS"],
    golden=[
        Golden({"data": D.NUMACC1}, {"mean": D.NUMACC1_CERT["mean"], "std": D.NUMACC1_CERT["sd"],
                                    "autocorrelation_lag1": D.NUMACC1_CERT["r1"]}, rel_tol=1e-12,
               source="NIST StRD NumAcc1 certified values: mean 10000002, s 1, r(1) -0.5 (exact)", kind="published"),
        Golden({"data": D.MAVRO}, {"mean": D.MAVRO_CERT["mean"], "std": D.MAVRO_CERT["sd"],
                                  "autocorrelation_lag1": D.MAVRO_CERT["r1"]}, rel_tol=1e-9,
               source="NIST StRD Mavro certified values: mean 2.001856, s 0.000429123454003053, r(1) "
                      "0.937989183438248", kind="published"),
        Golden({"data": D.NUMACC3}, {"mean": D.NUMACC3_CERT["mean"], "std": D.NUMACC3_CERT["sd"],
                                    "autocorrelation_lag1": D.NUMACC3_CERT["r1"]}, rel_tol=1e-9,
               source="NIST StRD NumAcc3 (1001 values near 1e6) certified: mean 1000000.2, s 0.1, r(1) -0.999",
               kind="published"),
        Golden({"data": D.MICHELSO}, {"mean": D.MICHELSO_CERT["mean"], "std": D.MICHELSO_CERT["sd"],
                                     "autocorrelation_lag1": D.MICHELSO_CERT["r1"]}, rel_tol=1e-9,
               source="NIST StRD Michelso (Michelson speed of light) certified: mean 299.8524, s 0.0790105478190518, "
                      "r(1) 0.535199668621283", kind="published"),
        Golden({"data": [2, 4, 4, 4, 5, 5, 7, 9]}, {"mean": 5.0, "std_population": 2.0, "median": 4.5, "q1": 4.0,
                                                    "q3": 5.5},
               rel_tol=1e-12, source="hand: sum 40/8 = 5; squared deviations 9+1+1+1+0+0+4+16 = 32; 32/8 = 4 -> "
                                     "sigma = 2; median (4+5)/2 = 4.5; type-7 quartiles at positions 2.75 and 6.25 = "
                                     "4 and 5.5", kind="hand"),
    ],
)
def descriptive_statistics(data):
    n = len(data)
    m = _mean(data)
    dev = [x - m for x in data]
    m2 = math.fsum(d * d for d in dev)
    m3 = math.fsum(d ** 3 for d in dev)
    m4 = math.fsum(d ** 4 for d in dev)
    var = m2 / (n - 1)
    s = math.sqrt(var)
    sn = math.sqrt(m2 / n)
    warnings = []
    if m2 == 0:
        g1 = g2 = r1 = 0.0
        warnings.append("all values are equal: skewness, kurtosis and autocorrelation are undefined (reported 0)")
    else:
        g1 = (m3 / n) / sn ** 3
        g2 = (m4 / n) / sn ** 4 - 3.0
        r1 = math.fsum(dev[i] * dev[i + 1] for i in range(n - 1)) / m2
    if m == 0:
        cv = 0.0
        warnings.append("mean = 0: the coefficient of variation is undefined (reported 0)")
    else:
        cv = s / abs(m) * 100.0
    q1, _, q3 = statistics.quantiles(data, n=4, method="inclusive")
    return {"n": n, "mean": m, "median": statistics.median(data), "std": s, "variance": var, "std_population": sn,
            "minimum": min(data), "maximum": max(data), "range": max(data) - min(data), "sum": math.fsum(data),
            "q1": q1, "q3": q3, "cv_percent": cv, "sem": s / math.sqrt(n),
            "rms": math.sqrt(math.fsum(x * x for x in data) / n), "skewness": g1,
            "skewness_adjusted": math.sqrt(n * (n - 1)) / (n - 2) * g1 if n > 2 else 0.0, "kurtosis_excess": g2,
            "autocorrelation_lag1": r1, "_warnings": warnings}


# ================================================================================================ normal
@calculator(
    id="normal_probability",
    title="Normal distribution probabilities: P(X < a), P(X > b), P(a < X < b), z-scores, ppm",
    description="Probabilities for a normally distributed quantity with given mean and standard deviation: below a "
                "lower limit, above an upper limit, between them, the z-scores and the out-of-limit fraction in ppm "
                "(tolerances, yield, scrap rate). Give lower and/or upper.",
    inputs=[Input("mean", "1", "mean mu (same unit as the limits)", default=0, default_note="standard normal"),
            Input("std", "1", "standard deviation sigma", default=1, default_note="standard normal", gt=0,
                  aliases=("sigma",)),
            Input("lower", "1", "lower limit a", optional=True), Input("upper", "1", "upper limit b", optional=True)],
    outputs=[Output("p_below_lower", "1", "P(X < lower) (0 if no lower limit)", sig=8),
             Output("p_above_upper", "1", "P(X > upper) (0 if no upper limit)", sig=8),
             Output("p_between", "1", "P(lower < X < upper) (open ends treated as infinite)", sig=10),
             Output("z_lower", "1", "(lower - mean) / std (0 if not given)", sig=8),
             Output("z_upper", "1", "(upper - mean) / std (0 if not given)", sig=8),
             Output("ppm_outside", "1", "parts per million outside the limits", sig=6)],
    formula=["z = (x - mu) / sigma", "Phi(z) = (1 + erf(z / sqrt(2))) / 2", "P(a < X < b) = Phi(z_b) - Phi(z_a)"],
    assumptions=["normal (Gaussian) distribution with known mean and standard deviation"],
    citations=[C_EH_NORMAL, C_AS_NORMAL],
    confidence="high",
    constraints=[Constraint("give lower and/or upper", lambda v: v["lower"] is not None or v["upper"] is not None,
                            fix="give at least one limit"),
                 Constraint("lower < upper", lambda v: v["lower"] is None or v["upper"] is None or
                            v["lower"] < v["upper"], fix="the lower limit must be below the upper limit")],
    tags=["normal distribution", "gaussian", "z score", "probability", "bell curve", "tolerance", "yield", "ppm",
          "six sigma", "cdf"],
    golden=[
        Golden({"lower": -1.96, "upper": 1.96}, {"p_between": 0.95}, rel_tol=1e-4,
               source="NIST e-Handbook 1.3.6.7.1: area 0 to 1.96 = 0.47500, so P(-1.96 < Z < 1.96) = 0.95000",
               kind="published"),
        Golden({"mean": 10, "std": 2, "upper": 12}, {"p_above_upper": 0.15866, "z_upper": 1.0}, rel_tol=2e-4,
               source="NIST e-Handbook 1.3.6.7.1: area 0 to 1.00 = 0.34134 -> P(Z > 1) = 0.5 - 0.34134 = 0.15866",
               kind="published"),
        Golden({"mean": 16, "std": 2, "lower": 8, "upper": 20}, {"ppm_outside": 22781.803}, rel_tol=1e-5,
               source="hand: P(Z > 2) = 0.0227501; P(Z < -4) = 3.16712e-5; total 0.02278180 = 22781.80 ppm",
               kind="hand"),
    ],
)
def normal_probability(mean, std, lower, upper):
    pl = norm_cdf((lower - mean) / std) if lower is not None else 0.0
    pu = norm_cdf(-(upper - mean) / std) if upper is not None else 0.0
    return {"p_below_lower": pl, "p_above_upper": pu, "p_between": max(0.0, 1.0 - pl - pu),
            "z_lower": (lower - mean) / std if lower is not None else 0.0,
            "z_upper": (upper - mean) / std if upper is not None else 0.0, "ppm_outside": (pl + pu) * 1e6}


@calculator(
    id="normal_quantile",
    title="Normal distribution quantile: value x for a given probability (inverse CDF, z value)",
    description="Value below which a given fraction of a normal population falls (e.g. the 99.9 % strength, the "
                "z for a confidence level), or the symmetric interval containing that fraction.",
    inputs=[Input("probability", "1", "probability / fraction (0..1), e.g. 0.975", gt=0, lt=1, aliases=("p",)),
            Input("mean", "1", "mean", default=0, default_note="standard normal"),
            Input("std", "1", "standard deviation", default=1, default_note="standard normal", gt=0),
            Input("tail", "text", "how the probability is meant", default="lower",
                  default_note="P(X < x) = probability",
                  choices={"lower": "P(X < x) = p", "upper": "P(X > x) = p",
                           "central": "P(-x' < X - mean < x') = p (symmetric interval)"})],
    outputs=[Output("x", "1", "quantile (upper bound of the central interval for tail=central)", sig=10),
             Output("x_low", "1", "lower bound of the central interval (= x for one-sided)", sig=10),
             Output("z", "1", "standardised value (x - mean)/std", sig=10)],
    formula=["x = mean + z std, z = Phi^-1(p) (lower), Phi^-1(1 - p) (upper), Phi^-1((1 + p)/2) (central)"],
    assumptions=["normal distribution"],
    citations=[C_EH_NORMAL, C_AS_NORMAL],
    confidence="high",
    tags=["normal quantile", "inverse normal", "z value", "percentile", "critical value", "probit"],
    golden=[
        Golden({"probability": 0.95, "tail": "central"}, {"z": 1.960, "x_low": -1.960}, rel_tol=2e-4,
               source="NIST e-Handbook 1.3.6.7.2 (infinity row): t(0.975, inf) = 1.960", kind="published"),
        Golden({"probability": 0.999}, {"z": 3.090}, rel_tol=2e-4,
               source="NIST e-Handbook 1.3.6.7.2 (infinity row): 0.999 -> 3.090", kind="published"),
        Golden({"probability": 0.05, "mean": 100, "std": 10, "tail": "upper"}, {"x": 116.4485363}, rel_tol=1e-8,
               source="hand: z(0.95) = 1.644853627; 100 + 10*1.644853627 = 116.4485", kind="hand"),
    ],
)
def normal_quantile(probability, mean, std, tail):
    if tail == "lower":
        z = norm_ppf(probability)
        return {"x": mean + z * std, "x_low": mean + z * std, "z": z}
    if tail == "upper":
        z = norm_ppf(1.0 - probability)
        return {"x": mean + z * std, "x_low": mean + z * std, "z": z}
    z = norm_ppf(0.5 + probability / 2.0)
    return {"x": mean + z * std, "x_low": mean - z * std, "z": z}


# ================================================================================================ t / chi-square
@calculator(
    id="student_t_critical",
    title="Student t critical value for a confidence level and degrees of freedom",
    description="Critical t value t(1 - alpha/2, df) (two-sided) or t(1 - alpha, df) (one-sided) for confidence "
                "intervals and t-tests, for any (also non-integer) degrees of freedom.",
    inputs=[Input("df", "1", "degrees of freedom (n - 1 for a mean)", gt=0, max=1e7, aliases=("dof", "nu")),
            Input("confidence", "%", "confidence level", default="95 %", default_note="95 % is the usual choice "
                  "(NIST e-Handbook 1.3.5.2)", min=50, lt=100, range_note="confidence levels are 50 to 99.99 %", fix="write the level in percent, e.g. '95 %' (a bare 0.95 means 0.95 %)"),
            Input("tails", "text", "two-sided or one-sided", default="two_sided", default_note="two-sided interval",
                  choices=["two_sided", "one_sided"])],
    outputs=[Output("t_critical", "1", "critical value", sig=8), Output("alpha", "1", "significance level 1 - C"),
             Output("probability", "1", "cumulative probability P(T < t_critical)", sig=8)],
    formula=["two-sided: t = t(1 - alpha/2, df); one-sided: t = t(1 - alpha, df)",
             ("P(T <= t) = 1 - I_x(df/2, 1/2)/2, x = df/(df + t^2)", C_AS_T)],
    assumptions=["Student t distribution"],
    citations=[C_EH_TDIST, C_EH_TTABLE, C_AS_T, C_DLMF_BETA, C_NR3_SPECIAL],
    confidence="high",
    tags=["t distribution", "student t", "t value", "critical value", "confidence interval", "degrees of freedom",
          "t table", "t critical value", "t value for confidence level", "critical t", "t score"],
    golden=[
        Golden({"df": 10}, {"t_critical": 2.228}, rel_tol=2.5e-4, source="NIST e-Handbook 1.3.6.7.2: t(0.975, 10) = "
                                                                     "2.228", kind="published"),
        Golden({"df": 1, "confidence": "99 %"}, {"t_critical": 63.657}, rel_tol=1e-5,
               source="NIST e-Handbook 1.3.6.7.2: t(0.995, 1) = 63.657", kind="published"),
        Golden({"df": 100, "confidence": "95 %", "tails": "one_sided"}, {"t_critical": 1.660}, rel_tol=3e-4,
               source="NIST e-Handbook 1.3.6.7.2: t(0.95, 100) = 1.660", kind="published"),
        Golden({"df": 194}, {"t_critical": 1.9723}, rel_tol=3e-5,
               source="NIST e-Handbook 1.3.5.2 confidence-interval example: t(1 - 0.025, 194) = 1.9723",
               kind="published"),
    ],
)
def student_t_critical(df, confidence, tails):
    alpha = 1.0 - confidence / 100.0
    p = 1.0 - alpha / 2.0 if tails == "two_sided" else 1.0 - alpha
    return {"t_critical": t_ppf(p, df), "alpha": alpha, "probability": p}


@calculator(
    id="t_test_p_value",
    title="p-value of a t statistic (one- and two-sided) for given degrees of freedom",
    description="Probability of a t statistic at least as extreme as observed, for one-sample, paired or two-sample "
                "t-tests and regression coefficients (t = estimate / standard error).",
    inputs=[Input("t", "1", "t statistic", aliases=("t_statistic",)),
            Input("df", "1", "degrees of freedom", gt=0, max=1e7, aliases=("dof",))],
    outputs=[Output("p_two_sided", "1", "P(|T| >= |t|)", sig=8), Output("p_upper", "1", "P(T >= t)", sig=8),
             Output("p_lower", "1", "P(T <= t)", sig=8)],
    formula=[("P(T <= t) = 1 - I_x(df/2, 1/2)/2 for t > 0, x = df/(df + t^2)", C_AS_T)],
    assumptions=["Student t distribution"],
    citations=[C_EH_TDIST, C_AS_T, C_DLMF_BETA],
    confidence="high",
    tags=["p value", "t test", "significance", "hypothesis test", "student t"],
    golden=[
        Golden({"t": 2.228, "df": 10}, {"p_two_sided": 0.05, "p_upper": 0.025}, rel_tol=2e-3,
               source="NIST e-Handbook 1.3.6.7.2: t(0.975, 10) = 2.228 (3 decimals) -> two-sided p = 0.05",
               kind="published"),
        Golden({"t": 0, "df": 5}, {"p_two_sided": 1.0, "p_lower": 0.5}, rel_tol=1e-12,
               source="hand: symmetry: P(T <= 0) = 0.5 -> two-sided p = 2*0.5 = 1", kind="hand"),
    ],
)
def t_test_p_value(t, df):
    lo = t_cdf(t, df)
    up = t_cdf(-t, df)
    return {"p_two_sided": min(1.0, 2.0 * min(lo, up)), "p_upper": up, "p_lower": lo}


@calculator(
    id="chi_square_critical",
    title="Chi-square critical value (quantile) and CDF for degrees of freedom",
    description="Chi-square value x with P(X < x) = p for given degrees of freedom (variance confidence intervals, "
                "goodness-of-fit tests), and optionally the CDF of an observed chi-square statistic.",
    inputs=[Input("df", "1", "degrees of freedom", gt=0, max=1e6, aliases=("dof", "nu")),
            Input("probability", "1", "cumulative probability P(X < x), e.g. 0.95 (upper 5 % point)", gt=0, lt=1,
                  aliases=("p",)),
            Input("statistic", "1", "observed chi-square value to evaluate (optional)", optional=True, min=0)],
    outputs=[Output("chi2_critical", "1", "x with P(X < x) = probability", sig=8),
             Output("cdf_of_statistic", "1", "P(X < statistic) (0 if not given)", sig=8),
             Output("p_upper_of_statistic", "1", "P(X > statistic) (1 if not given)", sig=8)],
    formula=[("P(X < x) = P(df/2, x/2) (regularized lower incomplete gamma)", C_AS_CHI)],
    assumptions=["chi-square distribution with df degrees of freedom"],
    citations=[C_EH_CHIDIST, C_EH_CHITABLE, C_DLMF_GAMMA, C_NR3_SPECIAL],
    confidence="high",
    tags=["chi-square", "chi squared", "critical value", "variance", "goodness of fit", "quantile"],
    golden=[
        Golden({"df": 10, "probability": 0.95}, {"chi2_critical": 18.307}, rel_tol=3e-5,
               source="NIST e-Handbook 1.3.6.7.4 upper tail: df 10, 0.95 -> 18.307", kind="published"),
        Golden({"df": 10, "probability": 0.05}, {"chi2_critical": 3.940}, rel_tol=2e-4,
               source="NIST e-Handbook 1.3.6.7.4 lower tail: df 10, 0.05 -> 3.940", kind="published"),
        Golden({"df": 99, "probability": 0.975}, {"chi2_critical": 128.422}, rel_tol=5e-6,
               source="NIST e-Handbook 1.3.5.8 GEAR example / 1.3.6.7.4: chi2(0.975, 99) = 128.422", kind="published"),
        Golden({"df": 2, "probability": 0.5, "statistic": 2}, {"cdf_of_statistic": 0.6321205588}, rel_tol=1e-9,
               source="hand: df = 2 is exponential: P(X < 2) = 1 - exp(-2/2) = 1 - 0.367879 = 0.632121", kind="hand"),
    ],
)
def chi_square_critical(df, probability, statistic):
    c = chi2_cdf(statistic, df) if statistic is not None else 0.0
    return {"chi2_critical": chi2_ppf(probability, df), "cdf_of_statistic": c,
            "p_upper_of_statistic": 1.0 - c if statistic is not None else 1.0}


# ================================================================================================ intervals
@calculator(
    id="confidence_interval_mean",
    title="Confidence interval for a mean (t-based) and one-sample t-test",
    description="Two-sided confidence interval for the population mean from data or from (mean, std, n), using "
                "Student t; optionally tests whether the mean equals a reference value mu0.",
    inputs=[Input("data", "1", "data values (or give mean, std and n instead)", many=True, optional=True,
                  min_items=2, max_items=100000),
            Input("mean", "1", "sample mean", optional=True), Input("std", "1", "sample standard deviation",
                                                                   optional=True, min=0),
            Input("n", "1", "sample size", optional=True, integer=True, min=2),
            Input("confidence", "%", "confidence level", default="95 %", default_note="95 % (NIST e-Handbook 1.3.5.2)",
                  min=50, lt=100, range_note="confidence levels are 50 to 99.99 %", fix="write the level in percent, e.g. '95 %' (a bare 0.95 means 0.95 %)"),
            Input("mu0", "1", "reference mean for a one-sample t-test (optional)", optional=True)],
    outputs=[Output("lower", "1", "lower confidence limit", sig=10), Output("upper", "1", "upper confidence limit",
                                                                             sig=10),
             Output("half_width", "1", "t s / sqrt(n)", sig=8), Output("t_critical", "1", "t(1 - alpha/2, n - 1)",
                                                                       sig=8),
             Output("mean", "1", "sample mean", sig=10), Output("sem", "1", "standard error s / sqrt(n)", sig=8),
             Output("t_statistic", "1", "(mean - mu0) / sem (0 if no mu0)", sig=8),
             Output("p_value", "1", "two-sided p-value of the t-test (1 if no mu0)", sig=6),
             Output("reject_mu0", "bool", "true if mu0 lies outside the interval")],
    formula=["mean +- t(1 - alpha/2, n - 1) s / sqrt(n)", "T = (mean - mu0) / (s / sqrt(n))"],
    assumptions=["independent, approximately normal data; sigma estimated by s"],
    citations=[C_EH_CI, C_EH_TTABLE],
    confidence="high",
    constraints=[Constraint("give data, or all of mean, std and n",
                            lambda v: (v["data"] is not None) != (v["mean"] is not None and v["std"] is not None and
                                                                 v["n"] is not None)
                            and (v["data"] is None or (v["mean"] is None and v["std"] is None and v["n"] is None)),
                            fix="either the data list, or mean + std + n")],
    tags=["confidence interval", "confidence interval of the mean", "mean", "t test", "one sample t test",
          "error bars", "margin of error", "CI", "95 percent"],
    golden=[
        Golden({"mean": 9.261460, "std": 0.022789, "n": 195}, {"lower": 9.258242, "upper": 9.264679,
                                                               "t_critical": 1.9723},
               rel_tol=1e-6, tol={"t_critical": 3e-5},
               source="NIST e-Handbook 1.3.5.2 (ZARR13.DAT): N = 195, mean 9.261460, s 0.022789 -> 95 % CI "
                      "(9.258242, 9.264679), t = 1.9723", kind="published"),
        Golden({"mean": 50, "std": 2, "n": 10}, {"half_width": 1.43062}, rel_tol=2e-4,
               source="hand: t(0.975, 9) = 2.262 (NIST table) -> 2.262*2/sqrt(10) = 1.43062", kind="hand"),
        Golden({"mean": 9.261460, "std": 0.022789, "n": 195, "mu0": 5}, {"t_statistic": 2611.284}, rel_tol=1.5e-5,
               source="NIST e-Handbook 1.3.5.2 t-test example: T = 2611.284 for mu0 = 5 (computed from unrounded "
                      "data; the printed mean/s give 2611.26)", kind="published"),
    ],
)
def confidence_interval_mean(data, mean, std, n, confidence, mu0):
    if data is not None:
        n = len(data)
        mean = _mean(data)
        std = math.sqrt(math.fsum((x - mean) ** 2 for x in data) / (n - 1))
    alpha = 1.0 - confidence / 100.0
    t = t_ppf(1.0 - alpha / 2.0, n - 1)
    sem = std / math.sqrt(n)
    hw = t * sem
    ts, p, rej = 0.0, 1.0, False
    if mu0 is not None:
        if sem == 0:
            raise RangeError("std = 0: the t statistic is undefined", fix="the data must vary")
        ts = (mean - mu0) / sem
        p = min(1.0, 2.0 * t_cdf(-abs(ts), n - 1))
        rej = abs(mean - mu0) > hw
    return {"lower": mean - hw, "upper": mean + hw, "half_width": hw, "t_critical": t, "mean": mean, "sem": sem,
            "t_statistic": ts, "p_value": p, "reject_mu0": rej}


@calculator(
    id="confidence_interval_std",
    title="Confidence interval for a standard deviation / variance and chi-square variance test",
    description="Two-sided confidence limits for the population standard deviation and variance from a sample "
                "standard deviation (chi-square based), with an optional test of sigma against a target sigma0.",
    inputs=[Input("std", "1", "sample standard deviation s", gt=0, aliases=("s",)),
            Input("n", "1", "sample size", integer=True, min=2),
            Input("confidence", "%", "confidence level", default="95 %", default_note="95 %", min=50, lt=100, range_note="confidence levels are 50 to 99.99 %", fix="write the level in percent, e.g. '95 %' (a bare 0.95 means 0.95 %)"),
            Input("sigma0", "1", "target standard deviation for the chi-square test (optional)", optional=True,
                  gt=0)],
    outputs=[Output("std_lower", "1", "lower limit for sigma", sig=8), Output("std_upper", "1", "upper limit for sigma",
                                                                              sig=8),
             Output("variance_lower", "1", "lower limit for sigma^2", sig=8),
             Output("variance_upper", "1", "upper limit for sigma^2", sig=8),
             Output("chi2_low", "1", "chi2(alpha/2, n - 1)", sig=8), Output("chi2_high", "1", "chi2(1 - alpha/2, n - 1)",
                                                                            sig=8),
             Output("test_statistic", "1", "(n - 1)(s/sigma0)^2 (0 if no sigma0)", sig=8),
             Output("reject_sigma0", "bool", "true if the statistic is outside [chi2_low, chi2_high]")],
    formula=["(n - 1) s^2 / chi2(1 - a/2, n - 1) <= sigma^2 <= (n - 1) s^2 / chi2(a/2, n - 1)",
             "T = (n - 1)(s / sigma0)^2"],
    assumptions=["normal population (the chi-square interval is sensitive to non-normality)"],
    citations=[C_EH_CHI_VAR, C_EH_CHITABLE],
    confidence="high",
    tags=["standard deviation confidence interval", "variance", "chi-square test", "precision", "repeatability"],
    golden=[
        Golden({"std": 0.0063, "n": 100, "sigma0": 0.1}, {"chi2_low": 73.361, "chi2_high": 128.422,
                                                          "reject_sigma0": True},
               rel_tol=1e-5, source="NIST e-Handbook 1.3.5.8 GEAR.DAT example: critical values 73.361 and 128.422 "
                                    "for N - 1 = 99; H0 sigma^2 = 0.01 rejected", kind="published"),
        Golden({"std": 2, "n": 10}, {"std_lower": 1.375663, "std_upper": 3.651484}, rel_tol=5e-4,
               source="hand: NIST table df 9: chi2(0.975) = 19.023, chi2(0.025) = 2.700 -> 2 sqrt(9/19.023) = "
                      "1.37566, 2 sqrt(9/2.700) = 3.65148", kind="hand"),
    ],
)
def confidence_interval_std(std, n, confidence, sigma0):
    a = 1.0 - confidence / 100.0
    lo, hi = chi2_ppf(a / 2.0, n - 1), chi2_ppf(1.0 - a / 2.0, n - 1)
    v = std * std
    stat, rej = 0.0, False
    if sigma0 is not None:
        stat = (n - 1) * (std / sigma0) ** 2
        rej = stat < lo or stat > hi
    return {"std_lower": math.sqrt((n - 1) * v / hi), "std_upper": math.sqrt((n - 1) * v / lo),
            "variance_lower": (n - 1) * v / hi, "variance_upper": (n - 1) * v / lo, "chi2_low": lo, "chi2_high": hi,
            "test_statistic": stat, "reject_sigma0": rej}


@calculator(
    id="two_sample_t_test",
    title="Two-sample t-test: are two means different? (pooled or Welch)",
    description="Compares the means of two independent samples (e.g. print setting A vs B, supplier 1 vs 2) from "
                "their means, standard deviations and sizes: t statistic, degrees of freedom (pooled or Welch), "
                "critical value, p-value and a decision at the chosen significance level.",
    inputs=[Input("mean1", "1", "mean of sample 1"), Input("std1", "1", "standard deviation of sample 1", gt=0),
            Input("n1", "1", "size of sample 1", integer=True, min=2),
            Input("mean2", "1", "mean of sample 2"), Input("std2", "1", "standard deviation of sample 2", gt=0),
            Input("n2", "1", "size of sample 2", integer=True, min=2),
            Input("equal_variances", "bool", "assume equal population variances (pooled test)", default=False,
                  default_note="Welch's unequal-variance test is the safer default"),
            Input("alpha", "1", "significance level", default=0.05, default_note="5 % (NIST e-Handbook 1.3.5.3)",
                  gt=0, lt=0.5)],
    outputs=[Output("t_statistic", "1", "(mean1 - mean2) / standard error", sig=8),
             Output("df", "1", "degrees of freedom (n1 + n2 - 2 pooled; Welch-Satterthwaite otherwise)", sig=8),
             Output("t_critical", "1", "two-sided critical value t(1 - alpha/2, df)", sig=8),
             Output("p_value", "1", "two-sided p-value", sig=6),
             Output("pooled_std", "1", "pooled standard deviation (pooled test; 0 for Welch)", sig=8),
             Output("standard_error", "1", "standard error of the difference", sig=8),
             Output("means_differ", "bool", "true if |t| > t_critical (reject equal means)")],
    formula=["pooled: s_p^2 = ((n1-1) s1^2 + (n2-1) s2^2)/(n1+n2-2), T = (m1 - m2) / (s_p sqrt(1/n1 + 1/n2))",
             "Welch: T = (m1 - m2) / sqrt(s1^2/n1 + s2^2/n2), df = (s1^2/n1 + s2^2/n2)^2 / [(s1^2/n1)^2/(n1-1) + "
             "(s2^2/n2)^2/(n2-1)]"],
    assumptions=["independent samples from approximately normal populations"],
    citations=[C_EH_T2, C_EH_TTABLE],
    confidence="high",
    tags=["two sample t test", "compare means", "Welch", "pooled t test", "A/B test", "hypothesis test",
          "significant difference"],
    golden=[
        Golden({"mean1": 20.14458, "std1": 6.41470, "n1": 249, "mean2": 30.48101, "std2": 6.10771, "n2": 79,
                "equal_variances": True},
               {"t_statistic": -12.62059, "pooled_std": 6.34260, "df": 326.0, "t_critical": 1.9673,
                "means_differ": True}, rel_tol=5e-6, tol={"t_critical": 3e-5},
               source="NIST e-Handbook 1.3.5.3 (AUTO83B.DAT): T = -12.62059, s_p = 6.34260, nu = 326, "
                      "t(0.975, 326) = 1.9673", kind="published"),
        Golden({"mean1": 10, "std1": 1, "n1": 10, "mean2": 12, "std2": 2, "n2": 10},
               {"t_statistic": -2.828427125, "df": 13.23529412}, rel_tol=1e-8,
               source="hand: Welch se = sqrt(0.1 + 0.4) = 0.707107; t = -2/0.707107 = -2.828427; df = 0.25/(0.01/9 + "
                      "0.16/9) = 0.25*9/0.17 = 13.235294", kind="hand"),
    ],
)
def two_sample_t_test(mean1, std1, n1, mean2, std2, n2, equal_variances, alpha):
    if equal_variances:
        sp = math.sqrt(((n1 - 1) * std1 ** 2 + (n2 - 1) * std2 ** 2) / (n1 + n2 - 2))
        se = sp * math.sqrt(1.0 / n1 + 1.0 / n2)
        df = float(n1 + n2 - 2)
    else:
        sp = 0.0
        v1, v2 = std1 ** 2 / n1, std2 ** 2 / n2
        se = math.sqrt(v1 + v2)
        df = (v1 + v2) ** 2 / (v1 ** 2 / (n1 - 1) + v2 ** 2 / (n2 - 1))
    t = (mean1 - mean2) / se
    tc = t_ppf(1.0 - alpha / 2.0, df)
    return {"t_statistic": t, "df": df, "t_critical": tc, "p_value": min(1.0, 2.0 * t_cdf(-abs(t), df)),
            "pooled_std": sp, "standard_error": se, "means_differ": abs(t) > tc}


@calculator(
    id="grubbs_outlier_test",
    title="Grubbs' test for a single outlier in normally distributed data",
    description="Tests whether the most extreme value (two-sided), the maximum or the minimum of a data set is an "
                "outlier: Grubbs statistic G, its critical value from the t distribution, the suspect value and "
                "the decision.",
    inputs=[Input("data", "1", "data values (n >= 3)", many=True, min_items=3, max_items=100000),
            Input("test", "text", "which value to test", default="two_sided", default_note="most extreme value",
                  choices={"two_sided": "the value farthest from the mean", "max": "the maximum", "min": "the minimum"}),
            Input("alpha", "1", "significance level", default=0.05, default_note="5 % (NIST e-Handbook example)",
                  gt=0, lt=0.5)],
    outputs=[Output("g_statistic", "1", "G = |y - mean| / s of the suspect value", sig=6),
             Output("g_critical", "1", "critical value of G", sig=6),
             Output("suspect_value", "1", "the tested value", sig=10),
             Output("suspect_index", "1", "0-based position of the tested value", integer=True),
             Output("is_outlier", "bool", "true if G > G_critical"),
             Output("mean", "1", "sample mean", sig=10), Output("std", "1", "sample standard deviation", sig=10)],
    formula=["G = max|Y_i - mean| / s (two-sided), (Y_max - mean)/s or (mean - Y_min)/s (one-sided)",
             "G_crit = ((N - 1)/sqrt(N)) sqrt(t^2 / (N - 2 + t^2)), t = t(alpha/(2N), N - 2) two-sided, "
             "t(alpha/N, N - 2) one-sided (upper critical values)"],
    assumptions=["the data without the outlier are approximately normal", "detects at most one outlier"],
    citations=[C_EH_GRUBBS],
    confidence="high",
    tags=["outlier", "Grubbs", "outlier test", "bad data point", "data cleaning", "maximum normed residual"],
    golden=[
        Golden({"data": [199.31, 199.53, 200.19, 200.82, 201.92, 201.95, 202.18, 245.57], "test": "max"},
               {"g_statistic": 2.4687, "g_critical": 2.032, "is_outlier": True, "suspect_value": 245.57},
               rel_tol=5e-5, tol={"g_critical": 3e-4},
               source="NIST e-Handbook 1.3.5.17.1 (Tietjen-Moore uranium data): G = 2.4687, upper one-tailed "
                      "critical value 2.032 at alpha = 0.05 -> outlier", kind="published"),
        Golden({"data": [1, 2, 3, 4, 5]}, {"g_statistic": 1.264911064, "is_outlier": False}, rel_tol=1e-9,
               source="hand: mean 3, s = sqrt(10/4) = 1.581139; G = 2/1.581139 = 1.264911", kind="hand"),
    ],
)
def grubbs_outlier_test(data, test, alpha):
    n = len(data)
    m = _mean(data)
    s = math.sqrt(math.fsum((x - m) ** 2 for x in data) / (n - 1))
    if s == 0:
        raise RangeError("all values are equal (s = 0): no outlier test possible", fix="give varying data")
    if test == "max":
        idx = max(range(n), key=lambda i: data[i])
        g = (data[idx] - m) / s
        a = alpha / n
    elif test == "min":
        idx = min(range(n), key=lambda i: data[i])
        g = (m - data[idx]) / s
        a = alpha / n
    else:
        idx = max(range(n), key=lambda i: abs(data[i] - m))
        g = abs(data[idx] - m) / s
        a = alpha / (2 * n)
    t = t_ppf(1.0 - a, n - 2) if n > 2 else 0.0
    gc = (n - 1) / math.sqrt(n) * math.sqrt(t * t / (n - 2 + t * t))
    return {"g_statistic": g, "g_critical": gc, "suspect_value": data[idx], "suspect_index": idx,
            "is_outlier": g > gc, "mean": m, "std": s}


# ================================================================================================ capability
@calculator(
    id="process_capability",
    title="Process capability Cp, Cpk, Cpu, Cpl, Cpm and expected out-of-spec ppm",
    description="Capability indices of a (normally distributed) process against its specification limits, with "
                "the expected fraction outside the limits (machined or printed dimensions, resistor values, fill "
                "weights). Give the mean and standard deviation and at least one limit.",
    inputs=[Input("mean", "1", "process mean (same unit as the limits)"),
            Input("std", "1", "process standard deviation", gt=0, aliases=("sigma", "s")),
            Input("usl", "1", "upper specification limit", optional=True),
            Input("lsl", "1", "lower specification limit", optional=True),
            Input("target", "1", "target value for Cpm (optional)", optional=True)],
    outputs=[Output("cp", "1", "(USL - LSL) / (6 s) (0 if one-sided)", sig=5),
             Output("cpk", "1", "min(Cpu, Cpl)", sig=5), Output("cpu", "1", "(USL - mean) / (3 s)", sig=5),
             Output("cpl", "1", "(mean - LSL) / (3 s)", sig=5),
             Output("cpm", "1", "(USL - LSL) / (6 sqrt(s^2 + (mean - T)^2)) (0 if no target)", sig=5),
             Output("ppm_above_usl", "1", "expected ppm above USL", sig=6),
             Output("ppm_below_lsl", "1", "expected ppm below LSL", sig=6),
             Output("ppm_total", "1", "expected ppm out of specification", sig=6)],
    formula=["Cp = (USL - LSL)/(6 s)", "Cpu = (USL - m)/(3 s), Cpl = (m - LSL)/(3 s), Cpk = min(Cpu, Cpl)",
             "Cpm = (USL - LSL)/(6 sqrt(s^2 + (m - T)^2))", "ppm = 1e6 [1 - Phi((USL - m)/s) + Phi((LSL - m)/s)]"],
    assumptions=["stable process with normally distributed output", "estimates need about 50+ data points "
                                                                    "(NIST e-Handbook 6.1.6)"],
    citations=[C_EH_CAPABILITY, C_EH_NORMAL],
    confidence="high",
    constraints=[Constraint("give usl and/or lsl", lambda v: v["usl"] is not None or v["lsl"] is not None,
                            fix="give at least one specification limit"),
                 Constraint("lsl < usl", lambda v: v["usl"] is None or v["lsl"] is None or v["lsl"] < v["usl"],
                            fix="the lower limit must be below the upper limit")],
    tags=["process capability", "Cp", "Cpk", "Cpm", "six sigma", "quality", "tolerance", "ppm", "yield",
          "SPC", "manufacturing"],
    golden=[
        Golden({"mean": 16, "std": 2, "usl": 20, "lsl": 8}, {"cp": 1.0, "cpk": 0.6667, "cpu": 0.6667, "cpl": 1.3333},
               rel_tol=1e-4, source="NIST e-Handbook 6.1.6 example: USL 20, LSL 8, mean 16, s 2 -> Cp = 1.0, Cpk = "
                                    "0.6667, Cpu = 0.6667, Cpl = 1.3333", kind="published"),
        Golden({"mean": 16, "std": 2, "usl": 20, "lsl": 8, "target": 14}, {"cpm": 0.7071067812,
                                                                           "ppm_total": 22781.803},
               rel_tol=1e-6, source="hand: Cpm = 12/(6 sqrt(4 + 4)) = 0.707107; ppm = 1e6 (0.0227501 + 3.16712e-5) "
                                    "= 22781.80", kind="hand"),
    ],
)
def process_capability(mean, std, usl, lsl, target):
    cpu = (usl - mean) / (3 * std) if usl is not None else math.inf
    cpl = (mean - lsl) / (3 * std) if lsl is not None else math.inf
    both = usl is not None and lsl is not None
    cp = (usl - lsl) / (6 * std) if both else 0.0
    cpm = (usl - lsl) / (6 * math.sqrt(std ** 2 + (mean - target) ** 2)) if (both and target is not None) else 0.0
    pu = norm_cdf(-(usl - mean) / std) if usl is not None else 0.0
    pl = norm_cdf((lsl - mean) / std) if lsl is not None else 0.0
    cpk = min(cpu, cpl)
    return {"cp": cp, "cpk": cpk, "cpu": cpu if usl is not None else 0.0, "cpl": cpl if lsl is not None else 0.0,
            "cpm": cpm, "ppm_above_usl": pu * 1e6, "ppm_below_lsl": pl * 1e6, "ppm_total": (pu + pl) * 1e6}


# ================================================================================================ uncertainty
@calculator(
    id="combined_uncertainty",
    title="Measurement uncertainty budget (GUM): combined, effective dof, coverage factor, expanded U",
    description="Combines standard-uncertainty components (each with a sensitivity coefficient and degrees of "
                "freedom) by the GUM law of propagation for uncorrelated inputs, computes the Welch-Satterthwaite "
                "effective degrees of freedom, the coverage factor k = t_p(v_eff) and the expanded uncertainty "
                "U = k u_c, plus the percentage contribution of each component.",
    inputs=[Input("uncertainties", "1", "standard uncertainties u(x_i) of the components (one consistent unit after "
                                        "multiplying by the sensitivity)", many=True, min_items=1, max_items=200,
                  aliases=("u",)),
            Input("sensitivities", "1", "sensitivity coefficients c_i = df/dx_i (omit = all 1)", many=True,
                  optional=True, min_items=1, max_items=200, aliases=("c",)),
            Input("dof", "1", "degrees of freedom of each component (omit = infinite; use >= 1e6 for infinite)",
                  many=True, optional=True, min_items=1, max_items=200, gt=0),
            Input("coverage_probability", "%", "level of confidence for U", default="95.45 %",
                  default_note="GUM: k = 2 for a normal distribution with infinite dof", gt=50, lt=100)],
    outputs=[Output("combined_uncertainty", "1", "u_c = sqrt(sum (c_i u_i)^2)", sig=6),
             Output("effective_dof", "1", "Welch-Satterthwaite v_eff (1e6 = infinite)", sig=6),
             Output("coverage_factor", "1", "k = t_p(v_eff), v_eff truncated to an integer (GUM G.6.4)", sig=5),
             Output("expanded_uncertainty", "1", "U = k u_c", sig=6),
             Output("contributions_percent", "%", "share of each (c_i u_i)^2 in u_c^2", many=True, sig=4)],
    formula=[("u_c^2 = sum (c_i u(x_i))^2", C_GUM_COMB), ("v_eff = u_c^4 / sum ((c_i u_i)^4 / v_i)", C_GUM_WS),
             "k = t_p(v_eff) from the t distribution (two-sided), U = k u_c"],
    assumptions=["uncorrelated input quantities", "linear model (first-order Taylor expansion)",
                 "v_eff is truncated to the next lower integer before looking up t_p (GUM G.6.4)"],
    citations=[C_GUM_COMB, C_GUM_WS],
    confidence="high",
    constraints=[Constraint("sensitivities and dof lists match the uncertainties list in length",
                            lambda v: (v["sensitivities"] is None or len(v["sensitivities"]) == len(v["uncertainties"]))
                            and (v["dof"] is None or len(v["dof"]) == len(v["uncertainties"])),
                            fix="give one sensitivity and one dof per uncertainty component")],
    tags=["measurement uncertainty", "GUM", "uncertainty budget", "expanded uncertainty", "coverage factor",
          "Welch-Satterthwaite", "effective degrees of freedom", "error propagation", "calibration", "RSS"],
    golden=[
        Golden({"uncertainties": [25, 9.7, 2.9, 16.6], "dof": [18, 25.6, 50, 2], "coverage_probability": "99 %"},
               {"combined_uncertainty": 32.0, "effective_dof": 16.0, "coverage_factor": 2.92,
                "expanded_uncertainty": 93.0}, tol={"combined_uncertainty": 0.015, "effective_dof": 0.05,
                                                    "coverage_factor": 1e-3, "expanded_uncertainty": 0.01},
               source="GUM (JCGM 100:2008) Example H.1 end gauge, Table H.1 and H.1.6: u_c = 32 nm, v_eff = 16, "
                      "U99 = t99(16) u_c = 2.92 x 32 nm = 93 nm (published values are rounded)", kind="published"),
        Golden({"uncertainties": [5.8, 3.9, 6.7], "dof": [24, 5, 8]}, {"combined_uncertainty": 9.7,
                                                                       "effective_dof": 25.6},
               tol={"combined_uncertainty": 3e-3, "effective_dof": 0.01},
               source="GUM H.1.3.2 / H.1.6: u(d) from 5.8, 3.9, 6.7 nm with v = 24, 5, 8 -> u = 9.7 nm, "
                      "v_eff(d) = 25.6 (published from unrounded components)", kind="published"),
        Golden({"uncertainties": [3, 4]}, {"combined_uncertainty": 5.0, "coverage_factor": 2.0,
                                          "expanded_uncertainty": 10.0, "contributions_percent": [36.0, 64.0]},
               rel_tol=3e-6, source="hand: sqrt(9 + 16) = 5; infinite dof at 95.45 % -> k = 2 (GUM Table G.2; "
                                    "the exact 95.45 % normal quantile is 2.0000024); "
                                    "9/25 = 36 %", kind="hand"),
    ],
)
def combined_uncertainty(uncertainties, sensitivities, dof, coverage_probability):
    c = sensitivities or [1.0] * len(uncertainties)
    terms = [abs(ci * ui) for ci, ui in zip(c, uncertainties)]
    uc2 = math.fsum(t * t for t in terms)
    if uc2 == 0:
        raise RangeError("all uncertainty contributions are zero", fix="give non-zero standard uncertainties")
    uc = math.sqrt(uc2)
    if dof is None:
        nu = _INF_DOF
    else:
        den = math.fsum(t ** 4 / d for t, d in zip(terms, dof) if d < _INF_DOF)
        nu = _INF_DOF if den == 0 else min(_INF_DOF, uc ** 4 / den)
    p = coverage_probability / 100.0
    nu_int = max(1, math.floor(nu)) if nu < _INF_DOF else _INF_DOF
    k = norm_ppf(0.5 + p / 2.0) if nu_int >= _INF_DOF else t_ppf(0.5 + p / 2.0, nu_int)
    return {"combined_uncertainty": uc, "effective_dof": nu, "coverage_factor": k, "expanded_uncertainty": k * uc,
            "contributions_percent": [t * t / uc2 * 100.0 for t in terms]}


@calculator(
    id="uncertainty_product_power",
    title="Uncertainty of a product / quotient of powers (relative uncertainties add in quadrature)",
    description="For y = c x1^p1 x2^p2 ... (e.g. R = V/I, P = V I, density = m/V, stress = F/A) the relative combined "
                "standard uncertainty is sqrt(sum (p_i u_i/x_i)^2). Give the values, their standard uncertainties "
                "and the exponents.",
    inputs=[Input("values", "1", "input values x_i", many=True, min_items=1, max_items=100),
            Input("uncertainties", "1", "standard uncertainties u(x_i) (same unit as each x_i)", many=True,
                  min_items=1, max_items=100, min=0),
            Input("exponents", "1", "exponents p_i (e.g. [1, -1] for x1 / x2)", many=True, min_items=1, max_items=100),
            Input("constant", "1", "constant factor c", default=1, default_note="no constant factor")],
    outputs=[Output("result", "1", "y = c prod x_i^p_i", sig=10),
             Output("relative_uncertainty", "1", "u_c(y) / |y|", sig=6),
             Output("relative_uncertainty_percent", "%", "u_c(y) / |y| * 100", sig=6),
             Output("combined_uncertainty", "1", "u_c(y)", sig=6)],
    formula=[("(u_c(y)/y)^2 = sum (p_i u(x_i)/x_i)^2", C_GUM_COMB)],
    assumptions=["uncorrelated inputs", "small relative uncertainties (first-order)", "x_i non-zero",
                 "a negative x_i needs a whole-number exponent p_i (otherwise x_i^p_i is not a real number)"],
    citations=[C_GUM_COMB],
    confidence="high",
    constraints=[Constraint("values, uncertainties and exponents have equal length",
                            lambda v: len(v["values"]) == len(v["uncertainties"]) == len(v["exponents"]),
                            fix="one uncertainty and one exponent per value")],
    tags=["uncertainty propagation", "relative uncertainty", "error propagation", "product", "quotient",
          "power law", "GUM", "measurement"],
    golden=[
        Golden({"values": [10, 2], "uncertainties": [0.1, 0.02], "exponents": [1, -1]},
               {"result": 5.0, "relative_uncertainty_percent": 1.414213562, "combined_uncertainty": 0.0707106781},
               rel_tol=1e-9, source="hand: R = V/I = 10/2 = 5; u_rel = sqrt(0.01^2 + 0.01^2) = 1.41421 %; u = 0.070711",
               kind="hand"),
        Golden({"values": [2], "uncertainties": [0.01], "exponents": [2], "constant": 3.141592653589793},
               {"result": 12.56637061, "relative_uncertainty": 0.01}, rel_tol=1e-9,
               source="hand: A = pi r^2, r = 2 +- 0.01: u_rel = 2*0.01/2 = 0.01; A = 12.566", kind="hand"),
        Golden({"values": [-2, 4], "uncertainties": [0.02, 0.04], "exponents": [3, -1]},
               {"result": -2.0, "relative_uncertainty": 0.0316227766}, rel_tol=1e-9,
               source="hand: y = (-2)^3 / 4 = -8/4 = -2; u_rel = sqrt((3*0.02/2)^2 + (1*0.04/4)^2) = sqrt(0.03^2 + "
                      "0.01^2) = sqrt(0.001) = 0.0316228", kind="hand"),
        Golden({"values": [-4], "uncertainties": [0.1], "exponents": [0.5]}, raises="RangeError",
               source="(-4)^0.5 is not a real number: refused", kind="hand"),
    ],
)
def uncertainty_product_power(values, uncertainties, exponents, constant):
    if any(x == 0 for x in values):
        raise RangeError("a value is zero: relative uncertainties are undefined", fix="use combined_uncertainty "
                         "with sensitivity coefficients instead")
    bad = [i for i, (x, p) in enumerate(zip(values, exponents)) if x < 0 and p != int(p)]
    if bad:
        i = bad[0]
        raise RangeError(f"values[{i}] = {fmt_number(values[i])} is negative and its exponent "
                         f"{fmt_number(exponents[i])} is not a whole number, so x^p is not a real number",
                         fix="use the magnitude |x| if the sign only marks a direction (the relative uncertainty "
                             "is the same), or use combined_uncertainty with sensitivity coefficients",
                         field="values")
    y = constant
    for x, p in zip(values, exponents):
        y *= x ** p
    rel = math.sqrt(math.fsum((p * u / x) ** 2 for x, u, p in zip(values, uncertainties, exponents)))
    return {"result": y, "relative_uncertainty": rel, "relative_uncertainty_percent": rel * 100.0,
            "combined_uncertainty": abs(y) * rel}


@calculator(
    id="type_b_uncertainty",
    title="Type B standard uncertainty from a tolerance or resolution (rect., triangular, U-shaped)",
    description="Standard uncertainty from a half-width a (+-a limits, datasheet tolerance, display resolution, "
                "temperature cycling) for an assumed distribution: rectangular a/sqrt(3), triangular a/sqrt(6), "
                "U-shaped (arcsine) a/sqrt(2), normal with stated coverage factor, digital resolution r/sqrt(12).",
    inputs=[Input("half_width", "1", "half-width a of the interval (for resolution: the resolution step)", gt=0,
                  aliases=("a", "tolerance")),
            Input("distribution", "text", "assumed distribution", default="rectangular",
                  default_note="GUM 4.3.7: use rectangular when only the limits are known",
                  choices={"rectangular": "u = a / sqrt(3)", "triangular": "u = a / sqrt(6)",
                           "u_shaped": "arcsine, u = a / sqrt(2) (cyclic variation)",
                           "normal": "a is an expanded uncertainty with coverage factor k: u = a / k",
                           "resolution": "a is the resolution step of a digital display: u = a / sqrt(12)"}),
            Input("coverage_factor", "1", "k for the 'normal' option", default=2, default_note="k = 2 (about 95 %)",
                  gt=0, max=10)],
    outputs=[Output("standard_uncertainty", "1", "standard uncertainty u", sig=8),
             Output("divisor", "1", "divisor applied to a", sig=8)],
    formula=[("rectangular u = a/sqrt(3); triangular u = a/sqrt(6)", C_GUM_TYPEB),
             "U-shaped (arcsine) u = a/sqrt(2); normal u = a/k; resolution u = r/sqrt(12) (= (r/2)/sqrt(3))"],
    assumptions=["a is the half-width of a symmetric interval"],
    citations=[C_GUM_TYPEB],
    confidence="high",
    tags=["type B uncertainty", "rectangular distribution", "tolerance", "resolution", "standard uncertainty",
          "datasheet accuracy", "GUM", "triangular", "arcsine"],
    golden=[
        Golden({"half_width": 1}, {"standard_uncertainty": 0.5773502692}, rel_tol=1e-9,
               source="GUM 4.3.7: u = a/sqrt(3) = 1/1.7320508 = 0.57735", kind="standard"),
        Golden({"half_width": 0.5, "distribution": "u_shaped"}, {"standard_uncertainty": 0.35}, rel_tol=0.011,
               source="GUM H.1.3.4: cyclic room-temperature variation of amplitude 0.5 degC, U-shaped (arcsine) "
                      "distribution -> u = 0.35 degC (0.5/sqrt(2) = 0.354)", kind="published"),
        Golden({"half_width": 0.01, "distribution": "resolution"}, {"standard_uncertainty": 0.002886751346},
               rel_tol=1e-9, source="hand: 0.01/sqrt(12) = 0.01/3.4641016 = 0.0028868", kind="hand"),
    ],
)
def type_b_uncertainty(half_width, distribution, coverage_factor):
    div = {"rectangular": math.sqrt(3.0), "triangular": math.sqrt(6.0), "u_shaped": math.sqrt(2.0),
           "normal": coverage_factor, "resolution": math.sqrt(12.0)}[distribution]
    return {"standard_uncertainty": half_width / div, "divisor": div}


# ================================================================================================ discrete / reliability
@calculator(
    id="binomial_probability",
    title="Binomial probabilities: P(X = k), P(X <= k), P(X >= k) for n trials",
    description="Probability of k successes (defects, failures, passes) in n independent trials with success "
                "probability p, cumulative probabilities, mean and standard deviation.",
    inputs=[Input("n", "1", "number of trials", integer=True, min=1, max=10000000),
            Input("p", "1", "probability of success per trial (0..1)", min=0, max=1, aliases=("probability",)),
            Input("k", "1", "number of successes", integer=True, min=0)],
    outputs=[Output("p_equal", "1", "P(X = k)", sig=8), Output("p_at_most", "1", "P(X <= k)", sig=8),
             Output("p_at_least", "1", "P(X >= k)", sig=8), Output("mean", "1", "n p"),
             Output("std", "1", "sqrt(n p (1 - p))")],
    formula=["P(X = k) = C(n, k) p^k (1 - p)^(n - k)", ("P(X <= k) = I_(1-p)(n - k, k + 1)", C_AS_BINOM)],
    assumptions=["independent trials with constant p"],
    citations=[C_EH_BINOM, C_AS_BINOM, C_DLMF_BETA],
    confidence="high",
    constraints=[Constraint("k <= n", lambda v: v["k"] <= v["n"], fix="k cannot exceed n")],
    tags=["binomial", "probability", "defects", "pass fail", "acceptance sampling", "trials", "success"],
    golden=[
        Golden({"n": 10, "p": 0.5, "k": 3}, {"p_at_most": 0.171875, "p_equal": 0.1171875, "p_at_least": 0.9453125},
               rel_tol=1e-9, source="hand: (1 + 10 + 45 + 120)/1024 = 176/1024 = 0.171875; C(10,3)/1024 = 120/1024; "
                                    "P(X >= 3) = 1 - 56/1024 = 0.9453125", kind="hand"),
        Golden({"n": 20, "p": 0.05, "k": 0}, {"p_equal": 0.3584859224}, rel_tol=1e-9,
               source="hand: 0.95^20 = 0.358486", kind="hand"),
    ],
)
def binomial_probability(n, p, k):
    pe = binom_pmf(k, n, p)
    le = binom_cdf(k, n, p)
    ge = 1.0 - binom_cdf(k - 1, n, p)
    return {"p_equal": pe, "p_at_most": le, "p_at_least": ge, "mean": n * p, "std": math.sqrt(n * p * (1 - p))}


@calculator(
    id="poisson_probability",
    title="Poisson probabilities: P(X = k), P(X <= k), P(X >= k) for a mean count",
    description="Probability of k events (failures per year, defects per board, arrivals per hour) when events "
                "occur at random with mean count lambda in the interval.",
    inputs=[Input("mean_count", "1", "expected number of events lambda", min=0, max=1e7, aliases=("lambda", "mu")),
            Input("k", "1", "number of events", integer=True, min=0)],
    outputs=[Output("p_equal", "1", "P(X = k)", sig=8), Output("p_at_most", "1", "P(X <= k)", sig=8),
             Output("p_at_least", "1", "P(X >= k)", sig=8), Output("std", "1", "sqrt(lambda)")],
    formula=["P(X = k) = e^-lambda lambda^k / k!", ("P(X <= k) = Q(k + 1, lambda)", C_DLMF_GAMMA)],
    assumptions=["independent events at a constant mean rate"],
    citations=[C_EH_POISSON, C_DLMF_GAMMA],
    confidence="high",
    tags=["Poisson", "probability", "count", "rare events", "failures", "defects per unit", "arrivals"],
    golden=[
        Golden({"mean_count": 3, "k": 2}, {"p_at_most": 0.4231900811, "p_equal": 0.2240418077}, rel_tol=1e-9,
               source="hand: e^-3 (1 + 3 + 4.5) = 8.5*0.0497871 = 0.423190; e^-3*9/2 = 0.224042", kind="hand"),
        Golden({"mean_count": 0.5, "k": 1}, {"p_at_least": 0.3934693403}, rel_tol=1e-9,
               source="hand: 1 - e^-0.5 = 1 - 0.606531 = 0.393469", kind="hand"),
    ],
)
def poisson_probability(mean_count, k):
    return {"p_equal": poisson_pmf(k, mean_count), "p_at_most": poisson_cdf(k, mean_count),
            "p_at_least": 1.0 - poisson_cdf(k - 1, mean_count), "std": math.sqrt(mean_count)}


@calculator(
    id="weibull_reliability",
    title="Weibull reliability: R(t), failure probability, hazard rate, MTTF, B10 life",
    description="Two- or three-parameter Weibull life model (bearings, fatigue, electronics wear-out): reliability "
                "at time t, cumulative failure probability, failure density, hazard rate, mean time to failure and "
                "the B-life (time by which a given % has failed).",
    inputs=[Input("shape", "1", "shape parameter beta (1 = constant failure rate)", gt=0, max=100, aliases=("beta",)),
            Input("scale", "1", "scale parameter eta (characteristic life, same unit as t)", gt=0, aliases=("eta",)),
            Input("time", "1", "time / cycles t (same unit as eta)", min=0, aliases=("t",)),
            Input("location", "1", "location (failure-free time) gamma", default=0, default_note="2-parameter Weibull",
                  min=0),
            Input("b_percent", "%", "B-life percentage (B10 = 10 %)", default="10 %", default_note="B10 life",
                  gt=0, lt=100)],
    outputs=[Output("reliability", "1", "R(t) = exp(-((t - gamma)/eta)^beta)", sig=8),
             Output("failure_probability", "1", "F(t) = 1 - R(t)", sig=8),
             Output("pdf", "1", "failure density f(t) (per unit of t)", sig=8),
             Output("hazard_rate", "1", "h(t) = f / R (per unit of t)", sig=8),
             Output("mttf", "1", "mean life gamma + eta Gamma(1 + 1/beta)", sig=8),
             Output("b_life", "1", "time at which b_percent have failed", sig=8)],
    formula=["R = exp(-((t - g)/eta)^beta)", "h = (beta/eta)((t - g)/eta)^(beta - 1)",
             ("MTTF = g + eta Gamma(1 + 1/beta)", C_DLMF_GAMMAFN), "B_p = g + eta (-ln(1 - p))^(1/beta)"],
    assumptions=["Weibull-distributed life; t >= gamma"],
    citations=[C_EH_WEIBULL, C_DLMF_GAMMAFN],
    confidence="high",
    tags=["Weibull", "reliability", "MTTF", "B10 life", "failure rate", "hazard", "life", "bearing life", "wear out"],
    golden=[
        Golden({"shape": 1, "scale": 1000, "time": 1000}, {"reliability": 0.3678794412, "mttf": 1000.0,
                                                           "hazard_rate": 0.001},
               rel_tol=1e-9, source="hand: beta = 1 (exponential): R = e^-1 = 0.367879; MTTF = eta = 1000; "
                                    "h = 1/1000", kind="hand"),
        Golden({"shape": 2, "scale": 1000, "time": 500}, {"reliability": 0.7788007831, "mttf": 886.2269255,
                                                          "b_life": 324.592846},
               rel_tol=1e-8, source="hand: R = exp(-0.25) = 0.778801; MTTF = 1000 Gamma(1.5) = 1000 sqrt(pi)/2 = "
                                    "886.227; B10 = 1000 sqrt(-ln 0.9) = 324.593", kind="hand"),
    ],
)
def weibull_reliability(shape, scale, time, location, b_percent):
    if time < location:
        raise RangeError("time is below the location (failure-free) parameter", fix="t must be >= gamma")
    z = (time - location) / scale
    r = math.exp(-(z ** shape))
    h = (shape / scale) * z ** (shape - 1) if (z > 0 or shape >= 1) else math.inf
    if not math.isfinite(h):
        raise RangeError("the hazard rate is infinite at t = gamma for beta < 1", fix="use t > gamma")
    return {"reliability": r, "failure_probability": 1.0 - r, "pdf": h * r, "hazard_rate": h,
            "mttf": location + scale * math.gamma(1.0 + 1.0 / shape),
            "b_life": location + scale * (-math.log(1.0 - b_percent / 100.0)) ** (1.0 / shape)}


@calculator(
    id="sample_size_mean",
    title="Sample size to estimate a mean or detect a shift (z or t based)",
    description="Minimum number of measurements to estimate a mean within +-delta, or to detect a shift delta of "
                "the mean with significance alpha and power 1 - beta (one- or two-sided), with known sigma (z) or "
                "with the t-iteration when sigma is only estimated.",
    inputs=[Input("sigma", "1", "standard deviation (same unit as delta)", gt=0, aliases=("std",)),
            Input("delta", "1", "allowed error / shift to detect", gt=0, aliases=("margin", "shift")),
            Input("purpose", "text", "what the sample is for", default="two_sided_test",
                  default_note="two-sided test of a mean shift",
                  choices={"estimate": "confidence interval half-width delta: N = (z_1-a/2 sigma/delta)^2",
                           "two_sided_test": "detect a shift delta: N = (z_1-a/2 + z_1-b)^2 (sigma/delta)^2",
                           "one_sided_test": "detect an increase delta: N = (z_1-a + z_1-b)^2 (sigma/delta)^2"}),
            Input("alpha", "1", "significance level", default=0.05, default_note="5 %", gt=0, lt=0.5),
            Input("beta", "1", "probability of missing the shift (1 - power)", default=0.10,
                  default_note="90 % power", gt=0, lt=0.5),
            Input("sigma_known", "bool", "sigma known (z) or estimated from data (t iteration)", default=True,
                  default_note="z formula as in NIST e-Handbook 7.2.2.2")],
    outputs=[Output("n_required", "1", "minimum sample size (rounded up)", integer=True),
             Output("n_exact", "1", "un-rounded formula value", sig=6)],
    formula=["estimate: N = (z_1-a/2 sigma / delta)^2", "test: N = (z_1-a(/2) + z_1-b)^2 (sigma/delta)^2",
             "sigma estimated: replace z by t with N - 1 degrees of freedom and iterate"],
    assumptions=["normal data, independent measurements"],
    citations=[C_EH_SAMPLESIZE, C_EH_TTABLE],
    confidence="high",
    tags=["sample size", "how many samples", "number of tests", "power analysis", "statistical power", "margin of "
                                                                                                   "error"],
    golden=[
        Golden({"sigma": 1, "delta": 1, "purpose": "one_sided_test"}, {"n_exact": 8.567, "n_required": 9},
               rel_tol=6e-4, source="NIST e-Handbook 7.2.2.2: alpha 0.05, beta 0.10, shift of one sigma: N = "
                                    "(1.645 + 1.282)^2 = 8.567 -> 9", kind="published"),
        Golden({"sigma": 1, "delta": 1, "purpose": "one_sided_test", "sigma_known": False}, {"n_required": 11},
               source="NIST e-Handbook 7.2.2.2 t-iteration: N = (1.860 + 1.397)^2 = 10.6 -> 11", kind="published"),
        Golden({"sigma": 2, "delta": 0.5, "purpose": "estimate"}, {"n_required": 62, "n_exact": 61.46334}, rel_tol=1e-5,
               source="hand: (1.959964*2/0.5)^2 = 7.839856^2 = 61.4633 -> 62 (NIST 7.2.2.2 form N >= (1.96/delta)^2 "
                      "sigma^2)", kind="hand"),
    ],
)
def sample_size_mean(sigma, delta, purpose, alpha, beta, sigma_known):
    def crit(q, nu):
        return norm_ppf(q) if nu is None else t_ppf(q, nu)

    def n_of(nu):
        if purpose == "estimate":
            return (crit(1 - alpha / 2, nu) * sigma / delta) ** 2
        a = crit(1 - alpha / 2, nu) if purpose == "two_sided_test" else crit(1 - alpha, nu)
        return (a + crit(1 - beta, nu)) ** 2 * (sigma / delta) ** 2

    n = n_of(None)
    if not sigma_known:
        nr = max(2, math.ceil(n))
        for _ in range(100):
            n = n_of(nr - 1)
            new = max(2, math.ceil(n))
            if new == nr:
                break
            nr = new
    return {"n_required": max(1, math.ceil(n - 1e-12)), "n_exact": n}
