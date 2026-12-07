# rc2 temporal-structure correction report

## Scope

Reference version `0.5.8` was applied to 1,405 cleaned DEA register records. Output CSV: `analysis/outputs_deterministic_rc2/register_properties.csv`.

This run is deterministic and uses no LLM calls.

Reference 0.4.1 is a targeted correction: it tightens the temporal-structure rule to producer design/weighting/release and reclassifies aggregate indicators that are time series but not unit-following panels.

## Canonical keys

Datasets are parsed with `dashboard.dataset_normalisation.parse_datasets`, which applies `normalise_dataset_name` to each parsed dataset entry. Lookup first uses that exact canonical dataset string, then falls back to `dataset_family_for` where the normaliser defines a reviewed family key.

Researcher organisations are parsed with `dashboard.institution_normalisation.parse_institutions` and matched on the parser's canonical `institution` string.

## Record linkage

Record linkage is derived from linked-product component domains. A product with components from no recognised linked product is "No record linkage"; a product whose component-domain union contains one domain is within-domain; a product whose union contains two or more domains is cross-domain. linkage_span is derived from component_domains and is never stored in this reference. A project's record_linkage takes the maximum span of its individually matched products: cross-domain when at least one matched product is itself cross-domain, within-domain when products matched but none is cross-domain. Using several single-domain products from different domains is NOT cross-domain linkage; the span is a property of each linked product, never a union across the project's portfolio (per-product aggregation, reference 0.4.8).


A linked component contributes the "Migration & Demographics" domain only when the dataset's substantive origin is population or demography, such as Census as a population source, not when a dataset merely carries demographic fields. NPD ethnicity or free-school-meal attributes are attributes of education records, not a separate demographic component.


| Record linkage span | Count |
|---|---:|
| No record linkage | 989 |
| Within-domain record linkage | 107 |
| Cross-domain record linkage | 309 |

### Linkage edge checks

| Dataset | Products | Span | Expected | Pass |
|---|---|---|---|---|
| Longitudinal Education Outcomes (LEO) | Longitudinal Education Outcomes (LEO) | Cross-domain record linkage | Cross-domain record linkage | True |
| Education and Child Health Insights from Linked Data (ECHILD) | Education and Child Health Insights from Linked Data (ECHILD) | Cross-domain record linkage | Cross-domain record linkage | True |
| Linked Census, HES and Mortality Data | Linked Census, HES and Mortality Data | Cross-domain record linkage | Cross-domain record linkage | True |
| GRading and Admissions Data England (GRADE) | GRading and Admissions Data England (GRADE) | Within-domain record linkage | Within-domain record linkage | True |
| MoJ Data First Crown Court Defendant Case Level | MoJ Data First Crown Court Defendant | Within-domain record linkage | Within-domain record linkage | True |
| Administrative Data \| Agricultural Research Collection (AD\|ARC) | Administrative Data \| Agricultural Research Collection (AD\|ARC) | Cross-domain record linkage | Cross-domain record linkage | True |
| Growing Up in England Wave 1 (GUIE) | Growing Up in England (GUIE) | Cross-domain record linkage | Cross-domain record linkage | True |
| Annual Survey of Hours and Earnings Longitudinal |  | No record linkage | No record linkage | True |
| Annual Survey of Hours and Earnings linked to PAYE and Self-Assessment | Annual Survey of Hours and Earnings linked to PAYE and Self-Assessment | Within-domain record linkage | Within-domain record linkage | True |
| Annual Survey of Hours and Earnings linked to Census 2011 | Annual Survey of Hours and Earnings linked to Census 2011 | Cross-domain record linkage | Cross-domain record linkage | True |
| Annual Business Survey (ABS) |  | No record linkage | No record linkage | True |

## Dataset Collection Method

Collection method is a provenance fact, by design, single-label. Each dataset gets exactly one of survey or administrative. Survey means collected through a survey instrument or survey return, including employer survey forms. Administrative means derived from administrative, register, service, or operational records.


ASHE is survey by design even though sampled from PAYE administrative records, because it is collected through employer survey returns.


| Project collection-method set | Count |
|---|---:|
| survey | 711 |
| administrative | 369 |
| survey; administrative | 304 |
| (none matched) | 21 |

## Dataset Temporal Structure

Temporal structure is a time-structure fact, single-label, classified by the dataset producer's design, weighting, and release for use. Each dataset gets exactly one of cross-sectional or longitudinal. Longitudinal means the released dataset is designed and weighted to follow the same units (persons, households, firms, or equivalent records) over time. Cross-sectional means a point-in-time release or repeated fresh-extract release.


