"""BLS bls.ics and monthly list snapshot retrieved 2026-12-22; UTC times, fallback only."""

from datetime import date, datetime, timezone

from services.economic_calendar.models import CalendarEvent, CalendarResult
from services.economic_calendar.providers.bls import BLS_SOURCE, BLS_SCHEDULE_URL, classify_bls_impact

RETRIEVED = datetime(2026, 12, 22, 23, 58, tzinfo=timezone.utc)
RELEASES = (
    ('2026-01-07T15:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-01-07T15:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-01-08T13:30', 'Productivity and Costs'),
    ('2026-01-09T13:30', 'Employment Situation'),
    ('2026-01-13T13:30', 'Real Earnings'),
    ('2026-01-13T13:30', 'Consumer Price Index'),
    ('2026-01-14T13:30', 'Producer Price Index'),
    ('2026-01-15T13:30', 'U.S. Import and Export Price Indexes'),
    ('2026-01-16T15:00', 'Occupational Requirements in the United States'),
    ('2026-01-16T15:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-01-22T15:00', 'Employer-Reported Workplace Injuries and Illnesses (Annual)'),
    ('2026-01-22T15:00', 'Work Experience of the Population (Annual)'),
    ('2026-01-27T15:00', 'State Job Openings and Labor Turnover'),
    ('2026-01-27T15:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-01-28T15:00', 'Usual Weekly Earnings of Wage and Salary Workers'),
    ('2026-01-29T13:30', 'Productivity and Costs'),
    ('2026-01-30T13:30', 'Producer Price Index'),
    ('2026-02-05T15:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-02-06T15:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-02-10T13:30', 'U.S. Import and Export Price Indexes'),
    ('2026-02-10T13:30', 'Employment Cost Index'),
    ('2026-02-11T13:30', 'Employment Situation'),
    ('2026-02-13T13:30', 'Consumer Price Index'),
    ('2026-02-13T13:30', 'Real Earnings'),
    ('2026-02-18T15:00', 'Union Membership (Annual)'),
    ('2026-02-19T15:00', 'Census of Fatal Occupational Injuries'),
    ('2026-02-19T15:00', 'State Job Openings and Labor Turnover'),
    ('2026-02-20T15:00', 'Major Work Stoppages (Annual)'),
    ('2026-02-24T15:00', 'Employer Costs for Employee Compensation'),
    ('2026-02-26T15:00', 'Quarterly Data Series on Business Employment Dynamics'),
    ('2026-02-27T13:30', 'Producer Price Index'),
    ('2026-03-03T15:00', 'People with a Disability: Labor Force Characteristics'),
    ('2026-03-05T13:30', 'Productivity and Costs'),
    ('2026-03-05T13:30', 'U.S. Import and Export Price Indexes'),
    ('2026-03-06T13:30', 'Employment Situation'),
    ('2026-03-10T14:00', 'County Employment and Wages'),
    ('2026-03-11T12:30', 'Real Earnings'),
    ('2026-03-11T12:30', 'Consumer Price Index'),
    ('2026-03-13T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-03-18T12:30', 'Producer Price Index'),
    ('2026-03-19T14:00', 'Total Factor Productivity'),
    ('2026-03-20T14:00', 'Employer Costs for Employee Compensation'),
    ('2026-03-24T12:30', 'Productivity and Costs'),
    ('2026-03-25T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-03-31T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-04-03T12:30', 'Employment Situation'),
    ('2026-04-08T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-04-10T12:30', 'Consumer Price Index'),
    ('2026-04-10T12:30', 'Real Earnings'),
    ('2026-04-14T12:30', 'Producer Price Index'),
    ('2026-04-15T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-04-16T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-04-16T14:00', 'Usual Weekly Earnings of Wage and Salary Workers'),
    ('2026-04-22T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-04-23T14:00', 'Employment Characteristics of Families'),
    ('2026-04-28T14:00', 'Employment Situation of Veterans'),
    ('2026-04-29T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-04-29T14:00', 'Quarterly Data Series on Business Employment Dynamics'),
    ('2026-04-30T12:30', 'Employment Cost Index'),
    ('2026-05-05T14:00', 'Labor Market Experience, Education, Partner Status, and Health for those Born 1980-1984'),
    ('2026-05-05T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-05-06T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-05-07T12:30', 'Productivity and Costs'),
    ('2026-05-08T12:30', 'Employment Situation'),
    ('2026-05-12T12:30', 'Real Earnings'),
    ('2026-05-12T12:30', 'Consumer Price Index'),
    ('2026-05-13T12:30', 'Producer Price Index'),
    ('2026-05-14T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-05-15T14:00', 'Occupational Employment and Wages'),
    ('2026-05-19T14:00', 'Labor Force Characteristics of Foreign-born Workers'),
    ('2026-05-19T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-05-22T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-05-28T14:00', 'Productivity and Costs by Industry: Wholesale Trade and Retail Trade'),
    ('2026-05-28T14:00', 'Productivity by State'),
    ('2026-06-02T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-06-02T14:00', 'County Employment and Wages'),
    ('2026-06-03T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-06-04T12:30', 'Productivity and Costs'),
    ('2026-06-05T12:30', 'Employment Situation'),
    ('2026-06-10T12:30', 'Real Earnings'),
    ('2026-06-10T12:30', 'Consumer Price Index'),
    ('2026-06-11T12:30', 'Producer Price Index'),
    ('2026-06-12T14:00', 'Employer Costs for Employee Compensation'),
    ('2026-06-16T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-06-23T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-06-24T14:00', 'Total Factor Productivity for Detailed Industries'),
    ('2026-06-24T14:00', 'Productivity and Costs by Industry: Manufacturing and Mining Industries'),
    ('2026-06-25T14:00', 'American Time Use Survey'),
    ('2026-06-30T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-07-01T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-07-02T12:30', 'Employment Situation'),
    ('2026-07-14T12:30', 'Real Earnings'),
    ('2026-07-14T12:30', 'Consumer Price Index'),
    ('2026-07-15T12:30', 'Producer Price Index'),
    ('2026-07-17T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-07-21T14:00', 'Usual Weekly Earnings of Wage and Salary Workers'),
    ('2026-07-21T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-07-22T14:00', 'State Job Openings and Labor Turnover'),
    ('2026-07-29T14:00', 'Quarterly Data Series on Business Employment Dynamics'),
    ('2026-07-29T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-07-31T12:30', 'Employment Cost Index'),
    ('2026-08-04T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-08-06T12:30', 'Productivity and Costs'),
    ('2026-08-07T12:30', 'Employment Situation'),
    ('2026-08-12T12:30', 'Real Earnings'),
    ('2026-08-12T12:30', 'Consumer Price Index'),
    ('2026-08-13T12:30', 'Producer Price Index'),
    ('2026-08-18T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-08-20T14:00', 'Summer Youth Labor Force'),
    ('2026-08-21T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-08-26T14:00', 'Access to and Use of Leave'),
    ('2026-08-27T14:00', 'Worker Displacement'),
    ('2026-08-27T14:00', 'Employment Projections and Occupational Outlook Handbook'),
    ('2026-08-28T14:00', 'Current Employment Statistics Preliminary Benchmark (State and Area)'),
    ('2026-08-28T14:00', 'County Employment and Wages'),
    ('2026-08-28T14:00', 'Current Employment Statistics Preliminary Benchmark (National)'),
    ('2026-09-01T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-09-02T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-09-03T12:30', 'Productivity and Costs'),
    ('2026-09-04T12:30', 'Employment Situation'),
    ('2026-09-09T14:00', 'Employer Costs for Employee Compensation'),
    ('2026-09-10T12:30', 'Producer Price Index'),
    ('2026-09-11T12:30', 'Real Earnings'),
    ('2026-09-11T12:30', 'Consumer Price Index'),
    ('2026-09-16T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-09-18T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-09-24T14:00', 'Job Flexibilities and Work Schedules'),
    ('2026-09-24T14:00', 'Employee Tenure'),
    ('2026-09-25T14:00', 'Employee Benefits in the United States'),
    ('2026-09-29T14:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-09-30T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-10-02T12:30', 'Employment Situation'),
    ('2026-10-14T12:30', 'Real Earnings'),
    ('2026-10-14T12:30', 'Consumer Price Index'),
    ('2026-10-15T12:30', 'Producer Price Index'),
    ('2026-10-16T12:30', 'U.S. Import and Export Price Indexes'),
    ('2026-10-20T14:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-10-21T14:00', 'Usual Weekly Earnings of Wage and Salary Workers'),
    ('2026-10-28T14:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-10-28T14:00', 'Quarterly Data Series on Business Employment Dynamics'),
    ('2026-10-29T14:00', 'Consumer Expenditures'),
    ('2026-10-30T12:30', 'Employment Cost Index'),
    ('2026-11-03T15:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-11-05T13:30', 'Productivity and Costs'),
    ('2026-11-06T13:30', 'Employment Situation'),
    ('2026-11-10T13:30', 'Consumer Price Index'),
    ('2026-11-10T13:30', 'Real Earnings'),
    ('2026-11-13T13:30', 'Producer Price Index'),
    ('2026-11-17T13:30', 'U.S. Import and Export Price Indexes'),
    ('2026-11-18T15:00', 'Employer-Reported Workplace Injuries and Illnesses (Annual)'),
    ('2026-11-20T15:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-12-01T15:00', 'Job Openings and Labor Turnover Survey'),
    ('2026-12-02T15:00', 'County Employment and Wages'),
    ('2026-12-02T15:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2026-12-04T13:30', 'Employment Situation'),
    ('2026-12-08T13:30', 'Productivity and Costs (R)'),
    ('2026-12-10T13:30', 'Consumer Price Index'),
    ('2026-12-10T13:30', 'Real Earnings'),
    ('2026-12-15T13:30', 'Producer Price Index'),
    ('2026-12-16T15:00', 'College Enrollment and Work Activity of High School Graduates'),
    ('2026-12-16T15:00', 'Employer Costs for Employee Compensation'),
    ('2026-12-17T13:30', 'U.S. Import and Export Price Indexes'),
    ('2026-12-18T15:00', 'State Employment and Unemployment (Monthly)'),
    ('2026-12-18T15:00', 'Work Experience of the Population (Annual)'),
    ('2026-12-30T15:00', 'Metropolitan Area Employment and Unemployment (Monthly)'),
    ('2027-01-05T15:00', 'Job Openings and Labor Turnover Survey'),
    ('2027-01-08T13:30', 'Employment Situation'),
    ('2027-01-13T13:30', 'Consumer Price Index'),
    ('2027-01-13T13:30', 'Real Earnings'),
    ('2027-01-14T13:30', 'Producer Price Index'),
    ('2027-01-15T13:30', 'U.S. Import and Export Price Indexes'),
    ('2027-01-20T15:00', 'Usual Weekly Earnings of Wage and Salary Workers'),
    ('2027-01-22T15:00', 'Occupational Requirements in the United States'),
    ('2027-01-26T15:00', 'State Employment and Unemployment (Monthly)'),
    ('2027-01-27T15:00', 'Quarterly Data Series on Business Employment Dynamics'),
    ('2027-01-29T13:30', 'Employment Cost Index'),
)
_months = {}


