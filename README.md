# Tastemaker

Tastemaker is a Sterling OMS customization agent powered by Plantrix. It provides:
- **Real-time fulfillment & inventory intelligence** through a modern web interface
- **Agentic code generation** for Sterling user exits and customizations
- **Query intelligence** for database diagnostics and root cause analysis
- **Knowledge Graph** semantic understanding of OMS tables, APIs, and workflows
- **MCP Server** integration with Claude for advanced AI capabilities

## Project Structure

```
Tastemaker/
├── frontend/                    # Next.js 16 React application (Port 3000/3001)
│   ├── src/
│   │   ├── app/                # Next.js App Router pages
│   │   │   ├── page.tsx        # Home page
│   │   │   ├── (pages)/
│   │   │   │   ├── dashboard/  # Dashboard page
│   │   │   │   ├── chat/       # Chat interface for diagnostics
│   │   │   │   └── code/       # Code generation interface (NEW)
│   │   │   └── api/            # API routes
│   │   │       ├── code-generation/      # Code generation endpoint
│   │   │       ├── code-approval/        # Approval endpoint
│   │   │       └── ...
│   │   ├── components/         # React components
│   │   ├── context/            # React context
│   │   ├── hooks/              # Custom React hooks
│   │   └── lib/                # Utilities and helpers
│   ├── package.json
│   └── tsconfig.json
│
├── mcp_server/                 # MCP Server (Port 8001)
│   ├── server.py               # Main server entry point
│   ├── tools/                  # MCP tool definitions
│   │   ├── skill_retrieval.py
│   │   ├── kg_query.py
│   │   ├── sterling_columns.py
│   │   ├── execute_sql_query.py
│   │   ├── get_ue_implementations.py (NEW)
│   │   └── ...
│   ├── api/                    # HTTP API routes
│   │   ├── routes.py
│   │   └── sps_commerce_mock.py (NEW - Mock external API)
│   ├── services/               # Business logic
│   │   ├── ue_implementation_loader.py (NEW)
│   │   └── ...
│   ├── db/                     # Database layer (NEW)
│   │   ├── models.py
│   │   └── session.py
│   ├── prompts/                # MCP prompt definitions
│   ├── resources/              # MCP resource definitions
│   ├── kg_layer.py             # Knowledge Graph initialization
│   └── requirements.txt        # Python dependencies
│
├── src/                        # Sterling customization code
│   ├── com/yantra/yfs/japi/ue/
│   │   └── INVGetSupplyCorrectionsUE.java (UPDATED - UE interface)
│   ├── com/aurora/oms/ue/
│   │   ├── INVGetSupplyCorrectionsUEImpl.java (NEW - With ONHAND_SUPPLY attr)
│   │   └── INVGetDemandCorrectionsUEImpl.java (NEW)
│   └── ...
│
├── .claude/                    # Claude Code configuration (NEW)
│   └── CLAUDE.md               # Sterling environment setup guide
│
├── implementation_config/      # Code generation configuration (NEW)
├── SPS_COMMERCE_MOCK_SETUP.md # Mock API documentation (NEW)
├── IMPLEMENTATION_CONFIG_SUMMARY.md # Architecture summary (NEW)
├── start.ps1                   # PowerShell startup script
├── README.md                   # This file (UPDATED)
└── .git/                       # Git repository
```

## Features

### Intelligence & Diagnostics
- **Dashboard**: Real-time fulfillment health metrics and KPIs
- **Order Management**: Track and manage orders with status updates
- **Inventory Diagnostics**: Monitor stock levels, safety stock, and availability
- **Query Generator**: Transform natural language into SQL queries
- **Root Cause Analysis**: Investigate stuck orders and fulfillment issues

### Agentic Code Generation (NEW)
- **User Exit Generator**: AI-powered Java code generation for Sterling user exits
- **Clarifying Questions**: Multi-turn conversation to refine requirements
- **Code Validation**: Syntax checking and compilation validation before deployment
- **Async Approval**: Request-based approval workflow with async notifications
- **Checkpointing**: Recover from network failures and long approval waits

