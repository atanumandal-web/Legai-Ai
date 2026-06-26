# Migration Guide for Legal AI Application

This guide provides instructions for migrating the Legal AI application to a new environment or AWS account.

## 1. Configuration Updates

All configurable values are centralized in the `config.py` file. Update the following values:

```python
config = {
    'lambda': {
        'function_name': 'LegalAiSearch',                                                # Update with new Lambda function name
        'function_url': 'https://j5hnygtlwra4dqrt456jvfblqe0ryrzq.lambda-url.us-east-1.on.aws/',  # Update with new Lambda URL
        'region': 'us-east-1'                                                           # Update with new region if different
    },
    'api': {
        'endpoint': 'https://rtb5kr8q05.execute-api.us-east-1.amazonaws.com/dev/generate',  # Update with new API Gateway endpoint
        'max_text_length': 19000  # Adjust if needed based on model limits
    },
    's3': {
        'bucket_name': 'legal-ai-input-files',                                          # Update with new S3 bucket name
        'prefix': 'Sample_TestData/',                                                   # Update if folder structure changes
        'sample_docs_prefix': 'Sample_TestData/Sample_Docs/'                            # Update if folder structure changes
    },
    'app': {
        'max_content_length': 10 * 1024 * 1024,  # 10MB max file size
        'company_name': 'Bennett, Coleman & Co Limited (BCCL)'                          # Update if company name changes
    }
}
```

## 2. AWS Resource Setup

### 2.1 Lambda Function

1. Create a new Lambda function in the target AWS account:
   ```bash
   aws lambda create-function \
     --function-name LegalAiSearch \
     --runtime python3.9 \
     --handler lambda_function.lambda_handler \
     --role arn:aws:iam::ACCOUNT_ID:role/LegalAiLambdaRole \
     --zip-file fileb://lambda_function.zip
   ```

2. Create a Lambda function URL:
   ```bash
   aws lambda create-function-url-config \
     --function-name LegalAiSearch \
     --auth-type NONE
   ```

3. Update the Lambda URL in `config.py`

### 2.2 S3 Bucket

1. Create a new S3 bucket:
   ```bash
   aws s3 mb s3://new-legal-ai-bucket
   ```

2. Copy documents from the old bucket:
   ```bash
   aws s3 sync s3://legal-ai-input-files/Sample_TestData/ s3://new-legal-ai-bucket/Sample_TestData/
   ```

3. Update the bucket name in `config.py`

### 2.3 EC2 IAM Role

If using direct Lambda invocation (not Lambda URLs), create an IAM role for the EC2 instance:

1. Create a policy file `ec2-lambda-policy.json`:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "lambda:InvokeFunction"
         ],
         "Resource": "arn:aws:lambda:REGION:ACCOUNT_ID:function:LegalAiSearch"
       },
       {
         "Effect": "Allow",
         "Action": [
           "s3:GetObject",
           "s3:ListBucket"
         ],
         "Resource": [
           "arn:aws:s3:::new-legal-ai-bucket",
           "arn:aws:s3:::new-legal-ai-bucket/*"
         ]
       }
     ]
   }
   ```

2. Create the IAM policy:
   ```bash
   aws iam create-policy \
     --policy-name LegalAiEC2Policy \
     --policy-document file://ec2-lambda-policy.json
   ```

3. Create an IAM role and attach the policy:
   ```bash
   aws iam create-role \
     --role-name LegalAiEC2Role \
     --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
   
   aws iam attach-role-policy \
     --role-name LegalAiEC2Role \
     --policy-arn arn:aws:iam::ACCOUNT_ID:policy/LegalAiEC2Policy
   ```

4. Create an instance profile and attach it to the EC2 instance:
   ```bash
   aws iam create-instance-profile --instance-profile-name LegalAiEC2Profile
   aws iam add-role-to-instance-profile --instance-profile-name LegalAiEC2Profile --role-name LegalAiEC2Role
   aws ec2 associate-iam-instance-profile --instance-id YOUR_INSTANCE_ID --iam-instance-profile Name=LegalAiEC2Profile
   ```

## 3. Application Deployment

1. Clone the repository to the new EC2 instance:
   ```bash
   git clone https://your-repo-url.git
   cd LegalAi
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Start the application:
   ```bash
   python app.py
   ```

## 4. Verification

1. Verify S3 access:
   ```bash
   aws s3 ls s3://new-legal-ai-bucket/Sample_TestData/
   ```

2. Verify Lambda access:
   ```bash
   aws lambda invoke --function-name LegalAiSearch --payload '{"prompt":"test"}' output.txt
   ```

3. Access the web interface at `http://your-ec2-ip:5000`

## 5. Troubleshooting

- **S3 Access Issues**: Check IAM permissions and bucket policy
- **Lambda Invocation Errors**: Verify IAM role and Lambda function configuration
- **Application Errors**: Check logs with `tail -f /var/log/cloud-init-output.log`