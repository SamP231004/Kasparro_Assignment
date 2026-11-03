# 🧰 Tech stack

What the project uses, why, and what was considered instead.

← [Back to README](../README.md)

---

## 📦 At a glance

| Layer | Technology | Version | Role |
|---|---|---|---|
| 🐍 Language | Python | 3.12 (Vercel) · 3.13 (local) | Everything server-side |
| ⚡ Web framework | FastAPI + Starlette | 0.162 · 1.10 | REST API, validation, OpenAPI schema |
| 🧾 Validation | Pydantic v2 | 2.14 | Request models (`extra="forbid"`) and model-output schema |
| 🗄️ Database (prod) | Neon serverless Postgres | — | Persistent store for the deployed app |
| 🗄️ Database (local/tests) | SQLite (stdlib `sqlite3`) | — | Zero-setup runs and the test suite |
| 🔌 Postgres driver | psycopg 3 (binary) | 3.3 | Neon connections |
| 🌐 HTTP client | httpx | 0.28 | Ollama adapter |
| 🤖 Model (shipped run) | Qwen2.5-7B-Instruct via **Ollama** | — | Semantic labelling: recommended, negative, entity confusion, evidence quotes |
| 🖥️ GPU for the model run | **Google Colab** free T4 | — | Ran Ollama for the recorded real-model run |
| 🧠 Hosted adapter (optional) | Anthropic SDK (`claude-opus-5-5`) | 2.4 | `live` mode, only with access approved by the hiring team |
| 🎨 Frontend | Plain HTML, CSS and JavaScript | — | Web app and API reference, no build step |
| ☁️ Hosting | Vercel | — | Python serverless function at `/api/*` and static `public/` |
| 🧪 Testing | pytest | 9.2 | 49 engineering tests |
| 📸 UI checks | Playwright (Chromium) | — | Screenshots in light, dark and mobile to review the UI |
| 🧭 Dev assistant | Claude Code | — | AI coding assistant (see [BUILD_JOURNEY](BUILD_JOURNEY.md#-ai-assistance)) |

Pinned runtime dependencies: [`requirements.txt`](../requirements.txt); dev extras: [`requirements-dev.txt`](../requirements-dev.txt).

---

## 🤔 Why these choices

| Decision | Why | Considered instead |
|---|---|---|
| **FastAPI** | Typed request validation, automatic OpenAPI (which powers the API reference), runs as an ASGI app on Vercel | Flask (no built-in validation or schema), Django (too heavy for a 6-hour build) |
| **Plain SQL, no ORM** | The schema stays readable in one file, and the same SQL runs on SQLite and Postgres (`?` → `%s`) | SQLAlchemy (more abstraction than the problem needs) |
| **Neon** | Serverless Postgres that pairs well with Vercel functions; free tier; pooled connections | Supabase, Vercel Postgres (similar); SQLite on Vercel (read-only filesystem, lost between instances) |
| **SQLite locally** | Reviewers can run everything and the tests without any account | Docker Postgres (extra setup) |
| **Rules first, LLM second** | Counts, mentions, citations and positions must be exact and reproducible; only meaning (recommend / criticise / confused) needs a model | Pure-LLM classification (can invent mentions; not verifiable) |
| **Qwen2.5-7B via Ollama** | Open weights, free, runs on a free GPU, JSON mode, good instruction following at 7B | Hosted APIs (need approved credits per the brief); smaller 3B models (weaker labels) |
| **Google Colab** | No local GPU was available; a free T4 runs a 7B model at temperature 0 with an 8k context | Running on CPU (slow), paid GPUs (not allowed) |
| **Record → replay** | One real run is recorded and replayed keylessly everywhere (Vercel, tests, reviewers), and the guards are re-applied on replay | Calling a model from Vercel (needs a key, costs money, varies between runs) |
| **Plain JS frontend** | No build pipeline, instant deploy as static files, small and auditable | React or Next.js (build step and dependencies for a small UI) |
| **Vercel** | One deploy for static UI and Python API; git-push deploys | Render or Fly (separate static hosting or longer setup) |
| **Time-budgeted batches** | Fits serverless execution limits without background workers | Celery or queues (not available on Vercel) |

---

## 🎨 Design system (frontend)

| Element | Choice |
|---|---|
| Typography | System UI sans-serif; tabular figures only in table columns |
| Colours | Neutral surfaces with one blue accent; engines use fixed categorical colours (AI Mode blue, ChatGPT orange, Gemini aqua) validated for colour-vision deficiency; status colours (good / warning / critical) always paired with a label |
| Themes | Light and dark are separately chosen palettes (not an inverted filter); the switch is a circular reveal from the clicked icon (View Transitions API) |
| Charts | Thin horizontal bars from one baseline, values at the tip, hover tooltips with 95 % CI, a legend whenever more than one series |
| Motion | Subtle rise and fade on navigation, sliding drawer, toasts; all disabled under `prefers-reduced-motion` |
| Accessibility | Keyboard-reachable controls, visible focus rings, ARIA labels, identity never conveyed by colour alone |
