"""Fetch daily and season counting stats from the MLB Stats API."""

from __future__ import annotations

import pandas as pd
import requests

MLB_STATS_API_URL = "https://statsapi.mlb.com/api/v1/stats"
MLB_SCHEDULE_API_URL = "https://statsapi.mlb.com/api/v1/schedule"


def _daily_hitting_row(split: dict) -> dict[str, object]:
    stat = split["stat"]
    player = split["player"]
    doubles = int(stat.get("doubles", 0))
    triples = int(stat.get("triples", 0))
    home_runs = int(stat.get("homeRuns", 0))
    hits = int(stat.get("hits", 0))

    return {
        "player_name": player["fullName"],
        "player_id": player["id"],
        "year": int(split["season"]),
        "Team": split.get("team", {}).get("name"),
        "G": int(stat.get("gamesPlayed", 0)),
        "AB": int(stat.get("atBats", 0)),
        "PA": int(stat.get("plateAppearances", 0)),
        "H": hits,
        "1B": hits - doubles - triples - home_runs,
        "2B": doubles,
        "3B": triples,
        "HR": home_runs,
        "R": int(stat.get("runs", 0)),
        "RBI": int(stat.get("rbi", 0)),
        "BB": int(stat.get("baseOnBalls", 0)),
        "IBB": int(stat.get("intentionalWalks", 0)),
        "SO": int(stat.get("strikeOuts", 0)),
        "HBP": int(stat.get("hitByPitch", 0)),
        "SF": int(stat.get("sacFlies", 0)),
        "SH": int(stat.get("sacBunts", 0)),
        "GDP": int(stat.get("groundIntoDoublePlay", 0)),
        "SB": int(stat.get("stolenBases", 0)),
        "CS": int(stat.get("caughtStealing", 0)),
        "AVG": stat.get("avg"),
    }


def _daily_pitching_row(split: dict) -> dict[str, object]:
    stat = split["stat"]
    player = split["player"]

    return {
        "player_name": f"{player.get('lastName', '')}, {player.get('firstName', '')}".strip(", "),
        "player_id": player["id"],
        "year": int(split["season"]),
        "Team": split.get("team", {}).get("name"),
        "G": int(stat.get("gamesPitched", stat.get("gamesPlayed", 0))),
        "GS": int(stat.get("gamesStarted", 0)),
        "IP": stat.get("inningsPitched"),
        "Outs": int(stat.get("outsPitched", stat.get("outs", 0))),
        "W": int(stat.get("wins", 0)),
        "L": int(stat.get("losses", 0)),
        "SV": int(stat.get("saves", 0)),
        "HLD": int(stat.get("holds", 0)),
        "BS": int(stat.get("blownSaves", 0)),
        "CG": int(stat.get("completeGames", 0)),
        "SHO": int(stat.get("shutouts", 0)),
        "R": int(stat.get("runs", 0)),
        "ER": int(stat.get("earnedRuns", 0)),
        "H": int(stat.get("hits", 0)),
        "HR": int(stat.get("homeRuns", 0)),
        "BB": int(stat.get("baseOnBalls", 0)),
        "IBB": int(stat.get("intentionalWalks", 0)),
        "SO": int(stat.get("strikeOuts", 0)),
        "HBP": int(stat.get("hitBatsmen", stat.get("hitByPitch", 0))),
        "BK": int(stat.get("balks", 0)),
        "WP": int(stat.get("wildPitches", 0)),
        "BF": int(stat.get("battersFaced", 0)),
        "NP": int(stat.get("numberOfPitches", 0)),
        "ERA": stat.get("era"),
        "WHIP": stat.get("whip"),
    }


