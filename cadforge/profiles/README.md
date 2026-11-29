# cadforge/profiles/

`fdm_default.yaml` (CAD_RULES §2, 0.4 mm nozzle) with a `conf` and `src` entry per value. `build_volume` (placeholder)
and `gap_per_side.press` are U, so FDM-BED-01 and press-fit FIT-FDM-01 can only WARN until the owner calibrates.

`printers/<printer>-<filament>.yaml` is written from the coupon print (`cadforge coupon`). `load_profile(printer,
filament)` merges it over the default; its values count as calibrated (conf V, src `coupon`) unless the file states
its own `conf`/`src`. Unknown keys are refused (a typo is an error). `id` is `<name>@v<version>`; a project pins the
profile it was built with in `rules.lock` (`cadforge.rules.rules_lock(rules, profile=...)`), and reports carry
`profile_label(p)` = `'<id> calibrated' | '<id> default'`.
