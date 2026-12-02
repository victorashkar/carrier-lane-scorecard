# Roadmap

What someone who buys freight for a shipper would still need, in the order it
matters. Finished items move to the bottom.

## Next

1. Fuel surcharge from a weekly diesel price table instead of one percentage.
2. Freight classes from density, negotiated discounts, and an absolute minimum charge;
   compared with the flat per-cwt tariff used now.
3. Recent shipments should count more in late rates. Test it on generated data with a
   carrier that gets worse half way through the year.
4. Upload of a new file adds to the old one instead of replacing it, so that a month
   can be added to a year.
5. Line items on invoices (linehaul, fuel, fees) and a claim file per carrier with a
   filing deadline.
6. A test of whether two carriers really differ in late rate, shown next to the ranking.
7. Tender acceptance: a first choice that refuses loads is not a first choice.
8. Delivery time windows, and moving stops between routes after the savings step.
9. Downloads for the Months and Transit tables; a page with the benchmark results.

## Known weak points

- The award counts shipments, not weight, and capacity is one number per week with no
  season; a carrier's capacity on one lane is not limited separately.

- The audit replays causes one at a time; two mistakes on one bill stay unexplained.
- Naming causes made the audit about four times slower (0.08 to 0.36 s for 11,906 invoices).
- The control chart assumes independent shipments; a storm breaks that.
- The generator has no trend, season or capacity, so the months it makes are calm and
  the control chart rarely has anything to find in the sample.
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
