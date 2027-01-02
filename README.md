# RunLog MCP

A remote **Model Context Protocol (MCP) server** that lets AI assistants log runs and analyze training progress. It's written in Python, runs on **Azure Functions**, stores data in **Cosmos DB**, sits behind **API Management**, and the whole environment is defined as code with **Bicep** and deployed with the **Azure Developer CLI (azd)**.

Talk to it in plain language from any MCP client:

> "I ran 5 miles this morning in 44:30, easy, effort 4."
> "What have I run this week?"
> "Is my easy pace getting faster?"

The AI picks the right tool, fills in the arguments, calls the server, and answers with the result.

> 🎥 **Demo video:** https://www.youtube.com/watch?v=v6og7TlgCpA

---

## Tools

| Tool | What it does | Inputs |
|---|---|---|
| `log_run` | Validates and saves a run, and returns a confirmation with pace | `distance`, `duration` (required); `unit`, `date`, `run_type`, `effort`, `notes` |
| `get_recent_runs` | Lists the latest runs, newest first, with distance, duration and pace | `limit`, `unit` |
| `weekly_summary` | Monday-to-Sunday totals: run count, distance, time, average pace, longest run, runs by type | `week_of`, `unit` |
| `pace_trend` | Average pace per week, plus first-vs-last change and a regression-based weekly trend | `weeks`, `run_type`, `unit` |
| `ping` | Health check | none |

---

## Architecture

```mermaid
flowchart LR
    subgraph clients["MCP clients"]
        claude["Claude"]
        vscode["VS Code + GitHub Copilot"]
        inspector["MCP Inspector"]
    end

    subgraph azure["Azure resource group"]
        apim["API Management (Consumption)<br/>subscription key + rate limit"]
        func["Azure Functions (Flex Consumption)<br/>Python + MCP extension"]
        cosmos[("Cosmos DB<br/>runlog / runs<br/>partition key: /userId")]
        storage[("Storage account<br/>host state + deployment package")]
        appi["Application Insights<br/>+ Log Analytics"]
        identity["User-assigned<br/>managed identity"]
    end

    gh["GitHub Actions<br/>(OIDC)"]

    claude --> apim
    vscode --> apim
    inspector --> apim
    apim -->|"adds x-functions-key"| func
    func -->|"managed identity"| cosmos
    func -->|"managed identity"| storage
    func -->|"telemetry"| appi
    identity -.- func
    gh -->|"azd provision + deploy"| apim
```

**Request flow:** the client calls APIM with its **subscription key** → APIM checks the key and the rate limit, then forwards the request with the function's **`mcp_extension` key**, which only APIM holds → the Function App runs the tool → the tool reads or writes Cosmos DB, authenticating with a **managed identity**, so no database keys exist anywhere.

### Azure resources

| Resource | Purpose |
|---|---|
| Azure Functions (Flex Consumption) | Hosts the MCP server; scales to zero when idle |
| Cosmos DB (NoSQL, free tier) | Stores runs as JSON documents |
| API Management (Consumption) | Gateway: authentication, rate limiting, hides the backend key |
| Storage account | Required by Functions; holds the deployment package |
| Application Insights + Log Analytics | Logs, live metrics and failures |
| User-assigned managed identity | The app's identity for Storage, Cosmos and App Insights |

---

## Security

- **No keys in code or config.** Storage and Cosmos DB have key-based access **disabled**; the app signs in with its managed identity.
- **Least-privilege RBAC.** The identity only has the roles it needs (Storage Blob/Queue/Table, Cosmos Data Contributor, Monitoring Metrics Publisher), scoped to each resource.
- **Gateway pattern.** Clients only ever hold an APIM subscription key. The function key lives inside APIM as a secret named value.
- **Rate limiting.** 30 calls per minute per subscription; extra calls get `429` at the gateway and never reach the backend.
- **Keyless CI/CD.** GitHub Actions authenticates to Azure with **OpenID Connect** (federated credentials), so no Azure secrets are stored in GitHub.
- HTTPS only, TLS 1.2 minimum, no public blob access.

## Cost guardrails

- Cosmos DB **free tier** with an account-wide cap of **1,000 RU/s**, so it can't scale into paid usage.
- Serverless hosting that **scales to zero**, capped at 40 instances.
- APIM **Consumption** tier (pay per call, with a monthly free allowance).
- The whole environment is torn down with one command when not in use: `azd down --purge`.

---

## Project structure

```
runlog-mcp/
├── function_app.py          # MCP tool definitions (thin layer)
├── runlog/
│   ├── runs.py              # Validation, unit conversion, pace math
│   ├── stats.py             # Recent runs, weekly summary, pace trend
│   └── store.py             # Storage: in-memory or Cosmos DB
├── tests/                   # 18 unit tests (pytest)
├── infra/
│   ├── main.bicep           # Resource group + module call
│   ├── resources.bicep      # All Azure resources
│   └── main.parameters.json
├── scripts/
│   └── set-apim-key.ps1     # azd postdeploy hook
├── .github/workflows/
│   └── azure-dev.yml        # CI/CD pipeline
├── azure.yaml               # azd project definition
└── host.json                # Functions host + MCP server settings
```

---

## Design decisions

