"""Database settings from a single connection URL (e.g. a Neon PostgreSQL URL).

    DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require&channel_binding=require

Query-string options (sslmode, channel_binding, connect_timeout, ...) are passed
straight to the PostgreSQL driver. With no DATABASE_URL the project uses SQLite.
"""

from urllib.parse import parse_qsl, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured

POSTGRES_SCHEMES = {"postgres", "postgresql", "pgsql"}


def database_from_url(url, conn_max_age=60):
    parsed = urlparse(url)
    if parsed.scheme not in POSTGRES_SCHEMES:
        raise ImproperlyConfigured(
            f"DATABASE_URL must start with postgresql:// (got '{parsed.scheme}://')."
        )
    name = unquote(parsed.path.lstrip("/"))
    if not (parsed.hostname and name):
        raise ImproperlyConfigured("DATABASE_URL must include a host and a database name.")

    options = dict(parse_qsl(parsed.query))
    host = parsed.hostname
    config = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": name,
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": host,
        "PORT": str(parsed.port or ""),
        "OPTIONS": options,
        # Reuse connections for a minute, and check them first: Neon suspends idle
        # databases, which closes connections Django might otherwise try to reuse.
        "CONN_MAX_AGE": conn_max_age,
        "CONN_HEALTH_CHECKS": True,
    }
    # Neon's pooled endpoint ("-pooler" in the host) runs PgBouncer in transaction
    # mode, which doesn't support server-side cursors.
    if "-pooler" in host:
        config["DISABLE_SERVER_SIDE_CURSORS"] = True
    return config
