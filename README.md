# carrier-lane-scorecard

[![ci](https://github.com/victorashkar/carrier-lane-scorecard/actions/workflows/ci.yml/badge.svg)](https://github.com/victorashkar/carrier-lane-scorecard/actions/workflows/ci.yml)

A Python tool that reads shipment, tariff and invoice CSV files and answers seven
logistics questions:

1. **Carrier rate comparison:** which carrier is the best choice on each lane
   (origin-destination pair) once late deliveries are given a cost?
2. **Lane award:** how should all lanes be shared out when each carrier can take only
   so many shipments a week?
3. **Tender acceptance:** in what order should a lane's loads be offered when carriers
   refuse some of them?
4. **Discount offers:** would a carrier's discount off a class-based base tariff have
   cost less than its own tariff on the same shipments?
5. **On-time delivery KPIs:** how often does each carrier deliver on time, and on
   time in full (OTIF)?
6. **Invoice audit:** which freight bills differ from the agreed tariff?
7. **Delivery stops:** in what order should trucks visit one day of stops?

It has a web interface and a command line. The calculations use only the Python standard
library (3.9 or newer) and SQLite; the web pages use Flask.

**The freight data is synthetic.** `lanescore/generate.py` makes it from a random seed.
The carrier names are invented, and no number here describes a real company. One input
can be real: the weekly U.S. diesel price used for fuel surcharges, from the U.S. Energy
Information Administration (EIA). A copy of the 2025 weeks is included; tick "Real EIA
diesel prices" on the Data page, or run `python3 -m lanescore generate --diesel eia`.
The default sample, the example output and the benchmark below use synthetic diesel
prices. [docs/DATA.md](docs/DATA.md) lists what is real and gives the source and terms.

## Problem

A shipper that moves freight between the same cities every week has to decide, lane
by lane, which trucking carrier gets the loads. The usual shortcut is to give each lane
to the carrier with the lowest quoted rate. That ignores three costs that show up later:

- **Late deliveries.** A cheap carrier that misses one delivery in three can cost more
  than a dearer one that is on time, once a missed appointment, a stock-out or an
  expedited replacement is counted. Late rates on a single lane rest on few shipments,
  so they have to be estimated with care.
- **Refused loads and capacity.** Carriers turn down some loads and can only take so
  many a week, so the cheapest carrier cannot simply get everything.
- **Billing errors.** Freight bills are often wrong: fuel surcharges at the wrong
  diesel price, a missed weight break, extra fees, the same shipment billed twice.
  Overcharges have to be claimed within a deadline.

The data to answer these questions already sits in a shipper's files: past shipments
with promised and actual delivery dates, each carrier's tariff and fuel table, tender
records and invoices. This tool reads those files, prices the same past shipments with
every carrier, adds the expected cost of being late, and shows the answer with its
reasons, so that a buyer can check a recommendation instead of trusting a single score.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m lanescore serve            # then open http://127.0.0.1:8000
```

Press "Load sample" on the Data page to start. The server listens on this computer only
and has no accounts; it is a single-user tool. Files are kept in the folder `data/`.
Seven files are optional: `capacity.csv` (shipments a week per carrier, for the Award
page), `tenders.csv` (every load offered to a carrier and whether it took it, for the
Tenders page), `fuel_schedules.csv` with `diesel_prices.csv` (fuel surcharge by the
week's diesel price instead of a fixed percentage), `base_rates.csv` with
`discounts.csv` (a base tariff by freight class and each carrier's discount off it,
for the Offers page), and `invoice_lines.csv` (the linehaul, fuel and fee lines of
each bill). An upload can replace a file or add its rows below the loaded ones.

The same calculations on the command line, without Flask:

```
python3 -m lanescore generate                  # write synthetic CSV files to data/
python3 -m lanescore load                      # load them into data/freight.db
python3 scripts/fetch_diesel.py                # optional: refresh the cached EIA prices
python3 -m lanescore kpi --by carrier          # or lane, month, carrier_lane, all
python3 -m lanescore transit                   # carriers against their own transit times
python3 -m lanescore compare                   # best carrier on every lane
python3 -m lanescore compare --lane ATL-CLT    # every carrier on one lane, and why
python3 -m lanescore award --backup-share 10  # all lanes at once within capacity
python3 -m lanescore tenders                   # routing guides that count refusals
python3 -m lanescore offers --carrier C4       # a discount offer against the own tariff
python3 -m lanescore audit
python3 -m lanescore routes
python3 -m lanescore report                    # out/report.md and out/routing_guide.csv
python3 -m lanescore results                   # the figures under Results below

python3 benchmark.py                           # measurements
```

The tests need Flask for the web pages; run them with `.venv/bin/python -m unittest`.

`compare` and `report` take `--late-cost` (USD per late delivery, default 150),
`--cost-per-day` (added for each day late, default 0) and `--method` (how late rates are
estimated: blended, recent or cautious). `award` takes `--backup-share`, the percent of
each lane kept for a second carrier. `kpi` takes `--early-days` for receivers that refuse early freight. `--as-of`
sets the report date; the default is the last day in the data.

Example, from the default data set:

```
$ python3 -m lanescore compare --lane ATL-CLT
lane     rank  carrier  avg freight  late   risk cost
ATL-CLT  1     C1       348.26       30.7%  394.27
ATL-CLT  2     C5       369.53       25.4%  407.70
ATL-CLT  3     C7       395.35       10.4%  411.02
ATL-CLT  4     C2       416.23       22.1%  449.38
excluded C6: quoted transit meets only 0% of promised dates

C1 has the lowest risk cost: $348.26 average freight plus $46.01 for an estimated 30.7% of deliveries being late.
The second choice, C5, costs $13.43 more per shipment.
It stays the first choice while a late delivery costs less than $232.77; the cost used here is $150.00.
On this lane C1 was late 15 of 52 times and C5 15 of 58. If both were equally punctual, a gap at least this large would come up by chance 83.1% of the time, so this lane's own record cannot tell them apart and the estimates lean on each carrier's record on all lanes.
14 of 283 shipments are left out of the comparison, because not every ranked carrier can price them.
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
| Tenders | share of tenders each carrier accepts, and each lane's routing guide once refusals cost money |
| Quote | price one shipment with every carrier and show each step, also under each discount offer |
| Offers | a carrier's discount offer against its own tariff by freight class; the terms can be changed |
| Invoice audit | wrong bills and their cause, line by line where bills list charges; claims per carrier with the date to file them by |
| Scorecard | one weighted score per carrier; the weights can be changed |
| Stops | routes for one day on a map within delivery windows, with each stop's arrival time |

The main tables can be downloaded as CSV. Wrong input gets a message that names the field.

More: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) explains every part in plain words,
[docs/WORKED_EXAMPLE.md](docs/WORKED_EXAMPLE.md) can be checked by hand, and
[docs/ROADMAP.md](docs/ROADMAP.md) lists what is missing.

## Screenshots

These are the real pages, taken with headless Chrome from the default sample
(12,000 synthetic shipments, seed 7) by `python3 scripts/screenshots.py`, which starts
the server, loads the sample and saves the images in `docs/screenshots/`.

One lane, ATL to CLT: why C1 is first, each carrier's freight and cost of being late,
and how the ranking changes with the cost of a late delivery. The figures are the
same as in the command line example above.

![Lane ATL to CLT: ranking, reasons and break-even chart](docs/screenshots/lane_atl_clt.png)

Best carrier on each lane, with a note where the pick is not the cheapest carrier:

![Routing guide for all lanes](docs/screenshots/lanes.png)

On-time delivery by carrier with 95 % ranges, and the invoice audit with the amount to
claim back from each carrier:

![On-time delivery KPIs by carrier](docs/screenshots/kpi.png)

![Invoice audit: findings and amount to claim per carrier](docs/screenshots/audit.png)

## Architecture

CSV files are checked row by row and loaded into one SQLite database. Every
calculation reads from it; the web pages and the command line only call the
calculations and format their answers. The pricing step (`rating.py`) is shared by
the ranking, the audit and the results, so a carrier's price is computed the same way
everywhere.

```mermaid
flowchart LR
    EIA[real/eia_diesel_weekly.csv<br>eia.py: EIA diesel prices] -. optional .-> G
    G[generate.py<br>generate_invoices.py<br>synthetic CSV] --> W[workspace.py<br>load.py: check rows]
    U[uploaded CSV] --> W
    W --> D[(SQLite)]
    D --> T[tariffs.py + rating.py<br>price a shipment]
    D --> F[freight_class.py, class_tariff.py<br>offer_compare.py: discount offers]
    T --> F
    F --> O
    D --> K[kpi.py, transit.py<br>control_chart.py]
    K --> L[reliability.py<br>late rates]
    T --> C[compare.py<br>rank carriers per lane]
    L --> C
    C --> E[sensitivity.py, explain.py<br>break-even and reasons]
    C --> AW[award.py + flow.py<br>all lanes within capacity]
    D --> TA[acceptance.py, tender.py<br>lane_guides.py: routing guides]
    C --> TA
    TA --> O
    AW --> O
    T --> A[audit.py, invoice_lines.py<br>billing_error.py, claims.py]
    K --> S[scorecard.py]
    A --> S
    C --> S
    W --> R[stops.py]
    E --> O[web/ and cli.py]
    A --> O
    S --> O
    R --> O
    T --> RS[results.py<br>picks and fuel at real diesel]
    C --> RS
    RS --> RC[cli.py results<br>README figures]
```

## Results

The one real input is the weekly U.S. diesel price from EIA, so the measured question
is how the carrier ranking and the fuel bill behave on real 2025 diesel prices. The
rest of the data is the synthetic default sample (12,000 shipments, seed 7). These
commands produce the figures:

```
python3 -m lanescore generate --diesel eia
python3 -m lanescore load
python3 -m lanescore results                   # --late-cost changes the $150
```

```
Diesel prices: real U.S. weekly averages. Source: U.S. Energy Information Administration (Dec 2026).
12,000 shipments; 53 weekly diesel prices from $3.451 to $3.868 a gallon, mean $3.657.

Carrier picks at a late cost of $150.00:
  lanes ranked                               40
  first choice is not the cheapest carrier   8
    ATL-DEN: C3 instead of C5
    ATL-PHX: C8 instead of C1
    CHI-MIA: C8 instead of C2
    CHI-PHX: C7 instead of C5
    LAX-DAL: C8 instead of C1
    LAX-MSP: C5 instead of C1
    NWK-BOS: C8 instead of C1
    NWK-DAL: C4 instead of C5
  on those lanes, extra freight paid         $37,889.82
  on those lanes, expected late cost avoided $74,349.25
  net saving over the year                   $36,459.43

Fuel surcharge on 12,000 shipments, each priced with the carrier that moved it:
  at the weekly prices    $619,295.98 of $4,230,029.34, 14.6% of the bill
  every week at $3.451    $586,804.40
  every week at $3.868    $655,510.42
  difference              $68,706.02, 1.6% of the bill

First choices that change when every week costs
  $3.451: 1 of 40 lanes (ATL-MIA C1 to C8)
  $3.868: 1 of 40 lanes (ATL-PHX C8 to C1)
```

Findings:

- Counting late deliveries moves the pick away from the cheapest carrier on 8 of 40
  lanes. On those lanes the more punctual carrier costs $37,890 more freight over the
  year and is expected to save $74,349 in late deliveries at $150 each, a net
  $36,459. At a late cost of $0 the program picks the cheapest carrier on every lane.
- Fuel surcharge is 14.6 % of the freight bill at the real 2025 prices. The year's
  spread of diesel, $0.417 a gallon from the cheapest to the dearest week, is worth
  $68,706 on these shipments, or 1.6 % of the bill.
- The diesel price rarely changes the pick. Priced as if every week had cost $3.451,
  one lane changes (ATL-MIA, C1 to C8); at $3.868 one other lane changes (ATL-PHX, C8
  to C1). In both cases the carrier whose fuel table climbs faster (C8 adds 0.30 % a
  5-cent step, C1 0.25 %) loses when diesel is dear and wins when it is cheap. A lane
  so close is one to re-check when diesel moves.

How the figures are made: each lane is ranked by risk cost exactly as `compare` does,
with blended late rates. A lane's money figures are the per-shipment gap between the
pick and the cheapest carrier times all the lane's shipments of the year. The
"every week at" rows reprice every shipment at one diesel price, the lowest and then the
highest of the 53 real weeks, and rank every lane again. `tests/test_results.py`
checks the calculation on a two-carrier lane computed by hand.

What the data cannot show:

- Anything about real carriers. Tariffs, fuel tables, shipments and delivery dates are
  synthetic, so the 8 lanes, the 14.6 % and the $36,459 describe this sample, not a
  real network. Only the diesel prices are real.
- Whether the late cost avoided is real money. It is the estimated late rate times the
  $150 the user chose; the program cannot know what a late delivery costs a shipper.
- How carriers set their real fuel tables. The tables here are invented and all start
  from $3.00, so the share of fuel in the bill and the two changed lanes follow from
  those assumptions as much as from the diesel prices.
- Regional prices or years other than 2025. The cache holds one national weekly
  series for 53 weeks; carriers in some regions use a regional EIA series, and a year
  with a wider swing in diesel would move more lanes.
- What happens after a pick. The figures replay last year's shipments and assume the
  next year looks the same, with prices and service that do not change with volume.

## Benchmark

Output of `python3 benchmark.py`. The generator knows the true late probability of every
carrier on every lane and every planted invoice error. The analysis never reads those
truth files; the benchmark compares against them. "Best" means the lowest true risk
cost among the carriers that were not excluded.

```
Python 3.9.6, Darwin arm64

Speed (12,000 shipments, seed 101)
  load CSV to SQLite       71026 rows in 0.27 s
  compare carriers         40 lanes, 202 carrier-lane pairs in 0.66 s
  audit invoices           11914 invoices in 0.29 s

Late-rate error in percentage points, mean of 5 seeds
  prior weight        0       2       5      10      20
    1500 ships    11.03    8.47    8.53    9.69   11.20
    4000 ships     6.62    6.08    6.01    6.71    8.25
   12000 ships     4.36    4.27    4.25    4.43    5.15

The same error for the other ways (weight 10), on all lanes and on the lanes
of C2, the carrier that is late 2.5 times as often from July
                    recent    cautious  blended C2   recent C2 cautious C2
    1500 ships        12.46       35.67       12.96       14.49       26.32
    4000 ships         9.47       19.87       11.52       11.56       13.87
   12000 ships         5.82        9.95       10.24        8.17        7.21

USD per shipment above the truly best pick, for the same prior weights
    1500 ships     6.47    4.29    3.73    3.72    3.58
    4000 ships     2.80    2.56    2.12    1.88    2.28
   12000 ships     0.74    0.81    0.90    0.98    0.97

Carrier picks against the truth, mean of 5 seeds (late delivery costs $150)
    1500 ships  cheapest freight  best pick on  64.0% of lanes, $8.12 above best per shipment
    1500 ships  lowest late rate  best pick on  20.0% of lanes, $31.21 above best per shipment
    1500 ships  risk cost         best pick on  72.5% of lanes, $3.72 above best per shipment
    1500 ships  cautious          best pick on  65.0% of lanes, $6.91 above best per shipment
    1500 ships  recent            best pick on  72.0% of lanes, $4.20 above best per shipment
    4000 ships  cheapest freight  best pick on  63.0% of lanes, $8.09 above best per shipment
    4000 ships  lowest late rate  best pick on  19.5% of lanes, $28.67 above best per shipment
    4000 ships  risk cost         best pick on  80.0% of lanes, $1.88 above best per shipment
    4000 ships  cautious          best pick on  71.0% of lanes, $3.44 above best per shipment
    4000 ships  recent            best pick on  80.5% of lanes, $1.97 above best per shipment
   12000 ships  cheapest freight  best pick on  64.0% of lanes, $7.97 above best per shipment
   12000 ships  lowest late rate  best pick on  26.0% of lanes, $25.40 above best per shipment
   12000 ships  risk cost         best pick on  82.5% of lanes, $0.98 above best per shipment
   12000 ships  cautious          best pick on  82.0% of lanes, $1.19 above best per shipment
   12000 ships  recent            best pick on  84.5% of lanes, $0.80 above best per shipment

Invoice audit at $1.00 tolerance, total of 5 seeds x 4,000 shipments
  fuel by fuel table: 955 planted errors, 955 flagged, 955 of them planted; precision 100.0%, recall 100.0%
  fuel by fixed rate: 955 planted errors, 6327 flagged, 954 of them planted; precision 15.1%, recall 99.9%

Likely cause of wrong invoices, same data
  from the total only
    FUEL         210 flagged, 210 given a cause, 210 of them the planted one
    FIRST_BREAK  138 flagged, 138 given a cause, 138 of them the planted one
    EXTRA_FEE    215 flagged, 215 given a cause, 215 of them the planted one
    TYPO         205 flagged, 205 given a cause, 199 of them the planted one
  from the bill's lines
    FUEL         210 flagged, 210 given a cause, 210 of them the planted one
    FIRST_BREAK  138 flagged, 138 given a cause, 138 of them the planted one
    EXTRA_FEE    215 flagged, 215 given a cause, 215 of them the planted one
    TYPO         205 flagged, 205 given a cause, 205 of them the planted one

Awarding all lanes within capacity, 12,000 shipments, mean of 5 seeds
  capacity  kept for   lane by lane    limits   regret above   unassigned   cheapest
            2nd        over limits     cost     cheapest       regret/cheapest  takes
      100%       0%            31.3%  $   5.02  $       0.94        20.4 /  0.0      8 ms
      100%      10%            28.5%  $   4.50  $       1.07        72.2 /  0.0     17 ms
       90%       0%            35.0%  $   6.67  $       0.42       269.8 /  0.0      9 ms
       90%      10%            32.3%  $   6.07  $       1.10       284.8 /  0.0     18 ms
  Costs are USD per shipment. Unassigned shipments found no carrier with room.

Discount offers (66 % to 72 % off the base tariff) against each carrier's own
tariff, 12,000 shipments, 5 seeds x 8 carriers
  freight density     shipments   break-even discount   offer cheaper
  15 lb/ft3 and up          41%                 64.1%       40 of 40
  8 to 15 lb/ft3            41%                 69.9%       12 of 40
  under 8 lb/ft3            18%                 74.7%        0 of 40
  all shipments            100%                 69.4%       15 of 40

Routing guides when carriers refuse tenders, mean of 5 seeds; a refusal
costs $40, spot is 30 % above the lowest risk cost; USD a load
                 by risk cost   refusals counted   with true acceptance   first choice changed
    1500 ships        370.72             369.53                 369.21                  25% of lanes
    4000 ships        366.24             365.09                 364.74                  26% of lanes
   12000 ships        361.28             360.17                 359.97                  24% of lanes

Control chart, 2000 simulated years of 100 shipments a month, late rate 20 %
  rules in use                   steady carrier flagged   20 % to 30 % in July:
                                 in the year              flagged by December
  limits only                          1.8%                    18.9%
  limits and 8 in a row                1.9%                    19.1%
  all four                             3.4%                    35.1%

Delivery stops
  40 cases of 9 stops: 0.73% above the shortest plan on average, worst 11.39%, exact in 28
  nearest-stop baseline on the same cases: 16.34% above on average
  20 cases of 60 stops: 27.9% fewer km than the baseline, 4 ms per plan
  20 cases of 40 stops, a third with a 2-hour window: keeping the windows takes 3.1% more km
  and 6.4 routes instead of 6.1; ignoring them reaches 5.0 stops a day after closing
```

What this shows:

- Ranking by risk cost beats both simpler rules at every size. With only 1,500 shipments
  (about seven per carrier and lane) its misses still cost $3.72 per shipment.
- Blending weight: 2 to 5 estimates late rates most accurately. For picks, a weight of 10
  or 20 is best when data is scarce, because choosing the minimum over carriers favours
  lucky short histories and blending damps that. With 12,000 shipments little blending
  is best, partly because C2 changed in July and its whole-year record misleads. The
  default stays 10, a middle course.
- Recent late rates follow C2's change: with 12,000 shipments they were 8.2 points off
  its true rate against 10.2 for blended, and they picked best on 84.5 % of lanes, the
  highest of all. With 1,500 shipments they were noisier and picked a little worse.
- The cautious late rate picks worse than blended at every size: it avoids good carriers
  with a short record on the lane.
- Delivery windows cost little distance (3.1 % more km on 40 stops with a third of them
  windowed) but planning without them reached 5 stops a day after they had closed.
- Counting refusals changed the first carrier on about a quarter of the lanes and saved
  about $1.10 a load against ordering by risk cost alone, judged with the true
  acceptance rates. Estimated acceptance came within $0.20 to $0.35 of a guide built on
  the true rates. The gain is small because most first choices accept most loads; it
  grows with the cost of a refusal.
- A discount off a class tariff suits dense freight. On shipments of 15 lb/ft3 and more
  every offer beat the carrier's own tariff; under 8 lb/ft3 none did, because the class
  tariff charges light freight far more per pound than a minimum density does. Over the
  whole sample mix 15 of 40 offers were cheaper, so the answer depends on the shipper's
  freight, which is why the Offers page shows it by class.
- Auditing with each carrier's fuel table finds every planted error and nothing else.
  Auditing the same invoices with one fixed fuel rate per carrier flags 6.6 times as
  many, 85 % of them correct bills. The causes are the ones the program knows, so naming
  them from the total alone is easy here; still, 6 of 205 typing errors happened to
  equal a wrong fuel rate. Reading the bill's lines named all 205 correctly, and it
  names two mistakes on one bill, which replaying one mistake at a time cannot.
- With the sample capacity, giving every lane to its best carrier would put 31 % of all
  shipments on carriers that have no room for them. Keeping every limit costs $4.50 to
  $6.70 per shipment. The regret rule is within about $1 of the cheapest award but leaves
  20 to 285 shipments without a carrier, where the min-cost flow places all of them.
- The shift rules almost double how often the control chart sees a rise from 20 % to
  30 % late within the six months after it (19 % to 35 % of simulated years), and
  almost double false alarms for a carrier that never changes (1.8 % to 3.4 %). Even
  so, most such rises go unflagged for half a year at 100 shipments a month.

Speed depends on the machine; the other figures repeat exactly because seeds are fixed.

## Limitations

- The filing window for claims is the user's to set and counts from delivery; real
  contracts may count from the invoice date, which the data does not have.
- Synthetic data has tidy causes. Real tariffs, delays and invoices are messier, so the
  accuracy figures say the method works on this model, not that it would reach them
  elsewhere.
- Pricing is a simplified less-than-truckload tariff. Freight classes come from density
  only; real commodities may have their own class. Discount offers are compared but not
  used for ranking, award or audit, which use each carrier's own tariff. The base tariff
  has no dates. A carrier has one fuel table for all lanes, and diesel has one national
  price a week.
- The award counts shipments, not weight or trucks, and assumes the next period ships
  what the last one did. A carrier's price and service do not change with the volume
  it is given.
- A refusal is given one cost, whatever the lane or the day. Acceptance is taken to be
  the same all year and not to depend on how much freight a carrier is given; in
  practice carriers refuse more when the market is tight.
- The late cost is a number the user gives; the program cannot know it. Days late are
  averaged over all of a carrier's lanes.
- Scorecard floors, targets and default weights are judgements, not industry standards.
- The web server has no accounts and is meant for one person on one computer.
- A carrier's history is assumed to predict its future. The recent late rate follows a
  change, but nothing models season, and the half-life of 91 days was not tuned.
- "Days late" counts calendar days. Transit and promised dates use business days.
- Stops use straight-line distance, one terminal and identical trucks. A delivery window
  is one span per stop. The worst 9-stop case without windows was 11.39 % above the
  shortest plan; with windows there is no exact plan to compare with.
- The generator spreads past shipments evenly at random over the carriers on a lane.
  Apart from one carrier that gets worse in July, its carriers do not change.

## What I learned

- The lowest quoted rate is the wrong question. Once a late delivery has a price, the
  pick moves away from the cheapest carrier on 8 of 40 lanes, and on synthetic data
  where the truth is known, ranking by risk cost picked the best carrier on 82.5 % of
  lanes against 64.0 % for the cheapest freight.
- Picking the minimum over carriers rewards luck. A carrier with a short, clean record
  on a lane looks best by chance, so `LateRates` in `reliability.py` blends each lane
  with the carrier's record on all lanes. The weight that estimated rates most
  accurately (2 to 5) was not the one that picked best on small data (10 or 20).
- A late rate needs the right denominator. A shipment that is not yet past its promised
  date is neither on time nor late, so it is left out (`status <> 'OPEN'`); counting it
  as on time makes a carrier with recent volume look better than it is.
- Small differences on one lane are usually noise. On ATL-CLT, C1 was late 15 of 52
  times and C5 15 of 58; Fisher's exact test puts the chance of a gap that large at
  83.1 %, so the explanation says the lane's own record cannot tell them apart.
- The order of a routing guide can be proved, not guessed. Swapping two neighbours in
  the guide gives the rule in `tender.py`: offer loads by risk cost plus refusal cost
  divided by acceptance. A brute-force test over every order checks it.
- Greedy is not enough when capacity binds. Vogel's regret rule came within about $1 a
  shipment of the cheapest award but left 20 to 285 shipments without a carrier; the
  min-cost flow in `flow.py` placed all of them.
- An audit is only as good as its fuel rule. With each carrier's fuel table it flagged
  every planted error and nothing else; with one fixed fuel rate the precision fell to
  15.1 %, so most flags would have been claims against correct bills.

## Next steps

- Award by weight or truckloads with a capacity per lane (`award.py`, `flow.py`), since
  carriers commit trucks, not shipment counts.
- Let an accepted discount offer become the carrier's tariff in `rating.py`, so the
  ranking, the award and the audit all use it, and give the base tariff dates.
- Add an invoice date to the invoice files so `claims.py` can count the filing window
  from the date the contract names.
- Make acceptance depend on season and on the volume given, and work out the award and
  the routing guide together; today the award ignores refusals and the guide ignores
  capacity.
- Try other half-lives than 91 days for the recent late rate in `benchmark.py`, and use
  a regional EIA diesel series for carriers whose fuel tables follow one.
- Move stops between routes after the savings step in `stops.py`, and allow more than
  one delivery window a stop.
