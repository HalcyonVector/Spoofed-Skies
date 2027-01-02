# Spoofed Skies: Where GPS Lies to Aircraft Around India

Aircraft broadcast the position their GPS gives them. When that signal is faked, several unrelated aircraft suddenly report the same wrong place. This project asks three questions of open flight-tracking data: where around India does that happen, how often, and is it really getting more common or are we just seeing more aircraft? It reduces 1,135 days of the adsb.lol archive (1 November 2023 to 10 December 2026) to 1.16 billion position reports, searches them for flying that cannot happen, and separates quiet days from days when nobody was listening.

Built with Python, DuckDB, pandas and scikit-learn on open ADS-B data from adsb.lol, with a hand-written HTML, SVG and canvas atlas to explore the results.

> **What it's for:** see where aircraft around India were shown in false positions, follow any of those places day by day, and check how far the evidence supports the claim that spoofing has increased.

**Live atlas:** [halcyonvector.github.io/Spoofed-Skies](https://halcyonvector.github.io/Spoofed-Skies/)

**Dataset:** [India GNSS Spoofing and Jamming from ADS-B on Kaggle](https://www.kaggle.com/datasets/halcyonvector/india-gnss-spoofing-ads-b), with a [starter notebook](https://www.kaggle.com/code/halcyonvector/getting-started-false-gps-positions-around-india). It is extended monthly, so it runs past the study period described here.

![The opening replay of 12 December 2026: real tracks over Punjab in purple, magenta lines joining aircraft to one false point west of Ludhiana, and the small ring they all appeared to fly enlarged on the right](docs/screenshots/replay.png)

![Map of 95 recurring false positions over three years of real air traffic, with the daily history of the place 20 km north of Gurdaspur](docs/screenshots/atlas-map.png)

---

## Disclaimer

**Spoofed Skies is an independent study, not an official record, and must not be used for navigation, flight planning or any safety decision.** A false position marks where aircraft appeared to be, not where a transmitter is. The data does not show who is responsible, and this project does not name or guess at anyone. No aircraft is identified on the atlas.

---

## Findings

- **On the western border, false positions went from some days to nearly all of them.** Between Jammu and Sri Ganganagar, 48% of well-covered days between December 2023 and February 2024 had at least one, against 94% of well-covered days from March 2025 on. The year in between had too little coverage to judge.
- **Better receivers do not explain it.** Each day was cut down to the traffic of a real early day and searched again. At equal traffic the share still rises from **40% to 93%** (95% interval for the rise: 41 to 65 points). Matching traffic by area, height and hour as well is so strict that it hides most detections, and the share still rises from 2% to 45% (37 to 48 points). Comparing only December to March gives the same conclusion, so it is not a seasonal effect.
- **On 12 December 2026, 42 aircraft were shown at one new spot in Punjab.** For a little over two hours they appeared to circle at about 49 knots, within roughly 200 metres of a point 22 km west of Ludhiana and 100 km inside Indian airspace. No false position had been found there on any earlier day. No outside report has confirmed it so far.
- **On 2 November 2025, 62 aircraft were shown flying the same tiny circuits near Delhi.** The false paths form two racetracks and a triangle a few kilometres across, flown at about 97 knots by airliners whose reported altitude ran up to 41,000 ft. False positions appeared around Delhi and Meerut on 9 days in three years, 7 of them between late October and mid-November 2025.
- **The same places come back.** 95 false positions were seen on two or more days. On the western border, the one 20 km north of Gurdaspur was active on 45% of the days its airspace was well covered, and the one 19 km north-west of Jammu on 38%. A new one 25 km south of Jammu has been active on 55 days since 8 October 2026.
- **Most of these aircraft said their GPS was fine.** Of 36,645 aircraft sightings at false positions, 56% (95% interval 55% to 57%) reported a good quality score (NIC 7 or more) in at least half of their reports from there: 66% on the western border and 82% near Delhi, though Delhi rests on 185 sightings. Leaving out the first two minutes, in case an old score was carried over, gives 58%. An interference map built only on that score, from the same data, would have shown nothing within 100 km of 15% of the false positions that had enough traffic to judge.
- **No sign of slow, shared drifts.** A model trained to spot positions being pulled away gradually was run over every day. It flagged 157 steady drifts by single aircraft. Outside three days of known bad data, only two of them were close enough in time, place and direction to be related, and 84% came from aircraft already reporting poor GPS. The spoofing seen here moves aircraft in one jump.
- **Myanmar has false positions almost daily.** They were found on 747 days, but receivers are too sparse around most of these places to turn that into a rate.
- **Overall:** 3,158 false positions, each place counted once a day, on 777 of 1,135 days. 170 were inside Indian airspace, 1,171 within 10 km of its boundary and 1,817 outside. The detectors also logged 10,400 jamming, 1,860 spoofing and 1,298 mixed events.

Problems found in the data, and what changed:

- **A missing day can look like a clean day.** Receivers covered almost none of the western border from late February 2024 to early March 2025. Every rate is therefore taken over days when that airspace was being observed normally, and the rest is shown as unknown.
- **The first spoofing rule missed most victims at Delhi.** It looked for sudden jumps, but many aircraft reappeared at the false point after minutes of silence. Two more signs, holding still and flying too slowly for a jet at that height, found 22 aircraft on 5 November 2025, up from 9 in the first pass.
- **Ordinary flying can imitate spoofing.** Taxiing aircraft whose transponders said "airborne" and slow final approaches into a headwind formed false clusters at Bengaluru, Pune, Hyderabad and Delhi. Heights and speeds near airports now have to rule those out, and four remaining clusters caused by one bad previous position were removed.
- **"Quiet" days were not all clean.** Some held one or two spoofed aircraft, too few to count as a false position. Training the drift model on them taught it that spoofing was normal, and it found only 21% of the affected aircraft in 40 real cases. With those aircraft removed from training it found 83%.
- **A drop in mid-2026 could not be confirmed.** Fewer false positions turned up in August and September 2026, but receivers covered too little of the border for the traffic-matched test to say anything.

---

## Features

### Opening Replay

- The page opens on the newest day with at least eight aircraft at one false position in India or at its boundary, rebuilt from real tracks and refreshed by the nightly run. The evening of 2 November 2025 over Delhi is one click away. Pink lines show aircraft being moved to the false point, and a magnified view collects the paths they appeared to fly.
- Play, pause or drag through the evening. The strip above the slider shows how many aircraft were at the false point at each moment.

### Western Border

- A calendar with one block for every day since November 2023: false position found, well covered with none found, too little coverage, or no data.
- The equal-traffic test as a before and after chart, with intervals on hover and a table.

### GPS Quality

- How often aircraft reported good GPS while shown at a false position, by region, with intervals on hover and a table.

### Article

- [The circuits that were not there](https://halcyonvector.github.io/Spoofed-Skies/story.html): the main results in plain words, with four figures.

### Map

- 95 recurring false positions over a backdrop made only from real flights, so the bare areas show where receivers heard little or nothing.
- Views for the western border, Delhi and Myanmar, with zoom, drag and a month-by-month slider that plays.
- Select a place for its active days, coverage-adjusted rate and day-by-day history.

### Other Regions, Events and Places

- Daily timelines for Delhi and Meerut, Hyderabad and Myanmar.
- Monthly jamming, mixed and spoofing counts, with a table.
- A sortable table of every recurring false position.

### Accessibility

- Controls work from the keyboard, the charts have text labels, the replay stays still when the system asks for reduced motion, and the layout works at phone width.

---

## Data Source

| Source | Type | API Key? | What It Provides |
|--------|------|----------|------------------|
| [adsb.lol globe history](https://github.com/adsblol/globe_history_2026) | Daily tar archives on GitHub releases | No | Aircraft broadcasts worldwide: position, altitude, speed and the aircraft's own measures of GPS quality. ODbL 1.0 |
| [VATSpy Data Project](https://github.com/vatsimnetwork/vatspy-data-project) | Bundled GeoJSON | No | Airspace (FIR) boundaries, used to say which side of India's boundary a position lies on. CC BY-SA 4.0 |
| [Natural Earth](https://github.com/nvkelso/natural-earth-vector) | GeoJSON | No | Coastline for the map. Public domain |

How the data is cleaned and joined:

1. **Filter.** Each day's archive, about 3 GB, is read as a stream and cut to India plus a 3 degree margin, so a jump that lands just outside the study area is kept.
2. **Fill.** GPS quality values arrive less often than positions, so the last reported value is carried forward within each aircraft's track.
3. **Keep GPS positions only.** Positions worked out by ground stations do not depend on the aircraft's GPS, so the spoofing detectors leave them out.
4. **Join.** Each false position is matched to its airspace region and to the coverage of the area its aircraft came from.

The filtered days are stored as Parquet files in this repository's [monthly data releases](https://github.com/HalcyonVector/Spoofed-Skies/releases). The archive has no usable release for 6 May 2026 and almost no data for 5 May 2026.

---

## Tech Stack

| Layer | Technology | Details |
|-------|-----------|---------|
| **Ingest** | Python, requests, orjson | Streams split tar archives without writing them to disk, and resumes dropped connections |
| **Storage** | Parquet, DuckDB | One file per day, queried in place |
| **Detection** | pandas, NumPy, scikit-learn | Physics rules, DBSCAN clustering, and gradient boosting for the drift model |
| **Study** | NumPy | Traffic matching and bootstrap intervals over days |
| **Atlas** | HTML, CSS, JavaScript | Canvas for the replay, SVG for the map and charts, no libraries |
| **Automation** | GitHub Actions | Backfill, nightly ingest, tests and the GitHub Pages deploy |
| **Testing** | pytest | Parser, detectors, coverage, study and atlas checks |

---

## Prerequisites

- **Python 3.12**: [download here](https://www.python.org/downloads/)
- About 400 MB of disk space for the two-week example below, or 21 GB for every day

No API keys or database are needed.

---

## Quick Start

To open the atlas, which ships with its data:

```bash
git clone https://github.com/HalcyonVector/Spoofed-Skies.git
cd Spoofed-Skies
python -m http.server 8123 --directory site
```

Open `http://localhost:8123`.

### Run the Detectors

This fetches the first half of November 2025, the period of the Delhi event, and searches it:

```bash
pip install -r requirements.txt
python -m ingest.fetch_store 2025-11-01 2025-11-15 --repo HalcyonVector/Spoofed-Skies
python -m detect.run 2025-11-01 --end 2025-11-15
```

Results are written to `data/derived/`. To process a day from the original archive instead, run `python -m ingest.process_day 2025-11-05 --out data`.

### Use the Results as a Dataset

`dataset/build.py` turns the results into ten documented tables, including 60 days of tracks with every position marked true or false. Aircraft are given random numbers that change daily. [starter.ipynb](dataset/starter.ipynb) shows how to use them. Building needs the tables from the next section:

```bash
python -m dataset.build                    # data/kaggle/
```

### Rebuild the Atlas

This needs every day in `data/`, plus Natural Earth's [ne_50m_coastline.geojson](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_50m_coastline.geojson) in `data/ref/`. List the days you have in a text file, one date per line:

```bash
python -m detect.batch --list days.txt     # detectors over every day
python -m detect.coverage                  # which areas were observed on which days
python -m studies.border_trend             # the equal-traffic test
python -m dataset.build                    # labelled days, needed by the next two
python -m models.scan                      # the drift model over every day
python -m studies.drift_search             # looks for slow drifts in the alarms
python -m studies.false_confidence         # GPS quality at false positions
python -m atlas.build                      # site/data.json
python -m atlas.replay                     # site/replay.json (Delhi) and site/traffic.webp
python -m atlas.replay latest 2026-12-12   # the largest case of one day
```

### Extend the Dataset

The Kaggle dataset gets a new version each month, with the days up to the end of the month before. This builds it from the tables the nightly run keeps, checks that no published row or id has changed, and stops before publishing:

```bash
python -m dataset.monthly
```

---

## Project Structure

```
Spoofed-Skies/
├── README.md
├── LICENSE
├── requirements.txt
├── geo.py                      # Study area, airports and distance helpers
├── airspace.py                 # Which airspace region a position lies in
├── ingest/                     # Archive to Parquet
│   ├── download.py             # Streams a day's split archive
│   ├── process_day.py          # Filters one day to the study area
│   ├── plan_days.py            # Works out which days are still missing
│   ├── fetch_store.py          # Downloads processed days from the releases
│   ├── probe_format.py         # Checks a day's format from a small slice
│   ├── starter_days.py         # The sample of days used during development
│   └── build_firs.py           # Builds the airspace boundary file
├── detect/
│   ├── spoofing.py             # Jumps, holds and impossible slow flight
│   ├── phantom.py              # Clusters them into shared false positions
│   ├── jamming.py              # Areas where GPS quality collapsed
│   ├── coverage.py             # Observed, unknown or sparse, per area and day
│   ├── events.py               # Combines detections into one event table
│   ├── store.py                # Reads the Parquet store
│   ├── run.py                  # A range of days
│   └── batch.py                # Many days in parallel
├── models/
│   ├── drift.py                # Features and training for the drift model
│   ├── drift.joblib            # The trained model
│   ├── scan.py                 # Runs it over stored days
│   ├── shared.py               # Alarms shared by several aircraft
│   └── isoforest.py            # The first model, kept for comparison
├── eval/                       # Benchmarks, injected spoofing and known events
├── studies/
│   ├── border_trend.py         # Is the rise real, or better coverage?
│   ├── outside_checks.py       # Figures compared with outside reports
│   ├── false_confidence.py     # Good GPS scores at false positions
│   ├── drift_real.py           # The drift model on 40 real cases
│   ├── drift_search.py         # Are there slow drifts in the archive?
│   ├── starter_days.txt
│   └── summarise_starter.py
├── atlas/
│   ├── build.py                # Writes site/data.json
│   ├── update.py               # Adds new days each night
│   ├── story.py                # Draws the article's figures
│   └── replay.py               # Writes the replay and the traffic backdrop
├── dataset/
│   ├── build.py                # Writes the public dataset
│   ├── monthly.py              # Extends the published dataset by a month
│   ├── docs.py                 # Column descriptions and metadata
│   ├── cover.html              # Draws the cover image
│   ├── DESCRIPTION.md
│   └── starter.ipynb           # Four worked examples
├── reference/                  # Airspace boundaries and their licence notice
├── site/                       # The published atlas
├── docs/screenshots/
├── tests/
└── .github/workflows/          # backfill, nightly, tests, pages
```

---

## Architecture

```
  adsb.lol daily archive
            │  streamed, filtered to India
            ▼
  Parquet, one file per day ──► monthly GitHub releases
            │
      ┌─────┴──────────────────┐
      ▼                        ▼
  Detectors                Coverage model
  jump, hold, too slow     observed / unknown / sparse
  jamming                      │
      │                        │
      ▼                        │
  Clusters of 3+ aircraft      │
      │                        │
      └─────┬──────────────────┘
            ▼
  Equal-traffic study and site rates
            │
            ▼
  site/  ──► GitHub Pages
```

How a false position is found:

1. **Flag impossible flying.** An aircraft moves at least 5 km at more than 1,200 knots, stays within 1 km for a minute while airborne, or is a jet flying under 110 knots at altitude.
2. **Look for company.** Flagged positions are clustered with DBSCAN. One counts as a false position only when at least three different aircraft appear within about 2 km of each other in a six-hour window.
3. **Detect jamming separately.** An area is flagged when the share of aircraft reporting poor GPS quality passes a threshold, leaving out aircraft whose equipment is poor all day.
4. **Account for coverage.** The aircraft seen in each area are compared with what normally flies there. Site rates count only days when at least half the expected traffic was seen.

The nightly workflow looks for days the atlas does not have yet, ingests and searches each one, rebuilds the atlas data and the opening replay, and publishes both. The combined tables are kept in the `atlas-state` release between runs, and a missed night is caught up by the next one. New days are judged against the coverage reference built from the whole archive. The equal-traffic test, the GPS quality study, the Delhi replay and the article are fixed results up to 10 December 2026.

---

## Validation

```bash
python -m pytest -q tests     # 40 tests
python -m eval.drift_benchmark  # rules and models on injected spoofing
python -m studies.outside_checks  # figures compared with outside reports
```

**Known event.** The detectors recover the Delhi event of 5 November 2025 without being told where to look: 22 aircraft at 29.10 N, 77.60 E, less than 1 km from the point found by an earlier manual analysis.

**Injected spoofing.** Artificial spoofing is added to real flights from days without false positions. Days are split between training, setting the alarm level and testing, and the results are averaged over five splits with about 900 cases each. The models were set to allow one false alarm per 100 flight-hours.

| Share of cases caught | Rules | Isolation Forest | Drift model |
|---------|-------|------|------|
| Sudden move | 98% | 58% | 100% |
| Slow drift, reported speed unchanged | 61% | 9% | 91% |
| Slow drift, speed and heading faked to match | 64% | 0% | 30% |
| The same, with GPS altitude shifted too | 66% | 29% | 86% |

The rules are credited when the aircraft jumps back at the end of a drift, so they notice it late or by its ending. The drift model has to notice it while it is happening. False alarms on untouched flights were 1.1 per 100 flight-hours for the Isolation Forest and 0.7 for the drift model.

**Real spoofing.** The drift model never trained on a real case. On 40 real days it found 83% of the 1,052 affected aircraft. Over the whole archive, leaving out its training days, it found 67% of the aircraft the rules had found, 459 more at the same places, and four false positions on days the rules had missed, all at places already known. These four are not added to the published counts.

**Outside reports**, checked on 13 December 2026:

| Case | What others reported | What this data shows | Result |
|------|------|------|------|
| Delhi, November 2025 | [Seven days](https://visionias.in/current-affairs/upsc-daily-news-summary/article/2025-11-07/the-hindu/security/airlines-report-severe-gps-spoofing-over-delhi-for-7-days) of severe spoofing within [60 nautical miles](https://www.businesstoday.in/latest/economy/story/dgca-looking-into-gps-spoofing-over-delhi-amid-aviation-safety-concerns-500993-2025-11-06) | The share of aircraft there with a poor GPS score was 15% to 35% on the seven days from 30 October to 5 November, against about 4% on other days | Agrees |
| Myanmar, 1 March 2025 | [Stanford](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Lo_ION_ITM_2026_Observations_of_Spoofing.pdf): 37 aircraft at a spot on the southern coast, and other spots | Also 37 aircraft there, but three spots around Naypyidaw were missed | Agrees in part |
| Western border | Stanford: circles about 300 m wide at about 110 km/h. Government: [about 465 incidents](https://www.theweek.in/wire-updates/business/2025/03/20/del31-lsq-flights-gps-interference.html) from November 2023 to February 2025 | Two spots on 12 December 2026 were 306 m wide, at 108 and 109 km/h. Three spots Stanford found on 6 March 2025 were missed, as no receiver covered the area | Agrees in part |
| Delhi, January and February 2026 | [623 cases of GPS interference](https://indusbusinessjournal.com/2026/03/airlines-report-623-gps-spoofing-incidents-in-delhi-airspace-during-first-two-months-of-2026/) reported by airlines | 88 jamming events, but no shared false position. The airline count does not separate spoofing from jamming | Agrees in part |
| Hyderabad | [Named](https://www.dailypioneer.com/2025/india/govt-flags-nearly-2000-aircraft-gps-spoofing-incidents.html) by the government among affected airports, without dates | False positions on 21 days | General support |
| Ludhiana, 12 December 2026 | No report found one day later | 42 aircraft at one spot | Not confirmed |

Stanford also worked from aircraft broadcasts, so it is a separate analysis and not a separate kind of evidence. The seven-day figure comes from a summary of a report in The Hindu.

**Tests** cover archive parsing, each detector and the situations that used to fool it, airspace lookup, the coverage model, traffic matching, and that neither the replay nor the dataset contains aircraft identity.

---

## Honest Limitations

- **Coverage decides what can be seen.** Receivers are run by volunteers and come and go. Much of 2024 on the western border, and most of Myanmar, is unknown rather than quiet.
- **The early period is short.** The comparison rests on 58 well-covered days from 12 December 2023 to 19 February 2024, against 298 from 12 March 2025 on. When the change happened in between cannot be seen here. [OPSGROUP](https://ops.group/dashboard/wp-content/uploads/2024/09/GPS-Spoofing-Technical-Guide-WG2024-OG2.pdf) and [Stanford](https://web.stanford.edu/group/scpnt/gpslab/pubs/papers/Lo_ION_ITM_2026_Observations_of_Spoofing.pdf) both place the start of daily spoofing around May 2024.
- **A careful drift could still hide.** If speed and heading are faked to match the false track, the drift model catches about 30% of cases, unless GPS altitude shifts too.
- **The drift model was improved after seeing the 40 real cases**, so its 83% there is likely a little generous. The archive-wide 67% is the safer figure.
- **The benchmark is injected.** There is no public list of confirmed spoofing events for the region to score against.
- **Small events are left out.** A false position needs three aircraft, so spoofing that reached one or two is not counted.
- **Airspace boundaries are good to a few kilometres.** They come from a community project, so places within 10 km of India's boundary are labelled as on it, not on one side.
- **Event counts are raw.** Monthly totals are not corrected for coverage, so they cannot be read as a trend.
- **Nothing here shows danger to a flight.** The data holds positions, not what the crew saw or did.

---

## Suggested Future Features

- **Compare with ground-station positions**, which do not depend on the aircraft's GPS, where both exist.
- **Refit the coverage reference** as new receivers appear, so nightly days are judged against current traffic.
- **Group the false paths by shape and speed** to see which places share the same pattern.

---

## Author

**Sagnik**

GitHub: [@HalcyonVector](https://github.com/HalcyonVector)

---

## License

Code is under the MIT License. See [LICENSE](./LICENSE).

The flight data in the releases, and the results derived from it, come from [adsb.lol](https://www.adsb.lol/) and are available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The airspace boundaries in `reference/` are under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
