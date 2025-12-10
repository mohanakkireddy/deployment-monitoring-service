from openai import AsyncAzureOpenAI
import structlog
from app.config import get_settings

logger = structlog.get_logger()


class AzureOpenAIService:
    """Service for AI-powered failure summarization using Azure OpenAI."""
    
    def __init__(self):
        settings = get_settings()
        self.client = AsyncAzureOpenAI(
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
            azure_endpoint=settings.azure_openai_endpoint
        )
        self.deployment = settings.azure_openai_deployment
    
    async def summarize_failure(
        self,
        workflow_name: str,
        repo_name: str,
        branch: str,
        logs: str,
        job_details: dict = None,
        pr_details: dict = None
    ) -> dict:
        """
        Analyze workflow failure and generate a summary.
        
        Returns:
            dict with keys: summary, root_cause, suggested_fix, severity
        """
        # Truncate logs if too long (keep last 4000 chars which usually contain the error)
        truncated_logs = logs[-4000:] if len(logs) > 4000 else logs
        
        # Build context
        context_parts = [
            f"Workflow: {workflow_name}",
            f"Repository: {repo_name}",
            f"Branch: {branch}",
        ]
        
        if pr_details:
            context_parts.extend([
                f"PR Title: {pr_details.get('title', 'N/A')}",
                f"PR Author: {pr_details.get('user', {}).get('login', 'N/A')}",
            ])
        
        if job_details:
            failed_jobs = [j for j in job_details.get("jobs", []) if j.get("conclusion") == "failure"]
            if failed_jobs:
                job_names = ", ".join([j["name"] for j in failed_jobs])
                context_parts.append(f"Failed Jobs: {job_names}")
        
        context = "\n".join(context_parts)
        
        prompt = f"""Analyze this GitHub Actions workflow failure and provide a structured summary.

Context:
{context}

Logs (last portion):
```
{truncated_logs}
```

Provide your analysis in the following JSON format:
{{
    "summary": "A brief 1-2 sentence summary of what failed",
    "root_cause": "The likely root cause of the failure",
    "suggested_fix": "Actionable steps to fix the issue",
    "severity": "critical|high|medium|low",
    "error_type": "build|test|deploy|dependency|configuration|permission|other"
}}

Respond with ONLY the JSON, no additional text."""

        try:
            response = await self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a DevOps expert analyzing CI/CD pipeline failures. "
                                   "Provide concise, actionable insights."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=500
            )
            
            content = response.choices[0].message.content.strip()
            
            # Parse JSON response
            import json
            # Handle potential markdown code blocks
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            
            return json.loads(content)
            
        except Exception as e:
            logger.error("Azure OpenAI summarization failed", error=str(e))
            return {
                "summary": "Failed to generate AI summary",
                "root_cause": "AI service unavailable",
                "suggested_fix": "Check the workflow logs manually",
                "severity": "unknown",
                "error_type": "other"
            }
    
    async def generate_teams_message(self, failure_summary: dict, workflow_run: dict, pr_details: dict = None) -> str:
        """Generate a formatted message for Teams notification."""
        repo = workflow_run.get("repository", {})
        
        message_parts = [
            f"**🚨 Deployment Failure Alert**",
            f"",
            f"**Repository:** {repo.get('full_name', 'Unknown')}",
            f"**Workflow:** {workflow_run.get('name', 'Unknown')}",
            f"**Branch:** {workflow_run.get('head_branch', 'Unknown')}",
            f"",
            f"**Summary:** {failure_summary.get('summary', 'N/A')}",
            f"",
            f"**Root Cause:** {failure_summary.get('root_cause', 'N/A')}",
            f"",
            f"**Suggested Fix:** {failure_summary.get('suggested_fix', 'N/A')}",
            f"",
            f"**Severity:** {failure_summary.get('severity', 'unknown').upper()}",
        ]
        
        if pr_details:
            message_parts.extend([
                f"",
                f"**PR:** [{pr_details.get('title', 'N/A')}]({pr_details.get('html_url', '#')})",
                f"**Author:** {pr_details.get('user', {}).get('login', 'N/A')}",
            ])
        
        message_parts.extend([
            f"",
            f"[View Workflow Run]({workflow_run.get('html_url', '#')})"
        ])
        
        return "\n".join(message_parts)

