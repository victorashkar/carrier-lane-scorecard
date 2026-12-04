# Changelog

## Unreleased

- The sample can bill fuel at real 2025 U.S. weekly diesel prices from EIA: a checkbox on the Data page or `generate --diesel eia`. `scripts/fetch_diesel.py` downloads the prices; see docs/DATA.md. The rest of the sample stays synthetic.
- New `results` command and a Results section in the README: on the sample with real EIA diesel prices, the late cost moves the pick away from the cheapest carrier on 8 of 40 lanes, fuel is 14.6 % of the bill, and the lowest or highest real diesel week changes the pick on one lane each.
- The README now opens with the problem the tool solves, shows four screenshots of the web pages (taken with headless Chrome by `scripts/screenshots.py` from the default sample), and its architecture diagram includes the EIA diesel prices and the `results` command.
