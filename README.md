# carrier-lane-scorecard

A Python tool that reads shipment, tariff and invoice CSV files and answers five
logistics questions:

1. **Carrier rate comparison:** which carrier is the best choice on each lane
   (origin-destination pair) once late deliveries are given a cost?
2. **Lane award:** how should all lanes be shared out when each carrier can take only
   so many shipments a week?
3. **On-time delivery KPIs:** how often does each carrier deliver on time, and on
   time in full (OTIF)?
4. **Invoice audit:** which freight bills differ from the agreed tariff?
5. **Delivery stops:** in what order should trucks visit one day of stops?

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

The same calculations on the command line, without Flask:

```
python3 -m lanescore generate                  # write synthetic CSV files to data/
python3 -m lanescore load                      # load them into data/freight.db
python3 -m lanescore kpi --by carrier          # or lane, month, carrier_lane, all
python3 -m lanescore transit                   # carriers against their own transit times
python3 -m lanescore compare                   # best carrier on every lane
python3 -m lanescore compare --lane ATL-CLT    # every carrier on one lane, and why
python3 -m lanescore award --backup-share 10  # all lanes at once within capacity
python3 -m lanescore audit
python3 -m lanescore routes
python3 -m lanescore report                    # out/report.md and out/routing_guide.csv

python3 benchmark.py                           # measurements
```

The tests need Flask for the web pages; run them with `.venv/bin/python -m unittest`.

`compare` and `report` take `--late-cost` (USD per late delivery, default 150),
`--cost-per-day` (added for each day late, default 0) and `--method` (how late rates are
estimated). `kpi` takes `--early-days` for receivers that refuse early freight. `--as-of`
sets the report date; the default is the last day in the data.

Example, from the default data set:

```
$ python3 -m lanescore compare --lane ATL-CLT
lane     rank  carrier  avg freight  late   risk cost
ATL-CLT  1     C1       335.48       32.8%  384.72
ATL-CLT  2     C7       380.54       7.1%   391.24
ATL-CLT  3     C5       356.23       24.5%  393.03
ATL-CLT  4     C2       400.56       10.3%  416.03
excluded C6: quoted transit meets only 0% of promised dates

C1 has the lowest risk cost: $335.48 average freight plus $49.25 for an estimated 32.8% of deliveries being late.
The second choice, C7, costs $6.51 more per shipment.
It stays the first choice while a late delivery costs less than $175.33; the cost used here is $150.00.
17 of 297 shipments are left out of the comparison, because not every ranked carrier can price them.
```

## Pages

| page | what it does |
|---|---|
| Data | load the sample or upload CSV files; lists every rejected row with its reason |
| On-time KPIs | on-time, in-window and OTIF rates by carrier, lane or month, with 95 % ranges |
| Months | a control chart per carrier: which months differ by more than chance |
| Transit | the promised date against the carrier's own quoted transit time |
| Lanes | best carrier per lane; each lane explains its ranking and its break-even late cost |
| Award | all lanes at once within carrier capacity: three methods, load per carrier, reason per lane |
| Quote | price one shipment with every carrier and show each step |
| Invoice audit | wrong bills, their likely cause, and the amount to claim from each carrier |
| Scorecard | one weighted score per carrier; the weights can be changed |
| Stops | routes for one day on a map, compared with driving to the nearest stop |

The main tables can be downloaded as CSV. Wrong input gets a message that names the field.

More: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) explains every part in plain words,
[docs/WORKED_EXAMPLE.md](docs/WORKED_EXAMPLE.md) can be checked by hand, and
[docs/ROADMAP.md](docs/ROADMAP.md) lists what is missing.

## Architecture

