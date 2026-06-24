# ASDLC — Agentic Software Development Lifecycle

An enterprise-grade, **fully traceable and auditable** multi-agent system that takes
software work from raw idea → validated Jira ticket → autonomously implemented,
reviewed, tested, human-gated pull request.

> **Philosophy:** Trustworthy · Resilient · Human-supervised · Fully traceable ·
> Fully observable · Self-aware. Agents *propose*; humans *approve* at risk-based gates.
> Every decision is logged, explained and reversible.

---

## 1. Architecture

```mermaid
flowchart TD
    subgraph MODE1["MODE 1 — Project Kickoff (one-time)"]
        U1[Upload transcripts / briefs] --> IA[IntakeAgent<br/>LangChain loaders]
        IA --> RA[RequirementsAgent<br/>MetaGPT ProductManager]
        RA --> AA[ArchitectAgent<br/>MetaGPT Architect]
        AA --> SP[StoryPointAgent<br/>CrewAI]
        SP --> JA[JiraAgent<br/>Jira REST v3]
    end

    subgraph MODE2["MODE 2 — Ongoing Operations (daily)"]
        U2[Submit Bug / Feature / Change] --> VA[ValidationAgent<br/>QA Gatekeeper]
        VA -->|valid| DA[DuplicateAgent<br/>embeddings]
        DA --> CA[ConflictAgent<br/>GitHub PRs]
        CA --> TA[TriageAgent]
        TA --> IMP[ImpactAgent<br/>file tree + risk]
        IMP --> TK[TicketAgent<br/>Jira REST v3]
        VA -->|reject / clarify / split| HUMAN1[Human]
    end

    subgraph EXEC["EXECUTION (shared)"]
        PL[PlannerAgent<br/>MetaGPT ProjectManager]
        PL -->|gate: Medium+| G1{Plan Gate}
        G1 --> BU[BuilderAgent<br/>OpenHands]
        BU --> RV[ReviewAgent<br/>self-critique]
        RV --> QA[QAAgent<br/>OpenHands tests]
        QA -->|gate: High/Critical| G2{Code Gate}
        G2 --> PR[PRAgent<br/>PyGithub]
        PR --> GH[(GitHub PR + CI)]
    end

    JA --> PL
    TK --> PL

    subgraph OBS["Cross-cutting"]
        LF[LangFuse — every LLM call traced]
        AU[(SQLite — projects, tickets, runs, audit, gates)]
        WS[FastAPI WebSockets — live events]
    end
```

The **orchestrator** (`backend/agents/orchestrator.py`) drives the conditional flow
that a plain sequential crew cannot express: validation branching, risk-based gates,
review-severity loops, QA retries, redo accounting. Each pipeline run is a single
**LangFuse session**; every agent LLM call is a nested trace.

---

## 2. Tool roles (why each tool)

| Tool | Exact role | Why this tool |
|---|---|---|
| **CrewAI** | Orchestrates agent pipelines, role assignment, task handoffs | Best multi-agent framework for sequential + parallel role workflows |
| **MetaGPT** | PRD, system design, implementation plans (structured artifacts only) | Purpose-built to emit real software documents |
| **OpenHands** | Writes code, runs tests, commits, branches | The open-source agent that autonomously executes in a real sandbox |
| **Jira REST v3** | Source of truth for all work items, status, story points | Industry-standard PM with a full API |
| **LangFuse** | Traces every LLM call — latency, cost, I/O, errors | Best open-source LLM observability |
| **LangChain** | Document loaders, splitters, embeddings | Best document + embedding tooling |
| **GitHub (PyGithub)** | Branches, PRs, diffs, file tree, CI status | Native code delivery integration |
| **SQLite + SQLAlchemy** | Projects, tickets, runs, audit, gates, traces | Zero-ops persistent state |
| **FastAPI + WebSockets** | API + real-time agent event streaming | Async, typed, WS-native |
| **Next.js + Tailwind** | Dark-mode dashboard, live updates | Fast app-router UI |

**Graceful degradation:** every external integration (Jira, GitHub, OpenHands,
LangFuse, vendor LLMs) runs in a deterministic **shadow / dry-run mode** when not
configured, so the whole system is demonstrable end-to-end with zero credentials —
and switches to the real path automatically once keys/servers are present.

---

## 3. Setup

### 3.1 One-command start

```bash
cp .env.example .env      # fill in whatever you have (all optional)
docker-compose up
```

- Frontend → http://localhost:3001
- Backend  → http://localhost:8000  (docs at `/docs`)
- Ollama   → http://localhost:11434

### 3.2 Local (no Docker)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Frontend
cd ../frontend
npm install
npm run dev
```

### 3.3 Per-tool credentials

| Tool | Where to get it | Env vars |
|---|---|---|
| **Anthropic** | console.anthropic.com → API keys | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` |
| **Gemini** | aistudio.google.com → API key | `GEMINI_API_KEY`, `GEMINI_MODEL` |
| **Ollama** | `ollama serve` then `ollama pull qwen2.5-coder` | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` |
| **Jira** | id.atlassian.com → API tokens | `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT_KEY` |
| **GitHub** | github.com → Settings → Developer → PAT (repo scope) | `GITHUB_TOKEN`, `GITHUB_REPO_OWNER`, `GITHUB_REPO_NAME` |
| **OpenHands** | Run the OpenHands server (`docker run ... ghcr.io/all-hands-ai/openhands`) | `OPENHANDS_BASE_URL`, `OPENHANDS_API_KEY` |
| **LangFuse** | cloud.langfuse.com → project → API keys | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` |

