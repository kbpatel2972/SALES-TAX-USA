from alembic import context

from app import models  # noqa: F401  registers the tables
from app.db import Base, engine

if context.is_offline_mode():
    context.configure(url=engine.url.render_as_string(False), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
