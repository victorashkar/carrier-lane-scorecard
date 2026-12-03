# Data

## What is real and what is synthetic

| data | origin |
|---|---|
| weekly diesel price (`diesel_prices.csv`), when you choose EIA prices | **real**: U.S. Energy Information Administration |
| weekly diesel price in the default sample | synthetic |
| carriers, tariffs, fuel tables, base tariff, discount offers, fees | synthetic |
| shipments, delivery dates, tenders, capacity, invoices, invoice lines, planted errors | synthetic |
| holidays, delivery stops | made up in `lanescore/generate.py` for the sample |

No real shipper, carrier, shipment or bill is in this project. Using real diesel
prices does not make any result describe a real company.

## Real source: weekly U.S. on-highway diesel price

- **Series:** Weekly U.S. No 2 Diesel Retail Prices, dollars per gallon
  (`EMD_EPD2D_PTE_NUS_DPG`)
- **Source URL:** <https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=EMD_EPD2D_PTE_NUS_DPG&f=W>
- **Licence:** U.S. government publications are in the public domain. EIA asks for an
  acknowledgment with the publication date:
  <https://www.eia.gov/about/copyrights_reuse.php>
- **Acknowledgment:** Source: U.S. Energy Information Administration (Dec 2026)
- **Retrieved:** 2026-12-03 (page release date 2026-12-01)
- **Cached extract:** `lanescore/real/eia_diesel_weekly.csv`, the 53 Mondays from
  2024-12-30 to 2025-12-29, prices from $3.451 to $3.868. Values are as published;
  only the layout is changed, into the columns of `diesel_prices.csv`.

## Fetch it again

```
python3 scripts/fetch_diesel.py                      # rewrite the cached extract
python3 scripts/fetch_diesel.py --from 2026-01-05 --to 2026-11-30 --out diesel_prices.csv
```

The script needs no key or account. It reads the HTML table on the page above, and
stops with a message if it finds no prices there. EIA can revise published figures;
if a refresh changes the extract, update the retrieval date and the figures here.
The tests never use the network.
