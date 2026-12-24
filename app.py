import json
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

load_dotenv()

from services.config import debug_enabled, env_flag, is_production
from services.economic_calendar import (
    CalendarUnavailable,
    economic_calendar_service,
    parse_filter_values,
    parse_iso_date,
)
from services.economic_calendar.models import utc_iso
from services.economic_calendar.service import (
    SUPPORTED_COUNTRIES,
    SUPPORTED_IMPORTANCES,
    current_week,
    validate_date_range,
)
from services.market_data import MarketDataUnavailable, market_data
from services.logging_config import configure_logging
from services.symbols import (
    MARKET_CONFIG,
    POPULAR_SYMBOLS,
    SYMBOL_EXCHANGES,
    SYMBOL_NAMES,
    VALID_SYMBOLS,
)
from services import analytics
from services.watchlist import WatchlistStore

app = Flask(__name__)
app.config["ENVIRONMENT"] = os.getenv("APP_ENV", "development")

if env_flag("TRUST_PROXY_HEADERS", default=is_production()):
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1,
    )

default_log_level = "INFO" if is_production() else "WARNING"
configure_logging(app, os.getenv("LOG_LEVEL", default_log_level))

PAGE_TITLES = {
    "markets": "Markets",
    "watchlist": "Watchlist",
    "economic-calendar": "Economic Calendar",
    "earnings": "Earnings",
    "sentiment": "Sentiment",
}
watchlist_store = WatchlistStore()
VISITOR_COOKIE_NAME = "marketv_visitor"
VISITOR_COOKIE_MAX_AGE = 365 * 24 * 60 * 60
VISITOR_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
CRITICAL_NEWS_KEYWORDS = (
    "attack",
    "bankruptcy",
    "emergency",
    "halt",
    "iran",
    "sanctions",
    "trump",
    "war",
)
WATCH_NEWS_KEYWORDS = (
    "acquisition",
    "cpi",
    "earnings",
    "fed",
    "jobs report",
    "merger",
    "tariff",
)
DEFAULT_NEWS_DOMAINS = (
    "apnews.com",
    "cnbc.com",
    "finance.yahoo.com",
    "marketwatch.com",
    "reuters.com",
)


def current_visitor_id():
    if hasattr(g, "visitor_id"):
        return g.visitor_id

    cookie_value = request.cookies.get(VISITOR_COOKIE_NAME, "")
    if VISITOR_ID_PATTERN.fullmatch(cookie_value):
        g.visitor_id = cookie_value
    else:
        g.visitor_id = secrets.token_urlsafe(32)
        g.new_visitor_id = True
    return g.visitor_id


@app.after_request
def attach_visitor_cookie(response):
    if getattr(g, "new_visitor_id", False):
        secure = (
            is_production()
            or request.is_secure
            or env_flag("VISITOR_COOKIE_SECURE", default=False)
        )
        response.set_cookie(
            VISITOR_COOKIE_NAME,
            g.visitor_id,
            max_age=VISITOR_COOKIE_MAX_AGE,
            httponly=True,
            secure=secure,
            samesite="Lax",
        )
    return response


@app.before_request
def start_request_timer():
    g.request_started_at = time.perf_counter()


@app.after_request
def log_request(response):
    started_at = getattr(g, "request_started_at", None)
    duration_ms = None
    if started_at is not None:
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)

    if not app.testing and analytics.allowed():
        if response.status_code == 200 and request.endpoint in {
            "markets", "watchlist_page", "news_page", "earnings", "economic_calendar", "sentiment"
        }:
            current_visitor_id()
            response.cache_control.private = True
        if request.path in analytics.ROUTES:
            try:
                analytics.record_api(request.path, response.status_code, duration_ms)
            except Exception:
                app.logger.warning("API metrics unavailable")

    app.logger.info(
        "request_completed",
        extra={
            "duration_ms": duration_ms,
            "event": "request_completed",
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
        },
    )
    return response


@app.post("/analytics/event")
def analytics_event():
    if (request.headers.get("Sec-Fetch-Site") != "same-origin"
            or request.mimetype != "text/plain" or not 0 < (request.content_length or 0) <= 64):
        return "", 400
    label = request.get_data().decode("ascii", errors="replace")
    if label not in analytics.PAGES | analytics.FEATURES or label in {"watchlist.add", "watchlist.remove"}:
        return "", 400
    if analytics.allowed():
        try:
            analytics.record_event(label, current_visitor_id())
        except Exception:
            app.logger.warning("Usage metrics unavailable")
    return "", 204


