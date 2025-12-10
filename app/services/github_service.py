import httpx
import structlog
from typing import Optional
from app.config import get_settings

logger = structlog.get_logger()


class GitHubService:
    """Service for interacting with GitHub API."""
    
    def __init__(self, token: Optional[str] = None):
        """
        Initialize GitHub service.
        
        Args:
            token: GitHub token. If not provided, uses token from environment.
        """
        settings = get_settings()
        self.base_url = settings.github_api_url
        github_token = token or settings.github_token
        
        self.headers = {
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28"
        }
        
        if github_token:
            self.headers["Authorization"] = f"Bearer {github_token}"
    
    async def get_workflow_run(self, owner: str, repo: str, run_id: int) -> dict:
        """Get details of a specific workflow run."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/actions/runs/{run_id}",
                headers=self.headers
            )
            response.raise_for_status()
            return response.json()
    
    async def get_workflow_run_logs(self, owner: str, repo: str, run_id: int) -> str:
        """Get logs for a workflow run."""
        async with httpx.AsyncClient() as client:
            # First, get the logs URL
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/actions/runs/{run_id}/logs",
                headers=self.headers,
                follow_redirects=True
            )
            
            if response.status_code == 200:
                return response.text
            
            # If direct logs fail, try to get job logs
            return await self._get_job_logs(client, owner, repo, run_id)
    
    async def _get_job_logs(self, client: httpx.AsyncClient, owner: str, repo: str, run_id: int) -> str:
        """Get logs from individual jobs in the workflow run."""
        jobs_response = await client.get(
            f"{self.base_url}/repos/{owner}/{repo}/actions/runs/{run_id}/jobs",
            headers=self.headers
        )
        jobs_response.raise_for_status()
        jobs_data = jobs_response.json()
        
        logs = []
        for job in jobs_data.get("jobs", []):
            if job.get("conclusion") == "failure":
                # Get steps that failed
                for step in job.get("steps", []):
                    if step.get("conclusion") == "failure":
                        logs.append(f"Job: {job['name']}, Step: {step['name']}, Status: {step['conclusion']}")
        
        return "\n".join(logs) if logs else "No detailed logs available"
    
    async def get_workflow_run_jobs(self, owner: str, repo: str, run_id: int) -> dict:
        """Get jobs for a workflow run."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/actions/runs/{run_id}/jobs",
                headers=self.headers
            )
            response.raise_for_status()
            return response.json()
    
    async def get_pull_request(self, owner: str, repo: str, pr_number: int) -> dict:
        """Get pull request details."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}",
                headers=self.headers
            )
            response.raise_for_status()
            return response.json()
    
    async def get_failed_workflow_runs(
        self, 
        owner: str, 
        repo: str, 
        per_page: int = 30,
        page: int = 1
    ) -> dict:
        """Get failed workflow runs for a repository."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/actions/runs",
                headers=self.headers,
                params={
                    "status": "failure",
                    "per_page": per_page,
                    "page": page
                }
            )
            response.raise_for_status()
            return response.json()
    
    async def get_org_failed_workflow_runs(
        self,
        org: str,
        per_page: int = 30,
        page: int = 1
    ) -> dict:
        """Get failed workflow runs across an organization."""
        async with httpx.AsyncClient() as client:
            # Get org repos first
            repos_response = await client.get(
                f"{self.base_url}/orgs/{org}/repos",
                headers=self.headers,
                params={"per_page": 100, "sort": "updated"}
            )
            repos_response.raise_for_status()
            repos = repos_response.json()
            
            all_failures = []
            for repo in repos[:10]:  # Limit to 10 most recently updated repos
                try:
                    runs = await self.get_failed_workflow_runs(org, repo["name"], per_page=5)
                    for run in runs.get("workflow_runs", []):
                        run["repository"] = repo
                        all_failures.append(run)
                except Exception as e:
                    logger.warning("Failed to get runs for repo", repo=repo["name"], error=str(e))
            
            # Sort by created_at descending
            all_failures.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            
            return {
                "total_count": len(all_failures),
                "workflow_runs": all_failures[:per_page]
            }
    
    async def get_workflow_run_annotations(self, owner: str, repo: str, run_id: int) -> list:
        """Get annotations (errors/warnings) from a workflow run."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.base_url}/repos/{owner}/{repo}/check-runs/{run_id}/annotations",
                headers=self.headers
            )
            if response.status_code == 200:
                return response.json()
            return []

