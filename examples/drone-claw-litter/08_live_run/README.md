# How this example was made

Request: *a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars*

- **Path:** the one design path, rules only (no model): the request's words call for the lift, navigation and grip
  functions; the rules add a radio control link, a flight controller and a flight battery.
- **Parts:** every bought part was read live on 2026-12-01 from Shop's catalog (Shopify stores) and Amazon. The
  lift block designed 5, 7, 10 and 13 inch propellers on 4S and 6S, and kept the cheapest option that passed every
  check: 10 inch propellers on 4S.
- **Record:** `lookups.jsonl.gz` holds every search and product page the run read, `events.jsonl` every stage,
  calculation and pick.
- **Replay:** `benchwright design "<request>" --replay 08_live_run/cassette.jsonl` gives the same design with no
  network and no model, from the recorded reads.
