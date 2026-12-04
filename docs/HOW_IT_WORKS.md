# How it works

Plain explanations of every part, with the reason for each choice and the file it
is in. [WORKED_EXAMPLE.md](WORKED_EXAMPLE.md) has the same steps with numbers. The
sample data is synthetic, except that its diesel prices can be real ones
([DATA.md](DATA.md)).

## The words

- **Lane**: an origin and a destination, such as CHI-DAL.
- **Tariff**: a carrier's price list for a lane and a range of dates.
- **Less-than-truckload (LTL)**: several shippers share a truck, so each pays by weight.
- **cwt**: 100 pounds. Rates are quoted per cwt and fall at each **weight break**.
- **Accessorial**: an extra service with a fixed fee, such as a liftgate.
- **Promised date**: what the customer was told. **Transit time**: what the carrier offered.
- **OTIF**: on time in full.
- **Freight class**: a number from 50 to 400 that says how costly freight is to carry;
  light, bulky freight has a high class. **Base tariff**: a published price list by
  lane, class and weight that contracts give a discount off.

## Loading (`load.py`, `workspace.py`)

Each CSV row is either stored or rejected with a reason: a wrong date, an unknown
carrier, a negative weight. One bad row does not stop the rest, because a year of
data always has some. A missing column does stop it, since then every row would be
wrong. A row with more values than the file has columns is rejected too: it
usually means a comma inside a value that was not put in quotes (`Acme, Inc` or
`LIFTGATE,RESIDENTIAL`), which moves every later value into the wrong column. Empty
cells after the last column are ignored, since they move nothing. New files are read in a temporary folder first and replace the old ones only
if that worked. `capacity.csv` may be left out; then no carrier has a limit. Money is stored as whole cents; computers cannot hold 0.10 exactly as
a decimal fraction.

## Pricing one shipment (`rating.py`, `tariffs.py`, `quote_steps.py`)

1. Billable weight is the larger of the real weight and volume x minimum density.
   Light, bulky freight fills the truck, so it pays as if it were denser.
2. The weight is priced at every break. A 480 lb shipment may be cheaper declared as
   500 lb at the next rate (**deficit weight**), and the carrier allows it.
3. The result is at least the minimum charge.
4. Fuel surcharge is a percentage of that. Fixed fees come last.

The tariff used is the one valid on the ship date, not today's.

**Fuel.** Diesel prices move every week, so carriers rarely fix the fuel surcharge.
They publish a table: a percentage at a base diesel price, and a step up for every
5 cents above it (a step down below it, never under zero). The price used is the
average published for the week of the ship date (`fuel.py`). A carrier without a
table, or a ship date before the first price, gets its fixed percentage from
`carriers.csv`.

**Real diesel prices** (`eia.py`). The U.S. Energy Information Administration
publishes the average pump price of diesel every week, and carriers' fuel tables often
refer to it. The sample can use the real 2025 figures. For example, the week of
20 January 2025 averaged $3.715. The sample carrier C1 charges 16.50 % at $3.00 and
0.25 % more for each full 5 cents; $3.715 is 14 full steps above $3.00, so its
surcharge that week is 16.50 + 14 x 0.25 = 20.00 %. The price is real; C1 and its
table are invented. A copy is kept with the program so that it works offline. The Data
page and the top of a report say which prices are loaded.

| fuel method | use it when |
|---|---|
| fuel table | the carrier bills by a fuel table, which is the usual case |
| fixed rate | the contract fixes the percentage |

Auditing table-billed invoices with a fixed rate is wrong in a costly way: in the
benchmark it flagged more than six times as many invoices, 85 % of them correct.

## Discount offers (`freight_class.py`, `class_tariff.py`, `offer_compare.py`, `offer_explain.py`)

The tariffs above are each carrier's own price per 100 lb. Many contracts are written
another way: a large discount, often around 70 %, off a published base tariff whose
rates depend on the **freight class**. The class comes from density (pounds per cubic
foot) on the 13-step scale the US freight classification uses since 2025: 50 lb/ft3 or
more is class 50, 15 to 22.5 is class 70, under 1 is class 400. A shipment on a step's
edge gets the denser class.

1. Class from density, or from a **FAK** rule ("freight all kinds"): every class up to
   a limit is rated as one class, such as 70. That makes a mixed shipper's prices
   predictable; dense freight below the FAK class pays a little more for it.
2. The base rate for that class at the best weight break, deficit weight allowed, but
   not below the base tariff's minimum charge.
3. Minus the discount.
4. Not below the **absolute minimum charge**. Without it a 70 % discount would make
   small shipments almost free.

