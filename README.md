# Protocol2Study

[![CI](https://github.com/aniketkambli/protocol2study/actions/workflows/ci.yml/badge.svg)](https://github.com/aniketkambli/protocol2study/actions/workflows/ci.yml)

**Live demo:** https://protocol2study.aniketkambli.site (a read-only snapshot; run it locally for the full app)

Turns a clinical trial protocol PDF into a CTMS study setup that a person reviews before it is used:
the visit schedule, the procedures at each visit, the eligibility criteria and the study overview, each
item linked to the page it came from.

Setting up a study in a CTMS means retyping a 100–200 page protocol by hand. The Schedule of Activities
is the hardest part: a grid of visits and procedures that runs across several landscape pages, with
footnotes, windows and merged cells. Protocol2Study reads that grid from the page images, not just the
text layer, and puts everything it extracts in front of a reviewer with the evidence next to it.

![Tour: the schedule read from the protocol's table, criteria with their page and registry match, the visit calendar, accuracy](docs/demo.gif)

**In numbers** (details under [Accuracy](#accuracy)):

- 6 real Phase 3 and Phase 2/3 protocols (92 to 165 pages) from ClinicalTrials.gov, about $0.01 and 31 seconds each with Claude
  Haiku 5.5.
- Against the sponsor's own registry record: phase, sex and maximum age 100%, minimum age 83%,
  exclusion criteria found 81%.
- 273 quotes, each checked against the PDF text: 18 pointed at the wrong page and were moved; every
  quote now highlights on its page.
- Exports JSON, a schedule CSV, CDISC USDM v3.0 and an `.ics` visit calendar.

```mermaid
flowchart LR
    pdf["Protocol PDF<br/>about 100-200 pages"] --> find["Find synopsis, eligibility<br/>and schedule pages"]
    find --> text["Claude on text<br/>overview + criteria"]
    find --> img["Claude on page images<br/>Schedule of Activities grid"]
    text --> check["Rule checks<br/>+ quote page check"]
    img --> check
    check --> review["Reviewer UI<br/>value next to highlighted page"]
    reg[("ClinicalTrials.gov<br/>record")] --> cmp["Registry comparison"]
    check --> cmp
    review --> out["JSON, CSV, USDM v3.0,<br/>visit calendar"]
    text -. "every call traced" .-> lens["llm-lens"]
```

## What it does

![The Schedule of Activities review grid next to the source PDF](docs/schedule.jpg)

1. **Finds the sections.** Heuristics over the PDF text locate the synopsis, the eligibility section
   and the Schedule of Activities pages (headings, X-mark density, the exclusion list that follows the
   inclusion list), so only about 15 of 150 pages go to the model.
2. **Extracts three things in parallel**, each against a strict JSON schema:
   - the overview (title, sponsor, phase, arms, population, endpoints),
   - eligibility criteria as numbered rules with a category,
   - the Schedule of Activities from page images and text: visits with day and window, procedures, and
     the visit × procedure matrix with footnotes.
   Every item carries the page numbers and a short quote from the source.
3. **Checks the result with rules**: visit ids that are unknown or repeated, days out of order,
   overlapping windows, procedures with no visit, missing endpoints. Problems show up as items to check.
4. **Checks every quote against the PDF** (`p2s/locate.py`, no model calls). The model sometimes cites
   the page before the one a quote is on, usually when a criteria list runs onto the next page. Each
   quote is matched word by word on its cited page and the two pages either side, and moved to the page
   holding the longest run of its words. On the 6 sample protocols, 18 of 273 quotes were on a
   neighbouring page; all 273 now open on the right page with the passage highlighted. Amendment
   markers such as "[Revision 01]" are ignored when matching.
5. **Review UI**: accept, edit or flag each item, see the source page with the quote highlighted,
   save the review, and export:
   - **CDISC USDM JSON** (`p2s/usdm.py`): the study design in the Unified Study Definitions Model v3.0
     structure, with arms, epochs, encounters, activities, a schedule timeline timed from Day 1 with
     visit windows, the population, eligibility criteria, and endpoints. Coded values use CDISC
     controlled terminology (phase, arm type, blinding, criterion category, endpoint level, timing type)
     where the C-code was checked against the NCI EVS terminology files; elsewhere the label is kept and
     the code left empty.
   - the full extraction as JSON, or the schedule as CSV.
6. **Visit calendar**: pick a participant's Day 1 and get the date of every visit, its allowed window,
   the procedures due, a warning for visits on a weekend, and an `.ics` file for any calendar app.
7. **Registry check on every study page**: each key field (phase, arms, age, sex, primary endpoint)
   shows whether the ClinicalTrials.gov record agrees, a summary under the title says how many match and
   what to check, each criterion found in the registry is marked, and registry criteria missing from
   the extraction are listed. On the samples it catches real misses, such as two dose arms extracted as
   one. Plain code over the saved registry records (`registry_check` in `p2s/evaluate.py`).
8. **Accuracy check** against ClinicalTrials.gov: for the sample studies, the registry record is the
   reference for phase, arms, age limits, sex and the eligibility lists.

The model is a setting (`P2S_MODEL`, default `claude-opus-5-5`). Calls go through
[llm-lens](https://github.com/aniketkambli/llm-lens), so each extraction is a trace with its cost
and latency.

## Sample data

Six public protocols posted on ClinicalTrials.gov, from phase 2 to phase 3, across obesity,
dermatology, COPD, ophthalmology and paediatric migraine (`data/samples.csv`). `./fetch_data.sh`
downloads the PDFs and the registry records.

## Accuracy

Measured on the six sample protocols with Claude Haiku 5.5 at low effort (`P2S_MODEL=claude-haiku-5-5`,
`P2S_EFFORT=low`), about $0.01 and 31 seconds per protocol:

| Field | Match with the registry |
|---|---|
| Phase | 100% |
| Number of arms | 67% |
| Minimum age | 83% |
| Maximum age | 100% |
| Sex | 100% |
| Primary endpoint | 67% |
| Inclusion criteria found | 65% |
| Exclusion criteria found | 81% |

Some misses come from the reference: one sample is an extension study whose protocol states no
age limit and whose registry criteria are reworded (0 on inclusion criteria and minimum age), and
arm counts differ where the registry lists dose groups separately. Others are real extraction gaps,
such as one protocol where only 20% of the registry's exclusion criteria were found. The per-study
table is on the site's Accuracy page. A larger model is a one-line setting.

## Use it from Claude (MCP)

`p2s/mcp_server.py` is an MCP server over the extracted studies, so Claude Desktop, Claude Code or any MCP
client can ask about them: `list_studies`, `get_study`, `get_eligibility` (with pages and structured
rules), `get_schedule` (visits, days, windows, procedures), `search_criteria` across all studies (for
example "pregnant" or "hepatitis B"), `check_against_registry` and `export_usdm`. It reads the saved JSON
only: no database, no model calls, no cost.

```bash
claude mcp add protocol2study -- uv run --directory /path/to/protocol2study python -m p2s.mcp_server
```

## Run it

Needs [uv](https://docs.astral.sh/uv/), Node 20+ and Claude API access
(`ant auth login`, or `ANTHROPIC_API_KEY` on a server).

```bash
./fetch_data.sh                         # sample protocols + registry records
uv sync
cd web && npm ci && npm run build && cd ..
uv run python -m p2s.cli                # extract every sample protocol (-f to redo one: p2s.cli NCT04464707 -f)
uv run python -m p2s.evaluate           # score the samples against the registry
uv run uvicorn p2s.api:app --port 8300  # open http://localhost:8300
uv run pytest
```

Settings are environment variables with the `P2S_` prefix; see `.env.example`. Uploads on a public
deployment are limited by size, page count, uploads per visitor per day and a daily spend cap.

`docker build -f protocol2study/Dockerfile .` from the parent folder builds one image with the web app
(the build needs the llm-lens SDK next to this repo).

## Layout

| Path | What it is |
|---|---|
| `p2s/pdf.py` | Page detection, text with page markers, page rendering with highlights |
| `p2s/schemas.py` | JSON schemas for the three extractions |
| `p2s/extract.py` | Claude calls (streamed, structured output, page images for the schedule) |
| `p2s/validate.py` | Rule checks on the extraction |
| `p2s/locate.py` | Checks each quote against the PDF text and fixes its page |
| `p2s/usdm.py` | CDISC USDM v3.0 export |
| `p2s/api.py` | FastAPI: studies, review, exports, uploads, accuracy |
| `p2s/evaluate.py` | Registry comparison |
| `p2s/mcp_server.py` | MCP server: studies, criteria, schedule, registry check and USDM as tools |
| `.github/workflows/ci.yml` | Tests (including USDM integrity on every saved extraction) and the web build |
| `web/` | React review UI |

## What I'd do next

- **Accuracy at scale.** Run the same extraction over ~150 registry protocols (about $1.50 with Haiku)
  so the accuracy table has real confidence intervals, and split errors by cause.
- **Learn from reviewers.** Every accept, edit and flag in the review UI is a labelled example; saving
  them as an eval set would measure the model against what coordinators actually fix.
- **CDISC conformance.** Validate the USDM export against the CDISC rules and extract objective text so
  the export is complete.
- **Push to a CTMS.** Post the reviewed setup to a CTMS API instead of a file download.

## Limits

- Only text-based PDFs; scanned protocols would need OCR first.
- The registry is an imperfect reference: it summarises criteria, so recall on criteria is measured by
  word overlap and reads low when the registry paraphrases.
- The output is a draft for a person to review, not a validated system of record.
- The USDM export follows the v3.0 structure but hasn't been run through the CDISC USDM conformance
  rules, and objectives hold only their endpoints because objective wording isn't extracted.
