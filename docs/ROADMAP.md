# Roadmap

What someone who buys freight for a shipper would still need, in the order it
matters. Finished items move to the bottom.

## Next

1. A web page for every command, so a user never has to open a terminal after
   starting it: load data, KPIs, lanes, audit, stops. Wrong input gets a message.
2. A quote page that prices one shipment with each carrier and shows every step.
3. Loading that survives real spreadsheets: Excel's byte order mark, a missing
   file, and a failed upload that must not destroy the data already loaded.
4. On-time rules that differ by customer: a delivery window with an early limit,
   because many receivers refuse or fine early freight as well as late freight.
5. A late cost that can grow with each day late, next to the flat amount, and a
   statement of when each is right.
6. How firm a lane's choice is: the late cost at which the first choice changes.
7. A cautious ranking for carriers with short histories, compared with the
   blended one in the benchmark.
8. A carrier scorecard with weights the user can change.
9. A control chart per carrier, to tell a bad month from ordinary variation.
10. The likely cause of each wrong invoice, so that a claim can be written.
11. A worked example that a reader can check by hand, and a plain explanation of
    every part.

## Later

12. Fuel surcharge from a weekly diesel price table instead of one percentage.
13. Freight classes from density, discounts, and an absolute minimum charge.
14. Awarding many lanes at once under carrier capacity limits and a minimum
    share for a second carrier.
15. Line items on invoices (linehaul, fuel, fees) with a claim file per carrier.
16. Delivery time windows and moving stops between routes.
17. Tender acceptance: a first choice that refuses loads is not a first choice.
18. Trend and season in late rates; older shipments should count less.

## Done

- Weight-break pricing, tariffs by date, lane ranking on one shared basket
- On-time and OTIF with a Wilson range; late rates blended with carrier history
- Invoice audit, delivery stops, command line, benchmark against known truth
