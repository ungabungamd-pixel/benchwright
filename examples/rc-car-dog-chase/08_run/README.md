# How this run was made

```
benchwright design "a small RC car toy, remote controlled or autonomous, made from commercially available parts, that dogs chase in fields; it has to be faster than a dog" --offline --evidence -o runs/rc-car
```

Offline: no model ran, so the rule fallbacks read the request (`ground/spec.py`) and every number came from engcalc.
A live run adds one model call that reads the request and one that
writes the concept note, and the rules still decide every field the request has no words for.

- `console.txt`: what the terminal showed
- `events.jsonl`: every event in order (stages, each engcalc calculation, each candidate, the pick)
- `evidence/`: the machine, wall time and peak RAM (`evidence/README.md`)

The output paths in these files were rewritten from the build machine's folder to `runs/rc-car`.
