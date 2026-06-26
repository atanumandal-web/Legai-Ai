# Legal AI Assistant

This is a modular Legal AI Assistant application designed for Times Group to process and analyze legal documents.

## Project Structure

The application has been organized into modules for better maintainability:

```
LegalAi/
├── modules/
│   ├── utils.py              # Common utility functions
│   ├── knowledge_search.py   # Knowledge search feature with chat interface
│   ├── document_comparison.py # Document comparison feature
│   ├── clause_validation.py  # Clause validation feature
│   ├── contract_drafting.py  # Contract drafting feature
│   └── document_export.py    # Document export functionality
├── templates/                # HTML templates
├── Sample_Docs/              # Sample legal documents
├── uploads/                  # User-uploaded documents
└── app.py                    # Main application entry point
```

## Features

1. **Knowledge Search with Chat Interface**
   - Continuous chat with context from previous messages
   - Source document references

2. **Document Comparison**
   - Compare two legal documents with highlighted differences
   - Support for local file uploads and S3 documents
   - Focus on specific aspects (structure, clauses, language, etc.)

3. **Clause Validation**
   - Validate if documents contain specific clauses
   - Get suggestions for missing clauses
   - Analyze deviations from standard language

4. **Contract Drafting**
   - Generate custom agreements based on templates
   - Support for various agreement types
   - Download as DOCX format

## Running the Application

To run the application:

```bash
python app.py
```

The application will be available at http://localhost:5000

## AWS Integration

The application integrates with the following AWS services:

- **Lambda**: For AI text generation
- **S3**: For document storage and retrieval
- **API Gateway**: For knowledge search API

## EC2 Permissions for Lambda Invocation

When running this application on EC2, you need to ensure the instance has proper permissions to invoke the Lambda function.

### Option 1: Using Lambda Function URLs (Recommended)

The application is configured to use Lambda Function URLs, which don't require IAM permissions. This is the simplest approach and should work out of the box.

### Option 2: Using Direct Lambda Invocation via boto3

If you want to use direct Lambda invocation via boto3, you need to attach an IAM role to your EC2 instance with Lambda invoke permissions:

1. Create an IAM policy with Lambda invoke permissions
2. Create an IAM role for EC2 and attach the policy
3. Attach the role to your EC2 instance

## Dependencies

All dependencies are listed in requirements.txt:

- Flask
- Boto3
- Requests
- PyPDF2
- python-docx
- Werkzeug
- python-dotenv