import httpx
import structlog
from app.config import get_settings

logger = structlog.get_logger()


class TeamsService:
    """Service for sending notifications to Microsoft Teams via webhook."""
    
    def __init__(self):
        settings = get_settings()
        self.webhook_url = settings.teams_webhook_url
    
    async def send_failure_alert(
        self,
        workflow_run: dict,
        failure_summary: dict,
        pr_details: dict = None
    ) -> bool:
        """
        Send a failure alert to Teams using Adaptive Card format.
        
        Returns True if successful, False otherwise.
        """
        if not self.webhook_url:
            logger.warning("Teams webhook URL not configured, skipping notification")
            return False
        
        repo = workflow_run.get("repository", {})
        severity = failure_summary.get("severity", "unknown")
        severity_color = self._get_severity_color(severity)
        
        # Build Adaptive Card
        card = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": [
                            {
                                "type": "Container",
                                "style": severity_color,
                                "items": [
                                    {
                                        "type": "TextBlock",
                                        "text": "🚨 Deployment Failure Alert",
                                        "weight": "Bolder",
                                        "size": "Large"
                                    }
                                ]
                            },
                            {
                                "type": "FactSet",
                                "facts": [
                                    {
                                        "title": "Repository",
                                        "value": repo.get("full_name", "Unknown")
                                    },
                                    {
                                        "title": "Workflow",
                                        "value": workflow_run.get("name", "Unknown")
                                    },
                                    {
                                        "title": "Branch",
                                        "value": workflow_run.get("head_branch", "Unknown")
                                    },
                                    {
                                        "title": "Severity",
                                        "value": severity.upper()
                                    },
                                    {
                                        "title": "Error Type",
                                        "value": failure_summary.get("error_type", "unknown")
                                    }
                                ]
                            },
                            {
                                "type": "TextBlock",
                                "text": "**Summary**",
                                "weight": "Bolder",
                                "spacing": "Medium"
                            },
                            {
                                "type": "TextBlock",
                                "text": failure_summary.get("summary", "No summary available"),
                                "wrap": True
                            },
                            {
                                "type": "TextBlock",
                                "text": "**Root Cause**",
                                "weight": "Bolder",
                                "spacing": "Medium"
                            },
                            {
                                "type": "TextBlock",
                                "text": failure_summary.get("root_cause", "Unknown"),
                                "wrap": True
                            },
                            {
                                "type": "TextBlock",
                                "text": "**Suggested Fix**",
                                "weight": "Bolder",
                                "spacing": "Medium"
                            },
                            {
                                "type": "TextBlock",
                                "text": failure_summary.get("suggested_fix", "Check logs for details"),
                                "wrap": True
                            }
                        ],
                        "actions": [
                            {
                                "type": "Action.OpenUrl",
                                "title": "View Workflow Run",
                                "url": workflow_run.get("html_url", "#")
                            }
                        ]
                    }
                }
            ]
        }
        
        # Add PR info if available
        if pr_details:
            card["attachments"][0]["content"]["body"][1]["facts"].extend([
                {
                    "title": "PR",
                    "value": pr_details.get("title", "N/A")
                },
                {
                    "title": "Author",
                    "value": pr_details.get("user", {}).get("login", "N/A")
                }
            ])
            card["attachments"][0]["content"]["actions"].append({
                "type": "Action.OpenUrl",
                "title": "View Pull Request",
                "url": pr_details.get("html_url", "#")
            })
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.webhook_url,
                    json=card,
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code in [200, 202]:
                    logger.info("Teams notification sent successfully", 
                               repo=repo.get("full_name"),
                               run_id=workflow_run.get("id"))
                    return True
                else:
                    logger.error("Teams notification failed",
                                status_code=response.status_code,
                                response=response.text)
                    return False
                    
        except Exception as e:
            logger.error("Failed to send Teams notification", error=str(e))
            return False
    
    def _get_severity_color(self, severity: str) -> str:
        """Get Adaptive Card container style based on severity."""
        severity_styles = {
            "critical": "attention",
            "high": "attention", 
            "medium": "warning",
            "low": "good",
            "unknown": "default"
        }
        return severity_styles.get(severity.lower(), "default")