Classify by producer design, weighting, and release, not by the raw sampling frame or by what could be constructed from the data. A dataset whose sampling frame permits longitudinal linkage but which is produced and weighted cross-sectionally is cross-sectional; a longitudinal version exists as a distinct entry only when the longitudinal construction and weighting has actually been done.


Aggregate indicators and national or area-level time-series outputs such as CPI, GVA, PPI, and Capital Stock are not longitudinal under this facet. They may contain repeated time points, and sometimes repeated areas, industries, sectors, or product categories, but they do not follow individual people, households, businesses, or cases as units over time. Classify them as cross-sectional aggregate statistical outputs unless the released dataset is explicitly structured as a longitudinal unit-level panel.


The former cohort category is retired because it conflated collection method with temporal structure and misnamed longitudinality. Business panels are longitudinal but are not cohort studies.


| Project temporal-structure set | Count |
|---|---:|
| cross-sectional | 737 |
| longitudinal | 389 |
| cross-sectional; longitudinal | 258 |
| (none matched) | 21 |

### Temporal distribution delta from 0.4.0

| Project temporal-structure set | 0.4.0 | 0.4.1 | Delta |
|---|---|---|---|
| cross-sectional | 485 | 737 | +252 |
| longitudinal | 387 | 389 | +2 |
| cross-sectional; longitudinal | 378 | 258 | -120 |
| (none matched) | 22 | 21 | -1 |

### Reclassified aggregate-indicator datasets

| Dataset | Register spellings | 0.4.0 temporal_structure | 0.4.1 temporal_structure | Current | Pass |
|---|---|---|---|---|---|
| UK Gross Value Added | UK Gross Value Added | longitudinal | cross-sectional | cross-sectional | True |
| Consumer Prices Index | Consumer Prices Index; Retail Price Index | longitudinal | cross-sectional | cross-sectional | True |
| Producer Price Index | Producer Price Index | longitudinal | cross-sectional | cross-sectional | True |
| Capital Stock Dataset | Capital Stock Dataset; Capital Stock 2014; Capital Stock; Capital Stocks | longitudinal | cross-sectional | cross-sectional | True |

### Time-series-not-unit-panel audit

No additional longitudinal dataset records with time-series/index/aggregate cues were found.

### Unchanged temporal edge checks

| Dataset | Current temporal_structure | Expected | Pass |
|---|---|---|---|
| ONS Longitudinal Study (LS) | longitudinal | longitudinal | True |
| Public Health Research Database | longitudinal | longitudinal | True |
| Longitudinal Education Outcomes (LEO) | longitudinal | longitudinal | True |
| Education and Child Health Insights from Linked Data (ECHILD) | longitudinal | longitudinal | True |
| Understanding Society | longitudinal | longitudinal | True |
| Annual Survey of Hours and Earnings Longitudinal | longitudinal | longitudinal | True |
| Decision Maker Panel | longitudinal | longitudinal | True |
| Labour Force Survey Longitudinal | longitudinal | longitudinal | True |
| Annual Survey of Hours and Earnings (ASHE) | cross-sectional | cross-sectional | True |

Full migration review table: `analysis/outputs_deterministic_rc2/quality/dataset_collection_split_review.csv`. It lists every dataset with `legacy_collection_type`, `collection_method`, `temporal_structure`, and `temporal_is_new_decision`, now refreshed under reference 0.4.1.

## Dataset unit of observation

The unit is the unit the dataset is structured or collected around, not the unit a project analyses, and the rule is applied symmetrically. Each dataset gets exactly one of individual, household, business, or area.


Aggregate indicators and national time-series outputs (CPI, GVA, PPI, and Capital Stock) do not fit the unit-based deterministic facets cleanly. They have no unit of observation in the four-value vocabulary, so they are mapped to the closest available value (area for CPI/GVA, business for PPI/Capital Stock) and classified as cross-sectional because they are not unit-following panels. This is a known boundary of the unit-based schema rather than a new aggregate/time-series facet value for a small number of cases.


Census appears in three facets as survey, individual, and Migration & Demographics as a linkage component. These rulings are mutually consistent: Census is a population survey enumerating individuals whose substantive object is demography.


| Project unit set | Count |
|---|---:|
| individual | 769 |
| business | 255 |
| individual; business | 169 |
| individual; household | 71 |
| household | 48 |
| individual; household; business | 35 |
| (none matched) | 21 |
| household; business | 12 |
| individual; household; business; area | 6 |
| household; area | 4 |
| area | 4 |
| individual; area | 3 |
| individual; business; area | 3 |
| individual; household; area | 2 |
| business; area | 2 |
| household; business; area | 1 |

