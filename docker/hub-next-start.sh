#!/bin/sh
# Start the hub of `make next`: forward the development stack's ports from the
# container's localhost to the host, migrate as a deploy does, then serve.
# 0.0.0.0 inside the container only: `make next` publishes the port on the
# host's 127.0.0.1, as `make dev` binds it, since the development SECRET_KEY is
# public.
set -e
for port in 7080 7432 7379; do
    socat "TCP-LISTEN:${port},bind=127.0.0.1,fork,reuseaddr" "TCP:host.docker.internal:${port}" &
done
alembic upgrade head
exec uvicorn metaseed_hub.main:app --host 0.0.0.0 --port 7001
