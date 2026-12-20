"""Tests for stonks_cli.doctor symbol and yfinance checks."""

from datetime import date
from unittest.mock import MagicMock, patch

from stonks_cli.bond_fetcher import BondQuote, BondSource
from stonks_cli.bonds import BondInfo
from stonks_cli.doctor import _yf_last_price, check_forex, check_symbols, check_yfinance
from stonks_cli.models import Position

BOND = Position(
    "UST5.0SEP31",
    15,
    100.47,
    bond=BondInfo(maturity=date(2031, 9, 30), coupon=5.0, cusip="91282CRN3"),
)


def _bond_fetcher(quotes: dict[str, BondQuote]) -> MagicMock:
    fetcher = MagicMock()
    fetcher.fetch_quotes.return_value = quotes
    return fetcher


def test_priced_bond_passes_without_yfinance(capsys):
    quote = BondQuote(99.75, 100.0, BondSource.FEDINVEST, date(2026, 10, 14))
    fetcher = _bond_fetcher({"UST5.0SEP31": quote})
    with (
        patch("stonks_cli.bond_fetcher.BondPriceFetcher", return_value=fetcher),
        patch("stonks_cli.doctor.yf") as yf,
    ):
        assert check_symbols([BOND]) is True
    yf.Ticker.assert_not_called()
    out = capsys.readouterr().out
    assert "UST5.0SEP31" in out
    assert "99.7500 (UST)" in out


def test_unpriced_bond_fails_with_hint(capsys):
    with patch(
        "stonks_cli.bond_fetcher.BondPriceFetcher", return_value=_bond_fetcher({})
    ):
        assert check_symbols([BOND]) is False
    assert "add a Treasury cusip or a manual price" in capsys.readouterr().out


class _InfoTicker:
    """Stand-in for yf.Ticker that only serves ``info``.

    ``fast_info`` is deprecated in yfinance, so touching it fails the test.
    """

    def __init__(self, info: dict) -> None:
        self.info = info

    @property
    def fast_info(self):
        raise AssertionError("yf.Ticker.fast_info is deprecated")


def test_yf_last_price_prefers_market_price():
    info = {"regularMarketPrice": 101.0, "regularMarketPreviousClose": 99.0}
    assert _yf_last_price(info) == 101.0


def test_yf_last_price_falls_back_to_previous_close():
    assert _yf_last_price({"regularMarketPreviousClose": 99.0}) == 99.0


def test_yf_last_price_missing_or_invalid_is_zero():
    assert _yf_last_price({}) == 0.0
    assert _yf_last_price(None) == 0.0


def test_equity_symbol_priced_from_info(capsys):
    info = {"quoteType": "EQUITY", "regularMarketPrice": 187.2}
    with patch("stonks_cli.doctor.yf") as yf:
        yf.Ticker.return_value = _InfoTicker(info)
        assert check_symbols([Position("SAP.DE", 1, 150.0)]) is True
    assert "last price: 187.20" in capsys.readouterr().out


def test_unknown_equity_symbol_fails(capsys):
    # yfinance returns an info dict without a quote type for unknown symbols.
    with patch("stonks_cli.doctor.yf") as yf:
        yf.Ticker.return_value = _InfoTicker({"trailingPegRatio": None})
        assert check_symbols([Position("NOTAREAL", 1, 1.0)]) is False
    assert "symbol not found" in capsys.readouterr().out


def test_equity_lookup_error_fails(capsys):
    with patch("stonks_cli.doctor.yf") as yf:
        yf.Ticker.side_effect = RuntimeError("rate limited")
        assert check_symbols([Position("AAPL", 1, 1.0)]) is False
    assert "rate limited" in capsys.readouterr().out


def test_check_yfinance_reads_info(capsys):
    with patch("stonks_cli.doctor.yf") as yf:
        yf.Ticker.return_value = _InfoTicker({"regularMarketPrice": 337.76})
        assert check_yfinance() is True
    assert "AAPL last price: 337.76" in capsys.readouterr().out


def test_check_forex_reads_info(capsys):
    with patch("stonks_cli.doctor.yf") as yf:
        yf.Ticker.return_value = _InfoTicker({"regularMarketPrice": 1.0669})
        assert check_forex() is True
    assert "rate: 1.0669" in capsys.readouterr().out
