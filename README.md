# Smart Food Delivery Dispatch System

A full-stack food-delivery dispatch simulation built with **FastAPI**, **React**, and **TypeScript**. It visualizes how a dispatch service can prioritize orders, find nearby delivery partners, batch nearby work, and handle urgent orders using custom data structures.

**Demo and walkthrough:** [View the project files on Google Drive](https://drive.google.com/drive/folders/1SWCKSkDEIkDiq4pZKUafltzXlYLu5pFc)

## 🎯 Core Functionality

The simulation covers the main dispatch lifecycle:

1. **Adding delivery partners:** Add partners to the 100 × 100 map.
2. **Placing orders:** Normal orders use priority `1`; urgent orders use priority `10` in the UI. The API accepts an integer priority.
3. **Dispatch allocation:** Pending orders are considered by priority and matched to the nearest available partner.
4. **Order batching:** Nearby pending orders can join the same partner up to a maximum batch capacity of **4 orders**.
5. **Live visualization:** The map displays partner and order locations, assigned routes, partner capacity, and centroid catchment rings.
6. **Lifecycle actions:** Complete a delivery, remove a partner or order, seed partners, or reset the simulation.

## 🧠 Behind the Scenes: How Orders Are Assigned

### 1. Priority queue and spatial search (Max-Heap and KD-Tree)

New orders enter a custom max-heap, where a larger numeric value means higher priority. Insertion and removal from the heap take **O(log N)** time. The dispatcher examines the highest-priority pending order and queries a custom 2D KD-Tree for the nearest available partner.

The KD-Tree prunes regions that cannot contain a closer partner. Its lookup is often close to **O(log P)** for a reasonably balanced tree, but this implementation does not rebalance, so a poorly ordered or skewed dataset can approach **O(P)**. Removing a partner currently rebuilds the tree, which costs **O(P)** plus reinsertion work.

### 2. Batching and centroid matching

When an available partner receives an order, the service sweeps the other pending orders and batches orders within a **20-unit Euclidean radius** of the primary order, stopping at the 4-order capacity. Because the API dispatches after each order arrives, this initial sweep batches orders that are already waiting in the queue.

If a partner is busy and still has capacity, the service calculates the centroid of the partner location and the locations of the orders in that partner's batch. A pending order within 20 units of this centroid can be added to that batch. The frontend's **Show/Hide Centroid Rings** toggle visualizes this catchment region.

### 3. Urgent-order pre-emption

An order with priority **9 or higher** can be routed to the closest busy partner when the available-partner path cannot serve it. If that partner's batch is full, the service finds the lowest-priority order in the batch and replaces it only when that order has a strictly lower priority. The displaced order returns to the pending queue.

### 4. Removal and completion behavior

Removing an active partner releases that partner's undelivered batch orders back to `PENDING`, removes the partner from the spatial indexes, and retries dispatch. Removing an assigned order removes it from the batch and updates the partner's capacity. Completing delivery marks that partner's assigned orders as delivered and makes the partner available again.

## 📊 Dispatch Scale Benchmark

The checked-in benchmark measures sequential `DispatchService.place_order` calls in two workloads: an empty partner roster, and one partner who fills a 4-order batch and then has no remaining capacity. The first case exposed an unnecessary full-queue retry on every new order; the second exposed the same issue when every partner was busy and full. The service now leaves the queue intact in both cases and retries when partner capacity changes. These are in-memory service-level measurements using prebuilt `Order` objects, not HTTP/network throughput or frontend rendering.

Run the same workload from `backend/`:

```bash
python -m benchmarks.benchmark_dispatch --sizes 100 1000 10000
```

**Empty partner roster**

| Orders submitted | Orders pending | Before: queue sweep (s, 1 run) | After: median total (s, 5 runs) | After: P95 service latency | After: ingest rate |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 100 | 0.0071 | 0.000052 | 0.000583 ms | 1,924,632 orders/s |
| 1,000 | 1,000 | 0.7961 | 0.000553 | 0.000500 ms | 1,809,136 orders/s |
| 10,000 | 10,000 | 102.7626 | 0.006404 | 0.000583 ms | 1,561,473 orders/s |

**One partner, then full**

| Orders submitted | Orders assigned | Orders pending | Median total (5 runs) | P95 service latency | Ingest rate |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 4 | 96 | 0.000204 s | 0.001375 ms | 489,795 orders/s |
| 1,000 | 4 | 996 | 0.001008 s | 0.000917 ms | 991,900 orders/s |
| 10,000 | 4 | 9,996 | 0.010931 s | 0.001042 ms | 914,833 orders/s |

**Environment:** Python 3.12.5, macOS 27.2, arm64, 8 logical CPUs. The post-change values are medians across five runs; the pre-change baseline is a single run from the same environment. The script emits the raw measurements as JSON so results can be reproduced and compared on another machine.

**How to read these tests:** before the no-partner early exit, the empty-roster backlog took 102.76 seconds at 10,000 orders because each arrival retried every queued order. The updated empty-roster case takes 0.006404 seconds at 10,000 orders. With one partner, the first four colocated orders are assigned and the remaining 9,996 stay pending; ingesting all 10,000 takes 0.010931 seconds. These figures show that pending intake stays inexpensive when no dispatch can make progress. They do not measure throughput while dispatching a large fleet, delivery completion, or HTTP requests. Adding partners to release a large backlog still triggers dispatch work and remains unmeasured.

### Successful Dispatch Hot-Path Benchmark

The separate hot-path benchmark generates orders through the same full-length UUID format as the API and gives the service one available partner per order. This deliberately provisions enough capacity to measure successful nearest-partner assignment rather than fleet exhaustion. Partner setup is timed separately; per-order latency includes UUID generation, Pydantic model creation, and `DispatchService.place_order`. HTTP transport/serialization is excluded. Each point is the median of three runs.

Run it from `backend/`:

```bash
python -m benchmarks.benchmark_successful_dispatch --sizes 100 1000 10000 --runs 3
```

| Orders | Partners | Assigned | Pending | Partner setup (s) | Dispatch time (s) | Orders/s | P50 (ms) | P95 (ms) | P99 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 100 | 100 | 0 | 0.000732 | 0.002661 | 37,583 | 0.025250 | 0.027375 | 0.079833 |
| 1,000 | 1,000 | 1,000 | 0 | 0.008558 | 0.028632 | 34,926 | 0.026958 | 0.030500 | 0.078917 |
| 10,000 | 10,000 | 10,000 | 0 | 0.112334 | 0.347560 | 28,772 | 0.030375 | 0.035167 | 0.082250 |

This workload also exposed the cost of removing each assigned partner by rebuilding the KD-Tree. The dispatch path now keeps partners in the spatial tree and filters by availability during nearest-neighbor search; removal rebuilds remain limited to actual partner deletion. These results are local in-memory service timings, not production capacity claims. The one-to-one partner/order ratio is intentionally generous and isolates the successful assignment path; a constrained-fleet workload and an HTTP load test are still useful follow-ups.

## ⚙️ Tech Stack and Architecture

- **Frontend:** React, TypeScript, Vite, Tailwind CSS; polls the partner and order endpoints once per second.
- **Backend API:** Python and FastAPI, with Pydantic request and response models.
- **Dispatch service:** in-memory orders, partners, and batches, with a synchronous dispatch loop.
- **Custom data structures:**
  - `KDTree`: nearest-partner lookup on the 2D map.
  - `PriorityQueue`: max-heap for pending order priority.
  - `Treap`: randomized balanced-tree structure maintained as a secondary index for available partners. It is not currently used by the dispatch hot path.

### Design trade-offs and production path

The custom structures make the algorithms inspectable and keep the simulation self-contained. The current application is a **single-process educational simulation**, not a production dispatch service. State is in memory and is lost on restart; multiple workers would not share state. There is no authentication, authorization, rate limiting, persistent database, or production observability. CORS is permissive for local development. Distances are straight-line measurements on a flat grid, not road distances or ETAs.

For a production system, I would persist state in a transactional database, use a shared queue or event stream for dispatch work, and run stateless API workers. PostGIS or a geospatial cache could serve spatial queries while a routing service calculates road distance and arrival time. The custom KD-Tree and in-memory heap would need profiling under realistic partner and order distributions before being considered for production use. Authentication, request limits, rate limiting, metrics, tracing, and multi-worker consistency would also be required.

## 🚀 Run Locally

### Docker Compose

Requires Docker Compose. From the repository root:

```bash
docker compose up --build
```

Open the map at [http://localhost:5173](http://localhost:5173). The API runs at [http://localhost:3000](http://localhost:3000), and its interactive docs are at [http://localhost:3000/docs](http://localhost:3000/docs).

### Run without Docker

Start the backend in one terminal:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Start the frontend in another terminal:

```bash
cd frontend
npm ci
npm run dev
```

The frontend defaults to `http://localhost:3000`. To use a different backend URL, set `VITE_API_URL` in `frontend/.env.local`. The root [.env.example](.env.example) documents the variable used by Docker Compose.

## 🧪 Tests, Benchmarks, and CI

Run backend tests from `backend/`:

```bash
python -m unittest discover -s tests -v
```

Run frontend checks from `frontend/`:

```bash
npm ci
npm run lint
npm test -- --run
npm run build
```

GitHub Actions runs backend tests, frontend tests, lint, and a production build on pushes and pull requests. The dispatch benchmark is a separate, reproducible command so its machine-dependent timings do not make CI flaky.

## 📄 License

See [LICENSE](LICENSE) for usage terms.
