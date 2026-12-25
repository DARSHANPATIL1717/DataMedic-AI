"""Deterministic tabular quality checks. Dataframe indices are original record numbers."""

import io

import numpy as np
import pandas as pd
from cleanlab.filter import find_label_issues
from scipy.stats import ks_2samp
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    normalized_mutual_info_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from security import UserError

WEIGHTS = dict(Completeness=30, Consistency=20, Uniqueness=20, Labels=20, Balance=10)
ACTIONS = [
    "Remove exact duplicates",
    "Normalize text",
    "Cap IQR outliers",
    "Fill missing values",
]


def read(raw):
    if len(raw) > 10_000_000:
        raise UserError("Choose a CSV under 10 MB.")
    d = pd.read_csv(
        io.BytesIO(raw),
        encoding="utf-8-sig",
        nrows=50001,
        na_values=["?", "null"],
        skipinitialspace=False,
    )
    if d.empty or len(d) > 50000 or not 2 <= len(d.columns) <= 100 or d.size > 2000000:
        raise UserError(
            "Use 1–50,000 records, 2–100 columns and at most 2 million cells."
        )
    d = d.replace(r"^\s*$", np.nan, regex=True).replace([np.inf, -np.inf], np.nan)
    d.index = pd.RangeIndex(1, len(d) + 1, name="Record")
    return d


def demo():
    rng = np.random.default_rng(7)
    n = 800
    months = rng.integers(1, 70, n)
    fee = rng.normal(65, 15, n).round(2)
    y = (fee - months + rng.normal(0, 7, n) > 50).astype(int)
    d = pd.DataFrame(
        dict(
            tenure=months,
            monthly_fee=fee,
            annual_fee=12 * fee,
            plan=rng.choice(["Basic", "Plus", "Pro"], n),
            churn=y,
        )
    )
    d.loc[:75, "monthly_fee"] = np.nan
    d.loc[80:95, "tenure"] = 850
    d.loc[100:145, "plan"] = " basic "
    d.loc[150:175, "churn"] = 1 - y[150:176]
    return pd.concat([d, d.iloc[200:250]]).to_csv(index=False).encode()


def normalize(s):
    return (
        s.astype("string")
        .str.strip()
        .str.casefold()
        .astype(object)
        .where(s.notna(), np.nan)
    )


def groups(x):
    x = x.copy()
    for c in x.select_dtypes(exclude="number"):
        x[c] = normalize(x[c])
    return pd.util.hash_pandas_object(x, index=False)


def split(d, t):
    labeled = d.dropna(subset=[t])
    x = labeled.drop(columns=t)
    y = labeled[t].astype(str)
    if not 2 <= y.nunique() <= 50 or y.value_counts().min() < 5:
        raise UserError(
            "Comparison needs 2–50 classes with at least five labeled examples each."
        )
    g = groups(x)
    for a, b in StratifiedGroupKFold(5, shuffle=True, random_state=19).split(x, y, g):
        if y.iloc[a].nunique() == y.iloc[b].nunique() == y.nunique():
            test = labeled.iloc[b]
            return d.drop(test.index), test
    raise UserError(
        "Unable to separate identical predictors while retaining every class. Disable holdout for profiling."
    )


def classifier(x):
    num = x.select_dtypes("number").columns.tolist()
    cat = [c for c in x if c not in num]
    pre = ColumnTransformer(
        [
            ("num", SimpleImputer(strategy="median", keep_empty_features=True), num),
            (
                "cat",
                make_pipeline(
                    SimpleImputer(strategy="most_frequent", keep_empty_features=True),
                    OneHotEncoder(handle_unknown="ignore", max_categories=64),
                ),
                cat,
            ),
        ]
    )
    return make_pipeline(
        pre, RandomForestClassifier(n_estimators=80, random_state=17, n_jobs=2)
    )


def features(x):
    x = x.copy()
    for c in x.select_dtypes(exclude="number"):
        x[c] = x[c].astype("string").astype(object).where(x[c].notna(), np.nan)
    return x


def bounds(s):
    a, b = s.quantile([0.25, 0.75])
    return (
        (a - 1.5 * (b - a), b + 1.5 * (b - a))
        if b > a and s.nunique() > 5
        else (-np.inf, np.inf)
    )