### Platform
- **API Integration**: Connect with OMS (Order Management System) and external APIs
- **Knowledge Graph**: Semantic understanding of tables, columns, workflows, and conventions
- **MCP Server**: Model Context Protocol backend for agentic AI capabilities

## Prerequisites

- **Node.js** 18+ and npm
- **Python** 3.9+
- **Git**
- Windows 10/11 (for PowerShell scripts)

## Quick Start

### Option 1: Using PowerShell Script (Recommended)

```powershell
# From the project root
.\start.ps1
```

This will automatically:
1. Activate the Python virtual environment
2. Start the MCP server on port 8001
3. Start the Next.js frontend on port 3000 (or 3001 if 3000 is busy)

### Option 2: Manual Setup

#### Step 1: Setup MCP Server

```bash
cd mcp_server

# Create and activate virtual environment (first time only)
python -m venv .venv
.\.venv\Scripts\activate  # On Windows

# Install dependencies
pip install -r requirements.txt

# Start the server
python server.py
```

The MCP server will start on `http://0.0.0.0:8001`

#### Step 2: Setup Frontend (in a new terminal)

```bash
cd frontend

# Install dependencies (first time only)
npm install

# Start development server
npm run dev
```

The frontend will be available at `http://localhost:3000`

## Ports

- **Frontend**: http://localhost:3000 (or 3001 if 3000 is busy)
- **MCP Server**: http://0.0.0.0:8001

## Configuration

### Environment Variables

Create a `.env` file in the `frontend/` directory:

```env
# API endpoints
NEXT_PUBLIC_API_URL=http://localhost:8001
MCP_HOST=0.0.0.0
MCP_PORT=8001

# Code generation
CODE_GEN_SANDBOX_DIRS=D:/Tastemaker,C:/Users/HomePC/Desktop
LANGSMITH_API_KEY=your_key_here
LANGSMITH_PROJECT=tastemaker-dev
```

### MCP Server Configuration

Edit `mcp_server/.env` for database and service credentials:

```env
# Database configuration
DB_HOST=localhost
DB_PORT=5432
DB_NAME=tastemaker
DATABASE_URL=sqlite:///./app.db

# API credentials
OMS_API_KEY=your_key_here
SPS_COMMERCE_BASE_URL=http://localhost:8001/sps-commerce

# Observability
LANGSMITH_API_KEY=your_key_here
LANGSMITH_PROJECT=tastemaker-dev
```

### Code Generation Sandbox

For security, code generation is restricted to whitelisted directories:
```env
CODE_GEN_SANDBOX_DIRS=D:/Tastemaker/src,C:/Users/HomePC/Desktop
```
Only paths in this list can be written to by the code generation tool.

## Key Endpoints

### Frontend Pages

- `/` - Home page
- `/dashboard` - Main dashboard with fulfillment metrics
- `/chat` - Chat interface for diagnostics and queries
- `/code` - Agentic code generation interface (NEW)

### MCP Server Endpoints

**Core**:
- `POST /mcp-http/` - MCP Streamable HTTP endpoint (also `/mcp`, `/mcp/`, `/mcp-http`); needs `Authorization: Bearer <token>`
- `POST /api/validate` - Golden-set answer check (UiPath Maestro); needs a token too

**Code Generation** (NEW):
- `POST /api/code-generation` - Generate Java code with research + clarification phases
- `POST /api/code-approval` - Approve/deny generated code for deployment
- `POST /api/checkpoints/list` - List session checkpoints
- `POST /api/checkpoints/latest` - Get most recent checkpoint
- `GET /api/notifications/list` - List code approval notifications

**External APIs**:
- `POST /sps-commerce/purchase-orders/shipped` - Mock SPS Commerce API (testing)

## Available Tools

The MCP server provides 10+ active tools. **See [`mcp_server/TOOL_REGISTRY.md`](mcp_server/TOOL_REGISTRY.md) for the authoritative registry.**

### Quick Reference