The program does not use offers to pick carriers. It answers the buyer's question
"would this offer have cost less than the carrier's tariff on our own freight?" by
pricing the same past shipments both ways: every shipment on the lanes where the
carrier has a tariff, whoever moved it. Only linehaul is compared, since fuel is a
percentage of it and fees do not change. It also finds the **break-even discount**:
the smallest discount at which the offer costs no more. A higher discount never costs
more, so it is found by halving the range from 0 % to 100 % until one basis point is
left. If the absolute minimum on every shipment already costs more than the tariff,
no discount can match it, and the page says so.

| pricing | charges light freight | use it when |
|---|---|---|
| own tariff, minimum density | as if it weighed volume x minimum density | the freight is light or bulky |
| class discount | at a higher class, so much more per pound | the freight is dense (15 lb/ft3 or more) |
| class discount with FAK | as the FAK class, up to its limit | the mix of classes changes a lot |

In the benchmark every offer was cheaper than the carrier's own tariff on freight of
15 lb/ft3 or more, and none on freight under 8 lb/ft3. Which one wins on a whole mix
depends on the mix, so the Offers page splits the result by class.

## On-time figures (`kpi.py`, `transit.py`, `control_chart.py`)

A shipment is judged once its promised date has passed. Before that it is open, even
if it already arrived: early arrivals are known at once but late ones are not, so
counting them would make the newest month look too good.

There is more than one fair question, so there is more than one figure:

| figure | question | use it when |
|---|---|---|
| on time | did the customer get it by the promised date? | reporting service to customers |
| in window | and not too early? | the receiver refuses or fines early freight |
| OTIF | and every piece? | the customer measures you that way |
| excl. excused | leaving out weather and consignee delays | judging what the carrier controls |
| kept its quote | did the carrier keep its own transit time? | talking to the carrier |

The last two differ from the first for a reason. A carrier quoting five days for a
four-day promise misses it every time while doing what it said. The shipper caused that.

A shipment still missing 30 days after its promised date is presumed lost. It stays
late, but one lost shipment would otherwise add hundreds of days to the average delay.

The **95 % range** (Wilson) shows how far a percentage from a few shipments can be
from the true rate. The **control chart** compares each month with
average +/- 3 x sqrt(average x (1 - average) / shipments). Months inside are ordinary
variation. A month outside deserves a question, and so does a shift that shows in a
few months at once (the Western Electric rules): 2 of the last 3 months more than two
standard errors to one side, 4 of the last 5 more than one, or eight in a row on one
side. It assumes that shipments are late independently of each other; a storm that
delays fifty at once breaks that, and the chart then signals more than it should.

In the sample, C2 is late far more often from July. No single month is outside the
limits and six months above average is too short a run; the shift rules flag it in
November. The price of more rules is more false alarms: C4, which never changes,
trips the 4-of-5 rule in July. In simulated years of 100 shipments a month the extra
rules raised the share of steady carriers flagged from 1.8 % to 3.4 %, and the share
of rises from 20 % to 30 % late seen within six months from 19 % to 35 %. The recent late rate (below) also follows a change.

## Choosing a carrier (`compare.py`, `reliability.py`, `sensitivity.py`, `explain.py`)

Average past invoices cannot be compared, because one carrier may have had the heavy
shipments. So every carrier prices the same basket of past shipments on the lane.
Carriers that cannot price 80 % of them, or whose quoted transit misses more than 5 %
of the promises, are left out and the reason is shown.

    risk cost = average freight + late rate x cost of one late delivery

**Cost of a late delivery.** Two forms, which can be added. A flat amount is right
when the harm happens once: a fine, a missed appointment. An amount per day is right
when the harm grows: a line that stands still, rent for a crane. The number is the
user's to give; the break-even shown on each lane tells how exact it must be.

**Late rate.** A carrier with 0 late of 3 is not perfect. Two ways to allow for that:

- *Blended* mixes the lane's record with the carrier's record everywhere, as if 10
  more shipments had been seen. It is the default because it picked better in the
  benchmark at every size tested.
- *Recent* is blended, but a shipment counts half as much for every 91 days of age.
  It is right when a carrier's service changes. The generator makes one carrier late
  2.5 times as often from July. With 12,000 shipments, recent was 8.2 points off that
  carrier's true late rate against 10.2 for blended, and it picked the best carrier on
  84.5 % of lanes against 82.5 %. With 4,000 or fewer it was no better, and over all
  carriers its error is larger: old shipments count for little, so fewer carry the
  estimate.
- *Cautious* uses the top of the 95 % range. It asks the carrier to prove itself. In
  the benchmark it picked worse, because it avoids good carriers with short records.
  It fits only when one late delivery is a disaster.