def log_provider_failure(provider, error):
    app.logger.warning(
        "provider_request_failed",
        extra={
            "error_type": type(error).__name__,
            "event": "provider_request_failed",
            "provider": provider,
        },
    )


def market_data_error_message(error, history=False):
    subject = "Market history" if history else "Market data"
    state = getattr(error, "state", "unavailable")
    if state == "rate_limited":
        return f"{subject} is temporarily rate limited"
    if state == "unsupported":
        return f"{subject} is unsupported for this symbol"
    if state == "unconfigured":
        return f"{subject} is not configured"
    return f"{subject} is unavailable right now"


def classify_news_importance(title):
    headline = str(title or "").lower()
    if any(keyword in headline for keyword in CRITICAL_NEWS_KEYWORDS):
        return "critical"
    if any(keyword in headline for keyword in WATCH_NEWS_KEYWORDS):
        return "watch"
    return "normal"


def get_preferred_news_domains():
    configured_domains = os.getenv("MARKETAUX_DOMAINS", "")
    if configured_domains.strip():
        return configured_domains

    return ",".join(DEFAULT_NEWS_DOMAINS)


def get_market_news(hours=None, page=1, topic=None):
    from services.headlines import headlines
    rows = headlines(hours, page, marketaux_rows, topic) if topic else headlines(hours, page, marketaux_rows)
    return [dict(row, importance=classify_news_importance(row["title"])) for row in rows]


def marketaux_rows():
    from urllib.parse import urlparse
    key = os.getenv("MARKETAUX_API_KEY")
    if not key:
        return []
    params = urlencode(dict(api_token=key, domains=get_preferred_news_domains(),
                            language="en", limit=3))
    req = Request("https://api.marketaux.com/v1/news/all?" + params,
                  headers={"Accept": "application/json", "User-Agent": "MarketV/1.0"})
    rows = []
    try:
        with urlopen(req, timeout=3) as response:
            data = json.loads(response.read(1000000))
        for item in data.get("data", []):
            title = item.get("title")
            url = item.get("url")
            link = urlparse(url)
            host = link.hostname or ""
            if link.scheme != "https" or not isinstance(title, str):
                continue
            if not any(host == domain or host.endswith("." + domain)
                       for domain in DEFAULT_NEWS_DOMAINS):
                continue
            stamp = datetime.fromisoformat(item["published_at"].replace("Z", "+00:00"))
            if stamp.tzinfo:
                rows.append(dict(title=title, source=host, url=url,
                                 published_at=stamp.astimezone(timezone.utc).isoformat(),
                                 symbols=[e["symbol"] for e in item.get("entities", []) if e.get("symbol")][:3]))
    except (OSError, AttributeError, TypeError, KeyError, ValueError, OverflowError):
        app.logger.warning("Marketaux unavailable, using public feeds")
    return rows


def render_dashboard(page="overview"):
    return render_template(
        "index.html",
        page=page,
        title=PAGE_TITLES.get(page, "Overview"),
        market_config=MARKET_CONFIG,
    )


@app.route("/")
def index():
    return redirect(url_for("markets"))


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "marketv",
    })


@app.route("/overview")
def overview():
    return redirect(url_for("markets"))


@app.route("/markets")
def markets():
    return render_dashboard("markets")


@app.route("/watchlist-page")
def watchlist_page():
    return render_dashboard("watchlist")


@app.route("/economic-calendar")
def economic_calendar():
    return render_template(
        "economic_calendar.html",
        page="economic-calendar",
        title=PAGE_TITLES["economic-calendar"],
        countries={"US": "United States"},
        market_config=MARKET_CONFIG,
    )


@app.route("/api/earnings")
def earnings_data():
    from services.earnings import snapshot
    try:
        return jsonify(snapshot()), 200, {"Cache-Control": "public, max-age=60, s-maxage=180"}
    except (OSError, ValueError, TypeError, KeyError):
        return jsonify(error="The earnings calendar is temporarily unavailable."), 503


@app.route("/earnings")
def earnings():
    return render_template(
        "earnings.html",
        page="earnings",
        title=PAGE_TITLES["earnings"],
        market_config=MARKET_CONFIG,
    )


