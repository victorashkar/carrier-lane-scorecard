# carrier-lane-scorecard

A Python tool that reads shipment, tariff and invoice CSV files and answers four
logistics questions:

1. **Carrier rate comparison:** which carrier is the best choice on each lane
   (origin-destination pair) once late deliveries are given a cost?
2. **On-time delivery KPIs:** how often does each carrier deliver on time, and on
   time in full (OTIF)?
3. **Invoice audit:** which freight bills differ from the agreed tariff?
4. **Delivery stops:** in what order should trucks visit one day of stops?

It has a web interface and a command line. The calculations use only the Python standard
library (3.9 or newer) and SQLite; the web pages use Flask.

**All data is synthetic.** `lanescore/generate.py` makes it from a random seed. The
carrier names are invented, and no number here describes a real company.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m lanescore serve            # then open http://127.0.0.1:8000
```

Press "Load sample" on the Data page to start. The server listens on this computer only
and has no accounts; it is a single-user tool. Files are kept in the folder `data/`.

The same results on the command line, without Flask:

```
python3 -m lanescore generate                  # write synthetic CSV files to data/
python3 -m lanescore load                      # load them into data/freight.db
python3 -m lanescore kpi --by carrier          # or lane, month, carrier_lane, all
python3 -m lanescore compare                   # best carrier on every lane
python3 -m lanescore compare --lane ATL-CLT    # every carrier on one lane
python3 -m lanescore audit
python3 -m lanescore routes
python3 -m lanescore report                    # out/report.md and out/routing_guide.csv

python3 -m unittest                            # tests
python3 benchmark.py                           # measurements
```

The tests need Flask for the web pages; run them with `.venv/bin/python -m unittest`.

`compare` and `report` take `--late-cost` (USD per late delivery, default 150). `kpi`,
`compare` and `report` take `--as-of` (report date, default the last day in the data).

Example, from the default data set:

```
$ python3 -m lanescore compare --lane ATL-CLT
lane     rank  carrier  avg freight  late   risk cost
ATL-CLT  1     C1       335.48       32.8%  384.72
ATL-CLT  2     C7       380.54       7.1%   391.24
ATL-CLT  3     C5       356.23       24.5%  393.03
ATL-CLT  4     C2       400.56       10.3%  416.03
excluded C6: quoted transit meets only 0% of promised dates
```

## Architecture

```mermaid
flowchart LR
    G[generate.py<br>synthetic CSV] --> L[load.py<br>parse, reject bad rows]
    L --> D[(SQLite<br>schema.sql)]
    D --> T[tariffs.py<br>tariff by lane and date]
    D --> K[kpi.py<br>on-time SQL]
    T --> R[rating.py<br>price one shipment]
    R --> C[compare.py<br>rank carriers per lane]
    R --> A[audit.py<br>check invoices]
    K --> B[reliability.py<br>blended late rate]
    B --> C
    W[workdays.py<br>business days] --> C
    C --> O[cli.py / report.py]
    A --> O
    K --> O
    G --> S[stops.py<br>savings + 2-opt]
    S --> O
```

How the main parts work:

- **Pricing** (`rating.py`): billable weight is the larger of actual weight and volume
  x minimum density. Each weight break is tried at the higher of the shipment weight
  and the break weight, because declaring a higher weight can be cheaper ("deficit
  weight"). Then come the minimum charge, fuel surcharge and accessorial fees. Money
  is whole cents, so there are no floating point cents.
- **Rate comparison** (`compare.py`): every carrier prices the same basket of past
  shipments, using the tariff valid on each ship date. Carriers that cannot price 80 %
  of the shipments, or whose quoted transit misses more than 5 % of promised dates,
  are excluded with a reason. The rest are ranked by
  `risk cost = average freight + late rate x cost of a late delivery`.
- **Late rate** (`reliability.py`): a lane with few shipments is blended with the
  carrier's rate on all its lanes.
- **KPIs** (`kpi.py`): a shipment counts once its promised date has passed. It is late if
  it arrived after that date or is still missing. "Excl. excused" removes late
  shipments with a weather or consignee reason. Rates come with a Wilson 95 % range.
- **Audit** (`audit.py`): recomputes each charge and reports overcharges, undercharges,
  duplicates, wrong carriers, and bills without a shipment or tariff. The generator
  prices invoices with a separate `Decimal` calculation, so the two check each other.
- **Stops** (`stops.py`): Clarke-Wright savings join stops into routes within truck weight
  and shift time; 2-opt then removes detours. `exact_stops.py` finds the true
  shortest plan for up to 10 stops and is used only to check it.

## Benchmark

Output of `python3 benchmark.py`. The generator knows the true late probability of every
carrier on every lane and every planted invoice error. The analysis never reads those
truth files; the benchmark compares against them. "Best" means the lowest true risk
cost among the carriers that were not excluded.

```
Python 3.9.6, Darwin arm64