### 3.4 MetaGPT config (`metagpt_config/config2.yaml`)

MetaGPT is pointed at the **same** LLM backend as the platform via an
OpenAI-compatible endpoint (Ollama directly, or a LiteLLM proxy in front of
Claude/Gemini). Set `OPENAI_COMPATIBLE_BASE_URL`, `OPENAI_COMPATIBLE_API_KEY` and
`METAGPT_MODEL` in `.env`. If MetaGPT is unavailable, the agents fall back to an
equivalent **LLMProvider** structured call (still traced in LangFuse).

### 3.5 LangFuse setup

1. Create a project at cloud.langfuse.com (or self-host).
2. Copy the public + secret keys into `.env`.
3. (Optional) Create managed prompts named `validation_system`, `triage_system`,
   `planner_system`, … — they override the local fallbacks in
   `backend/utils/prompt_templates.py` at runtime.
4. The **Observability** page reads aggregate stats; "Open Full LangFuse Dashboard"
   deep-links to your project.

---

## 4. Demo walkthrough

### Mode 1 — transcript → backlog → PR
1. Go to **Kickoff**, paste a transcript / brief (or upload PDFs), run the pipeline.
2. Watch live activity: Intake → Requirements (MetaGPT) → Architect (MetaGPT) →
   Story Points → Jira backlog.
3. Open **Knowledge** to read the generated PRD, architecture (with Mermaid),
   personas and API contracts.
4. Open **Backlog**, pick a story, **Execute**. Low-risk auto-runs to a PR;
   Medium+ pauses at a gate.

### Mode 2 — bug report → validated → PR
1. Go to **Submit**, file a bug. The **ValidationAgent always runs first**.
2. If it's vague → answer inline clarification questions; if it looks like a
   feature → accept the auto-correction; if it's too big → approve a split.
3. On pass: duplicate + conflict checks → triage → impact/risk → Jira ticket.
4. Risk drives gates (see below). Approve in **Review** to proceed to the PR.

---

## 5. Reading a trace (`/trace/[ticketKey]`)

- Vertical interactive **timeline** of every agent run; click a node for the raw
  input/output, LangFuse trace id, duration, provider/model.
- **Source** panel: exact transcript lines (Mode 1) or full form submission +
  validation flags + duplicate results (Mode 2).
- **Redo history**, **gates**, **rollback** panel, and a one-click **PDF audit
  report** (`GET /api/trace/{key}/pdf`).

---

## 6. Human-in-the-loop gates

| Risk | Auto-execute | Gates | Timeout |
|---|---|---|---|
| Low | ✅ | none | — |
| Medium | ❌ | Plan approval | 24h → escalates to High |
| High | ❌ | Plan + Code diff review | never |
| Critical | ❌ | Plan + Code + PR approval | never |

**Critical triggers:** auth/payments/security, DB migration, CI/CD config change,
>20 files, or 13 story points. In **Review**, each gate card shows the plan or the
inline diff; **Request Changes** (comment required) feeds back to the responsible
agent and triggers a redo. Every decision is written to the audit log.

---

## 7. Rollback

- **PR rollback** — close PR, delete branch, reopen Jira ticket.
- **Ticket rollback** — cancel Jira ticket + reverse all artifacts.
- **Full project rollback** — snapshot KB, close all agent PRs, cancel all agent
  tickets, preserve audit; requires typed confirmation `ROLLBACK PROJECT {name}`.

Steps run last-created-first; partial failures become flagged manual tasks rather
than aborting. Available from the trace page (`RollbackPanel`) and the rollback API.

---

## 8. Project layout

```
asdlc/
├── backend/        FastAPI app, agents, services, API routes
│   ├── agents/     intake, requirements, architect, validation, duplicate,
│   │               conflict, triage, impact, ticket, planner, builder, review,
│   │               qa, pr, rollback, orchestrator
│   ├── services/   llm (LangFuse-traced), jira, github, openhands, file,
│   │               embedding, knowledge, audit, trace, rollback, observability
│   └── api/routes/ kickoff, submit, pipeline, backlog, knowledge, review, audit,
│                   trace, rollback, observability, settings, websocket
├── frontend/       Next.js dashboard (dark mode, shadcn-style UI, WebSockets)
├── metagpt_config/ config2.yaml
├── docker-compose.yml, .env.example, README.md
```

## 9. Absolute constraints honoured

- Agents never import LLM SDKs — only `LLMProvider`.
- Every LLM call is LangFuse-traced; `langfuse_trace_id` stored on `ExecutionRun`.
- MetaGPT only for PRD / design / planning; CrewAI for orchestration/enrichment/
  review; OpenHands only for code+tests+commits; LangChain only for docs+embeddings.
- ValidationAgent always runs first. Jira REST v3 only. Story points
  `customfield_10016`. High/Critical gates are blocking. Every action audited.
