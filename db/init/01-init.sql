CREATE EXTENSION IF NOT EXISTS timescaledb;

DO
$$
BEGIN
   IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'as_stats_backend') THEN
      CREATE ROLE as_stats_backend LOGIN PASSWORD 'backend_pass';
   END IF;
   IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'as_stats_collector') THEN
      CREATE ROLE as_stats_collector LOGIN PASSWORD 'collector_pass';
   END IF;
END
$$;

GRANT CONNECT ON DATABASE as_stats TO as_stats_backend;
GRANT CONNECT ON DATABASE as_stats TO as_stats_collector;
GRANT USAGE, CREATE ON SCHEMA public TO as_stats_backend;
GRANT USAGE ON SCHEMA public TO as_stats_collector;

-- collector only reads config from PostgreSQL; traffic writes go to ClickHouse
ALTER DEFAULT PRIVILEGES FOR ROLE as_stats_backend IN SCHEMA public
GRANT SELECT ON TABLES TO as_stats_collector;

ALTER DEFAULT PRIVILEGES FOR ROLE as_stats_backend IN SCHEMA public
GRANT USAGE, SELECT ON SEQUENCES TO as_stats_collector;
