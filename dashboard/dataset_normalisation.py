import html
import re

import pandas as pd


DATASET_PROVIDER_RE = re.compile(
    r"""
    (?:^|\s+|(?<=[^\s]))
    (?=
        (?:
            # ONS and common spelling/case variants observed in the register.
            DEFRA,\s+Office\s+[Ff]or\s+[Nn]ational\s+Statistics|
            # Joint headers first seen in the 2026-11-30 register.
            HMRC;\s+Office\s+for\s+National\s+Statistics|
            Home\s+Office,\s+Office\s+for\s+National\s+Statistics|
            Department\s+of\s+Education;\s+Department\s+for\s+the\s+Economy;\s+NISRA|
            # Only before its own Observatory product: "Smart Energy Research
            # Lab: Statistical Data" elsewhere is a dataset title, not a header.
            Smart\s+Energy\s+Research\s+Lab(?=:\s*Smart\s+Energy\s+Research\s+Lab\s+Observatory)|
            (?<!HMRC;[ ])(?<!Home[ ]Office,[ ])Office\s+[Ff]or\s+[Nn]ational\s+Statistics|
            Office\s+of\s+National\s+Statistics|
            Offcie\s+for\s+National\s+Statistics|

            # Composite government/education provider headers observed in the register.
            Qualifications\s+Wales,\s+Department\s+[Ff]or\s+Education,\s+University\s+and\s+Colleges\s+Admission\s+Service|
            DfE,\s+DWP,\s+HMRC\s+and\s+Scottish\s+Government|
            DfE,\s+DWP\s+and\s+HMRC|
            OFQUAL\s+and\s+DfE|
            Ofqual/[\u00ad\-]?DfE[\u00ad\-]?/UCAS|

            # Government departments, agencies, and common standalone abbreviations.
            (?<!,[ ])(?<!Education;[ ])Department\s+[Ff]or\s+[^:\n]{1,120}|
            Department\s+of\s+Health\s+and\s+Social\s+Care|
            (?<!;[ ])(?<!and[ ])DfE(?=:)|
            DWP(?=:)|
            DBT(?=:)|
            DfT(?=:)|
            (?<!;[ ])DHSC(?=:)|
            DESNZ(?=:)|
            DLUHC(?=:)|
            DEFRA(?=:)|
            OFSTED(?=:)|
            Ofqual(?=:)|
            MOJ(?=:)|
            UKHSA(?=:)|
            Ministry\s+of\s+Justice|
            Home\s+Office(?:;\s+NHS)?|
            NHS(?:;\s+DfE)?|
            (?<!,[ ])(?<!/[ ])HM\s+Revenue(?:\s+and\s+Customs|\s*&\s*Customs)?|
            (?<!and[ ])HMRC(?=:)|
            (?<!/[ ])Valuation\s+Office\s+Agency|
            Bank\s+of\s+England|
            (?<!and[ ])Scottish\s+Government|
            National\s+Records\s+Scotland|

            # Education, justice, research, and data-service providers.
            SAIL\s+Databank(?:\s+Databank)?|
            UCAS|
            (?<!,[ ])University\s+and\s+Colleges\s+Admission\s+Service|
            (?<!-[ ])Northern\s+Ireland\s+[^:\n]{1,120}|
            (?<!Economy;[ ])NISRA|
            (?<!Northern[ ]Ireland[ ])Statistics\s+and\s+Research\s+Agency|
            Intellectual\s+Property\s+Office|
            IPO|
            NMC(?=:)|
            Understanding\s+Society|
            Institute\s+for\s+[^:\n]{1,120}|
            Institute\s+of\s+Social\s+and\s+Economic\s+Research|
            Economic\s+and\s+Social\s+Research\s+Council|
            Data\s+First|
            MoJ\s+Data\s+First|
            University\s+of\s+Leicester|
            World\s+Bank\s+open\s+data
        )
        [^:\n]{0,120}:
    )
    """,
    re.VERBOSE,
)

ALLOWED_SHORT_DATASET_NAMES = {
    "ASHE", "BHPS", "EOL", "LEO", "NN4B",
}

PROVIDER_ALIASES = {
    "": "Unknown / Unspecified",
    "DfE": "Department for Education",
    "Department For Education": "Department for Education",
    "DfT": "Department for Transport (DfT)",
    "DBT": "Department for Business and Trade (DBT)",
    "DEFRA": "Department for Environment, Food & Rural Affairs (DEFRA)",
    "DLUHC": "Department for Levelling Up, Housing and Communities (DLUHC)",
    "DWP": "Department for Work and Pensions (DWP)",
    "MOJ": "Ministry of Justice",
    "Office For National Statistics": "Office for National Statistics",
    "Office for national Statistics": "Office for National Statistics",
    "Office of National Statistics": "Office for National Statistics",
    "Offcie for National Statistics": "Office for National Statistics",
    "Office for National Statistcs": "Office for National Statistics",
    "Office for the National Statistics": "Office for National Statistics",
    "Department for Business and Trade": "Department for Business and Trade (DBT)",
    "Department for Business, Energy & Industrial Strategy": "Department for Business, Energy and Industrial Strategy",
    "Department for Environment, Food & Rural Affairs": "Department for Environment, Food & Rural Affairs (DEFRA)",
    "Department for Levelling Up, Housing & Communities": "Department for Levelling Up, Housing and Communities (DLUHC)",
    "Department for Levelling Up, Housing and Communities": "Department for Levelling Up, Housing and Communities (DLUHC)",
    "Department for Transport": "Department for Transport (DfT)",
    "Department For Transport": "Department for Transport (DfT)",
    "Department of Health and Social Care": "Department of Health and Social Care (DHSC)",
    "Institute for Economic and Social Research": "Institute for Social and Economic Research",
    "Institute for Social and Economic Research": "Institute for Social and Economic Research",
    "University and Colleges Admission Service": "Universities and Colleges Admissions Service (UCAS)",
    "UCAS": "Universities and Colleges Admissions Service (UCAS)",
    "NISRA": "Northern Ireland Statistics and Research Agency (NISRA)",
    "Northern Ireland Statistics and Research Agency": "Northern Ireland Statistics and Research Agency (NISRA)",
    "Northern Ireland Statitiscs and Research Agency": "Northern Ireland Statistics and Research Agency (NISRA)",
    "Northern Ireland Statistics and Reserach Agency": "Northern Ireland Statistics and Research Agency (NISRA)",
    "Northern Ireland Statistics Research Agency": "Northern Ireland Statistics and Research Agency (NISRA)",
    "SAIL Databank Databank": "SAIL Databank",
    "NHSD": "NHS Digital",
    "NMC": "Nursing and Midwifery Council",
    "Intellectual Property Office - UK DBT": "Intellectual Property Office",
    "HMRC": "HM Revenue and Customs (HMRC)",
    "HM Revenue and Customs": "HM Revenue and Customs (HMRC)",
    "HM Revenue & Customs": "HM Revenue and Customs (HMRC)",
    "UKHSA": "UK Health Security Agency",
    "Ofqual": "Office of Qualifications and Examinations Regulation (Ofqual)",
}

APPROVED_PROVIDER_ACRONYM_RENAMES = {
    "Department for Education": "Department for Education (DfE)",
    "Department for Work and Pensions": "Department for Work and Pensions (DWP)",
    "Department for Business, Energy and Industrial Strategy": (
        "Department for Business, Energy and Industrial Strategy (BEIS)"
    ),
    "Department for Environment, Food & Rural Affairs": (
        "Department for Environment, Food & Rural Affairs (DEFRA)"
    ),
    "Ministry of Justice": "Ministry of Justice (MoJ)",
    "Office for National Statistics": "Office for National Statistics (ONS)",
    "Financial Conduct Authority": "Financial Conduct Authority (FCA)",
    "Competition and Markets Authority": "Competition and Markets Authority (CMA)",
    "Intellectual Property Office": "Intellectual Property Office (IPO)",
    "Office for Health Improvement and Disparities": (
        "Office for Health Improvement and Disparities (OHID)"
    ),
    "Public Health England": "Public Health England (PHE)",
    "Public Health Scotland": "Public Health Scotland (PHS)",
    "Public Health Wales": "Public Health Wales (PHW)",
    "Low Pay Commission": "Low Pay Commission (LPC)",
    "Social Mobility Commission": "Social Mobility Commission (SMC)",
    "National Centre for Social Research": "National Centre for Social Research (NatCen)",
    "National Institute for Economic and Social Research": (
        "National Institute for Economic and Social Research (NIESR)"
    ),
    "Chartered Institute of Personnel and Development": (
        "Chartered Institute of Personnel and Development (CIPD)"
    ),
    "Institute for Fiscal Studies": "Institute for Fiscal Studies (IFS)",
    "Institute for Government": "Institute for Government (IfG)",
    "Institute for Employment Studies": "Institute for Employment Studies (IES)",
    "Institute for the Future of Work": "Institute for the Future of Work (IFOW)",
    "International Monetary Fund": "International Monetary Fund (IMF)",
    "University College London": "University College London (UCL)",
    "King's College London": "King's College London (KCL)",
    "London School of Hygiene and Tropical Medicine": (
        "London School of Hygiene and Tropical Medicine (LSHTM)"
    ),
    "Massachusetts Institute of Technology": "Massachusetts Institute of Technology (MIT)",
    "National Physical Laboratory": "National Physical Laboratory (NPL)",
}

