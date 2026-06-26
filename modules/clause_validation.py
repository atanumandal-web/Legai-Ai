"""
Clause Validation Module — Direct LLM approach
Validates whether a document contains specified clauses.
"""

import os
import tempfile
from flask import render_template, request
from werkzeug.utils import secure_filename
from modules.bedrock_client import get_bedrock_client
from modules.context_assembler import get_context_assembler
from modules.utils import get_s3_document_list, get_s3_document_content, extract_text_from_document, structure_response_text
from config import config


def clause_validation_route(app):
    @app.route('/clause-validation', methods=['GET', 'POST'])
    def clause_validation():
        validation_result = None
        error_details = None
        doc_name = None

        s3_documents = get_s3_document_list(app.logger)

        if request.method == 'POST':
            source_type = request.form.get('source_type', 'local')
            clauses = request.form.get('clauses', '').strip()

            if not clauses:
                error_details = "Please specify clauses to validate."
                return render_template('clause_validation_updated.html',
                                       validation_result=validation_result,
                                       error_details=error_details,
                                       s3_documents=s3_documents,
                                       doc_name=doc_name)

            try:
                # Get document text
                if source_type == 's3':
                    doc_key = request.form.get('s3_doc')
                    if not doc_key:
                        error_details = "Please select an S3 document for validation"
                        return render_template('clause_validation_updated.html',
                                               validation_result=validation_result,
                                               error_details=error_details,
                                               s3_documents=s3_documents)

                    doc_text, doc_name = get_s3_document_content(doc_key)

                else:
                    document = request.files.get('document')
                    if not document:
                        error_details = "Please upload a document for validation."
                        return render_template('clause_validation_updated.html',
                                               validation_result=validation_result,
                                               error_details=error_details,
                                               s3_documents=s3_documents)

                    doc_name = secure_filename(document.filename)
                    doc_path = os.path.join(tempfile.gettempdir(), doc_name)
                    document.save(doc_path)

                    try:
                        doc_text = extract_text_from_document(doc_path)
                    finally:
                        if os.path.exists(doc_path):
                            try:
                                os.remove(doc_path)
                            except:
                                pass

                # Truncate if too large
                max_chars = config['app']['max_context_chars']
                if len(doc_text) > max_chars:
                    doc_text = doc_text[:max_chars] + "\n\n[Document truncated due to size limits]"

                # Build prompt and invoke Claude
                assembler = get_context_assembler()
                system_prompt, user_message = assembler.build_clause_validation_prompt(
                    doc_text, doc_name, clauses
                )

                client = get_bedrock_client()
                result = client.invoke(system_prompt, user_message)

                if result['success']:
                    validation_result = structure_response_text(result['text'], app.logger)
                else:
                    error_details = f"AI Error: {result.get('error_message', 'Unknown error')}"

            except Exception as e:
                app.logger.error(f"Exception in clause validation: {str(e)}")
                error_details = f"Error: {str(e)}"

        # Categorize documents
        categorized_documents = {}
        for doc in s3_documents:
            category = doc.get('category', 'Other')
            if category not in categorized_documents:
                categorized_documents[category] = []
            categorized_documents[category].append(doc)

        return render_template('clause_validation_updated.html',
                               validation_result=validation_result,
                               error_details=error_details,
                               s3_documents=s3_documents,
                               categorized_documents=categorized_documents,
                               doc_name=doc_name)
