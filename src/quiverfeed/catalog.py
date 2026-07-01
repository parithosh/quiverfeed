from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

ParamValue = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class Dataset:
    name: str
    path: str
    plan: str | None
    event_col: str | None
    disclosure_col: str | None
    aliases: tuple[str, ...] = ()
    paginated: bool = True
    ignored_params: tuple[str, ...] = ()
    stripped_params: tuple[str, ...] = ()
    default_params: tuple[tuple[str, ParamValue], ...] = ()
    max_page_size: int | None = None
    envelope_key: str | None = None
    param_safety_note: str = ""
    ttl_hours: int | None = None
    notes: str = ""

    def defaults(self) -> dict[str, ParamValue]:
        return dict(self.default_params)


_DATASETS: dict[str, Dataset] = {
    "congresstrading": Dataset(
        name="congresstrading",
        path="/beta/bulk/congresstrading",
        plan="hobbyist",
        event_col="Traded",
        disclosure_col="Filed",
        aliases=("congress_trading", "congress_trades"),
        ignored_params=("date_from", "date_to"),
        default_params=(("version", "V2"),),
        notes=(
            "Congressional stock trades. Use available_at/Filed for "
            "point-in-time analysis; Traded is the event date. The catalog "
            "defaults to version='V2' because these PIT columns are the V2 "
            "shape advertised by the API."
        ),
    ),
    "insiders": Dataset(
        name="insiders",
        path="/beta/live/insiders",
        plan="tier2",
        event_col="Date",
        disclosure_col="fileDate",
        default_params=(("limit_codes", True),),
        notes=(
            "Recent insider transactions. Date is the transaction date; "
            "fileDate is when the filing became available. Tagged Tier 2 "
            "by the current OpenAPI schema."
        ),
    ),
    "politicians": Dataset(
        name="politicians",
        path="/beta/bulk/congress/politicians",
        plan="hobbyist",
        event_col=None,
        disclosure_col=None,
        aliases=("congress_politicians", "politician_net_worth"),
        notes=(
            "Roster of congressional traders, sortable by activity. Reference "
            "data, not an event stream; no event_time / available_at columns "
            "are added."
        ),
    ),
    "corporate_donors": Dataset(
        name="corporate_donors",
        path="/beta/bulk/corporatedonors",
        plan="hobbyist",
        event_col="TransactionDate",
        disclosure_col="Uploaded",
        aliases=("corporatedonors", "donors", "corporate_election_contributions"),
        notes=(
            "Bulk PAC donations to politicians. TransactionDate is the "
            "contribution date; Uploaded is treated as the public/ingestion "
            "date when parseable."
        ),
    ),
    "trump_stock_trades": Dataset(
        name="trump_stock_trades",
        path="/beta/bulk/trumpstocktrades",
        plan="hobbyist",
        event_col="Traded",
        disclosure_col="Filed",
        aliases=("trumpstocktrades",),
        notes=(
            "Bulk Trump-family stock trades. Traded is the event date; Filed "
            "is the disclosure date."
        ),
    ),
    "gov_contracts_live": Dataset(
        name="gov_contracts_live",
        path="/beta/live/govcontracts",
        plan="hobbyist",
        event_col=None,
        disclosure_col=None,
        aliases=("govcontracts_live",),
        paginated=False,
        notes=(
            "Recent quarterly government contract totals. The schema exposes "
            "Qtr/Year only, so no canonical PIT timestamps are added."
        ),
    ),
    "gov_contracts_all_live": Dataset(
        name="gov_contracts_all_live",
        path="/beta/live/govcontractsall",
        plan="hobbyist",
        event_col="action_date",
        disclosure_col="Date",
        aliases=("govcontractsall_live", "government_contracts_live"),
        notes=(
            "Recent government contract announcements. action_date is the "
            "contract action date; Date is the public announcement date."
        ),
    ),
    "gov_contracts_historical": Dataset(
        name="gov_contracts_historical",
        path="/beta/historical/govcontractsall/{ticker}",
        plan="hobbyist",
        event_col="action_date",
        disclosure_col="Date",
        aliases=("govcontracts", "gov_contracts", "government_contracts"),
        paginated=False,
        notes=(
            "Historical government contract announcements by ticker. "
            "Requires ticker=... as a path parameter."
        ),
    ),
    "lobbying_live": Dataset(
        name="lobbying_live",
        path="/beta/live/lobbying",
        plan="hobbyist",
        event_col="Date",
        disclosure_col=None,
        aliases=("lobbying", "corporate_lobbying"),
        stripped_params=("all", "date_from", "date_to"),
        max_page_size=5000,
        param_safety_note=(
            "date filters and all=True are unstable on /beta/live/lobbying; "
            "using the paginated endpoint with unsupported parameters removed"
        ),
        notes=(
            "Live corporate lobbying records. The advertised schema exposes "
            "one Date column, so quiverfeed adds event_time but not "
            "available_at."
        ),
    ),
    "lobbying_historical": Dataset(
        name="lobbying_historical",
        path="/beta/historical/lobbying/{ticker}",
        plan="hobbyist",
        event_col="Date",
        disclosure_col=None,
        aliases=("lobbying_by_ticker",),
        notes=(
            "Historical corporate lobbying records by ticker. Requires "
            "ticker=... as a path parameter."
        ),
    ),
    "off_exchange_live": Dataset(
        name="off_exchange_live",
        path="/beta/live/offexchange",
        plan="hobbyist",
        event_col="Date",
        disclosure_col=None,
        aliases=("offexchange_live",),
        notes=(
            "Live off-exchange trading data. Date is modeled as event_time; "
            "no separate disclosure date is advertised."
        ),
    ),
    "off_exchange_historical": Dataset(
        name="off_exchange_historical",
        path="/beta/historical/offexchange/{ticker}",
        plan="hobbyist",
        event_col="Date",
        disclosure_col=None,
        aliases=("offexchange", "off_exchange", "dark_pool"),
        paginated=False,
        notes=(
            "Historical off-exchange trading data by ticker. Requires "
            "ticker=... as a path parameter."
        ),
    ),
    "bill_summaries": Dataset(
        name="bill_summaries",
        path="/beta/live/bill_summaries",
        plan="tier1_enterprise",
        event_col="lastActionDate",
        disclosure_col=None,
        default_params=(("summary_limit", 5000),),
        notes=(
            "Recent congressional bill summaries. The current OpenAPI schema "
            "tags this endpoint Tier 1 plus enterprise/internal, so it is not "
            "included in the normal Hobbyist canary set."
        ),
    ),
    "legislation": Dataset(
        name="legislation",
        path="/beta/live/legislation",
        plan="tier1_enterprise",
        event_col=None,
        disclosure_col=None,
        aliases=("congress_legislation",),
        paginated=False,
        notes=(
            "Recent congressional legislation. Tagged Tier 1 plus "
            "enterprise/internal by the current OpenAPI schema. The response "
            "date column has not been verified against a live entitled "
            "response, so no PIT columns are added yet; run diagnose() with a "
            "token that can reach it to confirm the date column."
        ),
    ),
    "sec13f": Dataset(
        name="sec13f",
        path="/beta/live/sec13f",
        plan="tier2",
        event_col="ReportPeriod",
        disclosure_col="Date",
        aliases=("institutional_holdings", "sec_13f", "13f", "sec13f_holdings"),
        notes=(
            "SEC 13F institutional holdings. ReportPeriod is the holdings "
            "as-of period (event); Date is when the 13F was filed and became "
            "public (disclosure). Tagged Tier 2 (Trader+) by the current "
            "OpenAPI schema."
        ),
    ),
    "sec13f_changes": Dataset(
        name="sec13f_changes",
        path="/beta/live/sec13fchanges",
        plan="tier2",
        event_col="ReportPeriod",
        disclosure_col="Date",
        aliases=(
            "sec13fchanges",
            "institutional_holdings_changes",
            "13f_changes",
        ),
        notes=(
            "Period-over-period changes in SEC 13F institutional holdings. "
            "ReportPeriod is the holdings as-of period (event); Date is the "
            "filing date (disclosure). Tagged Tier 2 (Trader+)."
        ),
    ),
    "patents_historical": Dataset(
        name="patents_historical",
        path="/beta/historical/allpatents/{ticker}",
        plan="tier2",
        event_col="Date",
        disclosure_col=None,
        aliases=("patents", "allpatents", "patents_by_ticker"),
        paginated=False,
        notes=(
            "Patents granted to the given ticker. Date is the grant/"
            "publication date, modeled as event_time; no separate disclosure "
            "date is advertised. Requires ticker=... as a path parameter. "
            "Tagged Tier 2 (Trader+)."
        ),
    ),
    "patents_live": Dataset(
        name="patents_live",
        path="/beta/live/allpatents",
        plan="tier2",
        event_col="Date",
        disclosure_col=None,
        aliases=("allpatents_live", "recent_patents"),
        paginated=False,
        notes=(
            "Recently granted patents across all companies (max ~30 day "
            "range). Date is the grant/publication date, modeled as "
            "event_time. Tagged Tier 2 (Trader+)."
        ),
    ),
    "patent_drift": Dataset(
        name="patent_drift",
        path="/beta/live/patentdrift",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("patentdrift",),
        paginated=False,
        notes=(
            "Patent drift metric for all tickers. The response date column "
            "has not been verified against a live entitled response, so no "
            "PIT columns are added yet; run diagnose() with an entitled token "
            "to confirm. Tagged Tier 2 (Trader+)."
        ),
    ),
    "patent_momentum": Dataset(
        name="patent_momentum",
        path="/beta/live/patentmomentum",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("patentmomentum",),
        paginated=False,
        notes=(
            "Patent momentum metric for all tickers. The response date column "
            "has not been verified against a live entitled response, so no "
            "PIT columns are added yet; run diagnose() with an entitled token "
            "to confirm. Tagged Tier 2 (Trader+)."
        ),
    ),
    "executive_compensation": Dataset(
        name="executive_compensation",
        path="/beta/historical/executivecompensation/{ticker}",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("exec_comp", "executivecompensation"),
        notes=(
            "SEC executive compensation disclosures for the given ticker. "
            "Requires ticker=... as a path parameter. The official client "
            "parses no date column and the raw column casing (e.g. Year / "
            "filing date) is unverified, so no PIT columns are added yet; run "
            "diagnose() with an entitled token to confirm. Tagged Tier 2."
        ),
    ),
    "quiver_news": Dataset(
        name="quiver_news",
        path="/beta/live/quivernews",
        plan="tier2",
        event_col="time",
        disclosure_col=None,
        aliases=("quivernews", "news", "newsfeed", "quiver_newsfeed"),
        notes=(
            "Curated Quiver newsfeed. The publish timestamp is the lowercase "
            "'time' column, modeled as event_time (a published article is "
            "public when it appears). Tagged Tier 2 (Trader+)."
        ),
    ),
    "political_beta_live": Dataset(
        name="political_beta_live",
        path="/beta/live/politicalbeta",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("politicalbeta", "political_beta"),
        paginated=False,
        notes=(
            "Current Political Beta values for all companies. The official "
            "client parses no date column, so the response date column is "
            "unverified and no PIT columns are added yet; run diagnose() with "
            "an entitled token to confirm. Tagged Tier 2 (Trader+)."
        ),
    ),
    "political_beta_historical": Dataset(
        name="political_beta_historical",
        path="/beta/historical/politicalbeta/{ticker}",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("politicalbeta_by_ticker", "political_beta_by_ticker"),
        paginated=False,
        notes=(
            "Historical Political Beta values for the given ticker. Requires "
            "ticker=... as a path parameter. Date column unverified, so no "
            "PIT columns are added yet. Tagged Tier 2 (Trader+)."
        ),
    ),
    "political_beta_bulk": Dataset(
        name="political_beta_bulk",
        path="/beta/bulk/politicalbeta",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("politicalbeta_bulk",),
        paginated=False,
        notes=(
            "Full live and historical Political Beta values for all "
            "companies. Date column unverified, so no PIT columns are added "
            "yet. Tagged Tier 2 (Trader+)."
        ),
    ),
    "corporate_donors_historical": Dataset(
        name="corporate_donors_historical",
        path="/beta/historical/corporatedonors/{ticker}",
        plan="hobbyist",
        event_col="TransactionDate",
        disclosure_col="Uploaded",
        aliases=(
            "corporatedonors_historical",
            "donors_by_ticker",
            "corporate_donors_by_ticker",
        ),
        notes=(
            "PAC donations from a company to politicians, filtered by ticker. "
            "Same shape as the bulk corporate_donors feed: TransactionDate is "
            "the contribution date; Uploaded is the public/ingestion date. "
            "Requires ticker=... as a path parameter."
        ),
    ),
    "top_shareholders": Dataset(
        name="top_shareholders",
        path="/beta/live/topshareholders/{ticker}",
        plan="tier2",
        event_col=None,
        disclosure_col=None,
        aliases=("topshareholders", "shareholders"),
        paginated=False,
        envelope_key="ownership",
        notes=(
            "Top shareholders (direct and derivative) for the given ticker. "
            "Requires ticker=... as a path parameter. The response wraps rows "
            "under an 'ownership' key rather than 'data'. This is a live "
            "snapshot with no advertised date column, so no PIT columns are "
            "added. Tagged Tier 2 (Trader+)."
        ),
    ),
}

