"""
Contract Drafting Module — Direct LLM approach
Generates legal contracts using Claude directly.
"""

import re
import os
from datetime import datetime, timedelta
from flask import render_template, request
from modules.utils import get_s3_document_list, get_s3_document_content
from modules.bedrock_client import get_bedrock_client
from config import config


def contract_drafting_route(app):
    @app.route('/contract-drafting', methods=['GET', 'POST'])
    def contract_drafting():
        draft_result = None
        error_details = None
        reference_doc_name = None

        s3_documents = get_s3_document_list(app.logger)

        if request.method == 'POST':
            try:
                # Get form data
                contract_type = request.form.get('contract_type')
                party_name = request.form.get('party_name')
                jurisdiction = request.form.get('jurisdiction')
                term_length = request.form.get('term_length')
                term_unit = request.form.get('term_unit')
                special_clauses = request.form.get('special_clauses')
                reference_agreement = request.form.get('reference_agreement')

                # Validate required fields
                if not contract_type or not party_name or not jurisdiction:
                    error_details = "Please fill in all required fields."
                    return render_template('contract_drafting.html',
                                           draft_result=draft_result,
                                           error_details=error_details,
                                           s3_documents=s3_documents)

                # Get reference document if provided
                reference_content = None
                reference_structure = {}
                if reference_agreement:
                    try:
                        reference_content, reference_doc_name = get_s3_document_content(reference_agreement)
                        if reference_content:
                            title_match = re.search(r'^(.+?)\n', reference_content)
                            if title_match:
                                reference_structure['title'] = title_match.group(1).strip()
                            section_matches = re.findall(r'(?:\d+\.\s+)?([A-Z][A-Z\s]+)[:\n]', reference_content)
                            if section_matches:
                                reference_structure['sections'] = section_matches[:10]
                            defined_terms = re.findall(r'"([^"]+)"', reference_content)
                            if defined_terms:
                                reference_structure['terms'] = list(set(defined_terms))[:10]
                    except Exception as e:
                        app.logger.warning(f"Error loading reference document: {str(e)}")

                # Determine specific clauses based on contract type
                specific_clauses = ""
                if "Content License" in contract_type:
                    specific_clauses = "Licensed content definition, Rights granted, Territory and exclusivity, Payment terms and royalty structure, Content delivery specifications"
                elif "Media Rights" in contract_type:
                    specific_clauses = "Media rights description, Platforms and channels, Territory and exclusivity, Term and renewal, Payment and reporting"
                elif "Barter Agreement" in contract_type:
                    specific_clauses = "Goods/services exchanged, Valuation, Delivery timeline, Quality standards, Term and termination"
                elif "NDA" in contract_type or "Non-Disclosure" in contract_type:
                    specific_clauses = "Definition of confidential information, Permitted use, Exclusions, Non-disclosure obligations, Return/destruction of info, Term of obligations"

                company_name = config['app']['company_name']
                today = datetime.now().strftime("%d %B %Y")

                # Build system prompt
                system_prompt = """You are an expert legal contract drafter for Bennett, Coleman & Co Limited (BCCL), a leading Indian media company. 
Draft complete, professional legal agreements. Output ONLY the agreement text — no explanations, instructions, or meta-commentary.
Use proper legal language, numbered sections (1, 2, 3) and subsections (1.1, 1.2), and standard contract structure."""

                # Build user message
                user_message = f"""Draft a complete {contract_type} between {company_name} and {party_name}.

Details:
- Date: {today}
- Jurisdiction: {jurisdiction}
- Term: {term_length} {term_unit}
- Special requirements: {special_clauses or 'None'}

Include these sections:
1. Title and introduction
2. Parties information  
3. Recitals/whereas clauses
4. Definitions (Effective Date, Term, Territory, and other relevant terms)
5. Main operative clauses covering: {specific_clauses or 'standard terms for this agreement type'}
6. Standard boilerplate (representations, warranties, indemnification, confidentiality, force majeure, assignment, notices, amendment, severability)
7. Governing law ({jurisdiction}), dispute resolution, entire agreement
8. Signature blocks for both parties"""

                # Add reference document guidance
                if reference_structure:
                    if 'title' in reference_structure:
                        user_message += f"\n\nUse this title format: {reference_structure['title']}"
                    if 'sections' in reference_structure:
                        user_message += f"\n\nInclude sections like: {', '.join(reference_structure['sections'][:5])}"
                    if reference_content:
                        # Include first portion of reference for style guidance
                        ref_excerpt = reference_content[:3000]
                        user_message += f"\n\nFollow the style of this reference document excerpt:\n{ref_excerpt}"

                # Invoke Claude
                client = get_bedrock_client()
                result = client.invoke(system_prompt, user_message, max_tokens=4096)

                if result['success']:
                    combined_text = result['text']
                else:
                    app.logger.error(f"Bedrock error: {result.get('error_message')}")
                    error_details = f"Failed to generate contract: {result.get('error_message')}"

                    # Fallback content
                    first_of_next_month = (datetime.now().replace(day=1) + timedelta(days=32)).replace(day=1)
                    effective_date = first_of_next_month.strftime("%d %B %Y")
                    combined_text = f"""{contract_type.upper()}

This Agreement is made and entered into as of {today}, by and between:

{company_name} (hereinafter referred to as "BCCL")

and

{party_name} (hereinafter referred to as the "Company")

WHEREAS, the parties wish to enter into this {contract_type} under the terms and conditions set forth herein.

1. DEFINITIONS

"Effective Date" means {effective_date}.
"Term" means a period of {term_length} {term_unit} from the Effective Date.
"Territory" means {jurisdiction}.

2. SCOPE OF AGREEMENT

2.1 BCCL and {party_name} agree to the terms and conditions set forth in this Agreement.

3. TERM AND TERMINATION

3.1 This Agreement shall commence on the Effective Date and continue for the Term.

4. GOVERNING LAW

This Agreement shall be governed by the laws of {jurisdiction}.

IN WITNESS WHEREOF, the parties have executed this Agreement as of the date first above written.

For {company_name.split('(')[0].strip()}
Name: ________________________
Title: ________________________
Signature: ____________________

For {party_name}
Name: ________________________
Title: ________________________
Signature: ____________________
"""

                # Format the contract with HTML styling
                draft_result = _format_contract_html(combined_text)

            except Exception as e:
                app.logger.error(f"Exception in contract drafting: {str(e)}")
                error_details = f"Error: {str(e)}"

        # Categorize documents
        categorized_documents = {}
        for doc in s3_documents:
            category = doc.get('category', 'Other')
            if category not in categorized_documents:
                categorized_documents[category] = []
            categorized_documents[category].append(doc)

        return render_template('contract_drafting.html',
                               draft_result=draft_result,
                               error_details=error_details,
                               s3_documents=s3_documents,
                               categorized_documents=categorized_documents,
                               reference_doc_name=reference_doc_name)


def _format_contract_html(text):
    """Format contract text with HTML styling."""
    lines = text.split('\n')
    formatted = []

    formatted.append("""<style>
    .contract-title { text-align: center; margin-bottom: 20px; font-size: 24px; font-weight: bold; }
    .section-heading { margin-top: 20px; margin-bottom: 10px; font-weight: bold; }
    .subsection-heading { margin-top: 15px; margin-bottom: 8px; }
    </style>""")

    title_found = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            formatted.append("<br>")
            continue

        # Title (first non-empty line or all caps)
        if not title_found and stripped:
            if stripped.isupper() or len(formatted) <= 2:
                formatted.append(f"<h1 class='contract-title'>{stripped}</h1>")
                title_found = True
                continue

        # Section headings
        if re.match(r'^[0-9]+\.\s+[A-Z][A-Z\s]+', stripped) or (stripped.isupper() and len(stripped) > 3):
            formatted.append(f"<h3 class='section-heading'>{stripped}</h3>")
        # Subsections
        elif re.match(r'^[0-9]+\.[0-9]+\s+', stripped):
            formatted.append(f"<h4 class='subsection-heading'>{stripped}</h4>")
        else:
            formatted.append(f"<p>{stripped}</p>")

    return "\n".join(formatted)
