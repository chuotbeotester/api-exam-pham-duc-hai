# API Design & Integration — Course Standards

Reference summary distilled from `Init/` (`Integration-final.md`, `Integration-topics.md`, `demos-and-labs.md`, `required-tools.md`). Use when designing APIs, integration workflows, and practical-test deliverables.

---

## Course purpose

Equip engineers to design APIs, integrate systems, and secure connections to **banks, VNeID, e-invoice**, and EVN platforms (**EVNAPI, EVNConnect, EVNDXP**).

**SDLC Integration goals:**

- Seamless connection between systems
- Standardized APIs and service communication
- Secure access and authentication
- Error control, logging, tracing, and monitoring
- Reduced coupling / dependency risk

---

## Six skill pillars (core standards)

| # | Pillar | Must demonstrate |
| --- | --- | --- |
| **3.1** | **API Design** | REST resources, URI/methods, unified request/response, HTTP status codes, error model, versioning + backward compatibility, **stateless**, **idempotency**, pagination/filtering |
| **3.2** | **System Integration** | P2P / hub-and-spoke / event-driven; sync vs async; Gateway/ESB/broker; data mapping; **retry, timeout, circuit breaker, DLQ** |
| **3.3** | **OAuth2 & Security** | OAuth2 (+ OIDC when identity); tokens/JWT/scope; **client credentials** for S2S; API key/mTLS as needed; Gateway rate limit + audit; secrets not in repo |
| **3.4** | **OpenAPI & Docs** | **OpenAPI 3.0** contract-first; docs + mock; contract review; avoid implementation drift |
| **3.5** | **AMP / IdP / Gateway** | Separate roles: **IdP** (tokens), **Gateway** (edge), **AMP** (portal/catalog/lifecycle); Vault/secret store concepts |
| **3.6** | **Reference stack** | Lab stack only (not EVN production policy): OpenAPI → **Kong** + **Keycloak** → backend; Postman/Newman; Kafka/RabbitMQ; Prometheus + Grafana + Jaeger |

---

## Eight modules

| Module | Focus |
| --- | --- |
| **M1** | Integration in SDLC — styles, risks, EVNICT map |
| **M2** | Practical API Design — REST, errors, versioning, idempotency |
| **M3** | OpenAPI & Contract-First — spec, mock, catalog/portal |
| **M4** | Integration Patterns — sync/async, webhook/queue, orchestration, resilience |
| **M5** | OAuth2, Security & platforms — IdP, Gateway, AMP, secrets |
| **M6** | Partners & EVN platforms — bank, VNeID, e-invoice, EVNAPI/Connect/DXP |
| **M7** | Testing & Observability — API/contract/integration tests, tracing, health-check, runbook |
| **M8** | Capstone — end-to-end design pack + architecture review |

---

## Artifact chain (labs L2→L8)

Design must stay consistent across:

**Mapping → endpoints → `openapi.yaml` → patterns → security → architecture → tests/runbook → Integration Design Pack**

### Capstone Integration Design Pack

Expected contents:

1. `openapi.yaml` (reviewed contract)
2. Architecture diagrams (context + container or equivalent)
3. EVNICT mapping table and pattern/auth decisions
4. Security & resilience note (OAuth2/OIDC, secrets, retry/timeout/circuit breaker)
5. Test & ops pack (Postman/Newman, contract test approach, dashboard metrics, health-check, short runbook)
6. Architecture review checklist (≥10 items — Pass/Gap/N/A + remediation)
7. Group presentation (~10 minutes)

Suggested weights: architecture 30% · contract 25% · security 20% · test/ops 15% · presentation 10%.

---

## Practical-test checklist

Aligned with `trainees/sample/practical-test.md`.

### Standard

1. Pick a personal topic — a distinct business domain
2. Define a main business workflow that integrates with a Partner:
   - Integration pattern and flow
   - Draft API design following these course standards
   - Output: API documentation (OpenAPI)
3. Define technical stack to implement all services (including **at least 1 partner mock** service)

### Advanced

4. Integrate domain services with API Gateway (**Kong**) and Identity Provider (**Keycloak**)
5. Deploy to Kubernetes cluster
6. Use a message broker (Kafka, RabbitMQ, …)
7. Implement observability (EFK and/or Prometheus + Grafana)

---

## API Design checklist (M2 / pillar 3.1)

Use when reviewing trainee API docs:

- [ ] Resource-oriented URIs (nouns, not verbs); clear hierarchy
- [ ] Correct HTTP methods (GET, POST, PUT, PATCH, DELETE)
- [ ] Unified response shape; appropriate status codes
- [ ] Unified error model (`code`, `message`, `details[]` or equivalent) — enough to debug, no sensitive leakage
- [ ] Versioning strategy (`/v1/` or equivalent) + backward-compatibility notes
- [ ] Stateless design
- [ ] Idempotency for payment / partner-side POSTs (`Idempotency-Key` or equivalent)
- [ ] Pagination / filtering where lists are returned
- [ ] OpenAPI 3.0 with reusable `components.schemas` and 4xx/5xx responses

---

## Integration pattern checklist (M4 / pillar 3.2)

- [ ] Sync vs async chosen per business step with rationale
- [ ] Webhook / polling / queue decision documented
- [ ] Resilience: timeout, max retry, backoff, circuit breaker conditions
- [ ] DLQ (or equivalent) for poison / failed messages
- [ ] Idempotency combined with retry for partner callbacks

---

## Security checklist (M5 / pillar 3.3–3.5)

- [ ] OAuth2 client credentials for service-to-service (lab)
- [ ] OIDC noted when user identity is required (VNeID-style)
- [ ] Gateway enforces auth (401 without token); rate limit documented
- [ ] IdP vs Gateway vs AMP roles distinguished on diagram
- [ ] Secrets from env / vault — never committed

---

## Non-negotiables / out of scope

- Simulated data only — no real bank / VNeID / e-invoice / production EVN credentials
- Stack is **lab reference**; substitutes OK if learning outcomes stay the same (see `Init/required-tools.md` §9)
- Prefer **interoperability** (especially EVNDXP / EVN ecosystem)

---

## EVNICT partner groups (context)

| Category | Systems | Integration goal (summary) |
| --- | --- | --- |
| Third party | Bank, VNeID | High-assurance identity; payment automation |
| Digital infrastructure | E-invoice | Real-time issue / sync with business systems |
| EVN ecosystem | EVNAPI, EVNConnect | Shared connection point; standardized exchange |
| Digital transformation | EVNDXP | Cross-system services/data on DXP |

---

## Reference lab stack (illustration only)

| Role | Tools |
| --- | --- |
| Spec & docs | OpenAPI 3.0, Swagger Editor, Redoc |
| Gateway & policy | Kong |
| IdP (OAuth2/OIDC) | Keycloak |
| Sample backend | Spring Boot / Node.js |
| Message broker | Kafka or RabbitMQ |
| API test | Postman, Newman |
| Contract test | Pact (sample) |
| Observability | Prometheus, Grafana, OpenTelemetry / Jaeger |
| Secrets | Vault or env vars (not in repo) |

**Sources:** `Init/bk/Integration-final.md`, `Init/Integration-topics.md`, `Init/demos-and-labs.md`, `Init/required-tools.md`.
