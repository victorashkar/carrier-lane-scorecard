"""Measure speed and accuracy on synthetic data: python3 benchmark.py

Accuracy is checked against the generator's truth files, which the analysis
itself never reads. Accuracy figures repeat exactly; speed depends on the machine.
"""
import csv
import platform
import random
import tempfile
import time
from collections import Counter
from pathlib import Path

from lanescore import db
from lanescore.acceptance import AcceptanceRates
from lanescore.audit import audit_invoices
from lanescore.award import (by_regret, cheapest, demands_from, lane_by_lane, limits_for,
                             weekly_capacity, weeks_of_history)
from lanescore.class_tariff import read_offers
from lanescore.compare import Settings, compare_all
from lanescore.control_chart import judge_months
from lanescore.exact_stops import shortest_total_km
from lanescore.generate import generate
from lanescore.lane_guides import spot_cost
from lanescore.freight_class import density
from lanescore.load import load_directory
from lanescore.offer_compare import break_even_discount, compare_offer
from lanescore.reliability import CautiousLateRates, LateRates, RecentLateRates
from lanescore.stops import (Stop, Truck, nearest_stop_routes, plan, plan_ignoring_windows,
                             total_km)
from lanescore.tariffs import TariffBook
from lanescore.tender import Candidate, Guide, by_cost, by_effective_cost
from lanescore.workdays import calendar_from

AS_OF = "2025-12-31"
SEEDS = (101, 102, 103, 104, 105)  # not the seed used during development (7)
SIZES = (1500, 4000, 12000)
PRIOR_WEIGHTS = (0, 2, 5, 10, 20)


def timed(function, *args):
    start = time.perf_counter()
    result = function(*args)
    return result, time.perf_counter() - start


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def open_data(folder, size, seed):
    generate(folder, size, seed)
    connection = db.create()
    load_directory(connection, folder)
    with (Path(folder) / "truth_late.csv").open(newline="") as handle:
        truth = {(r["carrier_id"], r["origin"], r["dest"]): float(r["late_probability"])
                 for r in csv.DictReader(handle)}
    return connection, truth


def speed():
    print("Speed (12,000 shipments, seed 101)")
    with tempfile.TemporaryDirectory() as folder:
        generate(folder, 12000, 101)
        connection = db.create()
        (counts, rejects), seconds = timed(load_directory, connection, folder)
        rows = sum(counts.values()) + len(rejects)
        print(f"  load CSV to SQLite       {rows} rows in {seconds:.2f} s")
        book = TariffBook(connection)
        late = LateRates(connection, AS_OF)
        lanes, seconds = timed(compare_all, connection, book, late, calendar_from(connection))
        quotes = sum(len(lane.options) + len(lane.excluded) for lane in lanes)
        print(f"  compare carriers         {len(lanes)} lanes, {quotes} carrier-lane pairs "
              f"in {seconds:.2f} s")
        _, seconds = timed(audit_invoices, connection, book)
        print(f"  audit invoices           {counts['invoices.csv']} invoices in {seconds:.2f} s")
        connection.close()


def pick_regret(lanes, truth, settings, key):
    """(share of lanes where the pick is truly best, average extra USD per shipment)"""
    hits, extra = [], []
    for lane in lanes:
        if not lane.options:
            continue
        cost = {o.carrier_id: o.average_freight_cents + settings.late_cost_cents
                * truth[o.carrier_id, lane.origin, lane.dest] for o in lane.options}
        picked = cost[min(lane.options, key=key).carrier_id]
        best = min(cost.values())
        hits.append(picked == best)
        extra.append((picked - best) / 100)
    return mean(hits), mean(extra)


def late_rate_error(rates, lanes, truth, carrier=None):
    """Mean absolute error of the late rates of ranked carriers, optionally of one carrier."""
    return mean(abs(rates.late_rate(o.carrier_id, lane.origin, lane.dest)
                    - truth[o.carrier_id, lane.origin, lane.dest])
                for lane in lanes for o in lane.options
                if carrier in (None, o.carrier_id))


