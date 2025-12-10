# Deployment Monitoring Service

A Python FastAPI service that monitors deployment failures across organization repositories, uses Azure OpenAI to summarize failures, and sends alerts to Microsoft Teams.

## Features

- **Webhook Endpoint**: Receives deployment failure notifications from GitHub Actions
- **AI-Powered Summaries**: Uses Azure OpenAI to analyze logs and generate actionable failure summaries
- **Teams Notifications**: Sends formatted alerts to Microsoft Teams via webhooks
- **Dashboard APIs**: Exposes endpoints for the deployment dashboard UI

## Architecture

```
┌─────────────────┐     ┌──────────────────────┐     ┌─────────────────┐
│  Org Repos      │────▶│  Monitoring Service  │────▶│  MS Teams       │
│  (on failure)   │     │  - FastAPI           │     │  (alerts)       │
└─────────────────┘     │  - Azure OpenAI      │     └─────────────────┘
                        └──────────────────────┘
                                   │
                                   ▼
                        ┌─────────────────┐
                        │  Dashboard UI   │
                        │  (API consumer) │
                        └─────────────────┘
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/health/ready` | GET | Readiness check with dependency status |
| `/webhook/deployment-failure` | POST | Receive failure notifications |
| `/webhook/test-notification` | POST | Test Teams webhook |
| `/api/workflows/failures` | GET | List failed workflows |
| `/api/workflows/{owner}/{repo}/runs/{run_id}` | GET | Get workflow run details |
| `/api/workflows/{owner}/{repo}/runs/{run_id}/summary` | GET | Get AI summary of failure |
| `/api/workflows/{owner}/{repo}/runs/{run_id}/notify` | POST | Manually send Teams notification |

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_ORG/deployment-monitoring-service.git
cd deployment-monitoring-service
```

### 2. Configure environment variables

```bash
cp env.example .env
# Edit .env with your values
```

Required variables:
- `GITHUB_TOKEN`: Personal Access Token with `repo` scope
- `AZURE_OPENAI_ENDPOINT`: Your Azure OpenAI endpoint
- `AZURE_OPENAI_API_KEY`: Your Azure OpenAI API key
- `AZURE_OPENAI_DEPLOYMENT`: Deployment name (e.g., `gpt-4`)
- `TEAMS_WEBHOOK_URL`: Microsoft Teams incoming webhook URL

### 3. Run locally

```bash
# Install dependencies
pip install -r requirements.txt

# Run the service
python -m app.main
# or
uvicorn app.main:app --reload
```

### 4. Run with Docker

```bash
docker-compose up -d
```

## Integration with Other Repos

Add this workflow to any repository in your organization to monitor deployment failures:

```yaml
# .github/workflows/deploy.yml
name: Deploy

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Deploy
        run: ./deploy.sh

  # Monitor failures
  notify-on-failure:
    needs: deploy
    if: failure()
    uses: YOUR_ORG/deployment-monitoring-service/.github/workflows/deployment-monitor.yml@main
    with:
      repo: ${{ github.repository }}
      run_id: ${{ github.run_id }}
      workflow_name: ${{ github.workflow }}
      branch: ${{ github.ref_name }}
      pr_number: ${{ github.event.pull_request.number }}
    secrets:
      MONITORING_SERVICE_URL: ${{ secrets.MONITORING_SERVICE_URL }}
```

### Organization Secret

Add `MONITORING_SERVICE_URL` as an organization-level secret pointing to your deployed service (e.g., `https://your-monitoring-service.com`).

## Dashboard Integration

The dashboard can call these endpoints:

```typescript
// Get failed workflows
GET /api/workflows/failures?owner=myorg&per_page=20

// Get AI summary for a failure
GET /api/workflows/myorg/myrepo/runs/12345/summary
```

## Teams Webhook Setup

1. Go to your Teams channel
2. Click `...` → `Connectors`
3. Add `Incoming Webhook`
4. Configure and copy the webhook URL
5. Add to your `.env` as `TEAMS_WEBHOOK_URL`

## License

MIT