@app.route("/api/sentiment")
def market_sentiment_data():
    from services.sentiment import snapshot, summarize
    try:
        return jsonify(summarize(snapshot(), datetime.now(timezone.utc))), 200, {
            "Cache-Control": "public, max-age=60, s-maxage=180"}
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError):
        return jsonify(error="Market sentiment temporarily unavailable."), 503


@app.route("/sentiment")
def sentiment():
    return render_template(
        "sentiment.html",
        page="sentiment",
        title=PAGE_TITLES["sentiment"],
        market_config=MARKET_CONFIG,
    )


@app.route("/api/economic-calendar")
def economic_calendar_events():
    allowed_parameters = {"start", "end", "country", "importance"}
    unknown_parameters = sorted(set(request.args) - allowed_parameters)
    if unknown_parameters:
        return jsonify({
            "code": "invalid_parameters",
            "error": f"Unsupported query parameter: {unknown_parameters[0]}",
        }), 400

    for parameter in ("start", "end"):
        if len(request.args.getlist(parameter)) > 1:
            return jsonify({
                "code": "invalid_parameters",
                "error": f"Query parameter cannot be repeated: {parameter}",
            }), 400

    default_start, default_end = current_week()
    try:
        start_date = parse_iso_date(
            request.args.get("start", default_start.isoformat()),
            "start",
        )
        end_date = parse_iso_date(
            request.args.get("end", default_end.isoformat()),
            "end",
        )
        validate_date_range(start_date, end_date)
        countries = parse_filter_values(
            request.args.getlist("country"),
            SUPPORTED_COUNTRIES,
            "country",
            SUPPORTED_COUNTRIES,
        )
        importances = parse_filter_values(
            request.args.getlist("importance"),
            SUPPORTED_IMPORTANCES,
            "importance",
            SUPPORTED_IMPORTANCES,
        )
        result = economic_calendar_service.get_events(
            start_date,
            end_date,
            countries,
            importances,
        )
    except ValueError as exc:
        return jsonify({
            "code": "invalid_parameters",
            "error": str(exc),
        }), 400
    except CalendarUnavailable as exc:
        log_provider_failure("economic_calendar", exc)
        return jsonify({
            "code": "provider_unavailable",
            "error": "Economic calendar data is unavailable right now",
        }), 503

    return jsonify({
        "events": [event.to_dict() for event in result.events],
        "meta": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "providers": result.providers,
            "last_updated": utc_iso(result.last_updated) if result.last_updated else None,
            "stale": result.stale,
            "warning": result.warning,
            "refresh_attempt": utc_iso(result.refresh_attempt) if result.refresh_attempt else None,
            "schedule_partial": result.schedule_partial,
            "timezone": "UTC",
        },
    })


@app.route("/news-page")
def news_page():
    return render_template(
        "news.html",
        page="news",
        title="News",
        market_config=MARKET_CONFIG,
    )


@app.route("/quote")
def quote():
    ticker = request.args.get("ticker", "").strip().upper()
    if ticker not in VALID_SYMBOLS:
        return jsonify({"error": "Unsupported symbol"}), 400
    try:
        return jsonify(market_data.get_quote(ticker))
    except MarketDataUnavailable as exc:
        log_provider_failure("twelve_data", exc)
        return jsonify({
            "error": market_data_error_message(exc, history=False),
            "state": getattr(exc, "state", "unavailable"),
        }), 503


@app.route("/api/quotes")
def batch_quotes():
    raw_symbols = request.args.get("symbols", "")
    symbols = list(dict.fromkeys(
        symbol.strip().upper() for symbol in raw_symbols.split(",") if symbol.strip()
    ))
    if not symbols or len(symbols) > 8:
        return jsonify({"error": "Provide 1 to 8 symbols"}), 400
    if any(symbol not in VALID_SYMBOLS for symbol in symbols):
        return jsonify({"error": "Unsupported symbol"}), 400

    quotes, errors = market_data.get_quotes(symbols)
    status = 200 if quotes else 503
    return jsonify({"quotes": quotes, "errors": errors}), status


