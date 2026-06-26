"""
Knowledge Agent Module — Unified Direct LLM approach
Features:
- Knowledge search across S3 documents
- Conversational follow-ups with context
- Chat history persisted in session
- Document upload (PDF, DOCX, XLSX) for interactive Q&A
"""

import io
import os
import uuid
import threading
import tempfile
from datetime import datetime
from flask import render_template, request, session, abort, send_file, jsonify, redirect
from werkzeug.utils import secure_filename
from modules.bedrock_client import get_bedrock_client
from modules.document_selector import get_document_selector
from modules.metadata_index import get_metadata_index
from modules.utils import get_s3_resource, S3_BUCKET_NAME, structure_response_text, extract_text_from_document


SYSTEM_PROMPT = """You are a Legal AI Knowledge Agent for Bennett, Coleman & Co Limited (BCCL), a leading Indian media company. You are an expert in legal document analysis.

You have access to the company's legal document repository. Based on the documents provided as context, you can:
1. **Search & Answer** — Find specific information across documents and answer questions with citations
2. **Summarize** — Provide concise summaries of documents highlighting key terms, obligations, rights, and conditions
3. **Synopsis** — Extract structured key information (parties, dates, obligations, payment terms, termination, governing law)
4. **Analyze** — Provide legal analysis, identify risks, compare terms, or explain complex clauses

Rules:
- Answer based ONLY on the provided document content
- If the information is not in the documents, say so clearly
- Always cite the specific document name and section/clause number when referencing information
- Use clear, professional language appropriate for legal contexts
- Format responses with headers, bullet points, and numbered lists for readability
- When asked follow-up questions, use the conversation history for context
- When summarizing, cover: type of agreement, parties, key terms, obligations, financial terms, duration, and notable clauses

If the user asks about a specific document, focus your response on that document.
If the user asks a general question, search across all available documents for relevant information.
If the user uploaded a document, focus on that uploaded document unless they ask about something else."""


# In-memory progress tracking
_progress_store = {}

ALLOWED_EXTENSIONS = {'pdf', 'docx', 'doc', 'txt', 'xlsx', 'xls'}


def _allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _extract_xlsx_text(file_path):
    """Extract text from Excel files."""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, data_only=True)
        text = ""
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            text += f"\n--- Sheet: {sheet_name} ---\n"
            for row in ws.iter_rows(values_only=True):
                row_text = " | ".join(str(cell) if cell is not None else "" for cell in row)
                if row_text.strip() and row_text.strip() != "|":
                    text += row_text + "\n"
        return text
    except ImportError:
        raise Exception("openpyxl is required for Excel file support")


