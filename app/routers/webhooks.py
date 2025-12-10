from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional
import structlog

from app.services import GitHubService, AzureOpenAIService, TeamsService

router = APIRouter()
logger = structlog.get_logger()


class DeploymentFailurePayload(BaseModel):
    """Payload received when a deployment fails."""
    owner: str
    repo: str
    run_id: int
    workflow_name: str
    branch: str
    pr_number: Optional[int] = None
    triggered_by: Optional[str] = None
    github_token: Optional[str] = None  # Token from GitHub Actions


async def process_failure(payload: DeploymentFailurePayload):
    """Background task to process deployment failure."""
    github = GitHubService(token=payload.github_token)
    openai_service = AzureOpenAIService()
    teams = TeamsService()
    
    try:
        logger.info("Processing deployment failure", 
                   repo=f"{payload.owner}/{payload.repo}",
                   run_id=payload.run_id)
        
        # Fetch workflow run details
        workflow_run = await github.get_workflow_run(payload.owner, payload.repo, payload.run_id)
        
        # Fetch job details
        job_details = await github.get_workflow_run_jobs(payload.owner, payload.repo, payload.run_id)
        
        # Fetch logs
        logs = await github.get_workflow_run_logs(payload.owner, payload.repo, payload.run_id)
        
        # Fetch PR details if available
        pr_details = None
        if payload.pr_number:
            pr_details = await github.get_pull_request(payload.owner, payload.repo, payload.pr_number)
        
        # Generate AI summary
        summary = await openai_service.summarize_failure(
            workflow_name=payload.workflow_name,
            repo_name=f"{payload.owner}/{payload.repo}",
            branch=payload.branch,
            logs=logs,
            job_details=job_details,
            pr_details=pr_details
        )
        
        logger.info("Generated failure summary", 
                   summary=summary.get("summary"),
                   severity=summary.get("severity"))
        
        # Send Teams notification
        await teams.send_failure_alert(
            workflow_run=workflow_run,
            failure_summary=summary,
            pr_details=pr_details
        )
        
        logger.info("Failure processing complete",
                   repo=f"{payload.owner}/{payload.repo}",
                   run_id=payload.run_id)
        
    except Exception as e:
        logger.error("Failed to process deployment failure",
                    error=str(e),
                    repo=f"{payload.owner}/{payload.repo}",
                    run_id=payload.run_id)


@router.post("/deployment-failure")
async def handle_deployment_failure(
    payload: DeploymentFailurePayload,
    background_tasks: BackgroundTasks
):
    """
    Webhook endpoint to receive deployment failure notifications.
    
    Called by the reusable GitHub Actions workflow when a deployment fails.
    Processing is done in the background to respond quickly.
    """
    logger.info("Received deployment failure webhook",
               repo=f"{payload.owner}/{payload.repo}",
               run_id=payload.run_id)
    
    # Process in background
    background_tasks.add_task(process_failure, payload)
    
    return {
        "status": "accepted",
        "message": "Failure notification received and being processed",
        "run_id": payload.run_id
    }


@router.post("/test-notification")
async def test_notification():
    """Test endpoint to verify Teams webhook is working."""
    teams = TeamsService()
    
    test_run = {
        "id": 12345,
        "name": "Test Workflow",
        "head_branch": "main",
        "html_url": "https://github.com/test/test/actions/runs/12345",
        "repository": {
            "full_name": "test/test-repo"
        }
    }
    
    test_summary = {
        "summary": "This is a test notification from Deployment Monitoring Service",
        "root_cause": "Test notification - no actual failure",
        "suggested_fix": "No action needed - this is just a test",
        "severity": "low",
        "error_type": "other"
    }
    
    success = await teams.send_failure_alert(test_run, test_summary)
    
    if success:
        return {"status": "success", "message": "Test notification sent to Teams"}
    else:
        raise HTTPException(status_code=500, detail="Failed to send test notification")