def lookup(start, end, countries, importances):
    from services.economic_calendar.monthly import fetch_month

    now = datetime.now(timezone.utc)
    months = sorted({d.strftime("%Y/%m") for d in (start, end, start + (end-start)//2)})
    releases = []
    updated = now
    for month in months:
        stamp, rows = _months.get(month, (None, None))
        if not stamp or (now - stamp).total_seconds() >= (21600 if rows else 600):
            try:
                rows = fetch_month(month)
            except (OSError, ValueError):
                rows = None
            if len(_months) >= 24:
                _months.clear()
            stamp = now
            _months[month] = stamp, rows
        if not rows:
            rows = [row for row in RELEASES if row[0][:7] == month.replace("/", "-")]
            if not rows:
                return None
            stamp = RETRIEVED
        updated = min(updated, stamp)
        releases.extend(rows)
    return render(releases, updated, start, end, countries, importances)


def render(releases, updated, start, end, countries, importances):
    events = []
    for i, (stamp, name) in enumerate(releases):
        scheduled = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
        impact = classify_bls_impact(name)
        if start <= scheduled.date() <= end and "US" in countries and impact in importances:
            events.append(CalendarEvent(
                id=f"bls-list-{stamp}-{i}", name=name, provider="bls", scheduled_at=scheduled,
                importance=impact, country="US", currency="USD", source=BLS_SOURCE,
                source_url=BLS_SCHEDULE_URL, reporting_period=None, actual=None,
                forecast=None, previous=None,
            ))
    if updated != RETRIEVED:
        return CalendarResult(events, ["bls"], updated)
    return CalendarResult(events, ["bls"], RETRIEVED, stale=True,
                          warning="Using the December 22 BLS schedule snapshot. Dates may have changed.")