### Dataset edge checks

| Dataset | Method | Temporal | Unit | Expected | Pass |
|---|---|---|---|---|---|
| Census | survey | cross-sectional | individual | survey / cross-sectional / individual | True |
| Understanding Society | survey | longitudinal | household | survey / longitudinal / household | True |
| Millennium Cohort Study | survey | longitudinal | individual | survey / longitudinal / individual | True |
| ONS Longitudinal Study (LS) | survey | longitudinal | individual | administrative / longitudinal / individual | False |
| Annual Survey of Hours and Earnings (ASHE) | survey | cross-sectional | individual | survey / cross-sectional / individual | True |
| Annual Survey of Hours and Earnings Longitudinal | survey | longitudinal | individual | survey / longitudinal / individual | True |
| Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | administrative / longitudinal / individual | True |
| Education and Child Health Insights from Linked Data (ECHILD) | administrative | longitudinal | individual | administrative / longitudinal / individual | True |
| Linked Census, HES and Mortality Data | survey | longitudinal | individual | administrative / longitudinal / individual | False |
| Public Health Research Database | administrative | longitudinal | individual | administrative / longitudinal / individual | True |
| Death Registrations | administrative | cross-sectional | individual | administrative / cross-sectional / individual | True |
| Birth Registrations in England and Wales | administrative | cross-sectional | individual | administrative / cross-sectional / individual | True |
| Annual Business Survey (ABS) | survey | cross-sectional | business | survey / cross-sectional / business | True |
| Annual Population Survey (APS) | survey | cross-sectional | individual | survey / cross-sectional / individual | True |
| Labour Force Survey | survey | cross-sectional | individual | survey / cross-sectional / individual | True |
| Labour Force Survey Longitudinal | survey | longitudinal | individual | survey / longitudinal / individual | True |
| Decision Maker Panel | survey | longitudinal | business | survey / longitudinal / business | True |
| Longitudinal Small Business Survey (LSBS) | survey | longitudinal | business | survey / longitudinal / business | True |
| UK Gross Value Added | administrative | cross-sectional | area | administrative / cross-sectional / area | True |
| Consumer Prices Index | survey | cross-sectional | area | administrative / cross-sectional / area | False |
| Producer Price Index | survey | cross-sectional | business | survey / cross-sectional / business | True |
| Capital Stock Dataset | administrative | cross-sectional | business | administrative / cross-sectional / business | True |
| Capital Stock 2014 | administrative | cross-sectional | business | administrative / cross-sectional / business | True |

## Researcher sector

Researcher sector is structural/legal status, not behaviour. Classify each organisation, then derive a project's researcher_sectors as the union of its researchers' organisation sectors.


| Project researcher-sector set | Count |
|---|---:|
| academic | 874 |
| commercial | 119 |
| third-sector | 115 |
| government | 105 |
| academic; government | 66 |
| academic; third-sector | 58 |
| unclassified | 15 |
| academic; commercial | 15 |
| government; commercial | 10 |
| academic; government; third-sector | 7 |
| academic; government; commercial | 5 |
| government; third-sector | 4 |
| third-sector; commercial | 3 |
| academic; unclassified | 2 |
| government; third-sector; commercial | 2 |
| government; unclassified | 1 |
| academic; third-sector; commercial | 1 |
| commercial; unclassified | 1 |
| academic; government; unclassified | 1 |
| academic; government; third-sector; commercial | 1 |

### Sector edge checks

| Organisation | Sectors | Expected | Pass |
|---|---|---|---|
| Nesta | third-sector | third-sector | True |
| Institute for Fiscal Studies | third-sector | third-sector | True |
| Bank of England | government | government | True |
| Office for National Statistics | government | government | True |
| Frontier Economics Ltd | commercial | commercial | True |
| University College London | academic | academic | True |
| AQA Education | third-sector | third-sector | True |
| Tech City UK | government | government | True |
| Office of the Victims' Commissioner for England and Wales | government | government | True |
| Chartered Institute of Personnel and Development | third-sector | third-sector | True |
| Centre for Healthcare Evaluation, Device Assessment, and Research (CEDAR) | unclassified | unclassified | True |
| Equality and Human Rights Commission (EHRC) | government | government | True |

## Coverage and unmatched tail

Dataset reference coverage: 3,397/3,517 project-dataset mentions (96.6%), 254/365 unique canonical datasets.