def late_rates():
    """Error of the late-rate estimate, and how good the resulting picks are."""
    settings = Settings()
    rules = {
        "cheapest freight": lambda o: o.average_freight_cents,
        "lowest late rate": lambda o: o.late_rate,
        "risk cost": lambda o: o.risk_cost_cents,
    }
    errors = {}  # (size, prior weight) -> list of mean errors, one per seed
    by_weight = {}  # (size, prior weight) -> list of (hit share, extra USD)
    regret = {}  # (size, rule) -> list of (hit share, extra USD)
    for size in SIZES:
        for seed in SEEDS:
            with tempfile.TemporaryDirectory() as folder:
                connection, truth = open_data(folder, size, seed)
            book, calendar = TariffBook(connection), calendar_from(connection)
            lanes = compare_all(connection, book, LateRates(connection, AS_OF), calendar, settings)
            for rule, key in rules.items():
                regret.setdefault((size, rule), []).append(
                    pick_regret(lanes, truth, settings, key))
            for name, method in (("cautious", CautiousLateRates), ("recent", RecentLateRates)):
                again = compare_all(connection, book, method(connection, AS_OF), calendar,
                                    settings)
                regret.setdefault((size, name), []).append(
                    pick_regret(again, truth, settings, rules["risk cost"]))
                estimate = method(connection, AS_OF)
                errors.setdefault((size, name), []).append(
                    late_rate_error(estimate, lanes, truth))
                errors.setdefault((size, name, "C2"), []).append(
                    late_rate_error(estimate, lanes, truth, "C2"))
            errors.setdefault((size, "blended", "C2"), []).append(
                late_rate_error(LateRates(connection, AS_OF), lanes, truth, "C2"))
            for weight in PRIOR_WEIGHTS:
                rates = LateRates(connection, AS_OF, weight)
                errors.setdefault((size, weight), []).append(
                    late_rate_error(rates, lanes, truth))
                again = compare_all(connection, book, rates, calendar, settings)
                by_weight.setdefault((size, weight), []).append(
                    pick_regret(again, truth, settings, rules["risk cost"]))
            connection.close()

    print(f"\nLate-rate error in percentage points, mean of {len(SEEDS)} seeds")
    print("  prior weight " + "".join(f"{w:>8}" for w in PRIOR_WEIGHTS))
    for size in SIZES:
        print(f"  {size:>6} ships " + "".join(
            f"{100 * mean(errors[size, w]):>8.2f}" for w in PRIOR_WEIGHTS))

    print("\nThe same error for the other ways (weight 10), on all lanes and on the lanes")
    print("of C2, the carrier that is late 2.5 times as often from July")
    columns = [("recent", None), ("cautious", None),
               ("blended", "C2"), ("recent", "C2"), ("cautious", "C2")]
    print(" " * 14 + "".join(f"{name + (' C2' if c2 else ''):>12}" for name, c2 in columns))
    for size in SIZES:
        print(f"  {size:>6} ships " + "".join(
            f"{100 * mean(errors[(size, name, c2) if c2 else (size, name)]):>12.2f}"
            for name, c2 in columns))

    print("\nUSD per shipment above the truly best pick, for the same prior weights")
    for size in SIZES:
        print(f"  {size:>6} ships " + "".join(
            f"{mean(e for _, e in by_weight[size, w]):>8.2f}" for w in PRIOR_WEIGHTS))

    print(f"\nCarrier picks against the truth, mean of {len(SEEDS)} seeds "
          f"(late delivery costs ${settings.late_cost_cents / 100:.0f})")
    for size in SIZES:
        for rule in (*rules, "cautious", "recent"):
            hit = mean(h for h, _ in regret[size, rule])
            extra = mean(e for _, e in regret[size, rule])
            print(f"  {size:>6} ships  {rule:<17} best pick on {hit:6.1%} of lanes, "
                  f"${extra:.2f} above best per shipment")


def audit():
    print(f"\nInvoice audit at $1.00 tolerance, total of {len(SEEDS)} seeds x 4,000 shipments")
    planted, found, correct = 0, Counter(), Counter()
    for seed in SEEDS:
        with tempfile.TemporaryDirectory() as folder:
            connection, _ = open_data(folder, 4000, seed)
            with (Path(folder) / "truth_invoices.csv").open(newline="") as handle:
                truth = {r["invoice_id"] for r in csv.DictReader(handle)}
        planted += len(truth)
        for fuel, weekly in (("fuel table", True), ("fixed rate", False)):
            flagged = {f.invoice_id
                       for f in audit_invoices(connection, TariffBook(connection, weekly))}
            found[fuel] += len(flagged)
            correct[fuel] += len(truth & flagged)
        connection.close()
    for fuel in found:
        print(f"  fuel by {fuel}: {planted} planted errors, {found[fuel]} flagged, "
              f"{correct[fuel]} of them planted; precision {correct[fuel] / found[fuel]:.1%}, "
              f"recall {correct[fuel] / planted:.1%}")


