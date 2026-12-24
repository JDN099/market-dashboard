-- Private Neon reports. Dates use America/Toronto. No raw request or visitor logs.
CREATE TABLE IF NOT EXISTS marketv_counts (
    day date NOT NULL,
    kind text NOT NULL,
    label text NOT NULL,
    hits bigint NOT NULL DEFAULT 1,
    PRIMARY KEY (day, kind, label)
);
CREATE TABLE IF NOT EXISTS marketv_daily_ids (
    day date NOT NULL,
    browser bytea NOT NULL,
    PRIMARY KEY (day, browser)
);
CREATE TABLE IF NOT EXISTS marketv_timings (
    day date NOT NULL,
    route text NOT NULL,
    status integer NOT NULL,
    calls bigint NOT NULL DEFAULT 1,
    total_ms double precision NOT NULL,
    max_ms double precision NOT NULL,
    slow bigint NOT NULL,
    PRIMARY KEY (day, route, status)
);
CREATE OR REPLACE VIEW marketv_overview AS
WITH traffic AS (
    SELECT day, sum(hits) FILTER (WHERE kind='page') AS page_views,
           sum(hits) FILTER (WHERE kind='visitor') AS daily_visitors,
           sum(hits) FILTER (WHERE kind='feature') AS feature_uses
    FROM marketv_counts GROUP BY day
), api AS (
    SELECT day, sum(calls) AS api_requests,
           round((sum(total_ms)/sum(calls))::numeric,1) AS avg_ms,
           sum(slow) AS requests_over_1s,
           sum(calls) FILTER (WHERE status>=400) AS errors
    FROM marketv_timings GROUP BY day
)
SELECT day, coalesce(daily_visitors,0) AS daily_visitors,
       coalesce(page_views,0) AS page_views, coalesce(feature_uses,0) AS feature_uses,
       coalesce(api_requests,0) AS api_requests, avg_ms,
       coalesce(requests_over_1s,0) AS requests_over_1s, coalesce(errors,0) AS errors
FROM traffic FULL JOIN api USING(day) ORDER BY day DESC;
CREATE OR REPLACE VIEW marketv_usage AS
SELECT day,kind,label,hits FROM marketv_counts WHERE kind IN ('page','feature')
ORDER BY day DESC,kind,hits DESC;
CREATE OR REPLACE VIEW marketv_api_performance AS
SELECT day, route, sum(calls) AS requests,
       round((sum(total_ms)/sum(calls))::numeric,1) AS avg_ms,
       round(max(max_ms)::numeric,1) AS max_ms, sum(slow) AS requests_over_1s,
       coalesce(sum(calls) FILTER (WHERE status BETWEEN 400 AND 499),0) AS client_errors,
       coalesce(sum(calls) FILTER (WHERE status>=500),0) AS server_errors,
       round(100*coalesce(sum(calls) FILTER (WHERE status>=400),0)/sum(calls),2) AS error_pct
FROM marketv_timings GROUP BY day,route ORDER BY day DESC,requests DESC;
REVOKE ALL ON marketv_counts, marketv_daily_ids, marketv_timings, marketv_overview, marketv_usage, marketv_api_performance FROM PUBLIC;
