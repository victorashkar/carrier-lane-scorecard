# Worked example

Four made-up shipments on one lane, small enough to check with a calculator. The
files are in `docs/worked_example/`; upload all eleven on the Data page, or run
`python3 -m lanescore load --data docs/worked_example` (this also writes a
database there). The data is synthetic. `tests/test_worked_example.py` checks
every figure below.

Tariffs on CHI-DAL, USD per 100 lb:

| carrier | from 0 lb | from 500 lb | from 1000 lb | minimum | fuel | transit |
|---|---|---|---|---|---|---|
| A1 | 40 | 30 | 24 | 65 | 10 % | 3 working days |
| B1 | 42 | 32 | 25 | 70 | 20 % | 2 working days |

Both bill at least 10 lb per cubic foot. Liftgate costs 50 at A1 and 40 at B1.
All four shipments left on Monday 3 March 2025, promised for Thursday 6 March.

| shipment | moved by | lb | ft3 | service | delivered |
|---|---|---|---|---|---|
| S1 | A1 | 480 | 20 | | 6 March |
| S2 | A1 | 200 | 60 | | 10 March |
| S3 | B1 | 1200 | 50 | | 5 March, 5 of 6 pieces |
| S4 | B1 | 100 | 5 | liftgate | 5 March |

## 1. Prices

**S1 with A1.** Billable weight is the larger of 480 and 20 x 10 = 200, so 480 lb.
At its own break: 4.80 x 40 = 192. Declared as 500 lb: 5 x 30 = 150, cheaper. As
1000 lb: 10 x 24 = 240. Linehaul 150, fuel 10 % = 15, total **165.00**.

**S2 with A1.** 200 lb but 60 x 10 = 600 lb billable. 6 x 30 = 180, fuel 18, total
**198.00**.

**S4 with A1.** 1.00 x 40 = 40 is under the minimum of 65. Fuel is taken on 65:
6.50. Liftgate 50. Total **121.50**.

All of them, each carrier pricing every shipment:

| shipment | A1 | B1 |
|---|---|---|
| S1 | 165.00 | 5 x 32 = 160, + 32 = 192.00 |
| S2 | 198.00 | 6 x 32 = 192, + 38.40 = 230.40 |
| S3 | 12 x 24 = 288, + 28.80 = 316.80 | 12 x 25 = 300, + 60 = 360.00 |
| S4 | 121.50 | minimum 70, + 14 + 40 = 124.00 |
| average | 801.30 / 4 = **200.325** | 906.40 / 4 = **226.60** |

**Fuel by the week.** The files give A1 a fixed 10 % fuel rate. Most carriers
instead publish a fuel table and bill by the diesel price of the ship week. Suppose
A1's table were 10 % at $3.00 a gallon plus 0.25 % for every full 5 cents above it,
and diesel was $3.870 in the week of 3 March. That is 87 cents above, 17 full steps,
so 10 + 17 x 0.25 = 14.25 %. S1 would then cost 150 + 14.25 % x 150 = 150 + 21.375,
rounded half up to **171.38** instead of 165.00. (Upload a `fuel_schedules.csv` and a
`diesel_prices.csv` to price this way; without them the fixed rate applies.)

## 2. On time, report date 31 December 2025

| | A1 | B1 | both |
|---|---|---|---|
| on time | 1 of 2 | 2 of 2 | 3 of 4 = 75 % |
| on time in full | 1 of 2 | 1 of 2 (S3 was short) | 2 of 4 = 50 % |
| kept its quoted transit | 1 of 2 | 2 of 2 | |

S2 was 4 calendar days late (6 to 10 March), or 2 working days. B1 quoted two
working days, 5 March, and kept that.

If the receiver takes nothing early (window of 0 days), S3 and S4 also miss.

## 3. Late rates

Two shipments say little, so each step mixes the record with a wider one, as if 10
more shipments had been seen at the wider rate.

