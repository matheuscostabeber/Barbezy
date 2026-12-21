-- Roda uma vez, quando o volume do Postgres é criado.
-- btree_gist permite a exclusion constraint que impede dois agendamentos no mesmo horário.
CREATE EXTENSION IF NOT EXISTS btree_gist;