**Could the gap be chance?** Two carriers late 1 of 4 and 3 of 4 times look very
different, but with eight shipments that happens often by luck. Fisher's exact test
answers: if both were equally punctual, how often would the late shipments be split
at least this unevenly? It counts every way to share the late shipments between the
two and adds the chances of those no more likely than the one seen. Under 5 % the
gap is called probably real. The lane page shows this chance for every carrier
against the first. A high chance does not mean the ranking is wrong; it means the
lane's own record is too short, and the blended rate leans on the carrier's record
on all lanes.

**Break-even.** Risk cost is a straight line in the late cost: freight is where it
starts, the late rate is how steep it is. The cheapest carrier wins at zero and more
punctual ones take over at the crossings.

## Tender acceptance (`acceptance.py`, `tender.py`, `lane_guides.py`)

A **routing guide** lists the carriers of a lane in order. A load is offered
(**tendered**) to the first; if it refuses, to the second, and if all refuse, it goes
to the **spot market** at a higher price. A refusal is not free: someone offers the
load again and it leaves later. The user gives that cost (40 dollars by default) and
the spot price, as a percentage above the lane's lowest risk cost.

`tenders.csv` lists every tender and the answer. A carrier's share of accepted tenders
on a lane is blended with its share on all lanes, as for late rates.

The cheapest order is not "cheapest risk cost first". Each carrier is ranked by

    risk cost + refusal cost / share of tenders accepted

With a refusal cost of 40, a carrier that takes half its tenders adds 40 / 0.5 = 80
to its figure, one that takes 95 % adds 42. Where this comes from: swap two
neighbours in the guide and work out which order costs less on average; the
difference has the same sign as the difference of these figures. So no swap can
improve a guide sorted by them. `tests/test_tender.py` also tries every order and
every subset of carriers on random cases. A carrier whose
figure is above spot price + refusal cost is never worth asking, because the spot
market always takes the load.

| order | use it when |
|---|---|
| by risk cost | every carrier takes nearly every load, or refusals cost nothing |
| by risk cost + refusal cost / acceptance | carriers refuse loads, the usual case |

In the benchmark this changed the first carrier on a quarter of the lanes and saved
about a dollar a load; the saving grows with the refusal cost.

## Awarding all lanes at once (`award.py`, `flow.py`, `award_explain.py`)

Choosing each lane on its own can give one carrier more freight than it has trucks.
`capacity.csv` says how many shipments a week each carrier agreed to take; over the
weeks of history that is a limit. The past period's shipments are then handed out
again, each at its carrier's risk cost from the lane comparison, and a lane may be
split between carriers.

| method | what it does | use it when |
|---|---|---|
| lane by lane | each lane to its best carrier | to see the lowest cost possible; it breaks the limits |
| regret | lane that would lose most if its best carrier filled up goes first | a quick plan that can be followed on paper |
| cheapest | lowest total within every limit (min-cost flow) | the award itself |