Speed (12,000 shipments, seed 101)
  load CSV to SQLite       26083 rows in 0.12 s
  compare carriers         40 lanes, 202 carrier-lane pairs in 0.36 s
  audit invoices           11906 invoices in 0.08 s

Late-rate error in percentage points, mean of 5 seeds
  prior weight        0       2       5      10      20
    1500 ships    10.43    7.89    7.99    9.10   10.47
    4000 ships     5.76    5.20    5.09    5.82    7.39
   12000 ships     3.35    3.24    3.22    3.47    4.34

USD per shipment above the truly best pick, for the same prior weights
    1500 ships     6.17    4.30    3.07    2.66    2.54
    4000 ships     2.49    2.32    2.06    1.99    1.90
   12000 ships     0.65    0.75    0.68    0.75    0.69

Carrier picks against the truth, mean of 5 seeds (late delivery costs $150)
    1500 ships  cheapest freight  best pick on  70.5% of lanes, $3.90 above best per shipment
    1500 ships  lowest late rate  best pick on  16.0% of lanes, $33.02 above best per shipment
    1500 ships  risk cost         best pick on  72.0% of lanes, $2.66 above best per shipment
    4000 ships  cheapest freight  best pick on  72.0% of lanes, $3.53 above best per shipment
    4000 ships  lowest late rate  best pick on  21.5% of lanes, $29.41 above best per shipment
    4000 ships  risk cost         best pick on  78.0% of lanes, $1.99 above best per shipment
   12000 ships  cheapest freight  best pick on  72.0% of lanes, $3.79 above best per shipment
   12000 ships  lowest late rate  best pick on  24.5% of lanes, $28.07 above best per shipment
   12000 ships  risk cost         best pick on  86.0% of lanes, $0.75 above best per shipment

Invoice audit at $1.00 tolerance, total of 5 seeds x 4,000 shipments
  950 planted errors, 949 flagged, 949 of them planted
  precision 100.0%, recall 99.9%

Delivery stops
  40 cases of 9 stops: 0.73% above the shortest plan on average, worst 11.39%, exact in 28
  nearest-stop baseline on the same cases: 16.34% above on average
  20 cases of 60 stops: 27.9% fewer km than the baseline, 3 ms per plan
```

What this shows:

- Ranking by risk cost beats both simpler rules at 4,000 and 12,000 shipments. With only
  1,500 (about seven per carrier and lane) it is best on hardly more lanes than taking
  the cheapest carrier, although its misses cost less.
- A prior weight of 2 to 5 estimates late rates more accurately than 10, yet 10 gives better
  picks when data is scarce. Choosing the minimum over carriers favours lucky short
  histories, and stronger blending damps that. The default is 10.
- The audit result is high because the planted errors break exact tariff rules. The
  one miss is smaller than the $1.00 tolerance.

Speed depends on the machine; the other figures repeat exactly because seeds are fixed.

## Limitations

- Synthetic data has tidy causes. Real tariffs, delays and invoices are messier, so the
  accuracy figures say the method works on this model, not that it would reach them
  elsewhere.
- Pricing is a simplified less-than-truckload tariff: no freight classes, discounts, lane
  fuel tables or capacity limits. Each lane is decided on its own.
- The late cost is one flat amount per late shipment, however late it is.
- A carrier's history is assumed to predict its future; there is no trend or season.
- "Days late" counts calendar days. Transit and promised dates use business days.
- Stops use straight-line distance, one terminal, identical trucks and no delivery time
  windows. The worst 9-stop case was 11.39 % above the shortest plan.
- The generator spreads past shipments evenly at random over the carriers on a lane.
