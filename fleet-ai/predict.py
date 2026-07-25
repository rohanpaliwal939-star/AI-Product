"""
predict.py — score one trip: how likely is it to be late?

Takes a JSON object describing a single upcoming trip and prints the
probability that it finishes more than 15 minutes late, using the model
saved by train.py.

Usage (JSON as argument, or piped on stdin):
  python predict.py '{"hour": 18, "driver_id": "D07", "zone": "Z3",
                      "distance_km": 14.2, "vehicle_type": "van", "num_stops": 5}'

  echo '{"hour": 9, "driver_id": "D01", "zone": "Z1", "distance_km": 4.0,
         "vehicle_type": "bike", "num_stops": 2}' | python predict.py

Output (JSON on stdout):
  {"late_probability": 0.83, "flag_late": true, "model": "gradient boosting"}

How to read late_probability (PM version): it's the model's confidence,
0 to 1, that THIS trip will be >15 min late. 0.83 means "of 100 trips
that look exactly like this one, we expect ~83 to be late." It is a risk
score, not a verdict — the product decides what to do at which level
(e.g. >0.7: proactively message the customer; 0.4-0.7: watch it;
<0.4: nothing). flag_late just applies a 0.5 cutoff for convenience.
"""

import json
import os
import sys

import joblib
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "model.joblib")


def predict_one(trip, artifact):
    """Build the same features train.py used, in the same column order."""
    row = {
        "hour": int(trip["hour"]),
        "is_peak_hour": int(int(trip["hour"]) in set(artifact["peak_hours"])),
        # Driver history: the average delay we saw from this driver during
        # training. A driver we've never seen gets the fleet-wide average —
        # the honest guess when we know nothing about them yet.
        "driver_hist_avg_delay": artifact["driver_avg_delay"].get(
            trip["driver_id"], artifact["global_avg_delay"]
        ),
        "distance_km": float(trip["distance_km"]),
        "num_stops": int(trip.get("num_stops", 1)),
    }
    X = pd.DataFrame([row])
    # One-hot columns: set the matching zone/vehicle column to 1, all
    # others to 0. reindex guarantees the exact columns and order the
    # model was trained on (a mismatch would silently corrupt predictions).
    X[f"zone_{trip['zone']}"] = 1
    X[f"veh_{trip['vehicle_type']}"] = 1
    X = X.reindex(columns=artifact["feature_cols"], fill_value=0)

    return float(artifact["model"].predict_proba(X)[0, 1])


def main():
    if len(sys.argv) > 1:
        raw = sys.argv[1]
    else:
        raw = sys.stdin.read()
    trip = json.loads(raw)

    if not os.path.exists(MODEL_PATH):
        sys.exit("model.joblib not found — run train.py first")
    artifact = joblib.load(MODEL_PATH)

    prob = predict_one(trip, artifact)
    print(json.dumps({
        "late_probability": round(prob, 3),
        "flag_late": prob >= 0.5,
        "model": artifact["model_name"],
    }))


if __name__ == "__main__":
    main()