def repair(d, t, actions, drop=(), test=None):
    if t in drop or len(set(d.columns) - set(drop)) < 2:
        raise UserError("Keep the target and at least one predictor.")
    train = d.copy()
    if ACTIONS[0] in actions:
        train = train.drop_duplicates()
    frames = [train.drop(columns=list(drop))]
    if test is not None:
        frames.append(test.drop(columns=list(drop)))
    for c in frames[0].columns.drop(t):
        s = frames[0][c]
        numeric = pd.api.types.is_numeric_dtype(s)
        if ACTIONS[1] in actions and not numeric:
            for f in frames:
                f[c] = normalize(f[c])
        if ACTIONS[2] in actions and numeric:
            lo, hi = bounds(s)
            if np.isfinite(lo):
                for f in frames:
                    f[c] = (
                        pd.to_numeric(f[c], errors="coerce").astype(float).clip(lo, hi)
                    )
        if ACTIONS[3] in actions and s.notna().any():
            val = frames[0][c].median() if numeric else frames[0][c].mode().iloc[0]
            for f in frames:
                if numeric and f[c].isna().any():
                    f[c] = f[c].astype(float)
                f[c] = f[c].fillna(val)
    return frames if test is not None else frames[0]


def compare(d, test, t, plans):
    if test is None:
        raise UserError("Reserve a test set on Home first.")
    out = {}
    for name, steps in [("Original", []), ("Cleaned", plans)]:
        a, b = d.copy(), test.copy()
        for actions, drop in steps:
            a, b = repair(a, t, actions, drop, b)
        a = a.dropna(subset=[t])
        x = features(a.drop(columns=t))
        model = classifier(x).fit(x, a[t].astype(str))
        pred = model.predict(features(b.drop(columns=t)))
        y = b[t].astype(str)
        p, r, f, _ = precision_recall_fscore_support(
            y, pred, average="macro", zero_division=0
        )
        out[name] = dict(Accuracy=accuracy_score(y, pred), Precision=p, Recall=r, F1=f)
    return out


