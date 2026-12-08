import logging

import httpx

from app.services import branding, coingecko_client, yahoo_client

logger = logging.getLogger("tiberius.market_data")


def _error_summary(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code} from {exc.request.url.host}{exc.request.url.path}"
    return branding.scrub(f"{type(exc).__name__}: {str(exc)[:160]}")


async def get_quotes(symbols: list[str]) -> dict[str, dict]:
    if not symbols:
        return {}

    crypto = [s for s in symbols if coingecko_client.supports(s)]
    equities = [s for s in symbols if not coingecko_client.supports(s)]
    out: dict[str, dict] = {}
    failures: list[tuple[str, Exception]] = []

    if crypto:
        try:
            out.update(await coingecko_client.get_quotes(crypto))
        except Exception as exc:
            failures.append(("CoinGecko", exc))
            logger.warning(
                "CoinGecko quote request failed for %d symbols (%s); falling back to the backup quote source",
                len(crypto), _error_summary(exc),
            )
            equities.extend(crypto)

    if equities:
        try:
            out.update(await yahoo_client.get_quotes(equities))
        except Exception as exc:
            failures.append(("Market quotes", exc))
            logger.warning(
                "Quote request failed for %d symbols (%s)",
                len(equities), _error_summary(exc),
            )

    if failures and not out:
        provider, exc = failures[-1]
        logger.error("all market-data paths failed; last failure from %s", provider)
        raise exc

    if failures:
        failed_names = ", ".join(name for name, _ in failures)
        logger.warning(
            "partial market-data result: %d/%d quotes returned; degraded provider(s): %s",
            len(out), len(symbols), failed_names,
        )

    return out
