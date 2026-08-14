"""
Holds per-request context that tools need but can't receive as arguments.
Set by run_agent() at the start of each request. Not thread-safe but safe for
single-user async use (one request at a time from the extension).
"""

browser_session_cookie: str | None = None  # JSESSIONID from the user's browser