**Diagnostic & Query Tools**:
- `retrieve_skills_tool` - Skill and domain detection
- `query_kg` - Knowledge Graph queries
- `get_table_relationships` - Table relationship lookup
- `get_sterling_columns` - Column schema information
- `query_sterling_database` - OMS API integration
- `execute_sql_query` - Execute SQL queries
- `get_api_schema` - API schema lookup
- `refine_api_query_with_schema` - Schema-based query refinement
- `lookup_status_code` - Status code reference

**Code Generation Tools** (NEW):
- `sterling_framework_guide` - Sterling patterns, conventions, best practices
- `get_ue_implementations` - Existing user exit examples
- `get_event_templates` - Event-driven customization templates

### Tool Orchestration Strategy
When searching for information, Claude uses an intelligent multi-tool fallback chain:

1. **Tier 1 (Fast Structured)**: `query_kg`, `get_api_schema` — for business rules and entity relationships
2. **Tier 2 (Raw Data)**: `execute_sql_query` — for database metadata
3. **Tier 3 (Semantic)**: `retrieve_skills_tool` — for documentation and examples

**Key Rule**: If a tool returns empty results, switch to the next tier instead of retrying. See [`mcp_server/TOOL_ORCHESTRATION.md`](mcp_server/TOOL_ORCHESTRATION.md) for:
- Complete decision tree
- Multi-tool orchestration patterns
- Escalation strategies

### Knowledge Graph (Optional)
The system includes a Neo4j-based Knowledge Graph that enhances tool capabilities. **The KG is optional; system degrades gracefully if unavailable.**

See [`mcp_server/KG_DEPENDENCY_MAP.md`](mcp_server/KG_DEPENDENCY_MAP.md) for:
- Which tools require KG
- Fallback behavior if KG is unavailable
- Health check commands

## Development

### Building Frontend

```bash
cd frontend
npm run build
npm run start
```

### TypeScript Configuration

The project targets ES2020 for regex flags and modern syntax support. See `frontend/tsconfig.json`.

### Running Tests

```bash
# Frontend tests
cd frontend
npm run test

# MCP Server tests
cd mcp_server
pytest
```

### Code Generation Development

**For testing code generation locally**:

1. Start mock SPS Commerce endpoint (included in MCP server)
2. Use `/code` page to trigger code generation
3. Monitor LangSmith dashboard for trace logs: https://smith.langchain.com

**Key files for code generation**:
- `frontend/src/app/(pages)/code/page.tsx` - UI entry point
- `frontend/src/app/api/code-generation/route.ts` - Agentic loop
- `frontend/src/components/CodeGenerationInterface.tsx` - Chat orchestrator
- `mcp_server/tools/generate_java_code.py` - Java code generation tool
- `mcp_server/api/sps_commerce_mock.py` - Mock external API for testing

**Database for checkpoints & notifications**:
```bash
# Initialize database (SQLite)
cd mcp_server
python -c "from db import Base, engine; Base.metadata.create_all(bind=engine)"
```

## Production Deployment

For production deployment, see [`DEPLOYMENT.md`](DEPLOYMENT.md) for:
- Pre-deployment checklist
- Environment configuration
- Health endpoint setup
- Monitoring integration
- Operational safety guidelines
- Troubleshooting runbook

**Quick health checks**:
```bash
# MCP server health
curl http://localhost:8001/mcp/health

# Frontend API health
curl http://localhost:3000/api/health
```

## Troubleshooting

### Port Already in Use

If port 3000 or 8001 is already in use:

```powershell
# Find process using port 8001
Get-NetTCPConnection -LocalPort 8001 -ErrorAction SilentlyContinue

# Kill the process
Stop-Process -Id <PID> -Force
```

### Missing Dependencies

```bash
# Frontend
cd frontend && npm install

# MCP Server
cd mcp_server && pip install -r requirements.txt
```

### Knowledge Graph Issues

If the KG doesn't initialize:

```bash
cd mcp_server
python -c "from kg_layer import initialize_kg; initialize_kg(force_reset=True)"
```

