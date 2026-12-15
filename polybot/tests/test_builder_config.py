"""Unit tests for optional POLYMARKET_BUILDER_CODE handling in live_trader."""
import logging
import sys
from unittest.mock import MagicMock, patch

from py_clob_client_v2.client import ClobClient as RealClobClient
from py_clob_client_v2.clob_types import BuilderConfig


def _import_live_trader():
    sys.modules.pop("polybot.execution.live_trader", None)
    import polybot.execution.live_trader as lt
    return lt


def test_optional_builder_kwargs_unset_or_blank():
    lt = _import_live_trader()
    for val in (None, "", "   \t\n"):
        env = {} if val is None else {"POLYMARKET_BUILDER_CODE": val}
        with patch.dict("os.environ", env, clear=True):
            assert lt._optional_builder_kwargs(RealClobClient) == {}


def test_optional_builder_kwargs_valid_normalizes_lowercase():
    lt = _import_live_trader()
    upper = "0x" + ("A1B2C3D4" * 8)
    with patch.dict("os.environ", {"POLYMARKET_BUILDER_CODE": f"  {upper} \n"}, clear=True):
        kwargs = lt._optional_builder_kwargs(RealClobClient)
        assert "builder_config" in kwargs
        cfg = kwargs["builder_config"]
        assert isinstance(cfg, BuilderConfig)
        assert cfg.builder_code == upper.lower()


def test_optional_builder_kwargs_rejects_zero_and_malformed(caplog):
    lt = _import_live_trader()
    bad_values = [
        "0x" + ("0" * 64),
        "0x1234",
        "ab" * 32,
        "0x" + ("g" * 64),
        "0x" + ("1" * 65),
    ]
    for bad in bad_values:
        caplog.clear()
        with patch.dict("os.environ", {"POLYMARKET_BUILDER_CODE": bad}, clear=True):
            with caplog.at_level(logging.WARNING):
                assert lt._optional_builder_kwargs(RealClobClient) == {}
        assert any("POLYMARKET_BUILDER_CODE" in r.getMessage() for r in caplog.records)


def test_optional_builder_kwargs_skips_legacy_client_without_param(caplog):
    lt = _import_live_trader()

    class LegacyClient:
        def __init__(self, host: str, key: str = "", chain_id: int = 137):
            pass

    valid = "0x" + ("12" * 32)
    with patch.dict("os.environ", {"POLYMARKET_BUILDER_CODE": valid}, clear=True):
        with caplog.at_level(logging.WARNING):
            assert lt._optional_builder_kwargs(LegacyClient) == {}
    assert any("builder_config" in r.getMessage() for r in caplog.records)


def test_create_clob_client_passes_builder_config_when_set():
    valid = "0x" + ("DEADBEEF" * 8)
    mock_client = MagicMock()
    mock_client.derive_api_key.return_value = {"apiKey": "k", "secret": "s", "passphrase": "p"}
    with patch.dict(
        "os.environ",
        {
            "POLYMARKET_PRIVATE_KEY": "0x" + ("ab" * 32),
            "POLYMARKET_FUNDER": "0x863DB57D4a54fA306091D53B4Fe19f1611221Be8",
            "POLYMARKET_BUILDER_CODE": valid,
        },
        clear=True,
    ):
        with patch("py_clob_client_v2.client.ClobClient", return_value=mock_client) as MockClient:
            lt = _import_live_trader()
            client = lt._create_clob_client()
            assert client is mock_client
            MockClient.assert_called_once()
            passed = MockClient.call_args.kwargs
            assert "builder_config" in passed
            assert passed["builder_config"].builder_code == valid.lower()
            client.derive_api_key.assert_called_once()
            client.set_api_creds.assert_called_once()
    sys.modules.pop("polybot.execution.live_trader", None)
