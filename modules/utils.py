"""
Utility functions for the Legal AI application.
Handles text extraction, S3 access, and response formatting.
"""

import os
import json
import boto3
import tempfile
import logging
import re
from PyPDF2 import PdfReader
from docx import Document

from config import config

logger = logging.getLogger(__name__)

# S3 Configuration
S3_BUCKET_NAME = config['s3']['bucket_name']
S3_PREFIX = config['s3']['prefix']
S3_AWS_ACCESS_KEY_ID = config['s3'].get('aws_access_key_id')
S3_AWS_SECRET_ACCESS_KEY = config['s3'].get('aws_secret_access_key')
S3_REGION = config['s3'].get('region', 'ap-south-1')


def get_s3_resource():
    """Create S3 resource with configured credentials."""
    kwargs = {'region_name': S3_REGION}
    if S3_AWS_ACCESS_KEY_ID and S3_AWS_SECRET_ACCESS_KEY:
        kwargs['aws_access_key_id'] = S3_AWS_ACCESS_KEY_ID
        kwargs['aws_secret_access_key'] = S3_AWS_SECRET_ACCESS_KEY
    return boto3.resource('s3', **kwargs)


def extract_text_from_document(file_path, max_chars=None):
    """Extract text from various document formats.
    
    Args:
        file_path: Path to the document file
        max_chars: If set, stop extracting once this many characters are reached
    """
    file_ext = os.path.splitext(file_path)[1].lower()
    limit = max_chars or 500000  # Default limit - Claude can handle ~600K chars

    try:
        if file_ext == '.txt':
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read(limit)
                if len(text) >= limit:
                    text += "\n\n[Document text truncated at extraction]"
                return text

        elif file_ext == '.pdf':
            return _extract_pdf_text(file_path, limit)

        elif file_ext == '.docx':
            doc = Document(file_path)
            text = ""
            for para in doc.paragraphs:
                text += para.text + "\n"
                if len(text) >= limit:
                    text = text[:limit] + "\n\n[Document text truncated at extraction]"
                    break
            return text

        else:
            raise Exception(f"Unsupported file format: {file_ext}")

    except Exception as e:
        raise Exception(f"Error extracting text from {os.path.basename(file_path)}: {str(e)}")


def _extract_pdf_text(file_path, limit):
    """Extract text from PDF using pymupdf (fitz) with PyPDF2 fallback."""
    try:
        import fitz  # pymupdf
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            page_text = page.get_text()
            if page_text:
                text += page_text + "\n"
            if len(text) >= limit:
                text = text[:limit] + "\n\n[Document text truncated]"
                break
        doc.close()
        return text
    except ImportError:
        pass
    except Exception as e:
        logger.warning(f"pymupdf failed, falling back to PyPDF2: {str(e)}")

    # Fallback to PyPDF2
    text = ""
    with open(file_path, 'rb') as f:
        reader = PdfReader(f)
        for page in reader.pages:
            try:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
            except Exception:
                continue
            if len(text) >= limit:
                text = text[:limit] + "\n\n[Document text truncated]"
                break
    return text


def get_s3_document_list(app_logger=None):
    """Retrieve list of documents from the S3 bucket."""
    try:
        s3 = get_s3_resource()
        bucket = s3.Bucket(S3_BUCKET_NAME)

        documents = []
        for obj in bucket.objects.filter(Prefix=S3_PREFIX):
            if obj.key == S3_PREFIX or obj.key.endswith('/'):
                continue
            filename = os.path.basename(obj.key)
            if filename.startswith('.') or filename.startswith('~$'):
                continue

            _, ext = os.path.splitext(filename)
            ext = ext.lower().replace('.', '')

            if ext in ['pdf', 'docx', 'txt']:
                doc_category = _categorize(filename)
                documents.append({
                    'key': obj.key,
                    'name': filename,
                    'size': obj.size,
                    'modified': obj.last_modified,
                    'type': ext,
                    'category': doc_category
                })

        return sorted(documents, key=lambda x: x['name'].lower())
    except Exception as e:
        if app_logger:
            app_logger.error(f"Error listing S3 documents: {str(e)}")
        else:
            logger.error(f"Error listing S3 documents: {str(e)}")
        return []


def _categorize(filename):
    """Categorize document based on filename keywords."""
    name_lower = filename.lower()
    if "license" in name_lower or "licence" in name_lower:
        return "License Agreement"
    elif "media rights" in name_lower or "rights acq" in name_lower:
        return "Media Rights"
    elif "barter" in name_lower:
        return "Barter Agreement"
    elif "service" in name_lower:
        return "Service Agreement"
    elif "air borne" in name_lower or "airborne" in name_lower:
        return "Airborne Rights"
    elif "movie" in name_lower or "movies" in name_lower:
        return "Movie Acquisition"
    elif "nda" in name_lower or "non-disclosure" in name_lower or "confidential" in name_lower:
        return "NDA"
    elif "sha" in name_lower or "shareholder" in name_lower:
        return "Shareholders Agreement"
    elif "spa" in name_lower:
        return "Share Purchase Agreement"
    elif "ppm" in name_lower or "placement" in name_lower:
        return "Private Placement"
    elif "contribution" in name_lower:
        return "Contribution Agreement"
    else:
        return "Other"


def get_s3_document_content(document_key):
    """Retrieve document content from S3."""
    s3 = get_s3_resource()
    file_name = os.path.basename(document_key)
    temp_path = os.path.join(tempfile.gettempdir(), file_name)

    try:
        s3.Bucket(S3_BUCKET_NAME).download_file(document_key, temp_path)
        text_content = extract_text_from_document(temp_path)
        return text_content, file_name
    except Exception as e:
        raise Exception(f"Error processing S3 document: {str(e)}")
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass


def structure_response_text(text, app_logger=None):
    """Process raw response text to add HTML structure for readability."""
    if not text:
        return "<p>No response received.</p>"

    try:
        # Convert markdown-style formatting to HTML
        # Bold
        text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)

        # Headers
        text = re.sub(r'^### (.+)$', r'<h4>\1</h4>', text, flags=re.MULTILINE)
        text = re.sub(r'^## (.+)$', r'<h3>\1</h3>', text, flags=re.MULTILINE)
        text = re.sub(r'^# (.+)$', r'<h2>\1</h2>', text, flags=re.MULTILINE)

        # Bullet points
        text = re.sub(r'^- (.+)$', r'<li>\1</li>', text, flags=re.MULTILINE)
        text = re.sub(r'(<li>.*</li>\n?)+', r'<ul>\g<0></ul>', text)

        # Numbered lists
        text = re.sub(r'^\d+\. (.+)$', r'<li>\1</li>', text, flags=re.MULTILINE)

        # Paragraphs - wrap remaining text blocks
        paragraphs = text.split('\n\n')
        processed = []
        for para in paragraphs:
            para = para.strip()
            if para and not para.startswith('<'):
                processed.append(f"<p>{para}</p>")
            elif para:
                processed.append(para)

        return "\n".join(processed)

    except Exception as e:
        if app_logger:
            app_logger.error(f"Error formatting response: {str(e)}")
        # Return with minimal formatting
        paragraphs = text.split('\n\n')
        return "\n".join(f"<p>{p.strip()}</p>" for p in paragraphs if p.strip())