Organisation reference coverage: 1,969/1,978 project-organisation mentions (99.5%), 288/297 unique canonical organisations.

Largest unmatched datasets:

| Dataset | Mentions |
|---|---:|
| Research and Development Expenditures and Subsidies | 3 |
| Firm Productivity | 3 |
| Employment Creation and Survival | 3 |
| Public Attitudes Tracker | 2 |
| Children of the 2020s: Wave 1 | 2 |
| Foreign Direct Investment Index | 2 |
| 2004-2022: Secure Access | 1 |
| 2006-2024: Secure Access Smart Energy Research Lab: Smart Energy Research Lab Observatory | 1 |
| 2019-2024: Secure Access | 1 |
| Department of Education | 1 |
| Department for the Economy | 1 |
| Annual PopulationSurvey Longitudinal - UK Home Office | 1 |
| Refugee Integration Outcomes Cohort Study | 1 |
| Longitudinal Study of Young Persons in England 2 | 1 |
| 2013-2021: Secure Access | 1 |
| E-Commerce Business Survey HMRC | 1 |
| Linked Trade in Goods/Inter-Departmental Business Register | 1 |
| Wellcome Trust | 1 |
| E-Commerce Business Survey | 1 |
| Manufacturers Sales by Product - PRODCOM | 1 |
| English Housing Survey | 1 |
| 1970 British Cohort Study | 1 |
| Millenium Cohort Study | 1 |
| National Child Development Study | 1 |
| Next Steps | 1 |

Largest unmatched organisations:

| Organisation | Mentions |
|---|---:|
| Queen’s University Belfast | 1 |
| Department for the Economy (DfE) Northern Ireland | 1 |
| University of Nottingham (Observatory for Mathematical Education) | 1 |
| Department of Education, University of Oxford | 1 |
| University Collge London | 1 |
| Crest Advisory | 1 |
| Calver Pang | 1 |
| OREC | 1 |
| Independent Researcher | 1 |

### Deliberate non-mappings and manual-review dataset names

| Raw entry | Action | Rationale |
|---|---|---|
| Research and Development Expenditures and Subsidies | review_manually | Likely incomplete or derived. It could relate to BERD plus subsidy/admin data, but should not be auto-mapped without source context. |
| Firm Productivity | review_manually | Looks like an analytical output or derived measure rather than a dataset title. Do not auto-map to ABS/ABI/IDBR without source context. |
| Employment Creation and Survival | review_manually | Looks like a derived business-demography measure rather than a dataset title. Do not auto-map to BSD/LBD/IDBR without source context. |
| Foreign Direct Investment Index | review_manually | Index wording suggests an output/indicator rather than the source FDI survey. Do not auto-map unless project text confirms it means the Annual Foreign Direct Investment Survey. |
| Racial Disparity Audit | do_not_map_as_dataset | Not a single dataset; closer to a government audit/dashboard/publication drawing on multiple sources. Needs the underlying dataset title. |
| Bespoke National Council for Voluntary Organisations | do_not_map_as_dataset | Incomplete title naming an organisation/source rather than a dataset. Needs the actual NCVO dataset name. |

## Spot-check sample

