"""
Document Selector Module
Selects and retrieves documents for context assembly within token limits.
"""

import logging
from modules.metadata_index import get_metadata_index
from modules.utils import get_s3_document_content
from config import config

logger = logging.getLogger(__name__)


class DocumentSelector:
    """Selects relevant documents and retrieves their text within context limits."""

    def __init__(self):
        self.max_context_chars = config['app']['max_context_chars']

    def select_for_query(self, query, category=None, filenames=None, max_docs=5):
        """
        Select relevant documents for a knowledge search query.

        Args:
            query: User's search query
            category: Optional category filter
            filenames: Optional list of specific filenames
            max_docs: Maximum number of documents to include

        Returns:
            List of {"filename": str, "text": str, "truncated": bool}
        """
        index = get_metadata_index()

        # Get matching documents from metadata
        matches = index.search(query=query, category=category, filenames=filenames)

        if not matches:
            # If no keyword matches, return top documents by recency
            all_docs = index.get_all()
            matches = sorted(all_docs, key=lambda x: x.get('modified', ''), reverse=True)[:max_docs]

        # Limit candidates
        candidates = matches[:max_docs * 2]  # Get extra in case some fail to load

        # Retrieve text and enforce context limit
        selected = []
        total_chars = 0

        for doc_meta in candidates:
            if len(selected) >= max_docs:
                break

            try:
                text, filename = get_s3_document_content(doc_meta['key'])

                # Check if adding this document would exceed limit
                if total_chars + len(text) > self.max_context_chars:
                    # Truncate to fit remaining space
                    remaining = self.max_context_chars - total_chars
                    if remaining > 1000:  # Only include if we can fit at least 1000 chars
                        truncated_text = text[:remaining] + "\n\n[Document truncated due to size limits]"
                        selected.append({
                            'filename': filename,
                            'text': truncated_text,
                            'truncated': True
                        })
                        total_chars += len(truncated_text)
                    break
                else:
                    selected.append({
                        'filename': filename,
                        'text': text,
                        'truncated': False
                    })
                    total_chars += len(text)

            except Exception as e:
                logger.warning(f"Failed to load document {doc_meta['filename']}: {str(e)}")
                continue

        logger.info(f"Selected {len(selected)} documents ({total_chars} chars) for query: {query[:50]}")
        return selected

    def get_single_document(self, doc_key):
        """
        Retrieve a single document's full text.

        Args:
            doc_key: S3 key of the document

        Returns:
            tuple: (text, filename, truncated)
        """
        text, filename = get_s3_document_content(doc_key)

        if len(text) > self.max_context_chars:
            truncated_text = text[:self.max_context_chars] + "\n\n[Document truncated due to size limits]"
            return truncated_text, filename, True

        return text, filename, False

    def get_two_documents(self, doc1_key, doc2_key):
        """
        Retrieve two documents for comparison, proportionally truncating if needed.

        Args:
            doc1_key: S3 key of first document
            doc2_key: S3 key of second document

        Returns:
            tuple: (doc1_text, doc1_name, doc2_text, doc2_name)
        """
        text1, name1 = get_s3_document_content(doc1_key)
        text2, name2 = get_s3_document_content(doc2_key)

        combined = len(text1) + len(text2)

        if combined > self.max_context_chars:
            # Proportional truncation — each gets at least 20% of space
            available = self.max_context_chars
            min_per_doc = int(available * 0.2)

            if len(text1) <= min_per_doc:
                # Doc1 is small, give rest to doc2
                text2 = text2[:available - len(text1)] + "\n\n[Document truncated]"
            elif len(text2) <= min_per_doc:
                # Doc2 is small, give rest to doc1
                text1 = text1[:available - len(text2)] + "\n\n[Document truncated]"
            else:
                # Proportional split
                ratio1 = len(text1) / combined
                ratio2 = len(text2) / combined
                alloc1 = max(min_per_doc, int(available * ratio1))
                alloc2 = max(min_per_doc, int(available * ratio2))

                # Normalize if over budget
                if alloc1 + alloc2 > available:
                    excess = (alloc1 + alloc2) - available
                    alloc1 -= int(excess * ratio1)
                    alloc2 -= int(excess * ratio2)

                text1 = text1[:alloc1] + "\n\n[Document truncated]"
                text2 = text2[:alloc2] + "\n\n[Document truncated]"

        return text1, name1, text2, name2


# Singleton
_selector = None


def get_document_selector():
    """Get or create the singleton DocumentSelector instance."""
    global _selector
    if _selector is None:
        _selector = DocumentSelector()
    return _selector