```mermaid
flowchart LR
    G[generate.py<br>synthetic CSV] --> W[workspace.py<br>load.py: check rows]
    U[uploaded CSV] --> W
    W --> D[(SQLite)]
    D --> T[tariffs.py + rating.py<br>price a shipment]
    D --> K[kpi.py, transit.py<br>control_chart.py]
    K --> L[reliability.py<br>late rates]
    T --> C[compare.py<br>rank carriers per lane]
    L --> C
    C --> E[sensitivity.py, explain.py<br>break-even and reasons]
    C --> AW[award.py + flow.py<br>all lanes within capacity]
    AW --> O
    T --> A[audit.py, billing_error.py]
    K --> S[scorecard.py]
    A --> S
    C --> S
    W --> R[stops.py]
    E --> O[web/ and cli.py]
    A --> O
    S --> O
    R --> O
```

## Benchmark

Output of `python3 benchmark.py`. The generator knows the true late probability of every
carrier on every lane and every planted invoice error. The analysis never reads those
truth files; the benchmark compares against them. "Best" means the lowest true risk
cost among the carriers that were not excluded.

```
Python 3.9.6, Darwin arm64

Speed (12,000 shipments, seed 101)
  load CSV to SQLite       26083 rows in 0.12 s
  compare carriers         40 lanes, 202 carrier-lane pairs in 0.50 s
  audit invoices           11906 invoices in 0.36 s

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
    1500 ships  cautious          best pick on  59.5% of lanes, $5.99 above best per shipment
    4000 ships  cheapest freight  best pick on  72.0% of lanes, $3.53 above best per shipment
    4000 ships  lowest late rate  best pick on  21.5% of lanes, $29.41 above best per shipment
    4000 ships  risk cost         best pick on  78.0% of lanes, $1.99 above best per shipment
    4000 ships  cautious          best pick on  69.0% of lanes, $3.77 above best per shipment
   12000 ships  cheapest freight  best pick on  72.0% of lanes, $3.79 above best per shipment
   12000 ships  lowest late rate  best pick on  24.5% of lanes, $28.07 above best per shipment
   12000 ships  risk cost         best pick on  86.0% of lanes, $0.75 above best per shipment
   12000 ships  cautious          best pick on  82.5% of lanes, $1.22 above best per shipment

Invoice audit at $1.00 tolerance, total of 5 seeds x 4,000 shipments
  950 planted errors, 949 flagged, 949 of them planted
  precision 100.0%, recall 99.9%

Likely cause of wrong invoices, same data
  FUEL         211 flagged, 211 given a cause, 211 of them the planted one
  FIRST_BREAK  134 flagged, 134 given a cause, 134 of them the planted one
  EXTRA_FEE    209 flagged, 209 given a cause, 209 of them the planted one
  TYPO         203 flagged, 203 given a cause, 196 of them the planted one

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
- The cautious late rate picks worse than the blended one at every size: it avoids good
  carriers that have a short record on the lane. With 4,000 shipments or fewer it is even
  worse than taking the cheapest carrier.
- The audit result is high because the planted errors break exact tariff rules. The
  one miss is smaller than the $1.00 tolerance. The causes are the ones the program knows,
  so naming them is easy here; 7 of 203 typing errors happened to equal a wrong fuel rate.

Speed depends on the machine; the other figures repeat exactly because seeds are fixed.

## Limitations

- Synthetic data has tidy causes. Real tariffs, delays and invoices are messier, so the
  accuracy figures say the method works on this model, not that it would reach them
  elsewhere.
- Pricing is a simplified less-than-truckload tariff: no freight classes or discounts.
  A carrier has one fuel table for all lanes, and diesel has one national price a week.
- The award counts shipments, not weight or trucks, and assumes the next period ships
  what the last one did. A carrier's price and service do not change with the volume
  it is given.
- The late cost is a number the user gives; the program cannot know it. Days late are
  averaged over all of a carrier's lanes.
- Scorecard floors, targets and default weights are judgements, not industry standards.
- The web server has no accounts and is meant for one person on one computer.
- A carrier's history is assumed to predict its future; there is no trend or season.
- "Days late" counts calendar days. Transit and promised dates use business days.
- Stops use straight-line distance, one terminal, identical trucks and no delivery time
  windows. The worst 9-stop case was 11.39 % above the shortest plan.
- The generator spreads past shipments evenly at random over the carriers on a lane.
