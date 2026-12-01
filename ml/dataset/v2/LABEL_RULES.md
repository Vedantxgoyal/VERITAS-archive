# Dataset v2: label rules (DRAFT 0.1, 2026-11-30)

Status: **stopped on 2026-11-30 by the project owner's decision, after the first count failed the stop rule
(section 6a).** Never frozen; no v2 splits or models exist. Sections 1-6 were written
before any new data was downloaded or counted and have not been changed since. Dataset v1, its splits,
protocol and test ledger are untouched.

## 1. What v2 predicts

> Within 365 days after a company files its annual report, will it announce that previously issued
> financial statements can no longer be relied on (Form 8-K Item 4.02)?

This is a **non-reliance notice**, usually about an accounting error. It is not fraud, not an SEC finding,
and not proof that this particular report was wrong. v1 predicts a different thing (enforcement-linked
misstatement), so v1 and v2 results are never compared as if they were the same task.

## 2. Unit and prediction date

- Unit: one original Form 10-K. Company key: CIK.
- Prediction date: the SEC acceptance time of that 10-K. Only information in that filing, or public before
  it, may be a feature.
- Financial values: as filed in that 10-K, including its own prior-year comparatives. Later restated
  values are never used.

## 3. Population

Included: original 10-K filings accepted 2011-01-01 to 2020-12-31, found in the SEC Financial Statement
Data Sets, with total assets reported and an MD&A (Item 7) of at least 1,000 characters.

Excluded, with a count reported for each:

| Exclusion | Reason |
|---|---|
| 10-K/A and transition reports | Not an original annual report |
| SIC 6770 (blank check companies) | Shells; subject to one-off accounting waves |
| SIC 6189 (asset-backed issuers) | Not operating companies |
| Total assets under US$1 million | Mostly empty shells (judgement) |
| More than one original 10-K for the same CIK and period year | Cannot match text reliably |
| An Item 4.02 notice in the 365 days up to and including the 10-K acceptance | The problem was already public. Reported separately, never a feature |

Banks and insurers (SIC 6000-6999) stay in and are also reported separately. The first XBRL years are
size-selective: smaller companies enter only for periods ending after mid-June 2011.

## 4. Labels

- **Notice:** an 8-K or 8-K/A listing Item 4.02, filed under the company's CIK.
- **Event:** notices of one company are chained when each follows the previous one within 180 days. The
  event is identified by the first accession number and dated by its acceptance time.
- **Positive:** an event is dated after the 10-K acceptance and no more than 365 days after it.
- **Negative:** no such event. It means "no known notice in the window", not "clean". Errors fixed quietly
  in later reports, or disclosed outside Item 4.02, are counted as negative.
- **Maturity:** a label exists only when the full 365 days have passed.
- Companies that stop filing stay in as negatives and are flagged. Dropping them would use the future.
  A sensitivity analysis removes them.

### Label audit, before freezing

The item list does not say which periods a notice covers. A notice inside the window may concern only
quarters after the 10-K. Read 100 randomly drawn positives (fixed seed, tuning period only) and record
whether the notice covers a period in that 10-K. **If fewer than 70 do**, the simple rule is replaced by
one that requires the notice to name a covered period, and this document is revised before any split is
frozen. The share found is reported either way.

## 5. Splits (by 10-K acceptance date)

| Set | Accepted | Use |
|---|---|---|
| Tuning fit | 2011-2014 | fit candidates |
| Validation | 2016 | choose model and settings |
| Final fit | 2011-2016 | refit the frozen choice |
| **Test** | **2018-2019** | locked, scored once |
| Late check | 2020 | scored once, descriptive only |
| Unused | 2017 | label not yet known at the test start |

- Every label used for fitting was public before the first prediction it is used for. 2015 filings are
  skipped at tuning for that reason.
- The late check is kept apart because its windows reach into 2021, when an SEC staff statement on warrant
  accounting (April 2021) is expected to have caused a wave of notices. The size of that wave has not been
  verified here.
- No event may mark positives in more than one of fit, validation, test or late. Any fit positive that
  would is purged.
- A company may appear in several sets. Results are reported for previously seen and unseen companies.

## 6. Count gate (stop rule)

After all exclusions, count distinct events. Continue only if every minimum is met:

| Set | Minimum events |
|---|---|
| Tuning fit | 300 |
| Validation | 75 |
| Test | 200 |

