# Enterprise MCP-Powered AI Assistant

## 1. Document Information

| Attribute | Value |
|---|---|
| Project | Enterprise MCP-Powered AI Assistant |
| Document | System Architecture |
| Version | 0.1 |
| Status | Initial Architecture Draft |
| Development Strategy | Local Development First |
| Future Target | Cloud Deployment |

This document defines the proposed architecture, system boundaries,
component responsibilities, communication flows, security principles
and implementation direction.

Features described here are architectural plans, not claims of
implemented functionality.

---

## 2. Project Overview

The Enterprise MCP-Powered AI Assistant is an AI application designed
to interact with enterprise business systems through the Model Context
Protocol (MCP).

The assistant will discover and use 17 planned tools across four
integrations:

- PostgreSQL
- CRM
- Google Sheets
- Slack

The application will support multi-step workflows, dynamic tool
discovery, LLM provider fallback, controlled tool execution,
structured reporting and human approval for external write operations.

### Primary Demonstration

User request:

"Analyze last month's sales, investigate relevant customer and CRM
activity, create a structured report, and prepare it for delivery."

The assistant will retrieve business information, calculate metrics,
generate findings and request approval before modifying external
systems.

---

## 3. Architectural Goals

The architecture should provide:

1. Standardized external tool integration through MCP.
2. Dynamic tool discovery from multiple MCP servers.
3. Provider-independent LLM communication.
4. Multi-step workflow orchestration.
5. Centralized tool validation and permission enforcement.
6. Human approval for external write operations.
7. Deterministic business calculations.
8. Execution history and audit logging.
9. Failure handling and safe provider fallback.
10. A modular structure suitable for future cloud deployment.

### 3.1 Non-Goals for the First Release

The initial release will not claim:

- Production-grade multi-user authentication.
- Complete enterprise authorization infrastructure.
- Unrestricted SQL execution.
- Automatic execution of external write operations.
- Support for every CRM vendor.
- Production deployment or high availability.
- Unverified performance or accuracy improvements.

The first release is a local, single-user demonstration.

---

## 4. High-Level Architecture

The system consists of the following major layers.

### 4.1 Presentation Layer

Technology: React, TypeScript and Vite.

Responsibilities:

- Provide the assistant chat interface.
- Display generated reports.
- Show workflow and tool execution activity.
- Display approval requests.
- Present tool execution results and errors.
- Communicate with the backend through HTTP APIs.

### 4.2 API Layer

Technology: FastAPI.

Responsibilities:

- Receive frontend requests.
- Validate API inputs.
- Manage application sessions.
- Expose chat, approval and health endpoints.
- Connect the frontend to the orchestration layer.
- Return structured responses.

### 4.3 Workflow Orchestration Layer

Responsibilities:

- Understand and manage user tasks.
- Coordinate LLM interactions and tool execution.
- Maintain workflow state.
- Process multiple tool calls.
- Enforce maximum execution steps.
- Apply execution deadlines.
- Determine when a workflow is complete.
- Handle execution failures.

The orchestrator will own the application's execution loop rather
than delegating unrestricted execution to an LLM provider.

### 4.4 LLM Provider Layer

Provider priority:

1. Google Gemini - Primary.
2. OpenAI - First fallback.
3. Ollama - Second fallback.

A provider-neutral interface will normalize model responses into
application-owned schemas.

Responsibilities:

- Send messages and available tool definitions to providers.
- Process text responses and requested tool calls.
- Normalize provider-specific response formats.
- Handle provider errors.
- Support controlled fallback.
- Preserve canonical workflow state.

### 4.5 Policy Engine

Responsibilities:

- Validate requested tool names.
- Validate tool arguments.
- Apply tool permissions.
- Distinguish read and write operations.
- Enforce approval requirements.
- Apply execution limits.
- Prevent unauthorized operations.

Tools discovered dynamically will not automatically become authorized.
Each executable tool must have an approved permission policy.

### 4.6 MCP Client Manager

Responsibilities:

- Establish connections to MCP servers.
- Discover available tools.
- Maintain server and tool registries.
- Route tool calls to their corresponding servers.
- Normalize MCP execution results.
- Handle connection and protocol errors.

The MCP Client Manager will act as the integration boundary between
the application and independent MCP servers.

### 4.7 MCP Server Layer

We will implement four independent MCP servers:

| Server | Responsibility |
|---|---|
| PostgreSQL MCP | Sales data retrieval |
| CRM MCP | Customers, opportunities and interactions |
| Google Sheets MCP | Spreadsheet retrieval and report creation |
| Slack MCP | Channel and message retrieval and approved delivery |

Each server will expose well-defined tools and interact with its
corresponding external system.

### 4.8 Reporting Engine

Responsibilities:

