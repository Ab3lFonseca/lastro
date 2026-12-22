from alembic import context
from sqlalchemy import create_engine

from lastro.config import get_settings
from lastro.models import Base


def include_object(obj, name, type_, reflected, compare_to):
    # As tabelas do Procrastinate têm esquema próprio, aplicado pela biblioteca.
    return not (type_ == "table" and name.startswith("procrastinate_"))


url = context.config.attributes.get("url") or get_settings().database_url
with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()
