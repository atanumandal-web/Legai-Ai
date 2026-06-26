"""
Bedrock Client Module
Provides direct Claude invocation via bedrock-runtime invoke_model API.
"""

import json
import time
import boto3
import logging
from botocore.exceptions import ClientError
from config import config

logger = logging.getLogger(__name__)


class BedrockClient:
    """Unified interface for calling Claude directly via Bedrock Runtime."""

    def __init__(self):
        s3_config = config['s3']
        bedrock_config = config['bedrock']

        self.client = boto3.client(
            'bedrock-runtime',
            region_name=bedrock_config['region'],
            aws_access_key_id=s3_config.get('aws_access_key_id'),
            aws_secret_access_key=s3_config.get('aws_secret_access_key')
        )
        self.model_id = bedrock_config['model_id']
        self.max_tokens = bedrock_config['max_tokens']
        self.temperature = bedrock_config['temperature']
        self.top_p = bedrock_config['top_p']
        self.max_retries = bedrock_config['max_retries']
        self.retry_base_delay = bedrock_config['retry_base_delay']

    def invoke(self, system_prompt, user_message, max_tokens=None):
        """
        Call Claude via invoke_model with retry logic.

        Args:
            system_prompt: System-level instructions for Claude
            user_message: The user's message/query
            max_tokens: Override default max_tokens if needed

        Returns:
            dict: {"success": True, "text": "..."} or {"success": False, "error_code": "...", "error_message": "..."}
        """
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens or self.max_tokens,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "system": system_prompt,
            "messages": [
                {
                    "role": "user",
                    "content": user_message
                }
            ]
        }

        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.invoke_model(
                    modelId=self.model_id,
                    contentType="application/json",
                    accept="application/json",
                    body=json.dumps(body)
                )

                response_body = json.loads(response['body'].read())

                # Extract text from Claude's response
                text = ""
                if 'content' in response_body:
                    for block in response_body['content']:
                        if block.get('type') == 'text':
                            text += block['text']

                return {
                    "success": True,
                    "text": text,
                    "usage": response_body.get('usage', {}),
                    "stop_reason": response_body.get('stop_reason', '')
                }

            except ClientError as e:
                error_code = e.response['Error']['Code']
                error_message = e.response['Error']['Message']

                # Retry on throttling
                if error_code in ('ThrottlingException', 'TooManyRequestsException', 'ServiceUnavailableException'):
                    if attempt < self.max_retries:
                        delay = self.retry_base_delay * (2 ** attempt)
                        logger.warning(f"Bedrock throttled (attempt {attempt + 1}/{self.max_retries + 1}). Retrying in {delay}s...")
                        time.sleep(delay)
                        continue

                # Non-retryable error
                logger.error(f"Bedrock error: {error_code} - {error_message}")
                return {
                    "success": False,
                    "error_code": error_code,
                    "error_message": error_message
                }

            except Exception as e:
                logger.error(f"Unexpected error calling Bedrock: {str(e)}")
                return {
                    "success": False,
                    "error_code": "UnexpectedError",
                    "error_message": str(e)
                }

        # Exhausted retries
        return {
            "success": False,
            "error_code": "ThrottlingException",
            "error_message": "Request throttled after all retries"
        }


# Singleton instance
_client = None


def get_bedrock_client():
    """Get or create the singleton BedrockClient instance."""
    global _client
    if _client is None:
        _client = BedrockClient()
    return _client
