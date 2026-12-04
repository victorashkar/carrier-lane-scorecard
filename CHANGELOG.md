# Changelog

All notable changes are listed here. Versions follow [semantic versioning](https://semver.org/).

## Unreleased

- A CSV row with more values than columns, usually an unquoted comma such as
  `LIFTGATE,RESIDENTIAL`, is now rejected with the reason "14 values for 13 columns;
  quote any value that contains a comma". Before, it loaded with the later values in
  the wrong columns, which dropped a fee and changed the delay reason. Empty cells
  after the last column are still accepted.
- The README ends with "What I learned" (risk cost against the cheapest rate, blending
  short lane histories, open shipments, Fisher's test, routing guide order, the award,
  the fuel rule in the audit) and "Next steps" taken from docs/ROADMAP.md.

## [1.0.0] - 2026-12-03

First release. The tool reads a shipper's shipment, tariff, tender and invoice CSV
files into SQLite and answers seven questions, on a Flask web interface and on the
command line (`python3 -m lanescore <command>`). The calculations use only the Python
standard library; the web pages need Flask. The freight data is synthetic; the weekly
U.S. diesel price can be the real one from EIA.

### Carrier rate comparison

- Every carrier prices the same basket of past shipments on a lane with its weight
  breaks, minimum charge, fees and fuel surcharge; tariffs can change by date.
- The ranking adds the expected cost of late deliveries (a cost per late delivery and,
  optionally, per day late) to the average freight. Late rates count only shipments
  past their promised date, blend short lane histories with the carrier's record on all
  lanes, can weight recent shipments more (half-life 91 days), and leave out carriers
  whose own quoted transit cannot meet the promise.
- Each lane is explained in words: the price gap to the second choice, the late cost at
  which the pick would change, and Fisher's exact test of whether the two late rates
  really differ.

### Lane award and tender acceptance

- All lanes are awarded at once within each carrier's weekly capacity, lane by lane,
  by Vogel's regret rule and by a min-cost flow, with an optional share kept for a
  second carrier and the value of one more truck a week.
- Routing guides are ordered by risk cost plus refusal cost divided by acceptance,
  from each carrier's tender acceptance on each lane.

### Discount offers

- Freight class from density, a base tariff by class with an absolute minimum and FAK
  rules, and a carrier's discount off it compared with its own tariff on the same
  shipments, with the break-even discount.

### On-time delivery KPIs

- On time and on time in full (OTIF) by carrier, lane and month, with a Wilson range,
  delivery windows, early freight, lost shipments, and a control chart with shift rules.
- A weighted carrier scorecard and claims per carrier with filing deadlines.

### Invoice audit and delivery stops

- Freight bills are checked against the tariff, line by line where invoice lines exist
  (linehaul, fuel, fees), with the likely billing error named and a claim file.
- One day of delivery stops is ordered with Clarke-Wright savings and 2-opt, both
  checked against delivery windows.

### Data, results and documentation

- The sample can bill fuel at real 2025 U.S. weekly diesel prices from EIA: a checkbox
  on the Data page or `generate --diesel eia`. `scripts/fetch_diesel.py` downloads the
  prices; see docs/DATA.md. The rest of the sample stays synthetic.
- New `results` command and a Results section in the README: on the sample with real
  EIA diesel prices, the late cost moves the pick away from the cheapest carrier on 8
  of 40 lanes, fuel is 14.6 % of the bill, and the lowest or highest real diesel week
  changes the pick on one lane each.
- The README opens with the problem the tool solves, shows four screenshots of the web
  pages (taken with headless Chrome by `scripts/screenshots.py` from the default
  sample), and its architecture diagram includes the EIA diesel prices and the
  `results` command.
- `benchmark.py` measures the methods against the true late rates the generator knows.
  docs/HOW_IT_WORKS.md explains every part in plain words, and docs/WORKED_EXAMPLE.md
  works one small case by hand.
- `lanescore --version` prints the version, and the README shows the GitHub Actions
  CI status, which runs the tests, the commands and the benchmark on every push and
  pull request.