**Note**: KG is optional. Core tools work without it. See [`mcp_server/KG_DEPENDENCY_MAP.md`](mcp_server/KG_DEPENDENCY_MAP.md) for details.

## Documentation

### Core Documentation
- `.claude/CLAUDE.md` - Sterling OMS environment & Sterling API reference
- `frontend/AGENTS.md` - Agent configuration
- `frontend/SurfaceStylingSystemPrompt.md` - UI styling guidelines

### Code Generation Documentation (NEW)
- `SPS_COMMERCE_MOCK_SETUP.md` - Mock external API configuration
- `IMPLEMENTATION_CONFIG_SUMMARY.md` - Code generation architecture summary
- `mcp_server/TOOL_REGISTRY.md` - Complete tool registry
- `mcp_server/KG_DEPENDENCY_MAP.md` - Knowledge Graph dependency mapping
- `mcp_server/TOOL_ORCHESTRATION.md` - Multi-tool orchestration patterns

## Architecture

### Frontend (Next.js)

- **Framework**: Next.js 16 with App Router
- **UI Library**: React 19 with Tailwind CSS
- **State Management**: Zustand (chat store, code-generation store)
- **Markdown**: React Markdown with syntax highlighting (Shiki)
- **Code Display**: ReactMarkdown with copy/download buttons
- **Client**: Anthropic SDK for Claude integration

### Backend (MCP Server)

- **Framework**: FastMCP (MCP 2.x)
- **Server**: Uvicorn + FastAPI
- **Database**: SQLite (development) / Postgres (production)
- **ORM**: SQLAlchemy for DB abstraction
- **Knowledge Graph**: Neo4j-based semantic layer (optional, gracefully degrades)
- **API Integration**: RESTful APIs for OMS, SPS Commerce, and external services
- **Observability**: LangSmith tracing for all agent operations

### Code Generation Architecture

**Three-Phase Agentic Loop**:
1. **Research Phase**: Call `sterling_framework_guide`, `retrieve_skills_tool`, `query_kg`
2. **Clarification Phase**: Ask 2-4 contextual questions based on research
3. **Generation Phase**: Generate Java code with research + clarification context

**Resilience**:
- **Checkpointing**: Save state at each phase to persistent DB (survives crashes)
- **Async Approval**: Non-blocking approval via notifications
- **Tool Result Caching**: Cache tool results, avoid redundant calls
- **Graceful Degradation**: Fall back to input unchanged on external API failure

## API Schema & Knowledge Base

### API Schemas
The system manages 1276+ API schemas with XML example sets for common operations. Schemas are cached and validated through API schema tools.

### Sterling Knowledge Base (NEW)
For code generation, the system includes:
- **Sterling Framework Guide**: User exit patterns, event triggers, conventions
- **UE Implementation Examples**: Sample user exit code for common scenarios
- **Event Templates**: Event-driven customization patterns
- **Table Lineage**: API-to-table mappings for data validation
- **Business Rules**: Configuration rules that affect API behavior

## Contributing

When making changes:

1. Update TypeScript/Python code with proper typing
2. Run tests locally before committing
3. Update relevant documentation (especially for code generation changes)
4. Follow the existing code style

### Code Generation Changes

If modifying code generation (research, clarification, generation phases):
1. Update this README with new endpoints/features
2. Update `SPS_COMMERCE_MOCK_SETUP.md` if mock API changes
3. Add checkpoint migration if DB schema changes (use Alembic)
4. Update `IMPLEMENTATION_CONFIG_SUMMARY.md` with architectural changes
5. Document new tools in `mcp_server/TOOL_REGISTRY.md`

## Stopping Servers

### Using PowerShell

```powershell
# Kill all Node processes
Get-Process node | Stop-Process -Force

# Kill all Python processes
Get-Process python | Stop-Process -Force

# Kill by specific port
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8001).OwningProcess -Force
```

### Using Command Line

```bash
# Unix/Git Bash
lsof -i :3000 | xargs kill -9
lsof -i :8001 | xargs kill -9
```

## License

Proprietary - Plantrix

## Support

For issues or questions, check the project documentation or contact the development team.