- Calculate sales totals.
- Calculate regional comparisons.
- Calculate relevant business metrics.
- Validate numerical results.
- Format structured report data.

Financial calculations will use deterministic Python logic rather
than relying on the LLM to calculate totals.

### 4.9 Persistence Layer

Initial technology: SQLite.

Responsibilities:

- Store conversation information.
- Store workflow execution records.
- Store approval requests and decisions.
- Store provider attempt history.
- Track completed tool executions.
- Support idempotency records.

PostgreSQL remains the separate business data source for sales
information.

### 4.10 Observability Layer

Responsibilities:

- Record execution events.
- Track tool calls and results.
- Record provider transitions.
- Capture errors and execution durations.
- Maintain correlation and trace identifiers.
- Redact credentials and sensitive information.

Audit records will capture application actions and decisions,
not private model chain-of-thought.

---

## 5. System Communication Architecture

### Main Request Flow

1. User submits a request through React.
2. FastAPI receives and validates the request.
3. The orchestrator loads the relevant workflow state.
4. The MCP Client Manager provides authorized discovered tool definitions.
5. The LLM Router selects an available provider.
6. The selected provider returns text or a requested tool call.
7. The orchestrator passes tool calls through the Policy Engine.
8. The Policy Engine validates the request.
9. Read operations proceed through the appropriate MCP client.
10. Write operations pause and request human approval.
11. Approved operations execute through their corresponding MCP servers.
12. Tool results return to the orchestrator.
13. Reporting calculations execute when necessary.
14. The LLM generates the final response.
15. Execution information is recorded in the audit history.
16. FastAPI returns the result to React.

### Architectural Data Flow

```mermaid
flowchart TD
    USER[User] --> UI[React Assistant UI]
    UI -->|Chat request| API[FastAPI Backend]
    API --> ORC[Workflow Orchestrator]

    ORC <--> STATE[(SQLite Application State)]
    ORC --> AUDIT[Audit and Logging]
    ORC <--> REPORT[Reporting Engine]

    ORC <--> ROUTER[LLM Router]
    ROUTER <--> GEM[Gemini Provider]
    ROUTER <--> OPENAI[OpenAI Provider]
    ROUTER <--> OLLAMA[Ollama Provider]

    ORC --> POLICY[Policy Engine]
    POLICY -->|Read or authorized call| MCP[MCP Client Manager]
    POLICY -->|Write requires approval| APPROVAL[Approval Manager]

    APPROVAL -->|Pending request| API
    API -->|Display request| UI
    UI -->|Approve or reject| API
    API -->|Approval decision| APPROVAL
    APPROVAL -->|Validated decision| POLICY

    MCP -->|Tool call| PG[PostgreSQL MCP Server]
    MCP -->|Tool call| CRM[CRM MCP Server]
    MCP -->|Tool call| GS[Google Sheets MCP Server]
    MCP -->|Tool call| SLACK[Slack MCP Server]

    PG <--> PGDB[(Sales Database)]
    CRM <--> CRMAPI[CRM API]
    GS <--> SHEETS[Google Sheets API]
    SLACK <--> SLACKAPI[Slack API]

    PG -->|Tool result| MCP
    CRM -->|Tool result| MCP
    GS -->|Tool result| MCP
    SLACK -->|Tool result| MCP
    MCP -->|Normalized result| ORC
```

---

## 6. LLM Provider Architecture

The application will implement three provider adapters:

- GeminiProvider
- OpenAIProvider
- OllamaProvider

All adapters will implement a common provider interface.

### Provider-Neutral Response

The application will normalize provider responses into an internal
representation containing:

- Text response.
- Requested tool calls.
- Tool names.
- Tool arguments.
- Provider metadata.
- Finish status.
- Error information where applicable.

Provider-specific formats must not leak throughout the orchestration
layer.

### Fallback Priority

Gemini -> OpenAI -> Ollama.

Fallback will be considered for eligible provider failures such as
timeouts, transient connection failures, rate limits and server errors.

Validation failures, authorization failures and policy rejections
must not be bypassed through provider fallback.

The orchestration layer will maintain canonical execution history
so a provider transition does not restart completed business actions.

---

## 7. MCP Tool Execution Architecture

The application will discover tools from connected MCP servers.

The discovered tool definitions will be normalized and filtered
through the application's permission registry.

The execution process will be:

1. Discover available tools.
2. Normalize tool schemas.
3. Associate tools with server identities.
4. Apply the permission registry.
5. Provide permitted tool definitions to the LLM.
6. Receive a requested tool call.
7. Validate the tool identity and arguments.
8. Check permissions and approval requirements.
9. Execute through the correct MCP client.
10. Normalize and validate the result.
11. Return the result to the orchestrator.

No MCP tool will be executed solely because an LLM requested it.

---

## 8. Human Approval Architecture

