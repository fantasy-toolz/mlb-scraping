from unittest.mock import Mock, call

import pandas as pd

import mlbstatscraping
from mlbapi import mlbapiscraper


def test_get_mlbapi_all_counting_stats_forwards_season_and_stat_type(monkeypatch):
    stats = pd.DataFrame({"player_id": [123]})
    get_stats = Mock(return_value=stats)
    monkeypatch.setattr(mlbapiscraper, "get_all_counting_stats", get_stats)

    assert mlbstatscraping.get_mlbapi_all_counting_stats(2026) is stats
    assert mlbstatscraping.get_mlbapi_all_counting_stats("2026", "pitching") is stats
    assert get_stats.call_args_list == [call(2026, "batting"), call("2026", "pitching")]