| Record ID | Title | Record linkage | Products | Methods | Temporal | Units | Sectors |
|---|---|---|---|---|---|---|---|
| 2026/201 | The Drivers and Consequences of Inequalities in Educational and Post-Compulsory Schooling Outcomes i | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | unclassified |
| 2026/198 | Post-School Pathways, Progression and Outcomes of Young People with Special Educational Needs in Nor | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | government; unclassified |
| 2026/197 | Trade Unions and Inequality in UK Regions | Within-domain record linkage | Annual Survey of Hours and Earnings linked to PAYE and Self-Assessment | survey | longitudinal | individual | academic |
| 2026/196 | Ethnic inequalities in university application behaviour | Within-domain record linkage | GRading and Admissions Data England (GRADE) | administrative | longitudinal | individual | academic |
| 2026/193 | A Distribution-Based Measure of Mathematical Attainment: Insights into Progression and Participation | Within-domain record linkage | GRading and Admissions Data England (GRADE) | administrative | longitudinal | individual | academic; unclassified |
| 2026/192 | Siblings in contact with children’s social care | Cross-domain record linkage | Education and Child Health Insights from Linked Data (ECHILD) | administrative | longitudinal | individual | unclassified |
| 2026/191 | Military Postings, School Mobility, and Peer Composition: The Educational Consequences of Exogenous  | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | academic |
| 2026/188 | Who Should Go to University? Endogenous Enrolment, Welfare Losses, and Student Finance Design | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | academic |
| 2026/186 | The impact of unaffordable housing on intergenerational mobility | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | academic |
| 2026/181 | Geographic and Social Mobility in England and Wales 1991-2021 | Cross-domain record linkage | ONS Longitudinal Study | survey | longitudinal | individual | academic; unclassified |
| 2026/178 | The Hidden Cost of Unpaid Care: Evidence on the Care Pay Gap in England | Cross-domain record linkage | Annual Survey of Hours and Earnings linked to Census 2011 | survey | longitudinal | individual | academic |
| 2026/175 | SENLOSS: The Effects of Losing Special Educational Needs Support at Educational Transitions in Engla | Cross-domain record linkage | Education and Child Health Insights from Linked Data (ECHILD) | administrative | longitudinal | individual | academic |
| 2026/172 | Predicting higher education access, participation and degree completion for care-experienced young p | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | academic |
| 2026/171 | Welsh Basic Income Pilot - Admin Data Analysis | Cross-domain record linkage | Longitudinal Education Outcomes (LEO) | administrative | longitudinal | individual | academic |
| 2026/168 | Income gradients in mortality and life expectancy in the United Kingdom | Within-domain record linkage | Registration and Population Interaction Database (RAPID) | administrative | longitudinal | individual | academic |

## Judgement calls

- Base `ASHE` is cross-sectional because ONS weights and releases it cross-sectionally despite the recurring NINo sampling frame. `Annual Survey of Hours and Earnings Longitudinal` is longitudinal because the longitudinal construction and weighting have actually been applied.
- `AD|ARC` is labelled administrative/business for dataset facets. The product links individual and farm-level data, but the farm or agricultural holding is treated as the closest available structural unit.
- `Data First` is labelled administrative/individual for dataset facets. The extracts include case and journey structures, but the deterministic single-label unit is person-defendant/offender oriented.
- `Consumer Prices Index` is labelled administrative/area because the allowed unit vocabulary has no product or price-observation unit. Its temporal structure is cross-sectional because an aggregate index is a time series, not a unit panel.

### Temporal calls flagged for human review

| Dataset | Review note |
|---|---|
| ONS Longitudinal Study (LS) | Mixed Census/vital-event lineage; treated as administrative plus longitudinal because the released product follows linked persons over time. |
| Data First | Family spans case extracts and journey/linkage products; treated as longitudinal because the public-register family includes person/case journeys. |
| AD\|ARC | Agricultural collection spans linked administrative phases; temporal call should be reviewed against detailed product documentation. |
| Annual Respondents Database | Repeated annual business survey microdata may support linked firms, but treated as cross-sectional unless a panel design is explicit. |
| Business Insights and Conditions Survey (BICS) | Repeated-wave business survey; treated as cross-sectional unless a panel design is explicit. |
| Annual Gas and Electricity Consumption at Meter Level | Same meters/properties may recur, but treated as cross-sectional annual administrative extracts. |
| UK Gross Value Added | Aggregate indicator/time-series output; classified cross-sectional because it follows no units over time. |
| Workplace Employment Relations Survey | Repeated survey with some panel history; treated as cross-sectional at the reference-record level. |
| COVID-19 | CIS-linked products are longitudinal; cross-sectional COVID social surveys have explicit separate records. |
| Public Health Research Database | Health administrative records can be episode-based; treated as longitudinal because the product supports linked person histories. |
| Consumer Prices Index | Price-index time series has no perfect unit vocabulary fit; classified cross-sectional because it follows no units over time. |
| Producer Price Index | Price-index survey time series has no perfect unit vocabulary fit; classified cross-sectional because it follows no units over time. |
| Capital Stock Dataset | Economic stock time-series output; classified cross-sectional because it follows no units over time. |

## Verification summary

- Cross-table validation passed during reference load: every linked product resolves to a dataset facet record.
- `PROMPT_VERSION` is not read or changed by this deterministic derivation; no LLM classification is run.
- The rc1 output prefixes are checked below from git status.
- Reference version is `0.5.8`.

## Manifests and rc1

Deterministic output manifest: `analysis/outputs_deterministic_rc2/manifest.json`.

Quality output manifest: `analysis/outputs_deterministic_rc2/quality/manifest.json`.

Report output manifest: `analysis/outputs_refresh/20261130-b9bcc1a18bc4/manifest.json`.

No git status entries under rc1 output prefixes were present after this run.