# Which planted error each cause phrase means, when the cause is found by replaying
# known errors on the total and when it is read from the bill's lines. A typed-in
# wrong total leaves a round difference, or lines that do not add up to it. A
# duplicate is a kind of finding and has no cause.
CAUSE_OF_ERROR = {
    "FUEL": ("fuel surcharge", "FUEL"), "FIRST_BREAK": ("weight break", "LINEHAUL"),
    "EXTRA_FEE": ("not ordered", "LIFTGATE"), "TYPO": ("round amount", "lines add up")}


def billing_causes():
    """How often the named cause is the error that was really planted."""
    named, right, total = Counter(), Counter(), Counter()
    for seed in SEEDS:
        with tempfile.TemporaryDirectory() as folder:
            connection, _ = open_data(folder, 4000, seed)
            with (Path(folder) / "truth_invoices.csv").open(newline="") as handle:
                truth = {r["invoice_id"]: r["error"] for r in csv.DictReader(handle)}
        for use_lines in (False, True):
            for finding in audit_invoices(connection, TariffBook(connection),
                                          use_lines=use_lines):
                error = truth[finding.invoice_id]
                if error in CAUSE_OF_ERROR and finding.kind != "DUPLICATE":
                    total[error, use_lines] += 1
                    named[error, use_lines] += finding.cause != ""
                    phrase = CAUSE_OF_ERROR[error][use_lines]
                    right[error, use_lines] += (finding.cause.startswith(phrase) if use_lines
                                                else phrase in finding.cause)
        connection.close()
    print("\nLikely cause of wrong invoices, same data")
    for use_lines in (False, True):
        print("  from the bill's lines" if use_lines else "  from the total only")
        for error in CAUSE_OF_ERROR:
            key = error, use_lines
            print(f"    {error:<12} {total[key]} flagged, {named[key]} given a cause, "
                  f"{right[key]} of them the planted one")


def awards():
    """Price of the capacity limits, and how far the regret rule is from the cheapest award."""
    print(f"\nAwarding all lanes within capacity, 12,000 shipments, mean of {len(SEEDS)} seeds")
    print("  capacity  kept for   lane by lane    limits   regret above   unassigned   cheapest")
    print("            2nd        over limits     cost     cheapest       regret/cheapest  takes")
    cases = [(scale, share) for scale in (1.0, 0.9) for share in (0.0, 0.1)]
    results = {case: [] for case in cases}
    for seed in SEEDS:
        with tempfile.TemporaryDirectory() as folder:
            connection, _ = open_data(folder, 12000, seed)
        lanes = compare_all(connection, TariffBook(connection), LateRates(connection, AS_OF),
                            calendar_from(connection))
        demands = demands_from(lanes)
        weekly, weeks = weekly_capacity(connection), weeks_of_history(connection, AS_OF)
        connection.close()
        shipments = sum(d.shipments for d in demands)
        for scale, share in cases:
            limits = limits_for({c: n * scale for c, n in weekly.items()}, weeks)
            free = lane_by_lane(demands, share)
            over = sum(max(0, n - limits[c]) for c, n in free.load().items())
            best, seconds = timed(cheapest, demands, limits, share)
            regret = by_regret(demands, limits, share)
            served = shipments - sum(regret.unassigned.values())
            # Regret is compared per shipment it served, as it may serve fewer.
            regret_gap = (regret.cost_cents(demands) / served
                          - best.cost_cents(demands) / shipments)
            results[scale, share].append((
                over / shipments, (best.cost_cents(demands) - free.cost_cents(demands))
                / shipments, regret_gap, shipments - served, sum(best.unassigned.values()),
                seconds))
    for (scale, share), rows in results.items():
        over, price, gap, short, best_short, seconds = (mean(column) for column in zip(*rows))
        print(f"  {scale:>8.0%}  {share:>7.0%}  {over:>15.1%}  ${price / 100:>7.2f}  "
              f"${gap / 100:>11.2f}  {short:>10.1f} /{best_short:>5.1f}  {1000 * seconds:>5.0f} ms")
    print("  Costs are USD per shipment. Unassigned shipments found no carrier with room.")


