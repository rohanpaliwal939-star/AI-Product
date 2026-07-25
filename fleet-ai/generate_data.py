"""
generate_data.py — creates trips.csv: 5,000 synthetic delivery trips.

DATASET SPEC
============
One row = one completed delivery trip. Columns:

  trip_id        unique id, T00001..T05000
  date           trip date (YYYY-MM-DD), spread over 100 consecutive days
  hour           hour the trip started, 0-23 (weighted toward business hours)
  driver_id      one of 40 drivers, D01..D40
  zone           delivery zone, Z1..Z5 (think: areas of one city)
  vehicle_type   bike | van | mini_truck
  distance_km    trip distance, roughly 1-25 km
  num_stops      number of delivery stops on the trip, 1-8
  delay_minutes  how late the trip finished vs. its promised time (can be
                 negative = early). This is the raw outcome.
  is_late        1 if delay_minutes > 15, else 0. This is the label the
                 models in train.py predict.

HIDDEN PATTERNS (what a good model should discover)
===================================================
These are baked into how delay_minutes is generated, but NOT visible as
columns — the model has to learn them from the features:

  1. PEAK HOURS: trips starting 8-11am or 5-8pm pick up extra delay
     (morning/evening traffic). ~+9 min on average.
  2. BAD ZONE: Z3 is the congested old-city zone. ~+7 min always, and it
     gets WORSE during peak hours (congestion compounds: extra +5).
  3. SLOW DRIVERS: 8 of the 40 drivers are chronically slow — each carries
     a persistent personal delay of +6 to +14 min on every trip. This is
     why "driver's historical average delay" is such a strong feature.
  4. DISTANCE: delay grows with distance (~0.8 min/km), and trips over
     12 km pick up an extra penalty (long routes hit more traffic lights,
     more chances for things to go wrong).
  5. VEHICLE x PEAK INTERACTION: bikes filter through traffic, so peak
     hours barely slow them. Vans and mini-trucks eat the full peak
     penalty (mini-trucks worst). Off-peak, vehicle type barely matters.
  6. STOPS: each delivery stop adds ~1.5 min of delay on average.
  7. WEEKENDS: Saturdays/Sundays have lighter traffic, ~-6 min.
  8. NOISE: every trip gets random noise (std ~10 min), so nothing is
     deterministic — exactly like real operations data.

The base rate lands around 30-35% late, so "always predict on-time"
would be ~67% accurate while being useless — which is why train.py
reports precision/recall/F1/AUC instead of accuracy.

Usage:
  python generate_data.py          # writes trips.csv next to this file
"""

import csv
import os
import random
from datetime import date, timedelta

random.seed(42)  # fixed seed → same dataset every run (reproducible)

N_TRIPS = 5_000
N_DRIVERS = 40
START_DATE = date(2026, 3, 1)
N_DAYS = 100

ZONES = ["Z1", "Z2", "Z3", "Z4", "Z5"]
VEHICLES = ["bike", "van", "mini_truck"]

# Hidden pattern 3: 8 chronically slow drivers, each with a fixed personal
# delay offset. Every other driver gets a small random offset around 0.
SLOW_DRIVERS = {f"D{i:02d}": random.uniform(6, 14) for i in random.sample(range(1, N_DRIVERS + 1), 8)}
DRIVER_OFFSET = {
    f"D{i:02d}": SLOW_DRIVERS.get(f"D{i:02d}", random.gauss(0, 2))
    for i in range(1, N_DRIVERS + 1)
}

# Trip start hours are weighted toward business hours (real fleets don't
# run many 3am deliveries).
HOURS = list(range(24))
HOUR_WEIGHTS = [1, 1, 1, 1, 1, 2, 4, 6, 9, 10, 9, 8, 7, 7, 7, 7, 8, 9, 10, 9, 6, 4, 2, 1]

PEAK_HOURS = set(range(8, 12)) | set(range(17, 21))  # 8-11am, 5-8pm


def make_trip(i):
    d = START_DATE + timedelta(days=random.randrange(N_DAYS))
    hour = random.choices(HOURS, weights=HOUR_WEIGHTS)[0]
    driver = f"D{random.randint(1, N_DRIVERS):02d}"
    zone = random.choice(ZONES)
    vehicle = random.choices(VEHICLES, weights=[4, 4, 2])[0]
    distance = round(random.uniform(1, 25), 1)
    stops = random.randint(1, 8)

    is_peak = hour in PEAK_HOURS
    is_weekend = d.weekday() >= 5

    # Promised delivery times already include a ~20 min planning buffer,
    # so the average trip lands close to on-time; the patterns below are
    # what pushes a trip past it.
    delay = -20.0
    if is_peak:                       # pattern 1
        delay += 9
    if zone == "Z3":                  # pattern 2
        delay += 7
        if is_peak:
            delay += 5
    delay += DRIVER_OFFSET[driver]    # pattern 3
    delay += 0.8 * distance          # pattern 4
    if distance > 12:
        delay += 6
    if is_peak:                       # pattern 5 (vehicle x peak)
        delay += {"bike": 0, "van": 5, "mini_truck": 8}[vehicle]
    delay += 1.5 * stops             # pattern 6
    if is_weekend:                    # pattern 7
        delay -= 6
    delay += random.gauss(0, 10)     # pattern 8

    return {
        "trip_id": f"T{i:05d}",
        "date": d.isoformat(),
        "hour": hour,
        "driver_id": driver,
        "zone": zone,
        "vehicle_type": vehicle,
        "distance_km": distance,
        "num_stops": stops,
        "delay_minutes": round(delay, 1),
        "is_late": int(delay > 15),
    }


def main():
    trips = [make_trip(i) for i in range(1, N_TRIPS + 1)]
    # sort chronologically — train.py relies on time ordering
    trips.sort(key=lambda t: (t["date"], t["hour"], t["trip_id"]))

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trips.csv")
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(trips[0].keys()))
        writer.writeheader()
        writer.writerows(trips)

    late_rate = sum(t["is_late"] for t in trips) / len(trips)
    print(f"Wrote {len(trips)} trips to {out_path}")
    print(f"Late rate: {late_rate:.1%} (late = delay > 15 min)")


if __name__ == "__main__":
    main()