- All carriers: 1 late of 4 = 25 %.
- A1 everywhere: (1 + 10 x 0.25) / (2 + 10) = 29.17 %.
- A1 on this lane: (1 + 10 x 0.2917) / 12 = **32.64 %**.
- B1 everywhere: (0 + 2.5) / 12 = 20.83 %. On this lane: 2.0833 / 12 = **17.36 %**.

## 4. Which carrier

With 150 for a late delivery:

- A1: 200.325 + 0.3264 x 150 = 200.325 + 48.96 = **249.28**
- B1: 226.60 + 0.1736 x 150 = 226.60 + 26.04 = **252.64**

A1 wins by 3.36. B1 costs 26.275 more freight and is late 15.28 points less often,
so it wins once a late delivery costs more than 26.275 / 0.1528 = **171.98**.

**Could the gap be chance?** On the lane A1 was late 1 of 2 times and B1 0 of 2.
There was one late shipment among four. If both carriers were equally punctual it
would be A1's with chance 2 in 4 and B1's with chance 2 in 4; both shares are as
likely as the one seen, so the chance of a gap at least this large is **100 %**
(Fisher's exact test). Four shipments cannot tell the two apart, which is why the late
rates above lean so much on the wider records.

## 5. Invoices

- I1, I3 and I4 agree with the tariff.
- I2 bills 264.00 for S2. The tariff gives 198.00, so it is 66.00 too high. The
  first break gives 6 x 40 = 240, + 24 fuel = 264: the weight break was forgotten.
- I5 bills S3 a second time: 360.00 is not owed.

I2 also lists its charges (`invoice_lines.csv`): linehaul 240.00 and fuel 24.00.
The tariff gives 180.00 and 18.00, so the bill itself shows where the 66.00 comes
from: linehaul 60.00 too high and fuel 6.00 too high, because fuel is 10 % of a
linehaul that was already wrong. Without lines the program has to guess the cause by
replaying known mistakes, as above.

**Deadlines.** With a filing window of 180 days after delivery, I5 (S3 delivered 5
March) had to be claimed by 1 September and I2 (S2 delivered 10 March) by 6
September. On the report date, 31 December, both are 121 and 116 days too late and
the 426.00 is lost. Had the audit run on 1 September, B1 would have been sent a claim
for 360.00 and A1 one for 66.00.

## 6. Stops

Three stops at (0, 10), (10, 10) and (10, 0) km from a terminal at (0, 0). Driving
out and back to each takes 20 + 28.28 + 20 = 68.28 km. Joining N and NE saves
10 + 14.14 - 10 = 14.14 km, and joining NE and E saves the same. The route
terminal, N, NE, E, terminal is **40 km**; at 45 km/h that is 53.3 minutes, plus
3 x 15 at the stops = 98.3 minutes.

## 7. Awarding lanes when carriers are short of trucks

The files above have one lane, so this step starts from risk costs as the Lanes page
would give them for three lanes, one shipment a week each. Carriers A and B can each
take one shipment a week; C takes any number.

| lane | A | B | C |
|---|---|---|---|
| L1 | 30 | **10** | 50 |
| L2 | **30** | | 80 |
| L3 | **20** | 60 | |

**Lane by lane** gives L1 to B and L2 and L3 to A: 10 + 30 + 20 = 60. A would need
two trucks and has one, so this cannot be done.

**Regret.** For each lane, how much is lost if its cheapest carrier is gone: L1
30 - 10 = 20, L2 80 - 30 = 50, L3 60 - 20 = 40. L2 loses most and gets A. Now A is
full. L3 can only use B (regret without limit), so it gets B at 60. L1 is left with
C at 50. Total 30 + 60 + 50 = **140**.

**Cheapest.** L1 to B, L2 to C, L3 to A: 10 + 80 + 20 = **110**. Regret went wrong
because it gave A to L2 before seeing that L3 would then need B, which L1 needed more.

The min-cost flow gets there one cheapest step at a time. L1 to B (10), then L3 to A
(20). For L2, A is full, so a step may move freight already placed: give L2 A's place
(+30), move L3 to B (-20 + 60), and since B is full move L1 to C (-10 + 50). That
chain adds 110, against 80 for sending L2 straight to C. It takes C.

The 110 is 50 more than the lane-by-lane 60; that is the price of A's single truck.

**What one more truck is worth.** With two shipments a week for A: L1 to B, L2 and L3
to A, 60, so 50 saved. With two for B instead: L1 and L3 to B, L2 to A,
10 + 60 + 30 = 100, so 10 saved. Adding capacity at A is worth up to 50 a week; at B
only 10.

## 8. A discount offer instead of A1's own tariff

A1 offers another kind of contract: 70 % off a base tariff by freight class, but
never less than 60 for the linehaul (the absolute minimum). The base tariff, USD per
100 lb, with a minimum charge of 150:

| class | from 0 lb | from 500 lb | from 1000 lb |
|---|---|---|---|
| 65 | 100 | 80 | 60 |
| 70 | 110 | 85 | 65 |
| 250 | 320 | 240 | 180 |

The class comes from density, pounds per cubic foot:

| shipment | density | class | gross charge | after 70 % off | own tariff linehaul |
|---|---|---|---|---|---|
| S1 | 480 / 20 = 24 | 65 (22.5 to 30) | as 500 lb: 5 x 80 = 400 | **120.00** | 150.00 |
| S2 | 200 / 60 = 3.3 | 250 (2 to 4) | 2 x 320 = 640 | **192.00** | 180.00 |
| S3 | 1200 / 50 = 24 | 65 | 12 x 60 = 720 | **216.00** | 288.00 |
| S4 | 100 / 5 = 20 | 70 (15 to 22.5) | 1 x 110 = 110, raised to 150 | 45, raised to **60.00** | 65.00 |

The offer costs 588.00 against 683.00, so it saves 95.00 on these four. It is dearer
only for S2, the light, bulky one: A1's own tariff bills it as 600 lb at a low rate,
the class tariff as 200 lb at a very high one.

**Break-even discount.** At a discount d the offer costs
(1 - d) x (400 + 640 + 720) + 60, as long as S4 stays at the minimum (d of 60 % or
more). That equals 683 when 1 - d = 623 / 1760, so d = **64.60 %**. Rounded to whole
cents per shipment, 64.60 % gives 683.04, a little over, and the program reports the
next basis point, **64.61 %**. A1 offers 70 %, comfortably more.

Fuel would be the same percentage of the linehaul under both contracts, so it does not
change which one is cheaper.

## 9. When the first choice refuses loads

`tenders.csv` says A1 was offered four loads and took two; B1 was offered two and
took both. Blended as in step 3, as if 10 more tenders had been seen:

- All carriers: 4 of 6 = 66.67 %.
- A1 everywhere: (2 + 10 x 0.6667) / (4 + 10) = 61.90 %. On the lane:
  (2 + 10 x 0.6190) / 14 = **58.50 %**.
- B1 everywhere: (2 + 6.667) / 12 = 72.22 %. On the lane: (2 + 7.222) / 12 = **76.85 %**.

A refused tender costs 40 here, and a load nobody takes goes to the spot market at
30 % above the lowest risk cost: 249.28 x 1.3 = 324.07.

Ranked by risk cost, A1 is asked first. Counting refusals, each carrier costs its
risk cost plus 40 divided by its acceptance:

- A1: 249.28 + 40 / 0.5850 = **317.66**
- B1: 252.64 + 40 / 0.7685 = **304.69**, so B1 is asked first.

What a load costs on average, A1 first: A1 takes 58.50 % at 249.28 (145.84) and
refuses 41.50 % (16.60). B1 then takes 41.50 % x 76.85 % = 31.89 % at 252.64 (80.57)
and refuses 9.61 % (3.84). The last 9.61 % goes to spot (31.13). Total **277.98**.

B1 first: 76.85 % at 252.64 (194.16), refusals 23.15 % (9.26), A1 takes 23.15 % x
58.50 % = 13.54 % (33.76), refusals 9.61 % (3.84), spot 9.61 % (31.13). Total
**272.15**, 5.83 a load less. The share that ends on the spot market is the same
either way, because it is the chance that both refuse.