PROVIDER_COMPONENT_RENAMES = {
    "HM Revenue & Customs": "HM Revenue and Customs (HMRC)",
    "HM Revenue and Customs": "HM Revenue and Customs (HMRC)",
    "HMRC": "HM Revenue and Customs (HMRC)",
}


def _acronym_suffix(value: str) -> str:
    match = re.search(r"\(([^()]+)\)\s*$", value)
    return match.group(1) if match else ""


def _composite_member_acronym_map() -> dict[str, str]:
    member_map: dict[str, str] = {}

    def add(name: str, acronym: str) -> None:
        cleaned = str(name or "").strip()
        if cleaned and acronym:
            member_map[cleaned] = acronym

    for name, acronym_name in APPROVED_PROVIDER_ACRONYM_RENAMES.items():
        acronym = _acronym_suffix(acronym_name)
        add(name, acronym)
        add(acronym_name, acronym)
        add(acronym, acronym)

    for alias, canonical in PROVIDER_ALIASES.items():
        acronym_name = APPROVED_PROVIDER_ACRONYM_RENAMES.get(canonical, canonical)
        acronym = _acronym_suffix(acronym_name)
        add(alias, acronym)
        add(canonical, acronym)
        add(acronym_name, acronym)
        add(acronym, acronym)

    for name, acronym_name in PROVIDER_COMPONENT_RENAMES.items():
        acronym = _acronym_suffix(acronym_name)
        add(name, acronym)
        add(acronym_name, acronym)
        add(acronym, acronym)

    # Existing register source strings use this all-caps form in composites.
    add("OFQUAL", "Ofqual")
    return member_map


PROVIDER_COMPOSITE_MEMBER_ACRONYMS = _composite_member_acronym_map()


STANDALONE_PROVIDER_DISPLAY_NAMES = (
    set(PROVIDER_ALIASES.values())
    | set(APPROVED_PROVIDER_ACRONYM_RENAMES)
    | set(APPROVED_PROVIDER_ACRONYM_RENAMES.values())
    | set(PROVIDER_COMPONENT_RENAMES.values())
)


COMPOSITE_PROVIDER_SEPARATOR_RE = re.compile(r"\s*/\s*|,\s*|\s+and\s+|\.\s+")


def _has_composite_provider_separator(value: str) -> bool:
    return bool(COMPOSITE_PROVIDER_SEPARATOR_RE.search(value))


def _replace_provider_members(value: str, replacements: dict[str, str]) -> str:
    updated = value
    for name, replacement in sorted(
        replacements.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    ):
        updated = re.sub(
            rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])",
            replacement,
            updated,
            flags=re.IGNORECASE,
        )
    return updated