DENSITY_BANDS = (("15 lb/ft3 and up", 15, None), ("8 to 15 lb/ft3", 8, 15),
                 ("under 8 lb/ft3", 0, 8), ("all shipments", 0, None))


def discount_offers():
    """Which freight a discount off a class tariff suits, against each carrier's own tariff."""
    found = {name: [] for name, _, _ in DENSITY_BANDS}
    for seed in SEEDS:
        with tempfile.TemporaryDirectory() as folder:
            connection, _ = open_data(folder, 12000, seed)
        book, (base, offers) = TariffBook(connection), read_offers(connection)
        shipments = connection.execute("SELECT * FROM shipments").fetchall()
        connection.close()
        for name, low, high in DENSITY_BANDS:
            band = [s for s in shipments
                    if low <= density(s["weight_lb"], s["volume_ft3"]) < (high or 1e9)]
            for offer in offers.values():
                result = compare_offer(band, book, base, offer)
                found[name].append((len(result.priced), break_even_discount(result),
                                    result.offer_cents < result.tariff_cents))
    trials = len(SEEDS) * len(offers)
    print("\nDiscount offers (66 % to 72 % off the base tariff) against each carrier's own")
    print(f"tariff, 12,000 shipments, {len(SEEDS)} seeds x {len(offers)} carriers")
    print("  freight density     shipments   break-even discount   offer cheaper")
    total = mean(priced for priced, _, _ in found["all shipments"])
    for name, rows in found.items():
        priced = mean(p for p, _, _ in rows)
        needed = mean(bp for _, bp, _ in rows if bp is not None) / 100
        cheaper = sum(c for _, _, c in rows)
        print(f"  {name:<18} {priced / total:>10.0%}   {needed:>18.1f}%   "
              f"{cheaper:>6} of {trials}")


def tender_guides(refusal_cents=4000, premium_bp=3000):
    """Expected cost per load of three routing guides, judged with the true acceptance."""
    print(f"\nRouting guides when carriers refuse tenders, mean of {len(SEEDS)} seeds; a refusal")
    print(f"costs ${refusal_cents / 100:.0f}, spot is {premium_bp / 100:.0f} % above the lowest "
          "risk cost; USD a load")
    print("                 by risk cost   refusals counted   with true acceptance   "
          "first choice changed")
    for size in SIZES:
        results = []
        for seed in SEEDS:
            with tempfile.TemporaryDirectory() as folder:
                connection, _ = open_data(folder, size, seed)
                with (Path(folder) / "truth_acceptance.csv").open(newline="") as handle:
                    truth = {(r["carrier_id"], r["origin"], r["dest"]): float(r["acceptance"])
                             for r in csv.DictReader(handle)}
            lanes = compare_all(connection, TariffBook(connection),
                                LateRates(connection, AS_OF), calendar_from(connection))
            estimated = AcceptanceRates(connection, AS_OF)
            connection.close()
            for lane in (lane for lane in lanes if lane.options):
                spot = spot_cost(lane.options, premium_bp)

                def candidates(share):
                    return [Candidate(o.carrier_id, o.risk_cost_cents,
                                      share(o.carrier_id, lane.origin, lane.dest))
                            for o in lane.options]

                true = candidates(lambda *key: truth[key])

                def judged(guide):
                    """The guide's order, costed with the true acceptance."""
                    by_name = {c.carrier_id: c for c in true}
                    return Guide(tuple(by_name[c.carrier_id] for c in guide.order),
                                 refusal_cents, spot).expected_cost_cents()

                usual = by_cost(true, refusal_cents, spot)
                guided = by_effective_cost(candidates(estimated.rate), refusal_cents, spot)
                results.append((judged(usual), judged(guided),
                                by_effective_cost(true, refusal_cents, spot).expected_cost_cents(),
                                [c.carrier_id for c in usual.order[:1]]
                                != [c.carrier_id for c in guided.order[:1]]))
        usual, guided, oracle, changed = (mean(column) for column in zip(*results))
        print(f"  {size:>6} ships  {usual / 100:>12.2f}   {guided / 100:>16.2f}   "
              f"{oracle / 100:>20.2f}   {changed:>18.0%} of lanes")


