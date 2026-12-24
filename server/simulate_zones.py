"""Generate a SIMULATED multi-zone compliance dataset for the map layer.

IMPORTANT: this data is entirely SIMULATED. It stands in for a future
deployment of many ESP32-CAM field nodes across Tainan. The only MEASURED
data in this project is the live detector output (runs/events.csv) and the
ESP32 telemetry/feedback loop. The map is a projection, labelled as such in
the dashboard.

Coordinates are real Tainan locations; the compliance/volume numbers are made
up (deterministic via a fixed seed, so the demo is reproducible).

Outputs: data/zones_sim.csv
"""

import csv
import os
import random

# (zone_id, display name, lat, lon, base_volume, base_compliance, peak_hour)
ZONES = [
    ("Z1", "STUST Main Gate",        22.9940, 120.2230,  900, 0.92, 8),
    ("Z2", "Yongkang Zhongshan Rd",  23.0260, 120.2570, 1400, 0.74, 18),
    ("Z3", "Tainan Station",         22.9970, 120.2120, 1600, 0.81, 8),
    ("Z4", "NCKU East Gate",         23.0000, 120.2180, 1100, 0.88, 9),
    ("Z5", "Anping District",        23.0010, 120.1610,  700, 0.69, 17),
    ("Z6", "Eastern Ring Road",      22.9800, 120.2300, 1300, 0.63, 18),
    ("Z7", "Nanmen (Southern)",      22.9790, 120.1970,  800, 0.71, 17),
    ("Z8", "Chihkan / Central",      22.9980, 120.2020, 1000, 0.77, 19),
]

rng = random.Random(42)  # fixed seed -> reproducible demo


def main():
    os.makedirs("data", exist_ok=True)
    out = os.path.join("data", "zones_sim.csv")
    max_vol = max(z[4] for z in ZONES)

    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["zone_id", "name", "lat", "lon", "riders",
                    "with_helmet", "without_helmet", "compliance",
                    "severity", "peak_hour", "data_source"])
        for zid, name, lat, lon, base_vol, base_comp, peak in ZONES:
            riders = base_vol + rng.randint(-120, 120)
            compliance = min(0.99, max(0.45, base_comp + rng.uniform(-0.05, 0.05)))
            with_h = round(riders * compliance)
            without_h = riders - with_h
            # severity (#6): many riders + low compliance = worst. 0..10.
            severity = round((1 - compliance) * (riders / max_vol) * 10, 1)
            w.writerow([zid, name, f"{lat:.4f}", f"{lon:.4f}", riders,
                        with_h, without_h, round(compliance, 3),
                        severity, peak, "simulated"])

    print("wrote", out)
    with open(out) as f:
        print(f.read())


if __name__ == "__main__":
    main()
