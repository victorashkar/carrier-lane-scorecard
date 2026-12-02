# Roadmap

What someone who buys freight for a shipper would still need, in the order it
matters. Finished items move to the bottom.

## Next

1. Moving stops between routes after the savings step, and more than one window a stop.
2. Award by weight or truckloads instead of shipments, with capacity per lane.
3. A page with the benchmark results.
4. Use an accepted discount offer as the carrier's tariff in ranking, award and audit,
   and give the base tariff dates.
5. Acceptance that changes with the season and with the volume a carrier is given, and
   the award and the routing guide worked out together.

## Known weak points

- The award counts shipments, not weight, and capacity is one number per week with no
  season; a carrier's capacity on one lane is not limited separately.
- A bill with only a total is explained by replaying one mistake at a time; two
  mistakes on such a bill stay unexplained. Bills with lines do not have this problem.
- Claims count the filing window from delivery; there is no invoice date.
- The award ignores refusals, and the routing guide ignores capacity.
- The control chart assumes independent shipments; a storm breaks that. It finds only
  about a third of rises from 20 % to 30 % late within six months.
- Apart from one carrier that gets worse in July, the generator has no trend or season,
  so the control chart has little to find in the sample.
- The half-life of 91 days is a judgement; the benchmark tried only that one.
- Price index and late rates use only carriers with tariffs on a lane.
- Freight class is taken from density only; commodities with their own class are not
  known. Offers are compared but never used to price, rank or audit.

## Done

- Weight-break pricing, tariffs by date, lane ranking on one shared basket
- On-time and OTIF with a Wilson range; late rates blended with carrier history
- Invoice audit, delivery stops, command line, benchmark against known truth
- Web pages for every command, with uploads, charts, CSV export and input messages
- Quote steps, lane explanations and break-even late cost
- Delivery window, lost shipments, quoted transit against promise, control chart
- Late cost per day; a cautious late rate, benchmarked and found worse
- Likely billing error, claims per carrier, weighted scorecard
- Worked example with tests; plain explanation of every part
- Award of all lanes within carrier capacity: lane by lane, regret rule and min-cost
  flow, a share kept for a second carrier, and the value of one more truck
- Fuel surcharge from each carrier's fuel table and the weekly diesel price, with the
  fixed rate kept for contracts that fix it
- Recent late rate (half-life 91 days), tested on a carrier that gets worse in July
- Fisher's exact test of whether the first and another carrier really differ
- Uploads that add rows to the loaded files; CSV downloads for Months and Transit
- Shift rules on the control chart (2 of 3 beyond two errors, 4 of 5 beyond one)
- Freight class from density, discount offers off a base tariff with an absolute
  minimum and FAK, compared with the carrier's own tariff by class, with the
  break-even discount
- Tender acceptance per carrier and lane; routing guides ordered by risk cost plus
  refusal cost over acceptance, proved cheapest and benchmarked
- Delivery windows in the stop planner, with arrival times and what ignoring them breaks
- Invoice lines checked against the tariff's linehaul, fuel and fees; claims per
  carrier with a filing deadline and a claim file
