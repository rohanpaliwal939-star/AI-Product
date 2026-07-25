"""
train.py — trains "will this delivery trip be late?" models on trips.csv.

Pipeline:
  1. Load trips.csv (run generate_data.py first).
  2. Build features — including the driver's historical average delay,
     computed ONLY from trips that happened earlier (no leakage, see below).
  3. Split by TIME: first 80% of dates = training, last 20% = test.
     (Random splits would let the model peek at the future — a trip from
     the test week's Monday could inform a prediction about the previous
     month. Time splits mimic how the model is actually used: trained on
     the past, scored on the future.)
  4. Score a rule-of-thumb baseline (flag if distance > 12 km or peak hour),
     a logistic regression, and a gradient boosting model.
  5. Print a comparison table and save the best model + everything
     predict.py needs to score a single new trip.

Usage:
  python train.py
"""

import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, "trips.csv")
MODEL_PATH = os.path.join(HERE, "model.joblib")

PEAK_HOURS = set(range(8, 12)) | set(range(17, 21))  # 8-11am, 5-8pm


def build_features(df):
    """Add model features to the raw trips dataframe.

    The subtle one is driver_hist_avg_delay: for each trip, the average
    delay_minutes of that driver's PREVIOUS trips only. If we used the
    driver's overall average (including future trips), the feature would
    secretly contain the answer for the very rows we're predicting —
    that's "leakage", and it makes offline metrics look great while the
    deployed model underperforms. The expanding().mean().shift(1) trick
    guarantees each row only sees strictly earlier trips.
    """
    df = df.sort_values(["date", "hour", "trip_id"]).reset_index(drop=True)

    df["is_peak_hour"] = df["hour"].isin(PEAK_HOURS).astype(int)

    # Driver's running average delay over their own earlier trips.
    df["driver_hist_avg_delay"] = (
        df.groupby("driver_id")["delay_minutes"]
        .transform(lambda s: s.expanding().mean().shift(1))
    )
    # A driver's first-ever trip has no history. Fall back to the running
    # average across ALL earlier trips (still strictly past-only, so still
    # leak-free). The very first row of the dataset gets 0.
    global_running_mean = df["delay_minutes"].expanding().mean().shift(1)
    df["driver_hist_avg_delay"] = df["driver_hist_avg_delay"].fillna(global_running_mean).fillna(0)

    # One-hot encode the categorical columns (zone, vehicle_type) so the
    # models can use them; drop_first avoids redundant columns.
    df = pd.get_dummies(df, columns=["zone", "vehicle_type"], prefix=["zone", "veh"])
    return df


def metric_row(name, y_true, y_pred, y_prob):
    """Compute the four evaluation metrics. In PM terms:

    - PRECISION: of the trips we flagged as "will be late", what fraction
      actually were late? Low precision = crying wolf — ops teams get
      alerts they learn to ignore, customers get apology messages for
      deliveries that arrive on time.

    - RECALL: of the trips that truly ended up late, what fraction did we
      catch in advance? Low recall = late deliveries blindside us — no
      proactive customer message, no chance to re-route.

    - F1: single number balancing precision and recall (their harmonic
      mean). Useful when you want one score to compare models, because you
      can always max out one of the two by sacrificing the other (flag
      every trip → perfect recall, terrible precision).

    - AUC: "if I hand the model one late trip and one on-time trip, how
      often does it give the late one a higher risk score?" 0.5 = coin
      flip, 1.0 = perfect ranking. Unlike the other three, AUC doesn't
      depend on where we set the alert threshold — it measures whether
      the risk scores rank trips correctly at all. (For the rule baseline,
      the "score" is just 0 or 1, so its AUC is naturally weaker.)
    """
    return {
        "model": name,
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred),
        "f1": f1_score(y_true, y_pred),
        "auc": roc_auc_score(y_true, y_prob),
    }


def main():
    df = build_features(pd.read_csv(DATA_PATH))

    # ---- Time-based split: first 80% of distinct dates train, rest test ----
    dates = sorted(df["date"].unique())
    cutoff = dates[int(len(dates) * 0.8)]
    train_df = df[df["date"] < cutoff]
    test_df = df[df["date"] >= cutoff]
    print(f"Train: {len(train_df)} trips ({dates[0]} to {cutoff}), "
          f"Test: {len(test_df)} trips ({cutoff} to {dates[-1]})")

    feature_cols = (
        ["hour", "is_peak_hour", "driver_hist_avg_delay", "distance_km", "num_stops"]
        + [c for c in df.columns if c.startswith(("zone_", "veh_"))]
    )
    X_train, y_train = train_df[feature_cols], train_df["is_late"]
    X_test, y_test = test_df[feature_cols], test_df["is_late"]

    rows = []

    # ---- Rule baseline: flag if distance > 12 km OR peak hour ----
    # This is what a dispatcher's gut feel looks like as code. Any ML model
    # that can't beat it isn't worth deploying.
    rule_pred = ((test_df["distance_km"] > 12) | (test_df["is_peak_hour"] == 1)).astype(int)
    rows.append(metric_row("rule baseline", y_test, rule_pred, rule_pred))

    # ---- Logistic regression ----
    # Simple, fast, explainable: each feature gets a weight you can read.
    # Scaling first so features on different ranges (km vs. minutes) are
    # treated fairly.
    logreg = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    logreg.fit(X_train, y_train)
    lr_prob = logreg.predict_proba(X_test)[:, 1]
    rows.append(metric_row("logistic regression", y_test, (lr_prob >= 0.5).astype(int), lr_prob))

    # ---- Gradient boosting ----
    # Learns non-linear patterns and interactions (e.g. "vans are only slow
    # AT peak", "Z3 is worse DURING peak") that a linear model can't.
    gbm = GradientBoostingClassifier(random_state=42)
    gbm.fit(X_train, y_train)
    gb_prob = gbm.predict_proba(X_test)[:, 1]
    rows.append(metric_row("gradient boosting", y_test, (gb_prob >= 0.5).astype(int), gb_prob))

    # ---- Comparison table ----
    table = pd.DataFrame(rows).set_index("model")
    print("\nTest-set comparison (late = delay > 15 min):\n")
    print(table.round(3).to_string())

    # ---- Save the best model (by AUC — ranking quality, threshold-free) ----
    best_name, best_model = max(
        [("logistic regression", logreg), ("gradient boosting", gbm)],
        key=lambda item: table.loc[item[0], "auc"],
    )
    # predict.py needs more than the model: the exact feature column order,
    # and each driver's historical average delay as of the end of training
    # (a new trip's driver history = everything we've seen so far).
    artifact = {
        "model": best_model,
        "model_name": best_name,
        "feature_cols": feature_cols,
        "driver_avg_delay": train_df.groupby("driver_id")["delay_minutes"].mean().to_dict(),
        "global_avg_delay": float(train_df["delay_minutes"].mean()),
        "peak_hours": sorted(PEAK_HOURS),
    }
    joblib.dump(artifact, MODEL_PATH)
    print(f"\nSaved best model ({best_name}, AUC={table.loc[best_name, 'auc']:.3f}) to {MODEL_PATH}")


if __name__ == "__main__":
    main()
