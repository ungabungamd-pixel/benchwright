# Benchwright: describe a hardware project, get a build you can check

Benchwright is an open-source hardware project builder that runs on your own computer through AMD Lemonade. You describe the thing you want built in one sentence, such as "a drone with a claw that picks up litter up to 200 g, with GPS, for 15 minutes, under 500 dollars" or "a kitchen scale that weighs up to 5 kg with 1 g resolution". It hands back what you need to build it: 3D-printable CAD parts, the wiring, the firmware or flight controller settings, a parts list where every part is a real listing from a shop, a project report, a design review and a step-by-step build book. Every run ends with one organized zip: write-up, bill of materials, build book, 3D files, firmware and every calculation.

**Why you can trust it.** Small local models plan well and do arithmetic badly, so no model decides a number that can be checked. Every calculated value comes from engcalc: 862 engineering calculators and 126 reference tables, each with its formula and source. Each model gets one narrow job, such as reading the request or naming the sub-assemblies, and a gate of rules checks its answer. A passing answer is used. A failing one is logged and the rule result takes its place. A trace records every call, answer and check.

**Every part is real.** There is no parts catalog. Every bought part is looked up live, at design time, in Shop's catalog across Shopify stores and on Amazon: a specific in-stock listing whose own words state every value it was bought for. The parts must fit each other (plugs, mount patterns, voltages, protocols), every actuator is sized with stated margins, and an electrical rule check covers supply ranges, rail current, logic levels, switching stages, I2C addresses and lithium protection. A part no listing proves is named as such, never guessed.

**Verified like code.** Every sub-assembly and the whole design go through the same stages (requirements, sizing, parts, fit, electrical, mechanical, firmware, record), each a gate that passes, warns or fails. `benchwright verify` gates a repository's CI on them, rebuilding each design from its recording.

**Built on Lemonade.** One Lemonade server runs every model, loaded per role. Nine machine profiles run from an 8 GB graphics card to a Ryzen AI Max+ 395 with 128 GB, with ROCm, Vulkan and NPU paths. The tools also run as an MCP server for any coding agent.

**What it has done.** Seven unlike requests, from a slingshot and a bike hook to a 3D scanner, a weather station, a camera slider, a kitchen scale and the litter-picking drone, ran live with Qwen3.5-4B through Lemonade on one desktop, every part bought from a live listing. Every one met every stated requirement and verifies; the drone came out at $373.90 against the $500 asked, with 15.5 minutes of flight. When a requirement can't be met, it builds the closest design and says which requirement failed and by how much.

**How you check it.** Every package lists each part's listing and the words that prove each value, each calculation with its formula, each check it passed, and a design review with what is left to check by hand.

**Who it's for:** makers, students and engineers who want a first design they can verify, on their own machine. Apache-2.0.
