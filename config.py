"""
Configuration file for the Legal AI application.
Direct LLM architecture — calls Bedrock invoke_model directly.
Credentials loaded from environment variables (not hardcoded).
"""
import os

config = {
    'bedrock': {
        'model_id': 'apac.anthropic.claude-3-5-sonnet-20240620-v1:0',
        'region': 'ap-south-1',
        'max_tokens': 4096,
        'temperature': 0.3,
        'top_p': 0.9,
        'max_retries': 3,
        'retry_base_delay': 1.0  # seconds
    },
    's3': {
        'bucket_name': 'new-legal-ai-bucket',
        'prefix': 'optional/prefix/',
        'sample_docs_prefix': 'Sample_TestData/Sample_Docs/',
        'aws_access_key_id': os.environ.get('AWS_ACCESS_KEY_ID', ''),
        'aws_secret_access_key': os.environ.get('AWS_SECRET_ACCESS_KEY', ''),
        'region': 'ap-south-1'
    },
    'app': {
        'max_content_length': 10 * 1024 * 1024,  # 10MB max file size
        'company_name': 'Bennett, Coleman & Co Limited (BCCL)',
        'max_context_chars': 400000,  # Claude 3.5 Sonnet supports 200K tokens (~800K chars)
        'metadata_cache_ttl': 300  # 5 minutes
    }
}
