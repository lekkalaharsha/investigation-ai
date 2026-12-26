"""Alembic entry point. The connection is always handed over by app.db.Database.migrate()."""

from alembic import context

context.configure(connection=context.config.attributes["connection"], target_metadata=None)
with context.begin_transaction():
    context.run_migrations()
