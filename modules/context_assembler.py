"""
Context Assembler Module
Constructs prompts for different feature modules.
"""


class ContextAssembler:
    """Builds system prompts and user messages for each feature."""

    def build_knowledge_search_prompt(self, documents, query, chat_history=None):
        """
        Build prompt for knowledge search with document context.

        Args:
            documents: List of {"filename": str, "text": str}
            query: User's question
            chat_history: List of {"question": str, "answer": str} (last 3)

        Returns:
            tuple: (system_prompt, user_message)
        """
        system_prompt = """You are a legal AI assistant for Bennett, Coleman & Co Limited (BCCL). 
Answer questions based on the provided legal documents. Be accurate, thorough, and cite specific documents and sections when possible.

Rules:
- Only answer based on the provided document content
- If the answer is not in the documents, say so clearly
- Cite document names when referencing specific information
- Use clear, professional language appropriate for legal contexts
- Format responses with numbered points when listing multiple items"""

        # Build document context
        doc_context = ""
        for i, doc in enumerate(documents, 1):
            doc_context += f"\n\n--- Document {i}: {doc['filename']} ---\n{doc['text']}"

        # Build chat history context
        history_context = ""
        if chat_history:
            history_context = "\n\nPrevious conversation:\n"
            for msg in chat_history[-3:]:
                history_context += f"User: {msg['question']}\n"
                history_context += f"Assistant: {msg['answer'][:500]}...\n\n"

        user_message = f"""Documents provided as context:{doc_context}
{history_context}
Question: {query}"""

        return system_prompt, user_message

    def build_summary_prompt(self, document_text, document_name):
        """
        Build prompt for document summarization.

        Returns:
            tuple: (system_prompt, user_message)
        """
        system_prompt = """You are a legal document analyst. Provide a concise but comprehensive summary of the legal document provided. 

Your summary should cover:
1. Type of agreement and its purpose
2. Parties involved
3. Key terms and definitions
4. Main obligations of each party
5. Financial terms (payment, consideration, royalties)
6. Duration and termination conditions
7. Key rights granted or restricted
8. Notable or unusual clauses
9. Governing law and dispute resolution

Keep the summary clear and well-structured. Use bullet points for readability."""

        user_message = f"""Please summarize the following legal document:

Document: {document_name}

Full text:
{document_text}"""

        return system_prompt, user_message

    def build_synopsis_prompt(self, document_text, document_name):
        """
        Build prompt for structured synopsis extraction.

        Returns:
            tuple: (system_prompt, user_message)
        """
        system_prompt = """You are a legal document analyst. Extract a structured synopsis from the legal document provided.

Return the synopsis in the following format:

**Document Type:** [type of agreement]
**Date:** [execution/effective date if found]
**Parties:**
- Party 1: [name and description]
- Party 2: [name and description]

**Term/Duration:** [duration details]
**Territory/Jurisdiction:** [geographic scope]

**Key Obligations:**
- [Party 1 obligations]
- [Party 2 obligations]

**Financial Terms:**
- [payment/consideration details]

**Termination Conditions:**
- [how the agreement can be terminated]

**Governing Law:** [applicable law]
**Dispute Resolution:** [mechanism]

**Key Clauses:**
- [list notable clauses]

If any field cannot be determined from the document, mark it as "Not specified"."""

        user_message = f"""Extract a structured synopsis from this document:

Document: {document_name}

Full text:
{document_text}"""

        return system_prompt, user_message

    def build_comparison_prompt(self, doc1_text, doc1_name, doc2_text, doc2_name, focus_areas=None):
        """
        Build prompt for document comparison.

        Args:
            focus_areas: List of areas to focus on (e.g., ["structure", "clauses", "payment terms"])

        Returns:
            tuple: (system_prompt, user_message)
        """
        focus_text = ", ".join(focus_areas) if focus_areas else "all aspects"

        system_prompt = f"""You are a legal document comparison expert. Compare the two documents provided and identify key differences.

Focus your comparison on: {focus_text}

Structure your response as follows:
1. **Executive Summary** — High-level overview of major differences
2. **Structural Differences** — Changes in document organization and sections
3. **Content Differences** — Specific clauses, terms, or provisions that differ
4. **Added Content** — Content present in Document 2 but not Document 1
5. **Removed Content** — Content present in Document 1 but not Document 2
6. **Modified Content** — Content that exists in both but has been changed

For each difference, note the significance (High/Medium/Low) and potential legal implications.
Use clear formatting with headers and bullet points."""

        user_message = f"""Compare these two documents:

=== DOCUMENT 1: "{doc1_name}" ===
{doc1_text}

=== DOCUMENT 2: "{doc2_name}" ===
{doc2_text}

Provide a detailed comparison highlighting the key differences."""

        return system_prompt, user_message

    def build_clause_validation_prompt(self, document_text, document_name, clauses):
        """
        Build prompt for clause validation.

        Args:
            clauses: Comma-separated string or list of clauses to validate

        Returns:
            tuple: (system_prompt, user_message)
        """
        system_prompt = """You are a legal compliance analyst. Validate whether the provided document contains the specified clauses.

For each clause, provide:
1. **Status:** Present / Missing / Deviates from Standard
2. **Extracted Text:** (if present) The relevant text from the document
3. **Analysis:** Brief assessment of the clause's adequacy
4. **Recommendation:** (if missing or deviating) Suggested standard language

At the end, provide an overall compliance assessment rating the document's completeness."""

        user_message = f"""Validate whether this document contains the following clauses: {clauses}

Document: {document_name}

Full text:
{document_text}"""

        return system_prompt, user_message


# Singleton
_assembler = None


def get_context_assembler():
    """Get or create the singleton ContextAssembler instance."""
    global _assembler
    if _assembler is None:
        _assembler = ContextAssembler()
    return _assembler