The minimums are judgement, set before counting; v1 had 145 test positives and could not settle small
differences. The count is done twice: on SEC data alone, then again after requiring MD&A text. **If a
minimum fails, stop.** Windows, horizon and exclusions are not quietly widened; any change is a new dated
version of this document, made before any model result exists.

**Known risk:** the test minimum may well fail. Audit Analytics' 2019 restatement report gives 85
reissuance restatements (the Item 4.02 kind) for 2019, going by a search summary of the report; the
figure was not checked in the PDF.

## 6a. First count, 2026-11-30: gate failed

SEC data only, before the MD&A requirement (`count_cases.py`, totals in `count_report.json`).

| Set | Filings | Distinct events | Minimum | Met |
|---|---|---|---|---|
| Tuning fit (2011-2014) | 17,709 | 345 | 300 | yes |
| Validation (2016) | 5,069 | 64 | 75 | **no** |
| Final fit (2011-2016) | 28,153 | 492 | none set | |
| **Test (2018-2019)** | 9,667 | **96** (30 at companies not in final fit) | 200 | **no** |
| Late check (2020) | 4,738 | 50 | none set | |

- **Decision under section 6: stop.** The text requirement could only lower these counts, so the filing
  text was not downloaded, and the label audit (section 4) and leakage checks (section 7) were not run.
- 58,733 original 10-K rows; 47,509 kept. Largest exclusion: total assets under US$1 million (7,344).
- Item 4.02 notices at these companies fall from 327 in 2012 to 101 in 2019.
- Positive rate falls with size: 3.62% of filings at US$1-10 million in assets, 0.58% above US$10 billion.
- Confirmed from the files: item numbers are present for 2010-2021 (2 of the 8-K filings lack them), and the
  `sic` field is defined as assigned as of the filing date. Submission-history times are UTC and were
  converted to US Eastern; all 59,078 matched 10-K times then agreed with the financial data sets.

## 7. Leakage checks required before freezing

1. No feature comes from a document accepted after the prediction date.
2. Label, event, notice dates, split, CIK and filing year are never features.
3. Scalers, imputers and vocabularies are fitted on the fit set only.
4. Each event is in one split only; each fit label's window closed before the evaluated period began.
5. Text matches the original filing. EDGAR-CORPUS file names carry only CIK and year, so check 50 cases
   where a 10-K/A also exists. If amended text appears, the corpus cannot be used for those years as is.
6. The corpus year matches the filing's period (check a sample against the SEC period date).

Checks 5 and 6 must not drop rows because of anything filed after the prediction date.

## 8. Data needed

The two count-step downloads were made on 2026-11-30 (`download_sec.py`; sizes and hashes in the
git-ignored `ml/data/raw/sec/downloads.json` and copied into `count_report.json`). The text was not.

| Step | Source | Size | Needs |
|---|---|---|---|
| Count | SEC bulk `submissions.zip` (8-K item lists) | not confirmed | approval, SEC contact string |
| Count | SEC Financial Statement Data Sets, 2011Q1-2020Q4 | about 3.1 GB zipped | approval, SEC contact string |
| Text, only if the first count passes | EDGAR-CORPUS 2010-2020 on Hugging Face, same revision as v1 | about 20 GB streamed; the kept subset is smaller | approval |

The SEC asks automated clients to send a User-Agent with a name and contact email.

To confirm from the files themselves: that `submissions.zip` carries item numbers back to 2011, and that
the `sic` field reflects the company at the time of filing.

## 9. Open decisions

1. Horizon of 365 days (proposed). Longer catches more notices but needs wider gaps between sets.
2. Test window 2018-2019, with 2020 held apart (proposed), against a larger test that includes 2020.
3. The US$1 million asset floor.
4. Which contact email, if any, goes to the SEC.

## Sources

- [Form 8-K amendments, Federal Register, 2004](https://www.federalregister.gov/documents/2004/03/25/04-6332/additional-form-8-k-disclosure-requirements-and-acceleration-of-filing-date)
- [SEC 8-K interpretations](https://www.sec.gov/divisions/corpfin/guidance/8-kinterp)
- [SEC Financial Statement Data Sets](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets)
- [SEC: accessing EDGAR data](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)
- [EDGAR-CORPUS](https://huggingface.co/datasets/eloukas/edgar-corpus)
- [Audit Analytics, 2019 restatements](https://www.auditanalytics.com/doc/AA_RestatementReport_July2020.pdf)