def _with_standalone_provider_acronyms(canonical: str) -> str:
    if canonical in APPROVED_PROVIDER_ACRONYM_RENAMES:
        return APPROVED_PROVIDER_ACRONYM_RENAMES[canonical]

    updated = canonical
    for rename_map in (APPROVED_PROVIDER_ACRONYM_RENAMES, PROVIDER_COMPONENT_RENAMES):
        for name, acronym_name in sorted(
            rename_map.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            updated = re.sub(
                rf"(?<![A-Za-z0-9(]){re.escape(name)}(?!\s*\()",
                acronym_name,
                updated,
            )
    return updated


def _with_composite_provider_acronyms(canonical: str) -> str:
    return _replace_provider_members(canonical, PROVIDER_COMPOSITE_MEMBER_ACRONYMS)


def _with_approved_provider_acronym(canonical: str) -> str:
    if canonical in APPROVED_PROVIDER_ACRONYM_RENAMES:
        return APPROVED_PROVIDER_ACRONYM_RENAMES[canonical]
    if canonical in STANDALONE_PROVIDER_DISPLAY_NAMES:
        return canonical
    if _has_composite_provider_separator(canonical):
        return _with_composite_provider_acronyms(canonical)
    return _with_standalone_provider_acronyms(canonical)


SECURE_RESEARCH_SERVICE_PROVIDER_ALIASES = {
    "Office for National Statistics Secure Research Service": "Office for National Statistics",
    "Office of National Statistics Secure Research Service": "Office for National Statistics",
    "Office for National Statisticts Secure Research Service": "Office for National Statistics",
    "Office of Office of National Statistics Secure Research Service": "Office for National Statistics",
    "Northern Ireland Statistics and Research Agency": "Northern Ireland Statistics and Research Agency (NISRA)",
    "Northern Ireland Statistics Research Agency": "Northern Ireland Statistics and Research Agency (NISRA)",
}

INVALID_DATASET_FRAGMENTS = {
    "_x000D_", "amp", "and 2021", "britain", "britain,", "census", "data",
    "d wales", "database", "dwp and", "england", "index", "index,", "ireland", "ireland,",
    "level", "panel", "person", "person,", "scotland", "survey", "visa,",
    "wales",
    "standard extract england", "standard extract - england",
    "wales indexed", "wales with geography",
    "longitudinal and person",
    "office for national statistics /", "office for national statistics &",
    "office for national statistics/", "office for national",
    "census 2021 attributes - england and wales with geography",
    # Broken dataset fragments / geography-only leftovers / provider bleed-through
    "england and wales",
    "great britain",
    "wales and scotland",
    "wales and northern ireland",
    "home office",
    "food and rural affairs",
    "university of oxford",
    "business structure",
    "business register",
    "business impact of",
    "research and",
    "development",
    "economy survey",
    "employment survey",
    "food survey",
    "death",
    "labour force",
    "trace",
    "occurrences",
    "and earnings",
    "household",
    "households",
    "structure for",
    "udinal busin ess database",
    "udinal business database",
    "ed criminal courts",
    "low carbon and",
    "annual survey of hours and earnings annual",
    "producer price index (ppi",
    "annual population survey &amp",
    "ofqual/dfe/",
    "patents",
    "children looked after",
    "waves 1-18",
    "waves 1-5",
    "data given for all available years unless otherwise stated",
    "designs and trade marks",
    "prisons",
    "prisons and probation",
    "and harmonised bhps",
    "and probation",
    "waves 1-10 and harmonised bhps: waves 1-18",
    "waves 1-13",
    "waves 1-14",
    "waves 1-27",
    "waves 1-9",
    "all future releases",
    "impacts on great britain",
    "pension funds and trusts",
    "household sample",
    "infection survey",
    "living costs and food",
    "consumer prices",
    "offending",
    "department for environment",
    "rounds 5-7",
    "wales: household sample",
    "pay as you earn real time information in the",
    "business structure database in the",
    "offending data",
    "prisons and probation - england and wales",
    "pay as you earn real time information in the uk",
    "business structure database in the uk",
    "office for national statistics",
    "offcie for national statistics",
    "offcie for national statistics &",
    "offcie for national",
    "structure database",
    "business enterprise",
    "renewable energy",
    "designs and trade marks from",
    "designs and trade marks from intellectual property office",
    "maternal deaths",
    "national energy efficiency",
    "foreign direct investment",
    "racial disparity audit",
    "bespoke national council for voluntary organisations",
    "bespoke - national council for voluntary organisations",
}

PROVIDER_PARSE_ARTEFACTS = {
    "Survey, Census 2011 England and Wales",
}

COMMA_BEARING_DATASET_ALIASES = {
    re.compile(r"(?i)\blinked census,\s*hes and mortality data\b"): "Linked Census, HES and Mortality Data",
}

EXACT_COMPOUND_DATASET_SPLITS = {
    "Business Structure Database and Longitudinal Business Database": (
        "Business Structure Database (BSD)",
        "Longitudinal Business Database",
    ),
}

GEOGRAPHY_SUFFIX_FALLBACK_NAMES = {
    "benefits", "earnings", "income", "services", "trace",
}

DATASET_ALIASES = [
    # -- Explicit manual aliases for reviewed problem cases --
    # DWP/HMRC population-interaction dataset, held in the ONS SRS. Without
    # the expansion "RAPID dataset" normalises to "RAPID", which the
    # single-word short-name guard drops, losing the dataset entirely.
    (re.compile(r"(?i)^rapid(?: dataset)?$"), "Registration and Population Interaction Database (RAPID)"),
    # NISRA cross-government income dataset; same short-name problem.
    (re.compile(r"(?i)^cgiad(?:\s*20\d\d[-/](?:20)?\d\d)?$"), "Cross Government Income Administrative Dataset (CGIAD)"),
    (re.compile(r"(?i)^2011 census data welsh(?: residents)?$"), "Census Wales 2011"),
    (re.compile(r"(?i)^welsh census 2011$"), "Census Wales 2011"),
    (re.compile(r"(?i)^census 2011 welsh(?: records| residents)?$"), "Census Wales 2011"),
    (re.compile(r"(?i)^2011 census(?: data)?$"), "Census 2011"),
    (re.compile(r"(?i)^2021 \(welsh residents\)$"), "Census Wales 2021"),
    (re.compile(r"(?i)^2021 census data welsh(?: residents)?$"), "Census Wales 2021"),
    (re.compile(r"(?i)^census 2021 welsh(?: records)?$"), "Census Wales 2021"),
    (re.compile(r"(?i)^census \(2021\)$"), "Census 2021"),
    (re.compile(r"(?i)^2021 census$"), "Census 2021"),
    (re.compile(r"(?i)^2022 census$"), "Census 2022"),
    (re.compile(r"(?i)^2001 census$"), "Census 2001"),
    (re.compile(r"(?i)^2001 census: household sample of anonymised(?: records)?$"), "Census 2001 Household"),
    (re.compile(r"(?i)^census 2001 household(?: for the)?$"), "Census 2001 Household"),
    (re.compile(r"(?i)^(?:census )?2001 controlled(?: access microdata samples)?$"), "Census 2001 Individual"),
    (re.compile(r"(?i)^access microdata samples$"), "Census 2001 Individual"),
    (re.compile(r"(?i)^census 2001 individual$"), "Census 2001 Individual"),
    (re.compile(r"(?i)^census 2011 household$"), "Census 2011 Household"),
    (re.compile(r"(?i)^census 2011:\s*household$"), "Census 2011 Household"),
    (re.compile(r"(?i)^census 2011:\s*household sample$"), "Census 2011 Household Sample"),
    (re.compile(r"(?i)^secure census 2011 england and wales:\s*household sample$"), "Census 2011 Household Sample England and Wales"),
    (re.compile(r"(?i)^household sample scottish government:\s*secure census 2011 scotland$"), "Census 2011 Household Sample Scotland"),
    (re.compile(r"(?i)^census 2011 individual england and wales$"), "Census 2011 Individual England and Wales"),
    (re.compile(r"(?i)^census 2011 individual northern ireland$"), "Census 2011 Individual Northern Ireland"),
    (re.compile(r"(?i)^census 2011 individual scotland$"), "Census 2011 Individual Scotland"),
    (re.compile(r"(?i)^census 2011 individual secure sample in england and wales$"), "Census 2011 Individual Secure Sample England and Wales"),
    (re.compile(r"(?i)^census 2011 england and wales:\s*individual sample$"), "Census 2011 Individual Sample England and Wales"),
    (re.compile(r"(?i)^secure census 2011 origin\s*/\s*destination$"), "Census 2011 Origin-Destination"),
    (re.compile(r"(?i)^census 2011 origin\s*/\s*destination$"), "Census 2011 Origin-Destination"),
    (re.compile(r"(?i)^census 2011 origin-destination$"), "Census 2011 Origin-Destination"),
    (re.compile(r"(?i)^census 2011 origin/destination:\s*flow$"), "Census 2011 Origin-Destination Flow"),
    (re.compile(r"(?i)^2011 census:\s*aggregate$"), "Census 2011 Aggregate"),
    (re.compile(r"(?i)^2011 census ethnicity$"), "Census 2011 Ethnicity"),
    (re.compile(r"(?i)^census 2011 england$"), "Census 2011 England"),
    (re.compile(r"(?i)^census 2011 ni$"), "Census 2011 Northern Ireland"),
    (re.compile(r"(?i)^secure census 2011 england$"), "Census 2011 England"),
    (re.compile(r"(?i)^census 2011 e&w household structure for covid-19 models$"), "Census 2011 England and Wales Household Structure for COVID-19 Models"),
    (re.compile(r"(?i)^census 2011 england and wales household structure for covid-19 models$"), "Census 2011 England and Wales Household Structure for COVID-19 Models"),
    (re.compile(r"(?i)^census 2021 england and wales$"), "Census 2021 England and Wales"),
    (re.compile(r"(?i)^2021 census data welsh household$"), "Census Wales 2021 Household"),
    (re.compile(r"(?i)^indexed census 2021$"), "Census 2021 Indexed"),
    (re.compile(r"(?i)^census 2021 10% sample$"), "Census 2021 10% Sample"),
    (re.compile(r"(?i)^census 2021 comprehensive microdata \(c21cm\)$"), "Census 2021 Comprehensive Microdata"),
    (re.compile(r"(?i)^census 21 comprehensive microdata$"), "Census 2021 Comprehensive Microdata"),
    (re.compile(r"(?i)^census 2021 household secure microdata sample$"), "Census 2021 Household Secure Microdata Sample"),
    (re.compile(r"(?i)^census 2021 household secure microdata sample in england and wales$"), "Census 2021 Household Secure Microdata Sample England and Wales"),
    (re.compile(r"(?i)^census 2021 secure origin destination tables for england and wales$"), "Census 2021 Origin-Destination Tables England and Wales"),
    (re.compile(r"(?i)^census non response link study 2021 england and wales$"), "Census 2021 Non-Response Link Study England and Wales"),
    (re.compile(r"(?i)^census non response link study 2021 england and wales indexed$"), "Census 2021 Non-Response Link Study England and Wales Indexed"),
    (re.compile(r"(?i)^northern ireland census 2021 census microdata$"), "Northern Ireland Census 2021 Microdata"),
    (re.compile(r"(?i)^absences and english school census$"), "English School Census Absences"),
    (re.compile(r"(?i)^northern ireland school census$"), "Northern Ireland School Census"),
    (re.compile(r"(?i)^annual survey of hours and earnings linked to 2011 census$"), "Annual Survey of Hours and Earnings linked to Census 2011"),
    (re.compile(r"(?i)^annual survey of hours and earnings census 2011 linked$"), "Annual Survey of Hours and Earnings linked to Census 2011"),
    (re.compile(r"(?i)^annual survey of hours and earnings linked to 2011 census england and wales$"), "Annual Survey of Hours and Earnings linked to Census 2011 England and Wales"),
    (re.compile(r"(?i)^annual survey for hours and earnings / census 2011 linked datase$"), "Annual Survey of Hours and Earnings linked to Census 2011"),
    (re.compile(r"(?i)^2011 census linked to benefits and income$"), "Census 2011 linked to Benefits and Income"),
    (re.compile(r"(?i)^linked ni census-ashe$"), "Earnings and Employees Study (EES) 2011 - Northern Ireland"),
    (re.compile(r"(?i)^northern ireland census linked to ashe$"), "Earnings and Employees Study (EES) 2011 - Northern Ireland"),
    (re.compile(r"(?i)^earnings and employees study(?: \(ees\))?(?: 2011)?(?: northern ireland)?$"), "Earnings and Employees Study (EES) 2011 - Northern Ireland"),
    (re.compile(r"(?i)^nursing and midwifery council register - uk linked to census 2021$"), "Nursing and Midwifery Council Register linked to Census 2021"),
    (re.compile(r"(?i)^census 2011 and 2021 england and wales$"), "Census 2011 and Census 2021 England and Wales"),
    (re.compile(r"(?i)^census 2011 100% household and individual - england an$"), "Census 2011 Household and Individual England and Wales"),
    (re.compile(r"(?i)^integrated census microdata(?: .*)?$"), "Integrated Census Microdata"),
    (re.compile(r"(?i)^census data 1981$"), "Census 1981"),
    (re.compile(r"(?i)^census microdata 9% sample$"), "Census Microdata 9% Sample"),
    (re.compile(r"(?i)^census 2001$"), "Census 2001"),
    (re.compile(r"(?i)^ashe$"), "Annual Survey of Hours and Earnings (ASHE)"),
    (re.compile(r"(?i)^annual survey of hours$"), "Annual Survey of Hours and Earnings (ASHE)"),
    (re.compile(r"(?i)^annual survey of hours and earnings longitudinal(?: and linked to hmrc)?$"), "Annual Survey of Hours and Earnings Longitudinal"),
    (re.compile(r"(?i)^ashe longitudinal(?: data(?: england(?: and wales)?| great britain england)?)?$"), "Annual Survey of Hours and Earnings Longitudinal"),
    (
        re.compile(
            r"(?i)^(?:administrative data \| )?agricultural research collection"
            r"(?: \(ad\|arc\))?$"
        ),
        "Administrative Data | Agricultural Research Collection (AD|ARC)",
    ),
    (
        re.compile(r"(?i)^ad\|arc phase 2 - census 21 unlinked$"),
        "Administrative Data | Agricultural Research Collection (AD|ARC)",
    ),
    (
        re.compile(r"(?i)^education and child health insights from linked(?: data)?$"),
        "Education and Child Health Insights from Linked Data (ECHILD)",
    ),
    (
        re.compile(r"(?i)^education and child health insights from linked data research data$"),
        "Education and Child Health Insights from Linked Data (ECHILD)",
    ),
    (
        re.compile(r"(?i)^education and child health insights from linked data research database$"),
        "Education and Child Health Insights from Linked Data (ECHILD)",
    ),
    (re.compile(r"(?i)^annual business survey$"), "Annual Business Survey (ABS)"),
    (re.compile(r"(?i)^annual population survey$"), "Annual Population Survey (APS)"),
    (re.compile(r'(?i)^annual population survey\s*"*\s*aps persons$'), "Annual Population Survey Persons"),
    (re.compile(r"(?i)^annual population survey persons?$"), "Annual Population Survey Persons"),
    (re.compile(r"(?i)^annual survey of hours and earnings$"), "Annual Survey of Hours and Earnings (ASHE)"),
    (re.compile(r"(?i)^business enterprise research and development(?: england)?$"), "Business Enterprise Research and Development (BERD)"),
    (re.compile(r"(?i)^business insights and conditions survey$"), "Business Insights and Conditions Survey (BICS)"),
    (re.compile(r"(?i)^business impact of covid[-\s]?19(?: survey)?$"), "Business Insights and Conditions Survey (BICS)"),
    (re.compile(r"(?i)^business structure database$"), "Business Structure Database (BSD)"),
    (re.compile(r"(?i)^business register and employment survey$"), "Business Register and Employment Survey (BRES)"),
    (re.compile(r"(?i)^crime survey for england and wales$"), "Crime Survey for England and Wales (CSEW)"),
    (re.compile(r"(?i)^covid-19 infection survey$"), "COVID-19 Infection Survey (CIS)"),
    (re.compile(r"(?i)^covid-19 schools infection survey linked to test and trace$"), "COVID-19 Schools Infection Survey linked to Test and Trace"),
    (re.compile(r"(?i)^inter-departmental business register$"), "Inter-Departmental Business Register (IDBR)"),
    (re.compile(r"(?i)^labour force survey$"), "Labour Force Survey (LFS)"),
    (re.compile(r"(?i)^living costs and food survey$"), "Living Costs and Food Survey (LCF)"),
    (re.compile(r"(?i)^longitudinal education outcomes$"), "Longitudinal Education Outcomes (LEO)"),
    (re.compile(r"(?i)^longitudinal education$"), "Longitudinal Education Outcomes (LEO)"),
    (re.compile(r"(?i)^longitudinal small business survey$"), "Longitudinal Small Business Survey (LSBS)"),
    (re.compile(r"(?i)^management and expectations survey$"), "Management and Expectations Survey (MES)"),
    (re.compile(r"(?i)^new earnings survey$"), "New Earnings Survey (NES)"),
    (re.compile(r"(?i)^british household panel(?: survey)?$"), "Understanding Society"),
    (re.compile(r"(?i)^ons longitudinal study$"), "ONS Longitudinal Study (LS)"),
    (re.compile(r"(?i)^longitudinal study$"), "ONS Longitudinal Study (LS)"),
    (re.compile(r"(?i)^longitudinal study of england and wales$"), "ONS Longitudinal Study (LS)"),
    (re.compile(r"(?i)^longitudinal study 1971$"), "ONS Longitudinal Study 1971"),
    (re.compile(r"(?i)^opinions and lifestyle survey$"), "Opinions and Lifestyle Survey (OPN)"),
    (re.compile(r"(?i)^uk innovation survey$"), "UK Innovation Survey (UKIS)"),
    (re.compile(r"(?i)^universities and colleges admissions service(?: \(UCAS\))?$"), "Universities and Colleges Admissions Service (UCAS)"),
    (re.compile(r"(?i)^wealth and assets survey$"), "Wealth and Assets Survey (WAS)"),
    (re.compile(r"(?i)^education outcomes linkage \(EOL\)$"), "EOL"),
    (
        re.compile(
            r"(?i)^decision maker panel - business insights and conditions "
            r"survey matched(?: data)?$"
        ),
        "Decision Maker Panel matched to Business Insights and Conditions Survey UK",
    ),
    (
        re.compile(r"(?i)^united kingdom time use survey$"),
        "United Kingdom Time Use Survey (UKTUS)",
    ),
    (
        re.compile(r"(?i)^smart energy research lab: statistical data$"),
        "Smart Energy Research Lab: Statistical Data",
    ),
    # The unit-level household panel (UKDS SN 8666), distinct from the
    # aggregate Statistical Data product above.
    (
        re.compile(r"(?i)^smart energy research lab observatory data$"),
        "Smart Energy Research Lab Observatory Data",
    ),
    # "Our Future": DfE's second LSYPE cohort, not Next Steps (LSYPE1).
    (
        re.compile(r"(?i)^longitudinal study of young (?:people|persons) in england (?:2|cohort 2)$"),
        "Longitudinal Study of Young People in England Cohort 2 (LSYPE2)",
    ),
    # ONS and Home Office linked-data study of resettled refugees.
    (
        re.compile(r"(?i)^refugee integration outcomes cohort study$"),
        "Refugee Integration Outcomes (RIO) Cohort Study",
    ),
    (re.compile(r"(?i)^workplace employment relations study$"), "Workplace Employment Relations Study (WERS)"),
    (re.compile(r"(?i)^interdepartmental business register$"), "Inter-Departmental Business Register (IDBR)"),
    (re.compile(r"(?i)^registered deaths$"), "Death Registrations"),
    (re.compile(r'(?i)^community innovation survey\s*"\s*united kingdom innovation survey\b.*$'), "UK Innovation Survey (UKIS)"),
    # -- LEO --
    # Northern Ireland's LEO is a separate NISRA product (see LEO NI in the
    # reference); it must not fall through to the England catch-all below.
    (re.compile(r"(?i)^longitudinal education outcomes[\s-]*(?:northern ireland|ni)\b.*"), "Longitudinal Education Outcomes Northern Ireland (LEO NI)"),
    (re.compile(r"(?i)^leo[\s-]*ni$"), "Longitudinal Education Outcomes Northern Ireland (LEO NI)"),
    (re.compile(r"(?i)^longitudinal education outcomes.*"), "Longitudinal Education Outcomes (LEO)"),
    (re.compile(r"(?i)^leo\b.*"), "Longitudinal Education Outcomes (LEO)"),
    # -- ASHE --
    (re.compile(r"(?i)^annual survey (?:for|of) hours and earnings$"), "Annual Survey of Hours and Earnings (ASHE)"),
    (re.compile(r"(?i)^annual survey (?:for|of) hours and earnings \(ASHE\)$"), "Annual Survey of Hours and Earnings (ASHE)"),
    (re.compile(r"(?i)^annual survey (?:for|of) hours and earnings longitudinal(?:\s.*)?$"), "Annual Survey of Hours and Earnings Longitudinal"),
    (re.compile(r"(?i)^annual survey (?:for|of) hours and earnings\s*/\s*census(?:\s.*)?$"), "Annual Survey of Hours and Earnings linked to Census 2011"),
    # -- BRES --
    (re.compile(r"(?i)^business register (?:and )?employment surveys?(?:\s*\(BRES\))?$"), "Business Register and Employment Survey (BRES)"),
    # -- Monthly wages survey --
    (re.compile(r"(?i)^monthly wages? and salari?(?:y|es) surveys?$"), "Monthly Wages and Salary Survey"),
    # -- Employer skills survey --
    (re.compile(r"(?i)^employer skills? surveys?$"), "Employer Skills Survey"),
    (re.compile(r"(?i)^national employers? skills? survey.*"), "National Employer Skills Survey"),
    # -- Wealth and Assets Survey --
    (re.compile(r"(?i)^wealth and assets? survey$"), "Wealth and Assets Survey (WAS)"),
    # -- Living Costs and Food Survey --
    (re.compile(r"(?i)^living costs? and food surveys?$"), "Living Costs and Food Survey (LCF)"),
    (re.compile(r"(?i)^safeguarded living costs? and food surveys?$"), "Safeguarded Living Costs and Food Survey"),
    # -- UK Manufacturers Sales (apostrophe, special char, and spacing variants) --
    (re.compile(r"(?i)^products of the european community$"), "UK Manufacturers' Sales by Product Survey"),
    (re.compile(r"(?i)^uk manufacturers['\u2019\u00e8\u00b4]?\s*(?:['\u2019]?\s*)sales by products? survey"), "UK Manufacturers' Sales by Product Survey"),
    # -- Death registrations base forms --
    (re.compile(r"(?i)^births? registrations?$"), "Birth Registrations in England and Wales"),
    (re.compile(r"(?i)^deaths? registrations?$"), "Death Registrations"),
    (re.compile(r"(?i)^deaths? registrations?\s+(?:in\s+)?england and wales$"), "Death Registrations in England and Wales"),
    (re.compile(r"(?i)^deaths? registrations?\s+(?:in\s+)?england and wales\s+indexed$"), "Death Registrations in England and Wales Indexed"),
    (re.compile(r"(?i)^(?:ons )?deaths? registrations? finalised$"), "Death Registrations Finalised"),
    (re.compile(r"(?i)^(?:ons )?deaths? registrations?$"), "Death Registrations"),
    (re.compile(r"(?i)^births? registrations?\s+(?:in\s+)?england and wales$"), "Birth Registrations in England and Wales"),
    # (Death registration data provisional monthly extracts — handled below at line ~179)
    # -- International Trade in Services --
    (re.compile(r"(?i)^international trade in services(?:\s+survey)?$"), "International Trade in Services"),
    (re.compile(r"(?i)^annual international trade in services(?:\s+survey)?$"), "Annual International Trade in Services"),
    (re.compile(r"(?i)^annual outward foreign direct investment survey$"), "Annual Foreign Direct Investment Survey"),
    # -- Capital Stock --
    (re.compile(r"(?i)^capital stocks?$"), "Capital Stock Dataset"),
    # -- Opinions and Lifestyle Survey --
    (re.compile(r"(?i)^(?:ONS )?opinions and lifestyle survey$"), "Opinions and Lifestyle Survey (OPN)"),
    # -- Coronavirus social impacts --
    (re.compile(r"(?i)^coronavirus and the social impacts? on (?:Great Britain|GB)$"), "Coronavirus and the Social Impacts on Great Britain"),
    (re.compile(r"(?i)^coronavirus and the social(?:\s+impacts?\s+on)?$"), "Coronavirus and the Social Impacts on Great Britain"),
    # -- Quarterly Acquisitions survey --
    (re.compile(r"(?i)^quarterly a[cq]uisitions and disposals of capital assets survey"), "Quarterly Acquisitions and Disposals of Capital Assets Survey"),
    # -- Inter-Departmental Business Register --
    (re.compile(r"(?i)^longitudinal inter[- ]?departmental business register"), "Longitudinal Inter-Departmental Business Register"),
    (re.compile(r"(?i)^linked trade[- ]in[- ]goods/inter[- ]?departmental business register$"), "Linked Trade-in-Goods/Inter-Departmental Business Register"),
    (re.compile(r"(?i)^linked trade-in-goods/idbr dataset$"), "Linked Trade-in-Goods/IDBR"),
    # -- Annual Respondents Database --
    (re.compile(r"(?i)^annual respondents? database\s*(?:\(ARD\s*[X2x]\))?$"), "Annual Respondents Database"),
    (re.compile(r"(?i)^annual respondents? database\s*(?:ARD\s*)?[Xx]$"), "Annual Respondents Database X"),
    (re.compile(r"(?i)^annual respondents? database\s*[Xx]\s*\(ARD\s*[Xx]\)$"), "Annual Respondents Database X"),
    (re.compile(r"(?i)^annual respondents? database\s*(?:ARD\s*)?2$"), "Annual Respondents Database 2"),
    (re.compile(r"(?i)^annual respondents? database\s*(?:\(ARD\s*2\))$"), "Annual Respondents Database 2"),
    # -- Broad Economy Sales --
    (re.compile(r"(?i)^(?:broad|board) economy sales and exports"), "Broad Economy Sales and Exports"),
    # -- Mergers and Acquisitions --
    (re.compile(r"(?i)^(?:RETIRED )?mergers and acquisitions(?:\s+survey)?$"), "Mergers and Acquisitions Survey"),
    # -- Consumer Prices --
    (re.compile(r"(?i)^consumer (?:and retail )?prices? (?:indices|indicies|index)$"), "Consumer Prices Index"),
    # -- E-Commerce Survey --
    (re.compile(r"(?i)^E-Commerce surveys?$"), "E-Commerce Survey"),
    (re.compile(r"(?i)^E-Commerce and digital economy survey$"), "E-Commerce and Digital Economy Survey"),
    # -- GRADE --
    (re.compile(r"(?i)^GRading and Admissions Data England"), "GRading and Admissions Data England (GRADE)"),
    # -- Teacher workforce / time-use studies --
    (re.compile(r"(?i)^working lives of teachers and leaders$"), "Working Lives of Teachers and Leaders Survey"),
    (re.compile(r"(?i)^online time use(?: survey)?$"), "Online Time Use Survey (OTUS)"),
    # -- Household/economic statistical outputs with observed shortened titles --
    (re.compile(r"(?i)^effects of tax and benefits$"), "Effects of Taxes and Benefits on Household Income"),
    (re.compile(r"(?i)^statutory homelessness flows england$"), "Statutory Homelessness Flows - England"),
    (re.compile(r"(?i)^monthly inquiry into the distributive and services sector$"), "Monthly Inquiry into the Distributive and Services Sector (MIDSS)"),
    (re.compile(r"(?i)^monthly production inquiry$"), "Monthly Production Inquiry (MPI)"),
    # -- Prices survey Microdata --
    (re.compile(r"(?i)^prices survey microdata"), "Prices Survey Microdata"),
    # -- Death registration data provisional monthly extracts (various dash/space styles) --
    (re.compile(r"(?i)^death registration\s*(?:data)?\s*[-\s]*provisional monthly extracts"), "Death Registration Data - Provisional Monthly Extracts"),
    # -- Business Structure Database Longitudinal --
    (re.compile(r"(?i)^business structure database \(BSD\)$"), "Business Structure Database (BSD)"),
    (re.compile(r"(?i)^business structure database[\s:/-]+longitudinal$"), "Business Structure Database Longitudinal"),
    (re.compile(r"(?i)^longitudinal business structure database$"), "Business Structure Database Longitudinal"),
    # -- Business Enterprise Research (and)? Development --
    (re.compile(r"(?i)^business enterprise research (?:and )?development$"), "Business Enterprise Research and Development (BERD)"),
    # -- DBT prefix leaking into dataset name --
    (re.compile(r"(?i)^DBT:\s*"), None),
    # -- Bespoke prefix leaking into canonical survey names --
    (re.compile(r"(?i)^bespoke management and expectations survey$"), "Management and Expectations Survey (MES)"),
    # -- Annual gas and electricity consumption --
    (re.compile(r"(?i)^annual gas and electricity consumption at (?:the )?meter level$"), "Annual Gas and Electricity Consumption at Meter Level"),
    # -- Growing Up in England dash variants --
    (re.compile(r"(?i)^growing up in england wave 1$"), "Growing Up in England Wave 1 (GUIE)"),
    (re.compile(r"(?i)^growing up in england wave 2$"), "Growing Up in England Wave 2 (GUIE)"),
    (re.compile(r"(?i)^growing up in england wave 2\s*[-\s]+exclusions$"), "Growing Up in England Wave 2 - Exclusions"),
    (re.compile(r"(?i)^growing up in england wave 2\s*[-\s]+children in need$"), "Growing Up in England Wave 2 (GUIE)"),
    # -- Linked Census and death (truncated) --
    (re.compile(r"(?i)^linked census and death$"), "Linked Census and Death Occurrences"),
    (re.compile(r"(?i)^linked census and death occurrences$"), "Linked Census and Death Occurrences"),
    (re.compile(r"(?i)^linked census,\s*hes and mortality$"), "Linked Census, HES and Mortality Data"),
    (re.compile(r"(?i)^linked census,\s*hes and mortality data$"), "Linked Census, HES and Mortality Data"),
    # -- MoJ Data First shorthand and register codes --
    (re.compile(r"(?i)^family man$"), "MoJ Data First Family Court"),
    (re.compile(r"(?i)^family court\s*\(FACO\)$"), "MoJ Data First Family Court"),
    (re.compile(r"(?i)^magistrates court\s*\(MACO\)$"), "MoJ Data First Magistrates Court Defendant"),
    (re.compile(r"(?i)^crown court\s*\(CRCO\)$"), "MoJ Data First Crown Court Defendant"),
    (re.compile(r"(?i)^prisoner custodial journey(?: dataset)?\s*\(PRIS\)$"), "MoJ Data First Prisoner Custodial Journey"),
    (
        re.compile(
            r"(?i)^MOJDF\s+cross\s+justice\s+linking\s*"
            r"\(Cross-Justice System Linking dataset\)"
            r"(?:\s+and\s+MAGS\s+CROWN\s+JOURNEY)?$"
        ),
        "MoJ Data First Cross-Justice System Linking Dataset",
    ),
    (re.compile(r"(?i)^moj data first cross-justice system linking dataset england and wales$"), "MoJ Data First Cross-Justice System Linking Dataset"),
    (re.compile(r"(?i)^moj data first cross-justice system linking$"), "MoJ Data First Cross-Justice System Linking Dataset"),
    (re.compile(r"(?i)^administrative data \| agriculture research collection$"), "Administrative Data | Agricultural Research Collection (AD|ARC)"),
    (re.compile(r"(?i)^annual survey of hours and earnings linked to paye and self-assessment(?: data)?(?: great britain)?$"), "Annual Survey of Hours and Earnings linked to PAYE and Self-Assessment"),
    # -- ONS COVID-19 Weekly Opinions Survey --
    (re.compile(r"(?i)^(?:ONS )?COVID-19 Weekly Opinions Survey$"), "COVID-19 Weekly Opinions Survey"),
    # -- KIntegrated Data Service (leading K artifact) --
    (re.compile(r"(?i)^KIntegrated Data Service"), "Integrated Data Service"),
    # -- Department for Education prefix leak --
    (re.compile(r"(?i)^Department for Education:?\s*"), None),
    # -- Bespoke NCVO --
    (re.compile(r"(?i)^bespoke\s*-?\s*national council for voluntary organisations?$"), "Bespoke National Council for Voluntary Organisations"),
    # -- EOL --
    (re.compile(r"(?i)^eol(?:\s+dataset)?(?:\s*\(\d{4}[-\u2013]\d{4}\))?$"), "EOL"),
    # -- ABS with household suffix --
    (re.compile(r"(?i)^annual business survey household$"), "Annual Business Survey (ABS)"),
    (re.compile(r"(?i)^annual business survey in great britain$"), "Annual Business Survey (ABS)"),
    # -- MoJ Data First Prisoner Custodial Journey Level --
    (re.compile(r"(?i)^moj data first prisoner custodial journey(?:\s+level)?$"), "MoJ Data First Prisoner Custodial Journey"),
]

TRUNCATION_HINTS = (
    "datase",
    "england an",
    "for the",
)

REVIEW_CLEARED_ALIASES = {
    "annual survey for hours and earnings / census 2011 linked datase",
    "census 2011 100% household and individual - england an",
    "2022 census",
}

MULTI_DATASET_PATTERNS = (
    re.compile(r";"),
    re.compile(r"\b[A-Z]{3,}\);"),
)

ESCAPED_PROVIDER_COMPOUND_PATTERNS = (
    re.compile(r"\bEconomic and Social Research Council\s*:", re.IGNORECASE),
    re.compile(r"\bDBT\s*:", re.IGNORECASE),
    re.compile(r"\bDepartment For Education\s*:", re.IGNORECASE),
    re.compile(r"\bCompanies House\s*-\s*Census\s+\d{4}\b", re.IGNORECASE),
)

UNUSUAL_PUNCTUATION_RE = re.compile(r"[:;/]{2,}|[()]{2,}")


def _repair_known_text_corruption(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = text.replace("\u00ad", "")
    text = re.sub(r"\s*_x000D_\s*", " ", text, flags=re.IGNORECASE)
    text = text.replace("\u00c3\u008d \u00be", ";")
    text = text.replace("\u02dcLevelling Up\"", "\"Levelling Up\"")
    text = re.sub(r"\s*\u02dcBrain Drain\s*\u2122", " \"Brain Drain\"", text)
    text = re.sub(r"\s*\u2122\s*s\b", "'s", text)
    text = re.sub(r"\s*\u2122(?=\s|$)", "'", text)
    text = text.replace("\u00b4", "'")
    text = re.sub(r"(?<=21st Century)\s+\u201c\s+(?=Chapter\b)", " \u2013 ", text)
    # 2026/014 lost "Business " from the first dataset and had the second
    # broken mid-word ("udinal Busin ess"). The record is an ONS business-data
    # project naming the Business Structure Database and the Longitudinal
    # Business Database; without this both fragments parse to nothing.
    text = text.replace(
        "Structure Database - UK, udinal Busin ess Database - UK",
        "Business Structure Database - UK, Longitudinal Business Database - UK",
    )
    return text


def _decode_html_entities(text: str) -> str:
    return html.unescape(text.replace("&amp,", "&"))


def _clean_title_text(raw: str) -> str:
    text = _repair_known_text_corruption(str(raw))
    text = _decode_html_entities(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _clean_datasets_text(raw: str) -> str:
    text = _repair_known_text_corruption(str(raw))
    # _x000D_ is Excel's escaped carriage return: a line break between provider
    # lines, as in the researcher cleaner. Read as a space, it joined two
    # provider lines into one (2026/177, 2026/200).
    text = re.sub(r"\s*_x000D_\s*(?=,)", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*_x000D_\s*", "\n", text, flags=re.IGNORECASE)
    # UK Data Service catalogue titles end ", 2004-2022: Secure Access". The
    # colon would otherwise read as a provider header (2026/179, 2026/200).
    text = re.sub(
        r"(?i),\s*\d{4}\s*[-–—]\s*\d{4}\s*:\s*Secure Access\b",
        "",
        text,
    )
    text = _decode_html_entities(text)
    text = re.sub(r"<[^>]+>", " ", text)
    # In 2026/123 this is a dataset with a wave qualifier, not a provider
    # header; removing only this exact qualifier preserves the ONS provider for
    # both Understanding Society and the following Wealth and Assets Survey.
    text = re.sub(
        r"(?i)\bUnderstanding Society:\s*Waves 1-15\b",
        "Understanding Society",
        text,
    )
    text = text.replace("\r", "\n")
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    text = DATASET_PROVIDER_RE.sub(
        lambda m: "\n" if m.start() > 0 else "", text
    )
    return text.strip()


def _split_dataset_parts(rest: str) -> list[str]:
    protected = rest.strip()
    protected_values: dict[str, str] = {}
    for i, (pattern, canonical) in enumerate(COMMA_BEARING_DATASET_ALIASES.items()):
        token = f"__DATASET_COMMA_ALIAS_{i}__"
        protected = pattern.sub(token, protected)
        protected_values[token] = canonical

    parts = re.split(r"\s*,\s*|\s*;\s*|\s+&\s+", protected)
    expanded: list[str] = []
    for part in parts:
        cleaned = part.strip(" ,;:")
        if not cleaned:
            continue
        cleaned = protected_values.get(cleaned, cleaned)
        expanded.extend(EXACT_COMPOUND_DATASET_SPLITS.get(cleaned, (cleaned,)))
    return expanded


def _is_valid_dataset_fragment(name: str) -> bool:
    cleaned = name.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    bare = re.sub(r"[^A-Za-z0-9]+", "", cleaned)
    if lowered in INVALID_DATASET_FRAGMENTS:
        return False
    if re.fullmatch(r"(19|20)\d{2}", cleaned):
        return False
    if len(cleaned.split()) == 1 and len(bare) <= 8 and cleaned not in ALLOWED_SHORT_DATASET_NAMES:
        return False
    return True


def _basic_cleanup(name: str) -> str:
    name = name.strip()
    if not name:
        return name

    name = (
        name
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u00a0", " ")
        .replace("\u00ad", "")
        .replace("\u2122", "'")
    )
    name = re.sub(r"\s+", " ", name).strip()
    name = name.rstrip(".,;:'\"&")
    return name


def _apply_systematic_normalisation(name: str) -> str:
    original = name
    if re.fullmatch(
        r"(?i)education and child health insights from linked data research data(?:base)?",
        name.strip(),
    ):
        return "Education and Child Health Insights from Linked Data (ECHILD)"

    # "Data" is semantic here, unlike the generic trailing noise removed
    # below, so preserve the complete reviewed product title.
    if name.casefold() == "smart energy research lab: statistical data".casefold():
        return "Smart Energy Research Lab: Statistical Data"
    if name.casefold() == "smart energy research lab observatory data":
        return "Smart Energy Research Lab Observatory Data"

    name = re.sub(
        r"\s*-\s*(UK|GB|Great Britain|England|England and Wales|Wales|Scotland|Northern Ireland)\s*$",
        "",
        name,
        flags=re.IGNORECASE,
    ).strip()
    if name.lower() in GEOGRAPHY_SUFFIX_FALLBACK_NAMES:
        name = original

    noise_re = re.compile(r"\s+(?:data|dataset|datasets|statistics|records?)\s*$", re.IGNORECASE)
    prev = None
    while name != prev:
        prev = name
        name = noise_re.sub("", name).strip()

    geo_nodash = re.sub(r"\s+(UK|GB)\s*$", "", name).strip()
    if geo_nodash and geo_nodash.lower() not in GEOGRAPHY_SUFFIX_FALLBACK_NAMES and len(geo_nodash) > 5:
        name = geo_nodash

    # Strip trailing year-ranges: "(1997-2024)", "2005-2022", "1973 onwards)", "(2004-2023 secure access)"
    name = re.sub(r"\s*\(?\d{4}\s*[-\u2013]\s*\d{4}(?:\s*\))?\s*$", "", name).strip()
    name = re.sub(r"\s*\(?\d{4}\s+onwards\)?\s*$", "", name).strip()
    name = re.sub(r"\s*\(\d{4}[-\u2013]\d{4}\s+secure access\)\s*$", "", name).strip()

    name = re.sub(r"(?i)^MOJ\b", "MoJ", name)
    name = re.sub(r"(?i)^RETIRED\s+MOJ\b", "RETIRED MoJ", name)
    name = re.sub(
        r"(?i)^(RETIRED\s+)?Ministry of Justice Data First\b",
        lambda m: (m.group(1).upper() if m.group(1) else "") + "MoJ Data First",
        name,
    )
    name = re.sub(
        r"(?i)^(RETIRED\s+)?Data First\b",
        lambda m: (m.group(1).upper() if m.group(1) else "") + "MoJ Data First",
        name,
    )

    moj_match = re.match(r"^((?:RETIRED )?MoJ Data First )(.*)", name)
    if moj_match:
        name = moj_match.group(1) + moj_match.group(2).title()

    name = re.sub(r"(?i)\bCovid[\s-]*19\b", "COVID-19", name)
    name = re.sub(r"(?i)\bE[\s-]+[Cc]ommerce\b", "E-Commerce", name)
    name = re.sub(r"\bPopulationSurvey\b", "Population Survey", name)
    name = name.replace("Developement", "Development")
    name = name.replace("Probabation", "Probation")
    name = re.sub(r"\bAquisitions\b", "Acquisitions", name)
    name = re.sub(r"\bLongit?udunal\b", "Longitudinal", name)
    name = re.sub(r"\bLongistudinal\b", "Longitudinal", name)
    name = re.sub(r"\bLongitduinal\b", "Longitudinal", name)
    name = re.sub(r"\bIndicies\b", "Indices", name)
    name = re.sub(r"Surv\s+ey\b", "Survey", name)
    name = re.sub(r"Busin\s+ess\b", "Business", name)
    name = re.sub(r"InnovationSurvey\b", "Innovation Survey", name)
    name = re.sub(r"\bInter\s?Departmental\b", "Inter-Departmental", name)
    name = re.sub(r"Inter-Departmental-Business-Register", "Inter-Departmental Business Register", name)

    lfs_match = re.match(r"^(Labour Force Survey)\s*[-(/]?\s*(Person|Household|Longitudinal)s?\)?(.*)", name)
    if lfs_match:
        name = f"{lfs_match.group(1)} {lfs_match.group(2)}{lfs_match.group(3)}"

    aps_match = re.match(r"^(Annual Population Survey)\s*[-(/]?\s*(Person|Household)\)?(.*)", name)
    if aps_match:
        name = f"{aps_match.group(1)} {aps_match.group(2)}{aps_match.group(3)}"

    # Understanding Society sub-type delimiter: "- BHPS" / "- UKHLS" → "BHPS" / "UKHLS"
    us_match = re.match(r"^(Understanding Society)\s*-\s*(BHPS|UKHLS)\b(.*)", name)
    if us_match:
        name = f"{us_match.group(1)} {us_match.group(2)}{us_match.group(3)}"

    # ONS prefix on Longitudinal Study
    name = re.sub(r"^ONS Longitudinal Study of England and Wales$", "Longitudinal Study of England and Wales", name)

    name = re.sub(r"\bWell-?[Bb]eing\b", "Well-Being", name)
    name = re.sub(r"^(Annual Population) Surveys$", r"\1 Survey", name)
    name = re.sub(r"^(Living Costs and Food) Surveys$", r"\1 Survey", name)

    lower = name.lower()
    case_canonical = {
        "business structure database": "Business Structure Database",
        "annual population survey": "Annual Population Survey",
        "annual purchases survey": "Annual Purchases Survey",
        "low carbon and renewable energy economy survey": "Low Carbon and Renewable Energy Economy Survey",
        "business enterprise research and development": "Business Enterprise Research and Development",
    }
    if lower in case_canonical:
        name = case_canonical[lower]

    name = re.sub(r"(?i)\blinked with\b", "linked to", name)
    name = re.sub(r"(?i)\bLinked to\b", "linked to", name)
    name = re.sub(r"(?i)\bself[- ]assessment\b", "Self-Assessment", name)
    name = re.sub(r"(?i)\bcross[- ]justice system linking\b", "Cross-Justice System Linking", name)
    return name


def _looks_compound_or_linked(name: str) -> bool:
    if any(pattern.search(name) for pattern in MULTI_DATASET_PATTERNS):
        return True
    if any(pattern.search(name) for pattern in ESCAPED_PROVIDER_COMPOUND_PATTERNS):
        return True
    return False


def _has_truncation_hint(raw: str) -> bool:
    lowered = raw.lower().strip()
    return any(lowered.endswith(hint) for hint in TRUNCATION_HINTS)


def _looks_unresolved(raw: str, canonical: str, match_type: str) -> bool:
    lowered = raw.lower()
    if lowered in REVIEW_CLEARED_ALIASES:
        return False
    if match_type == "unresolved":
        return True
    year_only_census = re.fullmatch(r"(19|20)\d{2}\s+census", lowered)
    if year_only_census and lowered not in {"2001 census", "2011 census", "2021 census"}:
        return True
    if _has_truncation_hint(raw):
        return True
    if any(pattern.search(raw) for pattern in MULTI_DATASET_PATTERNS):
        return True
    if UNUSUAL_PUNCTUATION_RE.search(raw):
        return True
    if canonical == raw and ("..." in raw or "  " in raw):
        return True
    return False


def describe_dataset_normalisation(raw_name: str) -> dict[str, object]:
    raw = raw_name.strip()
    if not raw:
        return {
            "raw_dataset": raw_name,
            "canonical_dataset_name": raw,
            "match_type": "identity",
            "needs_review": 0,
        }

    cleaned = _basic_cleanup(raw)
    system_normalised = _apply_systematic_normalisation(cleaned)

    if _looks_compound_or_linked(raw):
        needs_review = 1
        return {
            "raw_dataset": raw,
            "canonical_dataset_name": system_normalised,
            "match_type": "compound_or_multi_dataset",
            "needs_review": needs_review,
        }

    for pattern, canonical in DATASET_ALIASES:
        match = pattern.match(system_normalised)
        if not match:
            continue
        if canonical is not None:
            match_type = "alias"
            final_name = canonical
        else:
            remainder = system_normalised[match.end():].strip()
            final_name = remainder if remainder else system_normalised
            match_type = "normalised_format"
        needs_review = 1 if _looks_unresolved(raw, final_name, match_type) else 0
        return {
            "raw_dataset": raw,
            "canonical_dataset_name": final_name,
            "match_type": match_type,
            "needs_review": needs_review,
        }

    if system_normalised != raw:
        match_type = "normalised_format"
        final_name = system_normalised
    elif _looks_unresolved(raw, raw, "identity"):
        match_type = "unresolved"
        final_name = raw
    else:
        match_type = "identity"
        final_name = raw

    needs_review = 1 if _looks_unresolved(raw, final_name, match_type) else 0
    return {
        "raw_dataset": raw,
        "canonical_dataset_name": final_name,
        "match_type": match_type,
        "needs_review": needs_review,
    }


def normalise_dataset_name(name: str) -> str:
    meta = describe_dataset_normalisation(name)
    return str(meta["canonical_dataset_name"])


def dataset_family_for(canonical_name: str) -> str | None:
    if not canonical_name:
        return None

    name = canonical_name.strip()
    lowered = name.lower()

    if ";" in name:
        if lowered.startswith("moj data first"):
            return "Data First"
        return None

    if "covid-19" in lowered:
        return "COVID-19"

    if (
        lowered.startswith("census ")
        or lowered.startswith("census wales ")
        or lowered.startswith("northern ireland census ")
        or lowered.startswith("integrated census microdata")
        or lowered.startswith("census microdata ")
    ):
        return "Census"

    if lowered == "linked census and death occurrences":
        return "Census"

    if lowered in {
        "death registrations",
        "death registrations in england and wales",
        "death registrations in england and wales indexed",
        "death registrations finalised",
        "ons death registrations",
    }:
        return "Death Registrations"

    if "school census" in lowered:
        return "School Census"

    if lowered.startswith("annual business survey"):
        return "ABS"

    if lowered.startswith("annual population survey"):
        return "APS"

    if "labour force survey" in lowered or lowered.startswith("quarterly labour force survey") or lowered.startswith("longitudinal labour force survey"):
        return "Labour Force Survey"

    if lowered.startswith("growing up in england wave"):
        return "GUIE"

    if lowered.startswith("annual survey of hours and earnings linked to paye and self-assessment"):
        return "ASHE"

    if lowered.startswith("annual survey of hours and earnings linked to census"):
        return "ASHE-linked"

    if (
        lowered == "annual survey of hours and earnings (ashe)"
        or lowered.startswith("ashe longitudinal")
        or lowered.startswith("annual survey of hours and earnings")
        or lowered.startswith("annual survey for hours and earnings")
    ):
        return "ASHE"

    if lowered.startswith("longitudinal education outcomes northern ireland"):
        return None
    if lowered.startswith("longitudinal education outcomes"):
        return "LEO"

    if lowered.startswith("moj data first"):
        return "Data First"

    if lowered.startswith("retired moj data first"):
        return "Data First"

    if (
        lowered.startswith("administrative data | agricultural research collection")
        or lowered.startswith("bespoke admin data - agricultural research collection")
        or lowered.startswith("bespoke admin data: agricultural research collection")
    ):
        return "AD|ARC"

    if (
        lowered.startswith("understanding society")
        or lowered.startswith("uk household longitudinal study")
        or "bhps" in lowered
    ):
        return "Understanding Society"

    return None


def _yield_dataset_parts(line: str, provider: str, rest: str):
    for part in _split_dataset_parts(rest):
        if _is_valid_dataset_fragment(part):
            yield line, provider, part


# Dataset titles that themselves contain a colon ("Annual Population Survey:
# Well-Being"). When one starts a wrapped line under an existing provider header
# it is a dataset, not a new provider (2026/064).
DATASET_TITLE_WITH_COLON_RE = re.compile(r"(?i)^annual population survey\s*:")

# "Understanding Society: <component>" lines name an Understanding Society
# dataset, not a provider. The full title is kept as the dataset and the
# provider is ISER, which owns the study, whichever header precedes the line.
# Datasets after it on the line, and on the lines that follow, continue the
# preceding header unless they are Understanding Society datasets themselves
# (2023/234 lists ONS surveys after the Innovation Panel).
UNDERSTANDING_SOCIETY_TITLE_RE = re.compile(r"(?i)^understanding society\s*:")
UNDERSTANDING_SOCIETY_PROVIDER = "Institute for Social and Economic Research"


def _understanding_society_line_entries(line: str, header_provider: str):
    parts = [part for part in _split_dataset_parts(line) if _is_valid_dataset_fragment(part)]
    for index, part in enumerate(parts):
        is_study_dataset = index == 0 or (
            dataset_family_for(normalise_dataset_name(part)) == "Understanding Society"
        )
        provider = UNDERSTANDING_SOCIETY_PROVIDER if is_study_dataset else header_provider
        yield line, provider, part


def iter_dataset_entries(raw: str):
    if not isinstance(raw, str) or not raw.strip():
        return
    cleaned = _clean_datasets_text(raw)
    current_provider = ""
    current_rest_parts: list[str] = []
    current_line_parts: list[str] = []

    def flush_current():
        nonlocal current_rest_parts, current_line_parts
        if not current_rest_parts:
            return
        rest = " ".join(part.strip() for part in current_rest_parts if part.strip())
        line = " ".join(part.strip() for part in current_line_parts if part.strip())
        for emitted in _yield_dataset_parts(line, current_provider, rest):
            yield emitted
        current_rest_parts = []
        current_line_parts = []

    for line in cleaned.split("\n"):
        line = line.strip()
        if not line:
            continue
        if UNDERSTANDING_SOCIETY_TITLE_RE.match(line):
            # current_provider stays the preceding header for what follows.
            yield from flush_current()
            yield from _understanding_society_line_entries(line, current_provider)
        elif ":" in line and not (
            current_provider and DATASET_TITLE_WITH_COLON_RE.match(line)
        ):
            yield from flush_current()
            provider, rest = line.split(":", 1)
            current_provider = provider.strip()
            current_rest_parts = [rest]
            current_line_parts = [line]
        else:
            current_rest_parts.append(line)
            current_line_parts.append(line)
    yield from flush_current()


def normalise_provider_name(name: str) -> str:
    provider = str(name or "").strip()
    return _with_approved_provider_acronym(PROVIDER_ALIASES.get(provider, provider))


def infer_provider_name(name: str) -> str:
    provider = str(name or "").strip()
    return _with_approved_provider_acronym(
        SECURE_RESEARCH_SERVICE_PROVIDER_ALIASES.get(
            provider,
            normalise_provider_name(provider),
        )
    )


def parse_datasets(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    col_idx = {col: idx for idx, col in enumerate(df.columns)}
    datasets_idx = col_idx.get("Datasets Used")
    if datasets_idx is None:
        return pd.DataFrame(rows)
    pid_idx = col_idx["Project ID"]
    record_id_idx = col_idx.get("Record ID")
    project_row_id_idx = col_idx.get("Project Row ID")
    year_idx = col_idx["Year"]
    quarter_date_idx = col_idx["quarter_date"]
    srs_idx = col_idx.get("Secure Research Service")

    for proj in df.itertuples(index=False, name=None):
        raw = proj[datasets_idx]
        if not isinstance(raw, str) or not raw.strip():
            continue
        pid = proj[pid_idx]
        record_id = proj[record_id_idx] if record_id_idx is not None else pid
        project_row_id = proj[project_row_id_idx] if project_row_id_idx is not None else record_id
        year = proj[year_idx]
        quarter_date = proj[quarter_date_idx]
        secure_research_service = proj[srs_idx] if srs_idx is not None else ""
        for _, provider, part in iter_dataset_entries(raw):
            dataset = normalise_dataset_name(part)
            if not _is_valid_dataset_fragment(dataset):
                continue
            provider_name = normalise_provider_name(provider)
            if provider_name in PROVIDER_PARSE_ARTEFACTS:
                provider_name = "Unknown / Unspecified"
            if provider_name == "Unknown / Unspecified":
                provider_name = infer_provider_name(secure_research_service)
            rows.append({
                "Project ID": pid,
                "Record ID": record_id,
                "Project Row ID": project_row_id,
                "Year": year,
                "quarter_date": quarter_date,
                "provider": provider_name,
                "dataset": dataset,
                "dataset_full": f"{provider}: {part}" if provider else part,
            })
    return pd.DataFrame(rows)
