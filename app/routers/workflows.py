from fastapi import APIRouter, HTTPException, Query, Header
from typing import Optional
import structlog

from app.services import GitHubService, AzureOpenAIService

router = APIRouter()
logger = structlog.get_logger()


def get_github_service(authorization: Optional[str] = None) -> GitHubService:
    """Create GitHub service with optional token from header."""
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    return GitHubService(token=token)


@router.get("/workflows/failures")
async def get_failed_workflows(
    owner: str = Query(..., description="Repository owner or organization"),
    repo: Optional[str] = Query(None, description="Repository name (optional, for org-wide search)"),
    per_page: int = Query(20, ge=1, le=100),
    page: int = Query(1, ge=1),
    authorization: Optional[str] = Header(None, description="Bearer token for GitHub API")
):
    """
    Get failed workflow runs for a repository or organization.
    
    If repo is not provided, returns failures across the organization.
    Pass your GitHub token in the Authorization header: Bearer <token>
    """
    github = get_github_service(authorization)
    
    try:
        if repo:
            # Single repo failures
            data = await github.get_failed_workflow_runs(owner, repo, per_page, page)
        else:
            # Org-wide failures
            data = await github.get_org_failed_workflow_runs(owner, per_page, page)
        
        return {
            "total_count": data.get("total_count", 0),
            "page": page,
            "per_page": per_page,
            "failures": [
                {
                    "id": run.get("id"),
                    "name": run.get("name"),
                    "status": run.get("status"),
                    "conclusion": run.get("conclusion"),
                    "head_branch": run.get("head_branch"),
                    "head_sha": run.get("head_sha")[:7] if run.get("head_sha") else None,
                    "html_url": run.get("html_url"),
                    "created_at": run.get("created_at"),
                    "updated_at": run.get("updated_at"),
                    "run_attempt": run.get("run_attempt"),
                    "repository": {
                        "name": run.get("repository", {}).get("name"),
                        "full_name": run.get("repository", {}).get("full_name"),
                        "html_url": run.get("repository", {}).get("html_url")
                    } if run.get("repository") else None,
                    "actor": {
                        "login": run.get("actor", {}).get("login"),
                        "avatar_url": run.get("actor", {}).get("avatar_url")
                    } if run.get("actor") else None
                }
                for run in data.get("workflow_runs", [])
            ]
        }
        
    except Exception as e:
        logger.error("Failed to fetch workflow failures", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/workflows/{owner}/{repo}/runs/{run_id}")
async def get_workflow_run_details(
    owner: str, 
    repo: str, 
    run_id: int,
    authorization: Optional[str] = Header(None)
):
    """Get detailed information about a specific workflow run."""
    github = get_github_service(authorization)
    
    try:
        run = await github.get_workflow_run(owner, repo, run_id)
        jobs = await github.get_workflow_run_jobs(owner, repo, run_id)
        
        return {
            "run": {
                "id": run.get("id"),
                "name": run.get("name"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "head_branch": run.get("head_branch"),
                "head_sha": run.get("head_sha"),
                "html_url": run.get("html_url"),
                "created_at": run.get("created_at"),
                "updated_at": run.get("updated_at"),
                "run_attempt": run.get("run_attempt"),
                "event": run.get("event"),
                "actor": run.get("actor")
            },
            "jobs": [
                {
                    "id": job.get("id"),
                    "name": job.get("name"),
                    "status": job.get("status"),
                    "conclusion": job.get("conclusion"),
                    "started_at": job.get("started_at"),
                    "completed_at": job.get("completed_at"),
                    "html_url": job.get("html_url"),
                    "steps": [
                        {
                            "name": step.get("name"),
                            "status": step.get("status"),
                            "conclusion": step.get("conclusion"),
                            "number": step.get("number")
                        }
                        for step in job.get("steps", [])
                    ]
                }
                for job in jobs.get("jobs", [])
            ]
        }
        
    except Exception as e:
        logger.error("Failed to fetch workflow run details", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/workflows/{owner}/{repo}/runs/{run_id}/summary")
async def get_workflow_run_summary(
    owner: str, 
    repo: str, 
    run_id: int,
    pr_number: Optional[int] = Query(None, description="Associated PR number"),
    authorization: Optional[str] = Header(None)
):
    """
    Get an AI-generated summary of a workflow run failure.
    
    This endpoint fetches logs and uses Azure OpenAI to analyze the failure.
    Pass your GitHub token in the Authorization header: Bearer <token>
    """
    github = get_github_service(authorization)
    openai_service = AzureOpenAIService()
    
    try:
        # Fetch all required data
        run = await github.get_workflow_run(owner, repo, run_id)
        jobs = await github.get_workflow_run_jobs(owner, repo, run_id)
        logs = await github.get_workflow_run_logs(owner, repo, run_id)
        
        pr_details = None
        if pr_number:
            pr_details = await github.get_pull_request(owner, repo, pr_number)
        
        # Generate AI summary
        summary = await openai_service.summarize_failure(
            workflow_name=run.get("name", "Unknown"),
            repo_name=f"{owner}/{repo}",
            branch=run.get("head_branch", "Unknown"),
            logs=logs,
            job_details=jobs,
            pr_details=pr_details
        )
        
        return {
            "run_id": run_id,
            "workflow_name": run.get("name"),
            "repository": f"{owner}/{repo}",
            "branch": run.get("head_branch"),
            "created_at": run.get("created_at"),
            "html_url": run.get("html_url"),
            "ai_summary": summary,
            "pr": {
                "number": pr_number,
                "title": pr_details.get("title") if pr_details else None,
                "author": pr_details.get("user", {}).get("login") if pr_details else None,
                "html_url": pr_details.get("html_url") if pr_details else None
            } if pr_number else None
        }
        
    except Exception as e:
        logger.error("Failed to generate workflow summary", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/workflows/{owner}/{repo}/runs/{run_id}/notify")
async def send_failure_notification(
    owner: str,
    repo: str,
    run_id: int,
    pr_number: Optional[int] = Query(None),
    authorization: Optional[str] = Header(None)
):
    """Manually trigger a Teams notification for a workflow failure."""
    from app.services import TeamsService
    
    github = get_github_service(authorization)
    openai_service = AzureOpenAIService()
    teams = TeamsService()
    
    try:
        # Fetch data
        run = await github.get_workflow_run(owner, repo, run_id)
        jobs = await github.get_workflow_run_jobs(owner, repo, run_id)
        logs = await github.get_workflow_run_logs(owner, repo, run_id)
        
        pr_details = None
        if pr_number:
            pr_details = await github.get_pull_request(owner, repo, pr_number)
        
        # Generate summary
        summary = await openai_service.summarize_failure(
            workflow_name=run.get("name", "Unknown"),
            repo_name=f"{owner}/{repo}",
            branch=run.get("head_branch", "Unknown"),
            logs=logs,
            job_details=jobs,
            pr_details=pr_details
        )
        
        # Add repository info to run
        run["repository"] = {"full_name": f"{owner}/{repo}"}
        
        # Send notification
        success = await teams.send_failure_alert(run, summary, pr_details)
        
        if success:
            return {"status": "success", "message": "Notification sent to Teams"}
        else:
            raise HTTPException(status_code=500, detail="Failed to send notification")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to send notification", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))

