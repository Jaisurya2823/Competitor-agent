# Competitor Analysis Agent

Production-grade multi-agent competitive intelligence system built on LangGraph.
Runs 5 parallel data gatherers, 5 LLM analyst agents, quality guardrails, and delivers
to JSON, PDF, Slack, email, and a live dashboard.

## Architecture

```
User Query
    │
    ▼
┌─────────────────────────────────────────┐
│          Supervisor / Planner           │  LangGraph StateGraph
│    Decomposes query → task plan         │
└─────────────┬───────────────────────────┘
              │ parallel fan-out
    ┌─────────┼──────────┬──────────┬──────────┐
    ▼         ▼          ▼          ▼          ▼
 Web Search  Scraper   News      Social    Finance
 (Tavily)  (Playwright)(NewsAPI) (Twitter) (SEC/CB)
    └─────────┼──────────┴──────────┴──────────┘
              │ join + embed to Pinecone
              ▼
    ┌─────────┼──────────┬──────────┬──────────┐
    ▼         ▼          ▼          ▼          ▼
  SWOT     Pricing  Sentiment  Positioning  Feature Gap
  Agent     Agent    Agent      Agent        Agent
    └─────────┼──────────┴──────────┴──────────┘
              │
              ▼
        Synthesizer Agent
              │
              ▼
        Quality Gate ──→ FAIL ──→ Replan (max 2 retries)
              │
           PASS
              │
              ▼
        Output Router
     ┌────┬────┬────┬────┐
     ▼    ▼    ▼    ▼    ▼
   JSON  PDF  Slack Email Dashboard
```

## Stack

| Component      | Technology                        |
|----------------|-----------------------------------|
| Agent graph    | LangGraph (Python)                |
| LLM            | Claude 3.5 Sonnet / GPT-4o       |
| Web search     | Tavily API                        |
| Scraping       | Playwright + trafilatura          |
| News           | NewsAPI + RSS (Google, TC, VB)    |
| Social         | Twitter API v2 + Reddit           |
| Financial      | SEC EDGAR + Crunchbase API        |
| Vector store   | Pinecone (text-embedding-3-small) |
| Cache          | Redis                             |
| Database       | PostgreSQL + SQLAlchemy async     |
| API            | FastAPI + Uvicorn                 |
| Task queue     | Celery + Redis broker             |
| PDF output     | WeasyPrint + Jinja2               |
| Alerts         | Slack Webhooks + SendGrid         |
| Evals          | RAGAS + custom LLM-as-judge       |
| Tracing        | LangSmith                         |
| Metrics        | Prometheus + Grafana              |
| Error tracking | Sentry                            |
| Deployment     | Docker + Kubernetes + HPA         |

## Quickstart

### 1. Clone and install

```bash
git clone https://github.com/your-org/competitor-agent
cd competitor-agent
make install
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in your API keys:
# - ANTHROPIC_API_KEY or OPENAI_API_KEY (required)
# - TAVILY_API_KEY (required for web search)
# - PINECONE_API_KEY (required for vector storage)
# - NEWSAPI_KEY (optional — news gathering)
# - TWITTER_BEARER_TOKEN (optional — social intel)
# - CRUNCHBASE_API_KEY (optional — funding data)
# - SLACK_WEBHOOK_URL (optional — Slack delivery)
# - SENDGRID_API_KEY (optional — email delivery)
# - LANGCHAIN_API_KEY (optional — LangSmith tracing)
# - SENTRY_DSN (optional — error tracking)
```

### 3. Start local stack

```bash
make dev-build
# Services:
# API:       http://localhost:8000
# Docs:      http://localhost:8000/docs
# Flower:    http://localhost:5555
# Grafana:   http://localhost:3000
# Prometheus: http://localhost:9090
```

### 4. Run your first analysis

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "target_company": "Notion",
    "query": "Full competitor analysis including pricing, SWOT, and sentiment",
    "depth": "standard"
  }'
# Returns: {"job_id": "...", "status": "pending", ...}

# Poll status
curl http://localhost:8000/api/v1/status/{job_id}

# Get reports
curl http://localhost:8000/api/v1/reports
```

## Development commands

```bash
make test              # Run all unit tests with coverage
make test-unit         # Unit tests only
make test-integration  # Integration tests (needs real API keys)
make eval company=Notion  # Run eval on a single company
make eval-regression   # Full regression suite (50 golden queries)
make load-test         # Locust concurrent load test
make lint              # Ruff + mypy
make trace             # Open LangSmith dashboard
make migrate           # Apply DB migrations
```

## Project structure

```
competitor-agent/
├── agents/
│   ├── planner/        # Supervisor agent — decomposes query
│   ├── gatherers/      # Data agents — web, scraper, news, social, finance
│   ├── analysts/       # LLM agents — SWOT, pricing, sentiment, positioning, feature gap
│   ├── synthesis/      # Synthesizer + deliver nodes
│   └── quality/        # Quality gate + replan nodes
├── core/               # State, config, LLM factory, graph definition
├── memory/             # Pinecone, Redis, PostgreSQL adapters
├── api/                # FastAPI app + routers + middleware
├── workers/            # Celery tasks
├── outputs/            # PDF, Slack, email, dashboard delivery
├── evals/              # RAGAS, rubric, regression, load tests
├── tests/              # Pytest unit + integration
├── observability/      # LangSmith, Prometheus metrics
└── infra/              # Docker, Kubernetes, Prometheus config
```

## Eval framework

| Layer | Tool | Metrics |
|-------|------|---------|
| RAGAS automated | RAGAS + LLM | Faithfulness ≥ 0.80, Relevancy ≥ 0.75 |
| Custom rubrics | LLM-as-judge (Claude) | SWOT completeness, Pricing accuracy, Citation coverage |
| Regression suite | Pytest + 50 golden queries | All must pass on every PR |
| Load test | Locust 10 concurrent users | p95 submit < 500ms |
| Production | LangSmith + Prometheus | Per-node latency, retry rate, confidence distribution |

## API reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/analyze` | Queue new analysis job |
| GET | `/api/v1/status/{job_id}` | Get job status |
| GET | `/api/v1/reports` | List all reports |
| GET | `/api/v1/reports/{id}` | Get specific report |
| GET | `/health` | Health check |
| GET | `/metrics` | Prometheus metrics |

## Deployment

```bash
# Build and push images
docker build -f infra/Dockerfile -t your-registry/competitor-agent-api:latest .
docker build -f infra/Dockerfile.worker -t your-registry/competitor-agent-worker:latest .

# Deploy to Kubernetes
kubectl apply -f infra/k8s/
```

## Environment variables

See `.env.example` for the complete list. Required for a minimal run:
- `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`
- `TAVILY_API_KEY`
- `PINECONE_API_KEY`
- `OPENAI_API_KEY` (also needed for embeddings even when using Claude as LLM)
- `DATABASE_URL` + `DATABASE_URL_SYNC`
- `REDIS_URL`
