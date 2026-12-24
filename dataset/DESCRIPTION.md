Aircraft broadcast the position their GPS gives them. When that signal is faked, several unrelated aircraft suddenly report the same wrong place. This dataset records where that happened in and around Indian airspace from 1 November 2023 to {end}, worked out from {points} billion open ADS-B position reports.

See it on a map: [Spoofed Skies](https://halcyonvector.github.io/Spoofed-Skies/). Method and code: [GitHub](https://github.com/HalcyonVector/Spoofed-Skies).

## What is inside

| File | One row is |
|---|---|
| `false_positions.csv` | A false position on one day, shared by at least three aircraft |
| `sites.csv` | A place where they occurred, with a coverage-adjusted rate |
| `entries.parquet` | One aircraft being shown at a false position |
| `events.csv` | A jamming, spoofing or mixed event |
| `daily_summary.csv` | A day, with counts and the status of four regions |
| `border_trend_test.csv` | A western border day, searched again at equal traffic |
| `jamming_cells.parquet` | GPS quality in a grid cell for one hour |
| `coverage.parquet` | How well a grid cell was observed on one day |
| `scenes.csv` | One of the 60 days with labelled tracks |
| `labelled_tracks.parquet` | One position report, marked true or false |

Every column is explained in `DATA_DICTIONARY.md`.

## Read this before using it

- **Check coverage before comparing days.** Receivers are run by volunteers and come and go. A day with no false position may simply be a day nobody was listening. Use the status columns in `daily_summary.csv`, or `coverage.parquet`.
- **The labels come from rules, not from confirmed reports.** A position is marked false when the aircraft was near a shared false position and moving too slowly to be real. A model trained on ground speed alone will look excellent because it relearns that rule. To learn something new, leave out `ground_speed_kt`, or test on whether a model finds cases the rules missed.
- **Some false positions are unlabelled.** Cases with fewer than three aircraft, and slow gradual drifts, are mostly missed.
- **Split by scene or date, never by row.** Neighbouring reports are nearly identical.
- **A false position is where aircraft appeared to be, not where a transmitter is.** The data does not show who is responsible.

## Updates

A new version comes out each month with the days up to the end of the month before. Rows and ids that are already published stay the same. The 60 labelled days, and the equal-traffic test in `border_trend_test.csv`, are fixed so that results can be compared between versions.

## Ideas

- How often does an aircraft report good GPS quality while its position is false?
- Can the false position be detected without using speed, from altitude differences or track shape?
- Do the same places switch on at the same hours?

## Privacy

Aircraft addresses, registrations, types and callsigns are removed. `aircraft_id` is a random number that changes every day or scene and is not comparable between files. Please do not try to identify individual flights.

## Source and licence

Flight data: [adsb.lol](https://www.adsb.lol/) globe history, under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). This dataset is a derived database and is shared under the same licence, so credit adsb.lol and share adapted databases alike. Airspace codes come from the [VATSpy Data Project](https://github.com/vatsimnetwork/vatspy-data-project) (CC BY-SA 4.0).

Not for navigation, flight planning or any safety decision.
