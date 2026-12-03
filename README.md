# Network Route Optimizer API

A REST API that stores network nodes and weighted links (latency in ms) and answers
"what is the lowest-latency route between A and B?", keeping a history of every lookup.

Built test-first with Django 5.2, Django REST Framework, MySQL 8.4 and pytest.
206 tests, 100% statement and branch coverage of the application code.

> The exercise brief is confidential material. Keep this repository private or share it
> only with the intended recipient.

## Quick start (Docker)

```bash
docker compose up --build
```

That starts MySQL and the API (migrations run on start). The API is at <http://localhost:8000>.
Every setting has a development default; to change them, copy `.env.example` to `.env`
(ports: `APP_PORT`, `DB_PORT`).

```bash
curl -X POST localhost:8000/nodes -H 'Content-Type: application/json' -d '{"name": "A"}'
```

## Local development

Requires Python 3.11 to 3.13 and Docker (for MySQL).

```bash
# 1. MySQL client library, needed to build the mysqlclient driver (macOS shown)
brew install mysql-client pkg-config
export PKG_CONFIG_PATH=/opt/homebrew/opt/mysql-client/lib/pkgconfig
# Debian/Ubuntu: sudo apt install default-libmysqlclient-dev pkg-config gcc

# 2. Python environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt     # or, faster: uv pip install -r requirements.txt

# 3. Configuration and database
cp .env.example .env            # then edit the passwords
docker compose up -d db         # MySQL on localhost:3306
python manage.py migrate
python manage.py runserver
```

## Running the tests

Tests run against MySQL (not SQLite), so the unique and check constraints are really
exercised. pytest-django creates and drops a throwaway `test_<DB_NAME>` schema.

```bash
docker compose up -d db
pytest                                              # all tests
pytest --cov=routing --cov-branch --cov-report=term-missing
```

## API

All bodies are JSON. Errors always look like `{"error": "<message>"}`. URLs have no
trailing slash.

| Method and path | Success | Errors |
| --- | --- | --- |
| `POST /nodes` | 201 `{id, name}` | 400 |
| `GET /nodes` | 200 list of `{id, name}` | |
| `DELETE /nodes/{id}` | 204 | 404 |
| `POST /edges` | 201 `{id, source, destination, latency}` | 400 |
| `GET /edges` | 200 list of `{id, source, destination, latency}` | |
| `DELETE /edges/{id}` | 204 | 404 |
| `POST /routes/shortest` | 200 `{total_latency, path}` | 404 no path, 400 |
| `GET /routes/history` | 200 list of lookups, newest first | 400 |

### Examples

```bash
H='Content-Type: application/json'
for n in A B C D E; do curl -s -X POST localhost:8000/nodes -H "$H" -d "{\"name\": \"$n\"}"; echo; done

curl -s -X POST localhost:8000/edges -H "$H" -d '{"source":"A","destination":"B","latency":10.0}'
curl -s -X POST localhost:8000/edges -H "$H" -d '{"source":"B","destination":"D","latency":13.4}'
curl -s -X POST localhost:8000/edges -H "$H" -d '{"source":"A","destination":"D","latency":30.0}'
curl -s -X POST localhost:8000/edges -H "$H" -d '{"source":"B","destination":"C","latency":10.1}'
# {"id":1,"source":"A","destination":"B","latency":10.0}
```

Shortest route (the 23.4 ms two-hop path beats the direct 30.0 ms link):

```bash
curl -s -X POST localhost:8000/routes/shortest -H "$H" -d '{"source":"A","destination":"D"}'
# {"total_latency":23.4,"path":["A","B","D"]}

curl -s -X POST localhost:8000/routes/shortest -H "$H" -d '{"source":"A","destination":"E"}'
# 404 {"error":"No path exists between A and E"}

curl -s -X POST localhost:8000/routes/shortest -H "$H" -d '{"source":"A","destination":"Nope"}'
# 400 {"error":"Node 'Nope' does not exist."}
```

History, with optional filters:

```bash
curl -s 'localhost:8000/routes/history'
curl -s 'localhost:8000/routes/history?source=A&destination=D&limit=5'
curl -s 'localhost:8000/routes/history?date_from=2026-02-20&date_to=2026-02-21'
```

| Parameter | Meaning |
| --- | --- |
| `source`, `destination` | Exact, case-sensitive match |
| `limit` | 1 to 1000, default 100 |
| `date_from`, `date_to` | Inclusive. ISO 8601 datetime (`Z` or offset; no offset means UTC) or a plain date, which covers the whole day |

Each history item: `id, source, destination, total_latency, path, created_at, status, error`,
where `status` is `success`, `no_path` or `error`.

Deleting:

```bash
curl -s -X DELETE localhost:8000/edges/1 -i     # 204
curl -s -X DELETE localhost:8000/nodes/5 -i     # 204, also removes the node's edges
```

## Design decisions

| Topic | Decision |
| --- | --- |
| Edge direction | Links are bidirectional and stored once, with the lower node id in `node_a`. A database check enforces this |
| Duplicate edge | The same pair in either order returns 400 |
| Self-loop edge | 400 |
| Delete node | Cascades to its edges, returns 204. Route history is untouched |
| Delete edge | Removes the single row, so both directions go. Returns 204 |
| Failed lookups | 404 no-path and 400 unknown-node lookups are logged. A body that fails validation (missing or malformed name) is not |
| Source equals destination | 200 with latency 0 and a one-node path (an assumption; logged as `success`) |
| History order | Newest first, with the id as a tiebreak |
| Node names | Strings, trimmed, 1 to 100 characters, unique and case-sensitive (`utf8mb4_bin`) |
| Latency | A JSON number (not a string or boolean) from 0.001 to 9,999,999.999 with at most 3 decimals, stored as `DECIMAL(10,3)` |
| Totals | Rounded to 3 decimals. Equal-cost paths resolve deterministically to the lower node id |
| Route logs | `RouteQuery` stores node names as plain text, not foreign keys, so unknown-node lookups can be logged and history survives deletions. Its total column is wider (`DECIMAL(15,3)`) because a route sums many edges |
| Algorithm | Dijkstra with `heapq`, stale heap entries skipped. `routing/services/graph.py` is pure Python with no Django imports. The graph is read fresh on every request (2 queries) |
| Errors | One shape everywhere, including 404, 405, 415 and 500. Unexpected errors never leak internals |

### Not built, on purpose

- **Authentication.** The brief defines none. Adding token or OAuth auth would be a DRF permission class away.
- **Pagination of `GET /nodes` and `GET /edges`.** Not in the brief.
- **A CI workflow.** Tests run locally with `pytest` against the Docker MySQL.
- **Caching the graph.** It is reloaded per request for correctness; a cache would need invalidation on every node or edge change.

## Project layout

```
config/            settings.py, urls.py, wsgi.py
routing/
  models.py        Node, Edge, RouteQuery and their constraints
  serializers.py   request validation and response shapes
  views.py         thin DRF views and the JSON 404/500 handlers
  exceptions.py    turns every error into {"error": "..."}
  services/
    graph.py       Dijkstra (pure Python)
    routing.py     build_graph() and find_shortest_route() with logging
    edges.py       create_edge()
    nodes.py       lookup_nodes()
    errors.py      ServiceError
tests/             pytest suite, grouped by endpoint and layer
docker/            container entrypoint and MySQL init script
```

## How it was built

Test-first: each slice has a failing test commit followed by the implementation commit. The
order was the pure algorithm, then models, then endpoints from simplest to most involved,
then a hardening pass for boundaries, query counts and race conditions.