Regret is a rule of thumb (Vogel's). It can give a full carrier's last truck to the
wrong lane, and on the sample data it also left some freight without any carrier while
the cheapest award placed all of it.

**Min-cost flow.** Think of pipes: from a start to every lane (as much as the lane
ships), from each lane to each carrier that may serve it (cost = risk cost), from each
carrier to an end (as much as its limit). Shipments are pushed one cheapest route at a
time; a route may take freight back from a lane where it was placed earlier and send
it elsewhere, which is how it fixes an early choice that later turns out wrong. The
result is the lowest total. Tests compare it with trying every possible assignment.

**Kept for a second carrier.** A lane can be made to keep a share, such as 10 %, for
its second carrier, so that someone already knows the freight if the first carrier
fails. It is rounded up in favour of the second carrier: 10 % of 7 shipments is 1.

**What capacity is worth.** For each full carrier the cheapest award is worked out again
with one more shipment a week. The saving is the most it is worth paying for that extra
truck. A carrier with room left would save nothing.

The award reuses the period's own shipments, so it assumes next period looks like the
last one. It does not know that a carrier given more freight may get worse, and it
treats a shipment as the unit, whatever its weight.

## Invoice audit (`audit.py`, `invoice_lines.py`, `billing_error.py`, `claims.py`)

Each bill is priced again from the tariff. Differences up to a tolerance are accepted,
since chasing cents costs more than it returns. Duplicates, bills from the wrong
carrier and bills for unknown shipments are not owed at all. A bill without a tariff
cannot be checked and is listed apart from the amounts to claim.

Most carriers list the charges on a bill: linehaul, fuel and each fee
(`invoice_lines.py`). Then each line is compared with what the tariff gives for it,
and the cause is plain: "FUEL 3.00 too high", "RESIDENTIAL billed but not owed", or
lines that do not add up to the total, which points to a typing error. Two mistakes
on one bill both show.

A bill that gives only a total needs a guess. The program makes each known mistake on
purpose: forget the weight break, use last period's tariff, use another fuel rate,
add a fee. If one gives the billed amount to the cent, that is the likely cause. Two
mistakes can give the same amount, so it is a question to ask and not a proof. A
wrong fuel rate is looked for in quarter points either side of the rate the fuel
table gives.

| cause from | finds | use it when |
|---|---|---|
| the bill's lines | every wrong line, several per bill | the carrier sends itemised bills |
| replaying mistakes | one known mistake that gives the total | only totals are available |

**Claims** (`claims.py`). Money billed but not owed is only recovered if the claim
reaches the carrier in time. The contract or the carrier's rules set a filing window;
here it counts from the delivery date, 180 days unless the user sets another. Each
carrier gets a claim file with its bills, the most urgent first. A bill for a shipment
that is not in the data has no delivery date and should be filed at once. Bills past
their deadline are shown as lost, so that the next audit runs sooner.

## Scorecard (`scorecard.py`)

Four measures become 0 to 100 points between a floor and a target, then a weighted
average. Floors, targets and weights are judgements, so they are shown and the weights
can be changed. A score suits a review with a carrier. It does not choose carriers:
adding points for price and punctuality hides what a late delivery costs, which the
risk cost states in money.

## Delivery stops (`stops.py`, `exact_stops.py`)

Every stop starts with its own truck. Joining two routes end to end saves the way back
and out again, minus the way between them (**Clarke-Wright savings**). Joins are made
from the largest saving down while weight and shift allow it. Then **2-opt** reverses
stretches of a route if that makes it shorter, which removes crossings.

**Delivery windows.** A receiver may take deliveries only between two times, given in
`stops.csv` as minutes after the trucks leave. The planner follows each route minute
by minute: drive, wait if the stop is not open yet, unload. A join or a 2-opt turn is
kept only if every stop is still reached before it closes. Direction now matters, so
a join is tried both ways round. The Stops page also plans the day as if there were no
windows and names the stops that plan would reach too late.

| method | quality | use it when |
|---|---|---|
| nearest stop | 16 % above the shortest in the benchmark | only to compare with |
| savings + 2-opt | 0.7 % above on average, 11 % at worst | any number of stops; used here |
| exact | shortest | up to 10 stops without windows; used to check the other two |

## Results on real diesel prices (`results.py`)

`python3 -m lanescore results` answers three questions about the loaded data, and the
README's Results section shows its answer for the sample billed at real 2025 EIA
diesel prices.

- **Where does the late cost change the pick?** For every lane it compares the first
  choice with the carrier that charges the least freight. Where they differ, the
  extra freight is the price gap per shipment times the lane's shipments, and the late
  cost avoided is the gap in late rates times the cost of one late delivery times the
  same shipments. If the second is bigger than the first, paying more for the punctual
  carrier was worth it, given the late cost the user chose.
- **How much of the bill is fuel?** Every shipment is priced again with the carrier
  that moved it, at its week's diesel price, and the fuel lines are added up.
- **Would a different diesel price change the pick?** Fuel tables differ: one carrier
  adds 0.25 % for every 5 cents, another 0.30 %. So when diesel rises, the second
  carrier's price rises faster and it can lose a lane it won when diesel was cheap. The
  program prices every week as if diesel had cost the cheapest real week's price, then
  the dearest, ranks every lane again and lists the lanes whose first choice moves.

Example in numbers (from the test): C1 bills $100 linehaul and C2 $101. C1's fuel is
10 % at $3.00 plus 0.5 % a 5-cent step; C2's is 10 % flat. At $3.00 C1 costs $110.00
and C2 $111.10, so C1 is cheaper; at $3.50 C1's fuel is 15 % and it costs $115.00, so
C2 is cheaper. The cheaper carrier depends on the price of diesel.

## The web pages (`web/`)

Each page reads its inputs from the address, computes, and fills a template, so a
result can be bookmarked. An upload either replaces a file or, with the box ticked,
adds its rows below the loaded ones; the header must then match. `inputs.py` turns text into values or says which field is
wrong. Charts are drawn on the server as SVG and need no JavaScript; hover over a mark
for its numbers. Nothing is stored between requests except the files in the data folder.

## How the results are checked

- Hand-computed cases, including the whole worked example.
- A second implementation: the generator prices invoices with its own code
  (`generate_invoices.py`: price the shipment correctly, then make one of five billing
  errors on about one bill in twenty), and the audit must agree to the cent. The exact stop planner checks the fast one.
- Known truth: the generator records the true late probabilities and planted errors,
  which the analysis never reads. `benchmark.py` compares the results with them.
