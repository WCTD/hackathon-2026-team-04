# ScholarGo — Global Catalogue Correction & Final Accuracy Report

## 1. Executive Summary & Recalculated Catalogue Counts

All counts below are computed directly from the canonical `backend/data/scholarships.json` catalogue using the shared classification helpers in `backend/countries_data.py` (`classify_citizenship_eligibility()` and `has_recorded_source_date_review()`).

| Metric | Count | Notes |
| --- | --- | --- |
| Total Catalogue Records | **151** | 150 prior records + 1 named Finnish university award (`aalto-university-scholarship-programme`). |
| Active (Non-Archived) Records | **147** | Persisted with `is_archived=0` and included in student discovery and assistant evaluation. |
| Archived / Historical Records | **4** | Persisted with `is_archived=1` and `record_status='archived'`; excluded from active discovery, assistant recommendations, and active impact metrics. |
| Active Recorded `open` / `upcoming` / `date_unverified` | **24 / 120 / 1** | Recorded `application_status` values (`24` `open` with `record_status='verified_open'`, `120` `upcoming`, `1` `date_unverified`). All `144` listed `open`/`upcoming` records currently carry `verification_level='date_unverified'`, meaning their listed cycle dates are **not yet independently verified** and require official portal confirmation. |
| Active `closed` Records | **2** | `reliance-ug` and `reliance-pg` (both `provider_country='IN'`, `verification_level='closed'`). |
| Active `verification_level='date_unverified'` Records | **145** | `129` with non-Indian provider countries (`provider_country != 'IN'`) and `16` with Indian provider countries (`provider_country == 'IN'`). |
| Active Records with Official HTTPS Source URLs | **147** | 160 total source objects across all 151 records (`142` records with 1 source; `9` records with 2 sources). |
| Records with Recorded Source/Date Review Metadata | **2** | Requires valid `https://` source URL, real ISO `YYYY-MM-DD` check date (excluding `"Not independently verified"` placeholders), allowed non-placeholder verification level (`officially_verified`, `partially_verified`, `closed`), and substantive notes (>= 20 chars). Measures recorded catalogue review metadata, not an independent certification. |
| Provider-Country Coverage (Active) | **46 countries** | All 5 world regions covered (`Europe`: 56, `Asia`: 55, `Americas`: 23, `Oceania`: 8, `Africa`: 5; 47 countries total including archived `NO`). |
| Study-Destination Coverage (Active) | **64 countries** | Distinct destination countries encoded in `study_destinations`. |
| Confirmed Cross-Border Citizenship Eligibility | **89** | `76` active `citizenship_scope='all'` records (whose exclusions leave non-provider countries) + `13` active `citizenship_scope='specific'` records with explicit multi-country `eligible_citizenships` lists. |
| Manual Country-List Verification Required | **38** | Active `citizenship_scope='specific'` records with `eligible_citizenships: []` whose eligible country lists vary by embassy, commission, or annual call. |
| Single-Country Domestic / Outbound Programmes | **20** | Active `citizenship_scope='specific'` records whose `eligible_citizenships` equals `[provider_country]` (`15` India-only schemes + `5` national outbound schemes). |
| Currencies Supported / Represented | **35 defined / 32 active** | All 33 currencies in the 151-record JSON (`32` active + `NOK` on archived `norway-norhed-partnership-grants`) are defined in `CURRENCIES` with ISO-prefixed labels. |

---

## 2. Catalogue Audit Table — Corrected & Archived Records

