# Reference data

`firs.geojson` holds flight information region (FIR) boundaries taken from the
[VATSpy Data Project](https://github.com/vatsimnetwork/vatspy-data-project),
licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
It is a subset (whole FIRs in and around the study area, coordinates rounded to
4 decimals) built by `ingest/build_firs.py`, and is shared under the same licence.
The rest of this repository is MIT licensed.

These boundaries are community-maintained and follow the published AIPs closely
but not exactly. Edges are good to a few kilometres, which is enough to say which
FIR a spoofing site lies in, not to settle a site sitting on the line.