DATASETS: Mapping[str, Dataset] = MappingProxyType(_DATASETS)

# User-registered datasets via register_dataset(); they override built-ins on
# name collision so callers can patch a built-in entry whose schema has
# drifted upstream without forking the package.
_USER_DATASETS: dict[str, Dataset] = {}


def normalize_dataset_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def all_datasets() -> dict[str, Dataset]:
    merged = dict(_DATASETS)
    merged.update(_USER_DATASETS)
    return merged


def register_dataset(dataset: Dataset, *, replace: bool = False) -> None:
    if not replace and dataset.name in _USER_DATASETS:
        raise ValueError(
            f"Dataset {dataset.name!r} already registered; pass replace=True "
            "to overwrite."
        )
    _USER_DATASETS[dataset.name] = dataset


def unregister_dataset(name: str) -> None:
    _USER_DATASETS.pop(name, None)


def get_dataset(name: str) -> Dataset | None:
    catalog = all_datasets()
    if name in catalog:
        return catalog[name]

    normalized = normalize_dataset_name(name)
    matches_by_name = {}
    for key, dataset in catalog.items():
        candidates = (key, dataset.name, *dataset.aliases)
        if any(
            normalize_dataset_name(candidate) == normalized
            for candidate in candidates
        ):
            matches_by_name[dataset.name] = dataset
    matches = list(matches_by_name.values())
    if len(matches) == 1:
        return matches[0]
    return None


def resolve_dataset_name(name: str) -> str | None:
    dataset = get_dataset(name)
    if dataset is None:
        return None
    return dataset.name