def _prepare_daily_export(stats: pd.DataFrame, stat_date: str, stat_type: str) -> pd.DataFrame:
    """Add export fields and match the single-day batting CSV shape."""
    if stats.empty:
        return stats

    export = stats.copy()
    export["Year"] = export["year"]
    export["StatDate"] = stat_date
    export["StatType"] = stat_type
    export["Name"] = (
        export["player_name"]
        .str.split(", ")
        .str[::-1]
        .str.join(" ")
        .str.normalize("NFKD")
        .str.encode("ascii", errors="ignore")
        .str.decode("utf-8")
    )
    return export.drop(columns=["player_name"])


def fetch_baseball_dates(year: int | str) -> list[str]:
    """Return the scheduled regular-season dates for an MLB season."""
    response = requests.get(
        MLB_SCHEDULE_API_URL,
        params={"sportId": 1, "season": year, "gameTypes": "R"},
        timeout=60,
    )
    response.raise_for_status()
    return [date_group["date"] for date_group in response.json().get("dates", [])]


def _fetch_daily_stats(year: int | str, stat_date: str, group: str) -> pd.DataFrame:
    response = requests.get(
        MLB_STATS_API_URL,
        params={
            "stats": "byDateRange",
            "group": group,
            "startDate": stat_date,
            "endDate": stat_date,
            "playerPool": "all",
            "season": year,
            "sportIds": 1,
            "gameType": "R",
            "limit": 10000,
        },
        timeout=60,
    )
    response.raise_for_status()
    parse_row = _daily_hitting_row if group == "hitting" else _daily_pitching_row
    return pd.DataFrame(
        parse_row(split)
        for stat_group in response.json().get("stats", [])
        for split in stat_group.get("splits", [])
    )


def fetch_batter_counting_stats(year: int | str, stat_date: str) -> pd.DataFrame:
    """Return regular-season batting counting stats for one YYYY-MM-DD date."""
    return _fetch_daily_stats(year, stat_date, "hitting")


def fetch_pitcher_counting_stats(year: int | str, stat_date: str) -> pd.DataFrame:
    """Return regular-season pitching counting stats for one YYYY-MM-DD date."""
    return _fetch_daily_stats(year, stat_date, "pitching")


def get_all_counting_stats(year: int | str, stat_type: str = "batting") -> pd.DataFrame:
    """Return daily regular-season counting stats for all players in a season.

    Pass "batting" or "pitching" to select the stats to return. The DataFrame
    uses the notebook's combined CSV format, including Name, StatDate, and
    StatType. Dates without stats are skipped.
    """
    fetchers = {
        "batting": fetch_batter_counting_stats,
        "pitching": fetch_pitcher_counting_stats,
    }
    if stat_type not in fetchers:
        raise ValueError("stat_type must be 'batting' or 'pitching'")

    fetch_stats = fetchers[stat_type]
    daily_frames = []
    for stat_date in fetch_baseball_dates(year):
        stats = fetch_stats(year, stat_date)
        if not stats.empty:
            daily_frames.append(_prepare_daily_export(stats, stat_date, stat_type))

    return pd.concat(daily_frames, ignore_index=True) if daily_frames else pd.DataFrame()


def summarize_counting_stats(daily_stats: pd.DataFrame) -> pd.DataFrame:
    """Aggregate daily stats by player and season and recompute rate stats.

    Team is the player's last recorded team in the supplied date window.
    Pitching IP is expressed as decimal innings for rate calculations.
    """
    if daily_stats.empty:
        return daily_stats.copy()

    groups = daily_stats.sort_values("StatDate").groupby(["player_id", "Year"])
    totals = groups[["Name", "Team"]].last().join(
        groups.sum(numeric_only=True).drop(
            columns=["year", "AVG", "IP", "ERA", "WHIP"], errors="ignore"
        )
    )
    if "AB" in totals:
        totals["AVG"] = totals["H"] / totals["AB"].where(totals["AB"].ne(0))
    if "Outs" in totals:
        totals["IP"] = totals["Outs"] / 3
        innings = totals["IP"].where(totals["IP"].ne(0))
        totals["ERA"] = 9 * totals["ER"] / innings
        totals["WHIP"] = (totals["BB"] + totals["H"]) / innings
    return totals.reset_index()