| `scheme_code` | Programme Name | Action Taken | Reason & Structured Rule Alignment |
| --- | --- | --- | --- |
| `mext-research-students-japan` | MEXT (Monbukagakusho) Research Students Scholarship | **Citizenship scope narrowed (`all` → `specific`, `eligible_citizenships: []`)** | Eligibility is restricted to countries having diplomatic relations with Japan under annual Embassy/University recommendation quotas rather than all citizenships unconditionally. Updated `citizenship_in` to `scope="specific", countries=[], excluded=["JP"]`, added `excluded_citizenships: ["JP"]`, and retained the `manual` Embassy/University track rule. |
| `fulbright-foreign-student-us` | Fulbright Foreign Student Program | **Citizenship scope narrowed (`all` → `specific`, `eligible_citizenships: []`)** | Administered through binational Fulbright Commissions and U.S. Embassies in participating countries whose availability and rules vary by cycle. Updated `citizenship_in` to `scope="specific", countries=[], excluded=["US"]`, added `excluded_citizenships: ["US"]`, and retained the `manual` Fulbright Commission rule. |
| `reach-oxford-scholarships` | Reach Oxford Scholarships | **Citizenship scope narrowed (`all` → `specific`, `eligible_citizenships: []`)** | Restricted to nationals of countries receiving official development assistance from the OECD Development Assistance Committee (DAC). Updated `citizenship_in` to `scope="specific", countries=[], excluded=["GB"]`, added `excluded_citizenships: ["GB"]`, and retained the `manual` OECD DAC country-list rule. |
| `australia-awards-scholarships` | Australia Awards Scholarships | **Citizenship & residence scopes narrowed (`all` → `specific` with 41 DFAT countries)** | Populated the 41 DFAT participating partner countries in `eligible_citizenships`, `eligible_residences`, `citizenship_in`, and `residence_in`, and excluded `AU` and `NZ`. |
| `vanier-canada-graduate-scholarships` | Vanier Canada Graduate Scholarships (Vanier CGS) | **Archived (`is_archived=true`, `record_status='archived'`)** | Discontinued as a standalone competition under Canada's tri-agency scholarship harmonization (consolidated into CGRS-D); preserved for historical reference only. |
| `banting-postdoctoral-fellowships-ca` | Banting Postdoctoral Fellowships | **Archived (`is_archived=true`, `record_status='archived'`)** | Concluded as a standalone competition under Canada's tri-agency scholarship harmonization (transitioned to CPRA); preserved for historical reference only. |
| `finland-scholarship-programme` | Finland Scholarship & Finnish Higher Education Institution Scholarships | **Archived aggregate & split into named university award** | Replaced misleading national-level aggregate with named university scholarships (`university-of-helsinki-scholarships` and newly added `aalto-university-scholarship-programme`). |
| `norway-norhed-partnership-grants` | NORHED II — Norwegian Programme for Capacity Development | **Archived (`is_archived=true`, `record_status='archived'`)** | Institutional capacity-building grant to university consortia rather than a direct individual student scholarship portal. |
| 12 European non-EU/EEA awards | Émile Boutmy, NL Scholarship, GOI-IES Ireland, Danish Govt, Utrecht, Lund, KTH, Trinity Dublin, Amsterdam Merit, Karolinska, Helsinki, DTU, Aalto | **Added explicit EU/EEA/CH exclusions (`31` codes, plus `GB` for Ireland)** | Preserved `citizenship_scope='all'` for non-EU/EEA worldwide applicants while explicitly excluding EU/EEA/Swiss citizens who are exempt from non-EU tuition fees. |
| 6 regional intergovernmental awards & 35 bilateral partner-country awards | Commonwealth Master's/PhD, PAU, Mandela Rhodes, OAS, ADB-JSP, Chevening, DAAD EPOS/Helmut-Schmidt, SI, Swiss Govt, GKS, etc. | **Populated exact member lists (6) / narrowed to `specific` + `manual` check (35)** | Eliminated over-broad `citizenship_scope='all'` claims where eligibility depends on intergovernmental membership or annually updated bilateral partner lists. |

### Unresolved / Ambiguous Records Documented Without Guessing

- **`mastercard-foundation-scholars-program`**, **`asian-university-for-women-auw-scholarships`**, and **`ashesi-university-financial-aid-gh`**: Kept with `citizenship_scope='all'` and explicit `manual` rules because while their primary mission targets Sub-Saharan Africa or Asia/Middle East, partner universities in North America and Europe (e.g., McGill, UBC, Edinburgh, Oxford, UC Berkeley) set institution-specific admission and financial-need eligibility rules.
- **38 `specific` / empty-list records (including MEXT Research, Fulbright, and Reach Oxford)**: Kept with `eligible_citizenships: []` and `manual` embassy/commission verification rules because participating country lists vary by diplomatic cycle and cannot be statically hardcoded without risking false rejections.

---

## 3. Verification Metrics, Dashboard Alignment & Student-Facing Date Wording (Phase 4)

- **Shared Classification Helpers (`backend/countries_data.py`):**
  - `classify_citizenship_eligibility()` is used by both `backend/import_catalogue.py` (`_summarize_records()`) and `backend/app.py` (`GET /api/impact`), guaranteeing identical counts (`89` confirmed cross-border, `38` manual country verification).
  - `has_recorded_source_date_review()` requires a valid `https://` `official_source_url`, an ISO `YYYY-MM-DD` `last_verified` date, a non-placeholder `verification_level` (`officially_verified`, `partially_verified`, `closed`), and substantive non-placeholder `verification_notes` (`>= 20` characters).
- **Truthful Dashboard Labels (`frontend/pages/impact.html`, `frontend/js/impact.js`, `backend/app.py`):**
  - Renamed `"Independently Verified Records"` to **`"Records with Recorded Source/Date Checks"`** (`catalogue_scholarships_recorded_review_metadata = 2`), keeping `catalogue_scholarships_independently_verified` and `international_eligible_scholarships` only as deprecated API aliases for backward compatibility.
  - Added **`"Confirmed Cross-Border Eligibility"`** (`89`) and **`"Manual Country Verification Required"`** (`38`) cards to the public Impact dashboard.
- **Consistent Student-Facing Date Wording (`frontend/js/app.js`, `assistant.js`, `discover.js`, `compare.js`, `deadlines.js`):**
  - Added `ScholarGoApi.formatCheckDateLabel()` so real ISO dates render as **`"Information last checked: YYYY-MM-DD"`** and placeholders render as **`"Information check date not recorded"`**.
  - `date_unverified` records separately display: **`"Current application dates have not been independently confirmed; check the official provider website."`**

---

## 4. Test Suite Execution & Integrity Verification (Phase 5)

- **Full Test Suite Commands:** `python -m pytest -v` and `python -m unittest discover -s tests`
- **Result:** **115 tests run across 18 test modules, 115 passed (plus 34 subtests in pytest), 0 failed, 0 errors** (including dedicated regression tests for `verification_level` vs. `application_status` consistency across discovery/deadlines/impact/assistant/reminders, MEXT Research/Fulbright/Reach Oxford matching, `JSON -> CSV -> JSON` lossless round-trip of all 151 records and 160 source objects, currency metadata coverage, single-origin frontend serving, reviewer demo seeding, and SQLite foreign-key preservation during migration).
