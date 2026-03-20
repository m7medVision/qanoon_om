from unittest.mock import AsyncMock, patch

import httpx
from click.testing import CliRunner

from qanoon_om_cli import cli


class TestCLI:
    def test_search_reports_network_error(self):
        runner = CliRunner()

        with patch(
            "qanoon_om_cli.QanoonOMClient.search",
            new=AsyncMock(side_effect=httpx.ConnectError("DNS lookup failed")),
        ):
            result = runner.invoke(cli, ["search", "قانون الجزاء"])

        assert result.exit_code != 0
        assert "Search request failed: DNS lookup failed" in result.output

    def test_get_reports_network_error(self):
        runner = CliRunner()

        with patch(
            "qanoon_om_cli.QanoonOMClient.get_document",
            new=AsyncMock(side_effect=httpx.ConnectError("DNS lookup failed")),
        ):
            result = runner.invoke(cli, ["get", "123"])

        assert result.exit_code != 0
        assert "Document request failed: DNS lookup failed" in result.output