@app.route("/api/history")
def history():
    ticker = request.args.get("symbol", "").strip().upper()
    if ticker not in VALID_SYMBOLS:
        return jsonify({"error": "Unsupported symbol"}), 400

    period = request.args.get("period", "1mo")
    interval = request.args.get("interval", "1d")
    try:
        points = market_data.get_history(ticker, period=period, interval=interval)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except MarketDataUnavailable as exc:
        log_provider_failure("twelve_data", exc)
        return jsonify({
            "error": market_data_error_message(exc, history=True),
            "state": getattr(exc, "state", "unavailable"),
        }), (429 if exc.state == "rate_limited" else 503), {
            "Retry-After": "61", "Cache-Control": "no-store"
        }

    return jsonify({
        "symbol": ticker,
        "period": period,
        "interval": interval,
        "points": points,
        "data_state": market_data.get_history_state(ticker, period, interval),
        "stale": market_data.get_history_state(ticker, period, interval) == "stale",
    })


@app.route("/api/history/batch")
def batch_intraday_history():
    raw_symbols = request.args.get("symbols", "")
    symbols = list(dict.fromkeys(
        symbol.strip().upper() for symbol in raw_symbols.split(",") if symbol.strip()
    ))
    if not symbols or len(symbols) > 8:
        return jsonify({"error": "Provide 1 to 8 symbols"}), 400
    if any(symbol not in VALID_SYMBOLS for symbol in symbols):
        return jsonify({"error": "Unsupported symbol"}), 400

    histories, errors = market_data.get_intraday_histories(symbols)
    limited = errors and all("rate limit" in msg.lower() for msg in errors.values())
    status = 200 if histories else (429 if limited else 503)
    return jsonify({
        "histories": histories,
        "errors": errors,
        "states": market_data.get_intraday_history_states(symbols),
    }), status, ({"Retry-After": "61", "Cache-Control": "no-store"} if not histories else {})


@app.route("/search")
def search():
    query = request.args.get("q", "").strip().upper()
    if not query:
        return jsonify([])

    matches = []
    seen = set()
    for symbol in POPULAR_SYMBOLS:
        if query in symbol:
            if symbol not in seen:
                seen.add(symbol)
                matches.append({
                    "symbol": symbol,
                    "instrument_name": SYMBOL_NAMES.get(symbol, symbol),
                    "exchange": SYMBOL_EXCHANGES.get(symbol, "United States")
                })
    return jsonify(matches[:10])


@app.route("/news")
def news():
    range_options = {
        "24h": 24,
        "7d": 24 * 7,
    }
    time_range = request.args.get("range", "")
    hours = range_options.get(time_range)
    topic = request.args.get("topic")
    if topic and topic not in ("macro", "equities", "commodities", "banks"):
        return jsonify(error="Unknown topic"), 400
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1

    try:
        return jsonify(
            {
                "articles": get_market_news(hours=hours, page=page, **({"topic": topic} if topic else {})),
                "page": page,
            }
        )
    except RuntimeError as exc:
        log_provider_failure("marketaux", exc)
        return jsonify(
            {
                "error": "Market news is unavailable right now",
            }
        ), 503


@app.route("/watchlist")
def watchlist():
    try:
        symbols = watchlist_store.get_symbols(current_visitor_id())
        return jsonify({"watchlist": symbols})
    except Exception as exc:
        log_provider_failure("postgresql", exc)
        return jsonify({"error": "Watchlist unavailable"}), 503


@app.route("/watchlist/add", methods=["POST"])
def add_to_watchlist():
    data = request.get_json(silent=True) or {}
    symbol = str(data.get("symbol", "")).strip().upper()

    if not symbol:
        return jsonify({"error": "Missing symbol"}), 400
    if symbol not in VALID_SYMBOLS:
        return jsonify({"error": "Unsupported symbol"}), 400

    try:
        watchlist_store.add_symbol(current_visitor_id(), symbol)
        return jsonify({"status": "added", "symbol": symbol})
    except Exception as exc:
        log_provider_failure("postgresql", exc)
        return jsonify({"error": "Watchlist unavailable"}), 503


@app.route("/watchlist/remove", methods=["DELETE"])
def remove_from_watchlist():
    data = request.get_json(silent=True) or {}
    symbol = str(data.get("symbol", "")).strip().upper()

    if not symbol:
        return jsonify({"error": "Missing symbol"}), 400

    try:
        watchlist_store.remove_symbol(current_visitor_id(), symbol)
        return jsonify({"status": "removed", "symbol": symbol})
    except Exception as exc:
        log_provider_failure("postgresql", exc)
        return jsonify({"error": "Watchlist unavailable"}), 503


if __name__ == "__main__":
    app.run(debug=debug_enabled())