- **Layered code.** `function_app.py` only defines tools. Logic lives in `runlog/runs.py` and `runlog/stats.py`, and storage in `runlog/store.py`. The logic can be tested without Azure Functions running.
- **Swappable storage.** `InMemoryRunStore` and `CosmosRunStore` share the same methods, and `create_store()` picks one from settings. Moving from in-memory to Cosmos DB changed one line in the tool code.
- **Metric units in storage.** Runs are stored in meters and seconds and converted to miles or kilometers on output. Pace is always calculated, never stored, so it can't get out of sync.
- **Correct averages.** Weekly average pace is total time divided by total distance, not the average of each run's pace, so short runs aren't overweighted.
- **Trend that resists outliers.** `pace_trend` reports both a simple first-vs-last change and a **linear regression** slope across every week, so one unusual week can't flip the result.
- **Validation with clear errors.** Bad input returns a readable message instead of failing, so an AI client can correct its call and retry.
- **Structured responses.** Read tools return JSON, which lets the AI present results as a table, a recap or a comparison.
- **Partitioning by `/userId`.** Queries are scoped to one partition, which keeps them cheap and leaves room for multiple users.

## Trade-offs and limitations

- **APIM Consumption tier.** Chosen for cost. APIM's built-in MCP server features need a higher tier, so APIM is configured as a plain HTTP passthrough to the Functions MCP endpoint. Long-running SSE connections aren't supported on Consumption, so the optional `GET` stream returns `405 Method Not Allowed`, which the MCP spec allows. Tool calls are regular `POST` requests and work normally.
- **Per-subscription rate limiting.** `rate-limit-by-key` isn't available on Consumption, so the limit applies per APIM subscription.
- **The Function App is still reachable directly** with its function key. Only APIM holds that key, but fully restricting the backend to APIM traffic would need network isolation and a higher APIM tier.
- **Single user.** The user ID is fixed in code for now.
- **Static subscription key.** Fine for a personal project; a production version would use Entra ID (OAuth) sign-in.

---

## Run it locally

**Prerequisites:** Python 3.14, Azure Functions Core Tools v4, Node.js, Azurite, the Azure Cosmos DB Emulator.

1. Create a virtual environment and install packages:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements-dev.txt
   ```

2. Create `local.settings.json` (not committed):

   ```json
   {
     "IsEncrypted": false,
     "Values": {
       "AzureWebJobsStorage": "UseDevelopmentStorage=true",
       "FUNCTIONS_WORKER_RUNTIME": "python",
       "RUNLOG_STORE": "cosmos",
       "COSMOS_ENDPOINT": "https://localhost:8081",
       "COSMOS_KEY": "<Cosmos DB Emulator well-known key>",
       "COSMOS_DATABASE": "runlog",
       "COSMOS_CONTAINER": "runs",
       "COSMOS_VERIFY_SSL": "false",
       "COSMOS_CREATE_IF_MISSING": "true"
     }
   }
   ```

   Set `RUNLOG_STORE` to `memory` to run without the emulator.

3. Start the Cosmos DB Emulator, then:

   ```powershell
   azurite --silent --location "$HOME\.azurite"   # terminal 1
   func start                                    # terminal 2
   npx @modelcontextprotocol/inspector           # terminal 3
   ```

4. In MCP Inspector, connect with **Streamable HTTP** to `http://localhost:7071/runtime/webhooks/mcp`.

### Run the tests

```powershell
python -m pytest
```

---

## Deploy to Azure

```powershell
azd auth login
azd env new runlog-dev
azd env set AZURE_LOCATION eastus2
azd env set APIM_PUBLISHER_EMAIL "<your-email>"
azd up
```

`azd up` provisions the infrastructure from Bicep, deploys the code, and runs a **postdeploy hook** (`scripts/set-apim-key.ps1`) that copies the function's `mcp_extension` key into APIM and restarts the app. That key only exists after the code is deployed, so it can't be set from Bicep.

Get the client endpoint and key:

```powershell
azd env get-value APIM_GATEWAY_URL   # endpoint: <gateway-url>/runlog/mcp
```

The subscription key is in the Azure portal under **API Management → Subscriptions → RunLog MCP client**.

Tear everything down:

```powershell
azd down --purge
```

`--purge` is needed because API Management is soft-deleted and its name stays reserved otherwise.

---

## CI/CD

`.github/workflows/azure-dev.yml`:

- **CI:** on every push and pull request to `main`, installs Python and runs the test suite.
- **CD:** a manual **Run workflow** trigger provisions and deploys with azd, and only runs if the tests pass (`needs: test`). Deploys are manual on purpose, to keep cloud costs under control.
- **Authentication:** OpenID Connect through a federated credential created by `azd pipeline config`. No Azure secrets are stored in GitHub.

---

## Connect an AI client

All clients use the APIM endpoint: `https://<apim-name>.azure-api.net/runlog/mcp`

**Claude:** add a custom connector with the endpoint followed by `?subscription-key=<key>`. Connectors also work from the Claude mobile app.

**VS Code + GitHub Copilot:** add the server to the user-level Copilot config (`~/.copilot/mcp-config.json`), so the key stays out of the repository:

```json
{
  "mcpServers": {
    "runlog": {
      "type": "http",
      "url": "https://<apim-name>.azure-api.net/runlog/mcp",
      "headers": { "Ocp-Apim-Subscription-Key": "<key>" },
      "tools": ["*"]
    }
  }
}
```

Then start a chat in **Agent** mode; the server starts with the session.

---

## Tech stack

Python · Azure Functions (MCP extension) · Cosmos DB · API Management · Application Insights · Managed identity · Bicep · Azure Developer CLI · GitHub Actions (OIDC) · pytest · MCP Inspector

## License

MIT