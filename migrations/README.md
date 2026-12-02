# Database migrations

Alembic migrations are the production PostgreSQL schema history. Applied
revision files are immutable: change the ORM model and add a new revision rather
than editing an existing migration.

Before deployment:

1. Back up PostgreSQL and record the current Git revision and image digests.
2. Review the generated SQL and its locking impact on populated tables.
3. Build the exact application image that will run the migration.
4. Run `docker compose -f deploy/compose.yaml run --rm migrate` once.
5. Start the API and worker only after the migration exits successfully.

`backend/sgp32/migrate.py` is the secret-safe production entry point. It loads
the database URL from the protected application settings and suppresses driver
details from ordinary logs. Direct Alembic commands are intended for development
and disposable test databases.

An Alembic `downgrade` is a development/test capability, not the default
production rollback mechanism. When a schema change is not backward-compatible,
restore the matching database backup together with the previous application
images.
