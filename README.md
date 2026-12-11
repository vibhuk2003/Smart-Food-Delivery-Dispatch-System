# Smart Food Delivery Dispatch System

**A full-stack simulation of spatial order dispatch, batching, and urgent-order handling.** Built with FastAPI, React, and TypeScript, with custom implementations of a KD-Tree, max-heap, and Treap.

**Demo & walkthrough:** [Open the project files on Google Drive](https://drive.google.com/drive/folders/1SWCKSkDEIkDiq4pZKUafltzXlYLu5pFc)

> **At a glance:** 100 × 100 dispatch map · batch capacity 4 · 20-unit matching radius · backend and frontend tests · reproducible 10,000-order service benchmark

## Contents

- [What the evaluator can explore](#what-the-evaluator-can-explore)
- [How dispatch works](#how-dispatch-works)
- [Architecture](#architecture)
- [Benchmark results](#benchmark-results)
- [Run locally](#run-locally)
- [Tests and CI](#tests-and-ci)
- [Trade-offs and limitations](#trade-offs-and-limitations)

## What the evaluator can explore

| Task | What happens |
| --- | --- |
| Add a delivery partner | Places an available partner on the map. |
| Place a normal or urgent order | Adds priority `1` or `10` work to the max-heap. |
| Watch an assignment | Finds the nearest available partner and draws the route. |
| Batch nearby work | Fills a partner's bag up to 4 orders using Euclidean distance. |
| See centroid matching | Toggle rings showing the 20-unit catchment area around a busy partner's route centroid. |
| Complete or remove work | Completes a delivery, cancels an order, or removes a partner and returns undelivered orders to the queue. |

## How dispatch works

```mermaid
flowchart TD
    A[Order arrives] --> B[Max-heap: highest priority first]
    B --> C{Available partner?}
    C -- Yes --> D[KD-Tree: nearest available partner]
    D --> E[Assign order]
    E --> F[Batch nearby pending orders<br/>up to capacity 4]
    C -- No --> G{Busy partner can accept it?}
    G -- Within 20 units of route centroid --> H[Add to existing batch]
    G -- Priority 9+ and lower-priority item exists --> I[Pre-empt and re-queue that item]
    G -- Otherwise --> J[Keep order pending]
```

### Priority and nearest partner

Orders are stored in a custom **max-heap**: higher numeric priority is served first. The dispatcher queries a custom **2D KD-Tree** for the nearest available partner. The tree keeps busy partners indexed and filters them during lookup, avoiding a full tree rebuild on every assignment.

### Batching and urgent orders

An available partner can receive nearby orders already waiting in the queue, up to **4 total orders** and within **20 map units** of the primary order. A busy partner with remaining capacity can accept an order within 20 units of the centroid of the partner and their batch. Orders with priority **9 or higher** may pre-empt the lowest-priority item in a full batch when that item has a strictly lower priority; the displaced order returns to `PENDING`.

### Removal and completion

Removing an active partner releases their undelivered orders back to the queue and retries dispatch. Removing an assigned order adjusts the batch and partner capacity. Completing a delivery marks its orders delivered and makes the partner available again.

## Architecture

```mermaid
flowchart LR
    UI[React + TypeScript map] <-->|REST polling and actions| API[FastAPI endpoints]
    API --> S[DispatchService]
    S --> H[Max-heap<br/>pending priorities]
    S --> K[KD-Tree<br/>partner locations]
    S --> T[Treap<br/>secondary availability index]
    S --> M[(In-memory orders,<br/>partners, and batches)]
```

| Layer | Responsibility |
| --- | --- |
| React + TypeScript | Map, controls, routes, partner capacity, and centroid rings; polls state once per second. |
| FastAPI | Partner, order, completion, deletion, and simulation endpoints. |
| `DispatchService` | Assignment, batching, pre-emption, and state transitions. |
| KD-Tree | Nearest-neighbor search, filtering out busy partners. |
| Max-heap | Pending orders, ordered by priority. |
| Treap | Secondary index maintained for available partners; not currently used on the dispatch hot path. |

## Benchmark results

The benchmarks below separate **queue-backlog intake** from **successful assignment**. They measure in-memory service work, not HTTP throughput or browser rendering.

### Successful dispatch hot path

This workload gives the service one available partner per order to isolate successful nearest-partner assignments. IDs use the same full UUID format as the API. The timer includes ID generation, Pydantic model creation, and `DispatchService.place_order`; partner setup is reported separately. Values are medians of three runs on Python 3.12.5, macOS 27.2, arm64.

Run from `backend/`:

```bash
python -m benchmarks.benchmark_successful_dispatch --sizes 100 1000 10000 --runs 3
```

| Orders | Partners | Assigned | Dispatch time | Throughput | P50 | P95 | P99 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 100 | 100 | 2.66 ms | 37,583/s | 0.025 ms | 0.027 ms | 0.080 ms |
| 1,000 | 1,000 | 1,000 | 28.63 ms | 34,926/s | 0.027 ms | 0.031 ms | 0.079 ms |
| 10,000 | 10,000 | 10,000 | 347.56 ms | 28,772/s | 0.030 ms | 0.035 ms | 0.082 ms |

The 10,000-partner index took **112 ms** to build; this setup time is excluded from dispatch throughput. The roster is intentionally well provisioned to measure successful assignment, not to model a constrained-fleet operating ratio. HTTP serialization and network time are also excluded.

### Pending-backlog intake

These overload cases cover an empty roster and one partner whose 4-order batch is full. They show that new orders remain inexpensive to enqueue when dispatch cannot make progress. The “before” column is a single pre-optimization run; current figures are five-run medians.

| Orders | Empty roster before | Empty roster now | One full partner now |
| ---: | ---: | ---: | ---: |
| 100 | 7.1 ms | 0.052 ms | 0.204 ms |
| 1,000 | 796 ms | 0.553 ms | 1.008 ms |
| 10,000 | 102.76 s | 6.404 ms | 10.931 ms |

In the one-partner case, only the first 4 orders are assigned; the rest are correctly left pending. These are **not dispatch-throughput numbers**. Reproduce them with:

```bash
python -m benchmarks.benchmark_dispatch --sizes 100 1000 10000 --runs 5
```

The successful-dispatch workload also surfaced the cost of rebuilding the KD-Tree after every assignment. The current lookup keeps partners indexed and filters by availability. The benchmarks are local measurements, not production-capacity guarantees; constrained-fleet and HTTP load tests remain useful follow-ups.

## Run locally

### Docker Compose

Requires Docker Compose. From the repository root:

```bash
docker compose up --build
```

| Service | URL |
| --- | --- |
| Map UI | [http://localhost:5173](http://localhost:5173) |
| API | [http://localhost:3000](http://localhost:3000) |
| Interactive API docs | [http://localhost:3000/docs](http://localhost:3000/docs) |

### Without Docker

Start the backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

In another terminal, start the frontend:

```bash
cd frontend
npm ci
npm run dev
```

The UI defaults to `http://localhost:3000` for the API. To change it, set `VITE_API_URL` in `frontend/.env.local`. The root [.env.example](.env.example) documents the Docker Compose variable.

## Tests and CI

Backend tests, from `backend/`:

```bash
python -m unittest discover -s tests -v
```

Frontend checks, from `frontend/`:

```bash
npm ci
npm test -- --run
npm run lint
npm run build
```

GitHub Actions runs backend tests, frontend tests, lint, and a production build on pushes and pull requests. Benchmarks are run separately because their timings vary by machine.

## Trade-offs and limitations

- **In-memory, single process:** state is lost on restart and is not shared between workers.
- **Flat-grid distance:** the simulation uses Euclidean distance, not road routing or ETA.
- **KD-Tree shape:** the tree does not rebalance; nearest-neighbor search can degrade toward linear time for skewed inputs. Actual partner removal rebuilds the tree.
- **Local-development defaults:** there is no authentication, authorization, rate limiting, persistent storage, or production observability; CORS is permissive.
- **Production direction:** persist state transactionally, use a shared queue and stateless API workers, add routing/ETA services, and profile the spatial index against real partner distributions.

## Technology and license

- **Frontend:** React · TypeScript · Vite · Tailwind CSS
- **Backend:** Python · FastAPI · Pydantic
- **Data structures:** custom KD-Tree · max-heap · Treap

See [LICENSE](LICENSE) for usage terms.