def knowledge_agent_route(app):

    @app.route('/knowledge-agent', methods=['GET', 'POST'])
    def knowledge_agent():
        chat_history = session.get('chat_history', [])
        error_details = None
        documents_used = []

        # Get categories for filter dropdown
        index = get_metadata_index()
        all_docs = index.get_all()
        categories = sorted(set(d['category'] for d in all_docs))

        # Get uploaded documents from session
        uploaded_docs = session.get('uploaded_docs', [])

        if request.method == 'POST':
            # Handle clear history
            if 'clear_history' in request.form:
                chat_history = []
                session['chat_history'] = chat_history
                session.pop('uploaded_docs', None)
                session.pop('uploaded_doc_texts', None)
                return render_template('knowledge_agent.html',
                                       chat_history=chat_history,
                                       error_details=None,
                                       categories=categories,
                                       documents_used=[],
                                       uploaded_docs=[])

            # Handle file upload
            if 'upload_doc' in request.files:
                file = request.files['upload_doc']
                if file and file.filename and _allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    file_path = os.path.join(tempfile.gettempdir(), filename)
                    file.save(file_path)

                    try:
                        # Extract text based on file type
                        ext = filename.rsplit('.', 1)[1].lower()
                        if ext in ('xlsx', 'xls'):
                            doc_text = _extract_xlsx_text(file_path)
                        else:
                            doc_text = extract_text_from_document(file_path)

                        # Store in session
                        uploaded_docs = session.get('uploaded_docs', [])
                        uploaded_doc_texts = session.get('uploaded_doc_texts', {})

                        uploaded_docs.append({
                            'filename': filename,
                            'size': os.path.getsize(file_path),
                            'uploaded_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        })
                        uploaded_doc_texts[filename] = doc_text[:550000]  # Cap at context limit

                        session['uploaded_docs'] = uploaded_docs
                        session['uploaded_doc_texts'] = uploaded_doc_texts

                        # Add system message to chat
                        chat_history.append({
                            'question': f'[Uploaded: {filename}]',
                            'answer': f'Document "{filename}" uploaded successfully ({len(doc_text):,} characters extracted). You can now ask questions about this document.',
                            'formatted_answer': f'<p>✅ Document <strong>{filename}</strong> uploaded successfully ({len(doc_text):,} characters extracted). You can now ask questions about this document.</p>',
                            'documents_used': [filename],
                            'is_system': True,
                            'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        })
                        session['chat_history'] = chat_history

                    except Exception as e:
                        error_details = f"Error processing uploaded file: {str(e)}"
                    finally:
                        if os.path.exists(file_path):
                            os.remove(file_path)

                    return render_template('knowledge_agent.html',
                                           chat_history=chat_history,
                                           error_details=error_details,
                                           categories=categories,
                                           documents_used=[],
                                           uploaded_docs=session.get('uploaded_docs', []))

            # Handle chat prompt (synchronous for reliability)
            user_prompt = request.form.get('prompt', '').strip()
            if not user_prompt:
                return render_template('knowledge_agent.html',
                                       chat_history=chat_history,
                                       error_details="Please enter a question or request.",
                                       categories=categories,
                                       documents_used=[],
                                       uploaded_docs=uploaded_docs)

            # Optional filters
            category_filter = request.form.get('category_filter', '').strip() or None
            doc_filter = request.form.get('doc_filter', '').strip() or None

            try:
                # Determine document context
                doc_context = ""
                documents_used = []

                # First check uploaded documents
                uploaded_doc_texts = session.get('uploaded_doc_texts', {})
                if uploaded_doc_texts:
                    for fname, ftext in uploaded_doc_texts.items():
                        doc_context += f"\n\n{'='*60}\nUPLOADED DOCUMENT: {fname}\n{'='*60}\n{ftext}"
                        documents_used.append(fname)

                # Also get S3 documents if query seems to need them
                # Skip S3 search if user has uploaded docs and query seems about them
                needs_s3 = True
                if uploaded_doc_texts:
                    upload_keywords = [f.lower().split('.')[0] for f in uploaded_doc_texts.keys()]
                    if any(kw in user_prompt.lower() for kw in upload_keywords) or \
                       any(word in user_prompt.lower() for word in ['uploaded', 'this document', 'this file', 'above document']):
                        needs_s3 = False

                if needs_s3:
                    selector = get_document_selector()
                    search_query = (doc_filter + " " + user_prompt) if doc_filter else user_prompt

                    # Fewer S3 docs if we already have uploaded docs
                    max_s3_docs = 1 if uploaded_doc_texts else 3

                    # Detect specific document query
                    specific_doc_keywords = ['from the', 'from this', 'in the', 'of the', 'this document', 'that document']
                    if any(kw in user_prompt.lower() for kw in specific_doc_keywords) or doc_filter:
                        max_s3_docs = 1

                    s3_documents = selector.select_for_query(
                        query=search_query,
                        category=category_filter,
                        max_docs=max_s3_docs
                    )

                    for doc in s3_documents:
                        doc_context += f"\n\n{'='*60}\nDOCUMENT: {doc['filename']}\n{'='*60}\n{doc['text']}"
                        documents_used.append(doc['filename'])

                if not doc_context:
                    # Fallback - get any docs
                    selector = get_document_selector()
                    s3_documents = selector.select_for_query(query=user_prompt, max_docs=2)
                    for doc in s3_documents:
                        doc_context += f"\n\n{'='*60}\nDOCUMENT: {doc['filename']}\n{'='*60}\n{doc['text']}"
                        documents_used.append(doc['filename'])

                # Build conversation context from history (last 3 exchanges for follow-ups)
                history_context = ""
                recent_history = [h for h in chat_history[-3:] if not h.get('is_system') and not h.get('error')]
                if recent_history:
                    history_context = "\n\nPrevious conversation (for follow-up context):\n"
                    for msg in recent_history:
                        history_context += f"User: {msg['question']}\n"
                        # Include more of the answer for better follow-up context
                        history_context += f"Assistant: {msg['answer'][:1000]}\n\n"

                # Build user message
                user_message = f"""Documents available:{doc_context}
{history_context}
Current user request: {user_prompt}"""

                # Invoke Claude
                client = get_bedrock_client()
                result = client.invoke(SYSTEM_PROMPT, user_message, max_tokens=4096)

                if result['success']:
                    raw_text = result['text']
                    formatted = structure_response_text(raw_text, app.logger)

                    chat_history.append({
                        'question': user_prompt,
                        'answer': raw_text,
                        'formatted_answer': formatted,
                        'documents_used': documents_used,
                        'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
                else:
                    error_msg = f"AI Error: {result.get('error_message', 'Unknown error')}"
                    chat_history.append({
                        'question': user_prompt,
                        'answer': error_msg,
                        'formatted_answer': f"<p class='text-danger'>{error_msg}</p>",
                        'documents_used': [],
                        'error': True,
                        'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
                    error_details = error_msg

                session['chat_history'] = chat_history

            except Exception as e:
                app.logger.error(f"Exception in knowledge agent: {str(e)}")
                error_msg = f"Error: {str(e)}"
                chat_history.append({
                    'question': user_prompt,
                    'answer': error_msg,
                    'formatted_answer': f"<p class='text-danger'>{error_msg}</p>",
                    'documents_used': [],
                    'error': True,
                    'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
                session['chat_history'] = chat_history
                error_details = error_msg

        return render_template('knowledge_agent.html',
                               chat_history=chat_history,
                               error_details=error_details,
                               categories=categories,
                               documents_used=documents_used,
                               uploaded_docs=session.get('uploaded_docs', []))

    # Backward compatibility
    @app.route('/knowledge-search', methods=['GET', 'POST'])
    def knowledge_search_redirect():
        return redirect('/knowledge-agent')

    @app.route('/view-document')
    def view_document():
        source_uri = request.args.get('uri')
        if not source_uri:
            abort(400, "Missing document URI")

        if source_uri.startswith('s3://'):
            parts = source_uri.replace('s3://', '').split('/', 1)
            key = parts[1] if len(parts) == 2 else source_uri
        else:
            key = source_uri

        s3 = get_s3_resource()
        try:
            file_obj = io.BytesIO()
            s3.Bucket(S3_BUCKET_NAME).download_fileobj(key, file_obj)
            file_obj.seek(0)

            file_name = os.path.basename(key)
            mimetype = 'application/pdf'
            if file_name.lower().endswith('.docx'):
                mimetype = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            elif file_name.lower().endswith('.txt'):
                mimetype = 'text/plain'

            return send_file(file_obj, download_name=file_name, as_attachment=False, mimetype=mimetype)
        except Exception as e:
            app.logger.error(f"Error downloading document {key}: {str(e)}")
            abort(404, "Document not found or access denied")