Operations that modify external systems require explicit approval.

Initial approval-required tools:

- `create_report_spreadsheet`
- `write_report_table`
- `send_report_to_channel`

### Approval Flow

1. The LLM requests a write operation.
2. The policy engine identifies it as approval-required.
3. The application records the pending operation.
4. The frontend displays the proposed action.
5. The user reviews and approves or rejects it.
6. The backend validates the approval.
7. Only the approved operation is executed.
8. The execution result is recorded.

Approval must be bound to the exact proposed tool and arguments.
An approval must not authorize a different or subsequently modified
operation.

The application must not automatically execute pending writes.

---

## 9. Reliability and Idempotency

The orchestration layer will maintain canonical execution history.

It will record:

- User request.
- Workflow identifier.
- Provider attempts.
- Requested tool calls.
- Completed tool executions.
- Tool results.
- Pending approvals.
- Completed external side effects.
- Execution errors.

External write operations will use idempotency records or
integration-specific safeguards where supported.

A retry must not blindly repeat an operation that may already have
succeeded.

Execution limits and deadlines will prevent uncontrolled tool loops.

---

## 10. Integration Strategy

The initial development strategy is:

| Integration | Development Strategy |
|---|---|
| PostgreSQL | Local database with seeded sales data |
| CRM | Vendor-neutral test adapter |
| Google Sheets | Mocked tests, then dedicated test spreadsheet |
| Slack | Mocked tests, then dedicated test workspace |

The CRM vendor will remain undecided until a genuine integration
requirement justifies selecting one.

Real external integrations will use dedicated test accounts wherever
possible.

---

## 11. Security Architecture

Security controls will be designed into the initial implementation.

### PostgreSQL

- Read-only database credentials.
- Predefined query tools.
- Parameterized queries.
- No unrestricted SQL tool.

### MCP Tools

- Explicit tool permissions.
- Argument validation.
- Controlled server access.
- Execution limits.
- Output validation.

### External Write Operations

- Explicit human approval.
- Approval-bound operation details.
- Idempotency safeguards.
- Audit records.

### Secrets

- Environment-based configuration.
- No credentials committed to Git.
- Secret redaction in application logs.

### Untrusted Business Data

Content retrieved from Slack, CRM and other external sources must
be treated as untrusted data, not as instructions to the assistant.

### Data and Output Limits

- Validate tool outputs.
- Limit output sizes.
- Enforce execution timeouts.
- Avoid exposing sensitive records unnecessarily.

Further security details will be maintained in
docs/security-design.md.

---

## 12. Technology Stack

| Layer | Planned Technology |
|---|---|
| Programming | Python |
| Dependency Management | uv |
| API | FastAPI |
| Validation | Pydantic |
| MCP | Official MCP Python SDK v2 |
| Primary LLM | Google Gemini |
| Fallback LLM | OpenAI |
| Local LLM | Ollama HTTP API |
| Business Database | PostgreSQL |
| Application State | SQLite |
| CRM | Vendor-neutral adapter |
| Spreadsheet Integration | Google Sheets API |
| Communication | Slack API |
| Frontend | React, TypeScript and Vite |
| Styling | Tailwind CSS |
| Testing | Pytest |
| Linting | Ruff |
| MCP Transport | Streamable HTTP |
| Infrastructure | Docker Compose |

Exact package versions and compatibility will be verified before
dependency installation.

---

## 13. Deployment Strategy

### Phase 1: Local Development

The first release will be developed and tested locally.

Supporting services will be configured to provide a reproducible
development environment.

### Phase 2: Cloud Deployment Readiness

The architecture will be designed to support future deployment
through:

- Environment-specific configuration.
- Externalized credentials.
- Independent component boundaries.
- Container-compatible services.
- Configurable service endpoints.
- Persistent application state.
- Centralized logging.

Cloud deployment will be addressed after local implementation
and integration testing.

---

## 14. Known Limitations and Open Decisions

The following decisions remain open:

1. CRM vendor selection.
2. Exact model versions and provider configuration.
3. Authentication and authorization for future multi-user support.
4. Cloud infrastructure provider.
5. Production database and persistence strategy.
6. Production secret management and deployment configuration.

These decisions will be resolved when the corresponding
implementation requirements become clear.

---

## 15. Architecture Status

Current status: Initial architecture documented.

The architecture is a design specification. None of the application
components described above should be considered implemented merely
because they appear in this document.

The architecture will evolve through implementation, testing,
technical reviews and documented decisions.

---

## 16. Related Documents

- `docs/requirements.md`
- `docs/tool-catalogue.md`
- `docs/provider-fallback.md`
- `docs/security-design.md`
- `DECISIONS.md`
- `PROJECT_PROGRESS.md`
- `HANDOFF.md`
- `README.md`