def control_chart():
    """How often a carrier that never changes is flagged, and how soon a change is seen."""
    rng = random.Random(101)
    years = 2000

    def simulated_year(late_rate_by_month):
        return [(f"m{month:02d}", 100, sum(rng.random() < rate for _ in range(100)))
                for month, rate in enumerate(late_rate_by_month)]

    def first_signals(counts):
        """{rule: first month index it fired in}"""
        found = {}
        for index, month in enumerate(judge_months(counts)[1]):
            if month.signal:
                rule = ("limits" if "chance" in month.signal else
                        "in a row" if "in a row" in month.signal else "shift")
                found.setdefault(rule, index)
        return found

    steady = [first_signals(simulated_year([0.2] * 12)) for _ in range(years)]
    worse = [first_signals(simulated_year([0.2] * 6 + [0.3] * 6)) for _ in range(years)]
    print(f"\nControl chart, {years} simulated years of 100 shipments a month, late rate 20 %")
    print("  rules in use                   steady carrier flagged   20 % to 30 % in July:")
    print("                                 in the year              flagged by December")
    for name, rules in (("limits only", {"limits"}), ("limits and 8 in a row",
                                                       {"limits", "in a row"}),
                        ("all four", {"limits", "in a row", "shift"})):
        false = mean(bool(rules & set(found)) for found in steady)
        caught = mean(any(found[r] >= 6 for r in rules & set(found)) for found in worse)
        print(f"  {name:<30} {false:>10.1%}               {caught:>10.1%}")


def random_stops(rng, count):
    return [Stop(f"T{n}", rng.uniform(-40, 40), rng.uniform(-40, 40),
                 rng.randint(100, 3000), rng.randint(10, 30)) for n in range(count)]


def routes():
    rng = random.Random(101)
    truck = Truck()
    gaps, baseline_gaps = [], []
    for _ in range(40):
        stops = random_stops(rng, 9)
        best = shortest_total_km(stops, truck)
        gaps.append(total_km(plan(stops, truck)) / best - 1)
        baseline_gaps.append(total_km(nearest_stop_routes(stops, truck)) / best - 1)
    print("\nDelivery stops")
    print(f"  40 cases of 9 stops: {mean(gaps):.2%} above the shortest plan on average, "
          f"worst {max(gaps):.2%}, exact in {sum(g < 1e-9 for g in gaps)}")
    print(f"  nearest-stop baseline on the same cases: {mean(baseline_gaps):.2%} above on average")
    planned = baseline = seconds = 0.0
    for _ in range(20):
        stops = random_stops(rng, 60)
        result, used = timed(plan, stops, truck)
        seconds += used
        planned += total_km(result)
        baseline += total_km(nearest_stop_routes(stops, truck))
    print(f"  20 cases of 60 stops: {1 - planned / baseline:.1%} fewer km than the baseline, "
          f"{1000 * seconds / 20:.0f} ms per plan")
    kept_km = ignored_km = broken = kept_routes = ignored_routes = 0
    for _ in range(20):
        stops = [Stop(s.stop_id, s.x_km, s.y_km, s.weight_lb, s.service_min, opens, opens + 120)
                 if rng.random() < 1 / 3 else s
                 for s, opens in ((s, rng.choice(range(0, 361, 60)))
                                  for s in random_stops(rng, 40))]
        kept = plan(stops, truck)
        ignored, late = plan_ignoring_windows(stops, truck)
        kept_km += total_km(kept)
        ignored_km += total_km(ignored)
        kept_routes += len(kept)
        ignored_routes += len(ignored)
        broken += len(late)
    print(f"  20 cases of 40 stops, a third with a 2-hour window: keeping the windows takes "
          f"{kept_km / ignored_km - 1:.1%} more km")
    print(f"  and {kept_routes / 20:.1f} routes instead of {ignored_routes / 20:.1f}; "
          f"ignoring them reaches {broken / 20:.1f} stops a day after closing")


if __name__ == "__main__":
    print(f"Python {platform.python_version()}, {platform.system()} {platform.machine()}\n")
    speed()
    late_rates()
    audit()
    billing_causes()
    awards()
    discount_offers()
    tender_guides()
    control_chart()
    routes()
