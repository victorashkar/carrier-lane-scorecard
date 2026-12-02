# Roadmap

What someone who buys freight for a shipper would still need, in the order it
matters. Finished items move to the bottom.

## Next

1. Freight classes from density, negotiated discounts, and an absolute minimum charge;
   compared with the flat per-cwt tariff used now.
2. Line items on invoices (linehaul, fuel, fees) and a claim file per carrier with a
   filing deadline.
3. Tender acceptance: a first choice that refuses loads is not a first choice.
4. Delivery time windows, and moving stops between routes after the savings step.
5. The control chart's run rule needs eight months; a rule for a shift in the last few
   months (or the recent late rate shown on the Months page) would catch a change like
   C2's sooner.
6. Award by weight or truckloads instead of shipments, with capacity per lane.
7. A page with the benchmark results.

## Known weak points

- The award counts shipments, not weight, and capacity is one number per week with no
  season; a carrier's capacity on one lane is not limited separately.
- The audit replays causes one at a time; two mistakes on one bill stay unexplained.
- Naming causes made the audit about four times slower (0.40 s for 11,914 invoices).
- The control chart assumes independent shipments; a storm breaks that.
- Apart from one carrier that gets worse in July, the generator has no trend or season,
  so the control chart has little to find in the sample.
- The half-life of 91 days is a judgement; the benchmark tried only that one.
- Price index and late rates use only carriers with tariffs on a lane.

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
