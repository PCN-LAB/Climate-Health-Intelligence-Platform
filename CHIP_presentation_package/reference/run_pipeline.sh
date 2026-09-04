#!/bin/bash
# Exit immediately if a command exits with a non-zero status
set -e

echo "=== CHIP Data Cleaning Pipeline Setup ==="

# 1. Recreate the Python Virtual Environment
echo "Recreating Python virtual environment..."
if [ -d "venv" ]; then
    echo "Removing old/broken venv..."
    rm -rf venv
fi

python3 -m venv venv
echo "Installing dependencies (psycopg2-binary)..."
./venv/bin/pip install --upgrade pip
./venv/bin/pip install psycopg2-binary

# 2. Check and start PostgreSQL in Docker
echo "Checking Docker connection..."
DOCKER_CMD="docker"
if ! docker ps >/dev/null 2>&1; then
    if sudo docker ps >/dev/null 2>&1; then
        DOCKER_CMD="sudo docker"
        echo "Using 'sudo docker' for container commands."
    else
        echo "Error: Docker daemon is not accessible. Please ensure Docker is running and your user has permissions (or run this script with sudo)."
        exit 1
    fi
fi

CONTAINER_NAME="chip_postgres"
DB_NAME="chip_db"
DB_USER="admin"
DB_PASS="12345"

# Helper function to check if port is in use
is_port_in_use() {
    local port=$1
    if command -v python3 >/dev/null 2>&1; then
        python3 -c "import socket; s = socket.socket(); s.connect(('127.0.0.1', $port))" >/dev/null 2>&1
        return $?
    elif command -v nc >/dev/null 2>&1; then
        nc -z 127.0.0.1 $port >/dev/null 2>&1
        return $?
    else
        (echo > /dev/tcp/127.0.0.1/$port) >/dev/null 2>&1
        return $?
    fi
}

# Helper function to find a free port
find_free_port() {
    local port=$1
    while is_port_in_use $port; do
        port=$((port + 1))
    done
    echo $port
}

CONTAINER_EXISTS=$($DOCKER_CMD ps -a --format '{{.Names}}' | grep -Eq "^${CONTAINER_NAME}$" && echo "yes" || echo "no")

if [ "$CONTAINER_EXISTS" = "yes" ]; then
    IS_RUNNING=$($DOCKER_CMD ps --format '{{.Names}}' | grep -Eq "^${CONTAINER_NAME}$" && echo "yes" || echo "no")
    if [ "$IS_RUNNING" = "yes" ]; then
        # Container is already running. Get its host port.
        DB_PORT=$($DOCKER_CMD port ${CONTAINER_NAME} 5432 | head -n1 | awk -F':' '{print $NF}')
        DB_PORT=$(echo "$DB_PORT" | tr -d '[:space:]')
        if [ -z "$DB_PORT" ]; then
            DB_PORT=5432
        fi
        echo "PostgreSQL container '${CONTAINER_NAME}' is already running on port ${DB_PORT}."
    else
        # Container exists but is stopped. Get configured port.
        EXISTING_PORT=$($DOCKER_CMD inspect --format='{{(index (index .HostConfig.PortBindings "5432/tcp") 0).HostPort}}' ${CONTAINER_NAME} 2>/dev/null || echo "")
        EXISTING_PORT=$(echo "$EXISTING_PORT" | tr -d '[:space:]')
        if [ -z "$EXISTING_PORT" ]; then
            EXISTING_PORT=5432
        fi
        
        if is_port_in_use ${EXISTING_PORT}; then
            echo "Container '${CONTAINER_NAME}' is stopped, but its mapped port ${EXISTING_PORT} is in use by another process."
            echo "Recreating container '${CONTAINER_NAME}' on a free port..."
            $DOCKER_CMD rm ${CONTAINER_NAME}
            DB_PORT=$(find_free_port 5432)
            echo "Starting new PostgreSQL container '${CONTAINER_NAME}' on port ${DB_PORT}..."
            $DOCKER_CMD run --name ${CONTAINER_NAME} \
                -e POSTGRES_DB=${DB_NAME} \
                -e POSTGRES_USER=${DB_USER} \
                -e POSTGRES_PASSWORD=${DB_PASS} \
                -p ${DB_PORT}:5432 \
                -d postgres:latest
        else
            echo "Starting existing PostgreSQL container '${CONTAINER_NAME}' on port ${EXISTING_PORT}..."
            $DOCKER_CMD start ${CONTAINER_NAME}
            DB_PORT=${EXISTING_PORT}
        fi
    fi
else
    DB_PORT=$(find_free_port 5432)
    echo "Starting new PostgreSQL container '${CONTAINER_NAME}' on port ${DB_PORT}..."
    $DOCKER_CMD run --name ${CONTAINER_NAME} \
        -e POSTGRES_DB=${DB_NAME} \
        -e POSTGRES_USER=${DB_USER} \
        -e POSTGRES_PASSWORD=${DB_PASS} \
        -p ${DB_PORT}:5432 \
        -d postgres:latest
fi

echo "Waiting for PostgreSQL inside container to accept connections..."
for i in {1..30}; do
    if $DOCKER_CMD exec -i ${CONTAINER_NAME} pg_isready -U ${DB_USER} -d ${DB_NAME} >/dev/null 2>&1; then
        echo "PostgreSQL is ready!"
        break
    fi
    echo "Still waiting for PostgreSQL to start... ($i/30)"
    sleep 1
done

export DB_PORT
export DB_NAME
export DB_USER
export DB_PASS

# 3. Restore database dump
echo "Checking if database needs restoration..."
# Run a simple query to see if table_registry exists
TABLE_EXISTS=$($DOCKER_CMD exec -i ${CONTAINER_NAME} psql -U ${DB_USER} -d ${DB_NAME} -t -c "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'table_registry');" 2>/dev/null | tr -d '[:space:]')

if [ "$TABLE_EXISTS" = "t" ]; then
    echo "Database appears to be already restored (table_registry exists). Skipping restore."
else
    echo "Loading SQL dump from chip_db_dump.sql into '${DB_NAME}'..."
    $DOCKER_CMD exec -i ${CONTAINER_NAME} psql -U ${DB_USER} -d ${DB_NAME} -q < chip_db_dump.sql >/dev/null
    echo "Database restored successfully."
fi

# 4. Run the scripts
echo "Running ingestion script (Bronze layer)..."
./venv/bin/python ingest.py

echo "Running parsing script (Silver layer)..."
./venv/bin/python parse_silver.py

echo "=== Pipeline completed successfully! ==="
