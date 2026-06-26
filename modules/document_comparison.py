"""
Document Comparison Module — Direct LLM approach
Compares multiple legal documents using Claude directly.
Supports comparison of 2+ documents.
"""

import os
import tempfile
from flask import render_template, request
from werkzeug.utils import secure_filename
from modules.bedrock_client import get_bedrock_client
from modules.document_selector import get_document_selector
from modules.context_assembler import get_context_assembler
from modules.utils import get_s3_document_list, get_s3_document_content, extract_text_from_document, structure_response_text
from config import config


def _build_folder_tree(documents):
    """Build a folder tree structure from flat S3 document list for the template.
    Template expects: tree_node.folders as dict with .items() and tree_node.files as list.
    """
    tree = {'name': 'root', 'files': [], 'folders': {}}

    for doc in documents:
        key = doc['key']
        parts = key.split('/')
        filename = parts[-1]

        # Navigate/create folder structure
        current = tree
        for folder_name in parts[:-1]:
            if folder_name not in current['folders']:
                current['folders'][folder_name] = {'name': folder_name, 'files': [], 'folders': {}}
            current = current['folders'][folder_name]

        # Add file to current folder
        current['files'].append(doc)

    return tree


def document_comparison_route(app):
    @app.route('/document-comparison', methods=['GET', 'POST'])
    def document_comparison():
        comparison_result = None
        error_details = None
        doc1_name = None
        doc2_name = None

        s3_documents = get_s3_document_list(app.logger)
        folder_tree = _build_folder_tree(s3_documents)

        if request.method == 'POST':
            source_type = request.form.get('source_type', 'local')

            try:
                # Get document texts - support multiple documents
                doc_texts = []
                doc_names = []

                if source_type == 's3':
                    # Support multiple S3 document selection
                    doc1_key = request.form.get('s3_doc1')
                    doc2_key = request.form.get('s3_doc2')

                    # Also check for multi-doc selection
                    multi_docs = request.form.getlist('s3_docs')

                    if multi_docs and len(multi_docs) >= 2:
                        # Multi-document comparison
                        for doc_key in multi_docs:
                            text, name = get_s3_document_content(doc_key)
                            doc_texts.append(text)
                            doc_names.append(name)
                    elif doc1_key and doc2_key:
                        # Two-document comparison (existing flow)
                        selector = get_document_selector()
                        doc1_text, doc1_name, doc2_text, doc2_name = selector.get_two_documents(doc1_key, doc2_key)
                        doc_texts = [doc1_text, doc2_text]
                        doc_names = [doc1_name, doc2_name]
                    else:
                        error_details = "Please select at least two documents for comparison"
                        return render_template('document_comparison.html',
                                               comparison_result=comparison_result,
                                               error_details=error_details,
                                               s3_documents=s3_documents,
                                               folder_tree=folder_tree)

                else:
                    # Handle local file uploads
                    uploaded_files = request.files.getlist('documents')
                    if not uploaded_files or len(uploaded_files) < 2:
                        # Fallback to old two-file approach
                        doc1 = request.files.get('document1')
                        doc2 = request.files.get('document2')
                        if not doc1 or not doc2 or doc1.filename == '' or doc2.filename == '':
                            error_details = "Please upload at least two documents for comparison."
                            return render_template('document_comparison.html',
                                                   comparison_result=comparison_result,
                                                   error_details=error_details,
                                                   s3_documents=s3_documents,
                                                   folder_tree=folder_tree)
                        uploaded_files = [doc1, doc2]

                    for uploaded_file in uploaded_files:
                        if uploaded_file.filename == '':
                            continue
                        fname = secure_filename(uploaded_file.filename)
                        fpath = os.path.join(tempfile.gettempdir(), fname)
                        uploaded_file.save(fpath)
                        try:
                            text = extract_text_from_document(fpath)
                            doc_texts.append(text)
                            doc_names.append(fname)
                        finally:
                            if os.path.exists(fpath):
                                try:
                                    os.remove(fpath)
                                except:
                                    pass

                if len(doc_texts) < 2:
                    error_details = "Need at least 2 documents to compare."
                    return render_template('document_comparison.html',
                                           comparison_result=comparison_result,
                                           error_details=error_details,
                                           s3_documents=s3_documents,
                                           folder_tree=folder_tree)

                # Build focus areas
                focus_areas = []
                if request.form.get('focusStructure') == '1':
                    focus_areas.append("document structure")
                if request.form.get('focusClauses') == '1':
                    focus_areas.append("legal clauses")
                if request.form.get('focusLanguage') == '1':
                    focus_areas.append("language and terminology")
                if request.form.get('focusRights') == '1':
                    focus_areas.append("rights and licensing terms")
                if request.form.get('focusPayment') == '1':
                    focus_areas.append("payment and royalty terms")

                # Truncate documents to fit context
                max_chars = config['app']['max_context_chars']
                max_per_doc = max_chars // len(doc_texts)

                truncated_texts = []
                for text in doc_texts:
                    if len(text) > max_per_doc:
                        truncated_texts.append(text[:max_per_doc] + "\n\n[Document truncated]")
                    else:
                        truncated_texts.append(text)

                # Build prompt for multi-document comparison
                focus_text = ", ".join(focus_areas) if focus_areas else "all aspects"

                system_prompt = f"""You are a legal document comparison expert. Compare the documents provided and identify key differences between them.

Focus your comparison on: {focus_text}

Structure your response as follows:
1. **Executive Summary** — High-level overview of major differences across all documents
2. **Document-by-Document Overview** — Brief description of each document's purpose and scope
3. **Key Differences** — Specific clauses, terms, or provisions that differ between documents
4. **Common Elements** — Terms and clauses consistent across all documents
5. **Risk Analysis** — Any potential conflicts or concerns

For each difference, note which documents are affected and the significance (High/Medium/Low).
Use clear formatting with headers and bullet points."""

                # Build user message with all documents
                user_message = "Compare these documents:\n"
                for i, (text, name) in enumerate(zip(truncated_texts, doc_names), 1):
                    user_message += f"\n{'='*60}\nDOCUMENT {i}: \"{name}\"\n{'='*60}\n{text}\n"

                user_message += "\n\nProvide a detailed comparison highlighting the key differences."

                # Invoke Claude
                client = get_bedrock_client()
                result = client.invoke(system_prompt, user_message, max_tokens=4096)

                if result['success']:
                    comparison_result = structure_response_text(result['text'], app.logger)
                    doc1_name = doc_names[0] if len(doc_names) > 0 else None
                    doc2_name = doc_names[1] if len(doc_names) > 1 else None
                else:
                    error_details = f"AI Error: {result.get('error_message', 'Unknown error')}"

            except Exception as e:
                app.logger.error(f"Exception in document comparison: {str(e)}")
                error_details = f"Error: {str(e)}"

        # Categorize documents
        categorized_documents = {}
        for doc in s3_documents:
            category = doc.get('category', 'Other')
            if category not in categorized_documents:
                categorized_documents[category] = []
            categorized_documents[category].append(doc)

        return render_template('document_comparison.html',
                               comparison_result=comparison_result,
                               error_details=error_details,
                               doc1_name=doc1_name,
                               doc2_name=doc2_name,
                               s3_documents=s3_documents,
                               categorized_documents=categorized_documents,
                               folder_tree=folder_tree)