def diagnose(d, t, ref=None):
    x = d.drop(columns=t)
    num = x.select_dtypes("number")
    issues = []
    notes = []

    def add(kind, col, ids, message, level="Warning", count=None):
        ids = list(ids)
        issues.append(
            dict(
                Check=kind,
                Column=col,
                Severity=level,
                Count=len(ids) if count is None else count,
                Advice=message,
                Records=[int(i) for i in ids[:100]],
            )
        )

    for c in d:
        m = d[c].isna()
        if m.any():
            tip = (
                "Recover labels from source. Unlabeled rows are excluded from training."
                if c == t
                else (
                    "No observed values. Consider removing this field."
                    if m.all()
                    else "Fill with the median to limit sensitivity to extreme values."
                    if c in num
                    else "Consider the most frequent category if missingness is incidental."
                )
            )
            add(
                "Missing values",
                c,
                d.index[m],
                f"{m.mean():.1%} missing. " + tip,
                "Critical" if m.mean() >= 0.2 or c == t else "Warning",
            )
    dup = d.duplicated()
    if dup.any():
        add(
            "Exact duplicates",
            "All",
            d.index[dup],
            "Confirm repeated observations are accidental before removing extra copies.",
        )
    bad = set()
    for c in x:
        s = x[c]
        if s.nunique() <= 1:
            add(
                "Constant",
                c,
                [],
                "Consider removing this field. It carries no variation.",
                count=len(s),
            )
        if c in num:
            l, h = bounds(s)
            idx = s.index[(s < l) | (s > h)]
            if len(idx):
                bad.update(idx)
                add(
                    "IQR outliers",
                    c,
                    idx,
                    f"Check values outside {l:.3g} to {h:.3g}. Cap only if extreme values are errors.",
                )
        else:
            z = normalize(s)
            idx = s.index[
                s.notna()
                & (
                    s.astype(str).str.strip().ne(s.astype(str))
                    | z.isin(z[s.astype(str).groupby(z).transform("nunique") > 1])
                )
            ]
            if len(idx):
                bad.update(idx)
                add(
                    "Text variants",
                    c,
                    idx,
                    "Review spelling variants before trimming whitespace and folding case.",
                )
    if len(num.columns) and len(x) >= 25:
        flags = IsolationForest(n_estimators=70, random_state=14).fit_predict(
            num.fillna(num.median()).fillna(0)
        )
        if (flags < 0).any():
            add(
                "Isolation Forest",
                "Numeric",
                x.index[flags < 0],
                "Inspect unusual combinations. These may be valid rare events.",
                "Review",
            )
    corr = num.corr().abs()
    for i, c in enumerate(corr):
        for k in corr.index[:i]:
            if corr.loc[c, k] >= 0.95:
                add(
                    "Redundancy",
                    c,
                    [],
                    f"Absolute correlation with {k} is {corr.loc[c, k]:.3f}. Consider retaining one.",
                    count=int(x[[c, k]].dropna().shape[0]),
                )
    unique = x.drop_duplicates().iloc[:2000]
    if len(unique) >= 2:
        docs = [
            " ".join(f"{j}={str(v)[:50]}" for j, v in enumerate(row))
            for row in unique.itertuples(index=False, name=None)
        ]
        vec = TfidfVectorizer(
            analyzer="char", ngram_range=(3, 3), max_features=30000, lowercase=False
        ).fit_transform(docs)
        dist, near = (
            NearestNeighbors(n_neighbors=2, metric="cosine").fit(vec).kneighbors(vec)
        )
        pairs = {
            tuple(sorted((int(unique.index[i]), int(unique.index[j]))))
            for i, (ds, js) in enumerate(zip(dist, near))
            for r, j in zip(ds, js)
            if j != i and r <= 0.05
        }
        if pairs:
            add(
                "Near duplicates",
                "Predictors",
                [v for p in sorted(pairs)[:50] for v in p],
                "Records are listed in pairs with cosine similarity ≥ 0.95. Verify manually.",
                "Review",
                len(pairs),
            )
    notes.append(
        "Near matches use character trigrams on the first 2,000 distinct predictor rows, up to 50 characters per cell."
    )
    a = d.dropna(subset=[t])
    y = a[t].astype(str)
    freq = y.value_counts()
    balance = labels = None
    if 2 <= len(freq) <= 50:
        balance = float(freq.min() / freq.max())
        if balance < 0.5:
            add(
                "Class imbalance",
                t,
                [],
                f"Largest class is {1 / balance:.1f}× the smallest. Track macro F1 and consider class weights.",
                count=int(freq.min()),
            )
        for c in x:
            s = a[c]
            if s.nunique() < 2:
                continue
            rel = (
                abs(s.corr(pd.Series(pd.factorize(y)[0], index=y.index)))
                if c in num and len(freq) == 2
                else 0
            )
            nmi = (
                normalized_mutual_info_score(y, s.astype(str))
                if s.nunique() <= max(10, len(y) // 10)
                else 0
            )
            if rel >= 0.95 or nmi >= 0.9:
                add(
                    "Possible leakage",
                    c,
                    [],
                    f"Strong target association (|r| {rel:.2f}, NMI {nmi:.2f}, untested measures shown as zero). Verify availability at prediction time.",
                    "Critical",
                    len(y),
                )
        g = groups(a.drop(columns=t))
        folds = min(4, int(freq.min()))
        if folds >= 2 and len(a) <= 15000 and len(a) >= 20 and g.nunique() >= folds:
            xx = features(a.drop(columns=t))
            cv = list(
                StratifiedGroupKFold(folds, shuffle=True, random_state=11).split(
                    xx, y, g
                )
            )
            if all(y.iloc[i].nunique() == len(freq) for i, _ in cv):
                probs = cross_val_predict(
                    classifier(xx), xx, y, cv=cv, method="predict_proba"
                )
                ids = find_label_issues(
                    labels=np.unique(y, return_inverse=True)[1],
                    pred_probs=probs,
                    n_jobs=1,
                    return_indices_ranked_by="self_confidence",
                )
                labels = 1 - len(ids) / len(a)
                if len(ids):
                    add(
                        "Possible label errors",
                        t,
                        a.index[ids],
                        "Cleanlab found disagreement with out-of-fold predictions. Verify against source records before relabeling.",
                        "Review",
                    )
    if labels is None:
        notes.append(
            "Label review unavailable. Requires 20–15,000 labeled rows, 2–50 classes and adequate grouped folds."
        )
    if ref is not None:
        for c in num:
            if (
                c in ref.select_dtypes("number")
                and min(num[c].count(), ref[c].count()) >= 5
            ):
                stat, p = ks_2samp(num[c].dropna(), ref[c].dropna())
                if p < 0.05 and stat >= 0.1:
                    add(
                        "Distribution drift",
                        c,
                        [],
                        f"KS statistic {stat:.3f}, p={p:.3g}. Check sampling and unit changes.",
                        count=int(num[c].count()),
                    )
        notes.append(
            "Drift compares shared numeric predictors with at least five values each. KS flags require p < .05 and D ≥ .10."
        )
    parts = dict(
        Completeness=1 - d.isna().sum().sum() / d.size,
        Consistency=1 - len(bad) / len(d),
        Uniqueness=1 - dup.mean(),
        Labels=labels,
        Balance=balance,
    )
    return dict(
        parts={
            k: None if v is None else round(float(v) * 100, 2) for k, v in parts.items()
        },
        issues=issues,
        notes=notes,
    )


def score(parts, weights):
    active = {k: v for k, v in parts.items() if v is not None and weights[k] > 0}
    if not active:
        raise UserError("Assign a positive weight to an available component.")
    return round(
        sum(weights[k] * v for k, v in active.items())
        / sum(weights[k] for k in active),
        1,
    )
