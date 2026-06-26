"""
Metadata Index Module
Lightweight document index built from S3 object listings.
"""

import os
import time
import boto3
import logging
from config import config

logger = logging.getLogger(__name__)


class MetadataIndex:
    """Lightweight in-memory index of documents in S3."""

    def __init__(self):
        s3_config = config['s3']
        self.bucket_name = s3_config['bucket_name']
        self.prefix = s3_config['prefix']
        self.aws_access_key_id = s3_config.get('aws_access_key_id')
        self.aws_secret_access_key = s3_config.get('aws_secret_access_key')
        self.region = s3_config.get('region', 'ap-south-1')
        self.cache_ttl = config['app']['metadata_cache_ttl']

        self._cache = []
        self._last_refresh = 0

    def _get_s3_resource(self):
        kwargs = {'region_name': self.region}
        if self.aws_access_key_id and self.aws_secret_access_key:
            kwargs['aws_access_key_id'] = self.aws_access_key_id
            kwargs['aws_secret_access_key'] = self.aws_secret_access_key
        return boto3.resource('s3', **kwargs)

    def refresh(self):
        """List S3 objects and build metadata entries."""
        try:
            s3 = self._get_s3_resource()
            bucket = s3.Bucket(self.bucket_name)

            documents = []
            for obj in bucket.objects.filter(Prefix=self.prefix):
                # Skip folders, hidden files, temp files
                if obj.key == self.prefix or obj.key.endswith('/'):
                    continue
                filename = os.path.basename(obj.key)
                if filename.startswith('.') or filename.startswith('~$'):
                    continue

                # Get extension
                _, ext = os.path.splitext(filename)
                ext = ext.lower().replace('.', '')

                # Only supported types
                if ext not in ('pdf', 'docx', 'txt'):
                    continue

                # Categorize
                category = self._categorize(filename)

                documents.append({
                    'key': obj.key,
                    'filename': filename,
                    'type': ext,
                    'size': obj.size,
                    'modified': obj.last_modified,
                    'category': category
                })

            self._cache = sorted(documents, key=lambda x: x['filename'].lower())
            self._last_refresh = time.time()
            logger.info(f"Metadata index refreshed: {len(self._cache)} documents")

        except Exception as e:
            logger.error(f"Error refreshing metadata index: {str(e)}")

    def _categorize(self, filename):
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

    def get_all(self):
        """Return all documents in the index, refreshing if cache expired."""
        if time.time() - self._last_refresh > self.cache_ttl:
            self.refresh()
        return self._cache

    def search(self, query=None, category=None, filenames=None):
        """
        Search metadata index.

        Args:
            query: Keywords to match against filenames
            category: Filter by document category
            filenames: List of specific filenames to match

        Returns:
            List of matching metadata entries sorted by relevance
        """
        docs = self.get_all()

        # Filter by specific filenames
        if filenames:
            filenames_lower = [f.lower() for f in filenames]
            docs = [d for d in docs if d['filename'].lower() in filenames_lower]
            return docs

        # Filter by category
        if category:
            docs = [d for d in docs if d['category'].lower() == category.lower()]

        # Keyword search against filenames and paths
        if query:
            # Extract meaningful keywords (skip common words)
            stop_words = {'the', 'a', 'an', 'from', 'in', 'of', 'to', 'and', 'or', 'for', 'is',
                         'it', 'this', 'that', 'with', 'on', 'at', 'by', 'my', 'me', 'get',
                         'give', 'pull', 'out', 'find', 'show', 'what', 'how', 'which', 'all',
                         'can', 'do', 'does', 'document', 'documents', 'file', 'files', 'clause',
                         'clauses', 'please', 'i', 'want', 'need', 'about', 'some'}
            keywords = [w.lower() for w in query.split() if w.lower() not in stop_words and len(w) > 1]

            if not keywords:
                return docs

            # Count how many documents each keyword appears in (rarity weighting)
            keyword_doc_count = {}
            for kw in keywords:
                count = sum(1 for d in docs if kw in d['filename'].lower() or kw in d['key'].lower())
                keyword_doc_count[kw] = max(count, 1)

            scored = []
            for doc in docs:
                name_lower = doc['filename'].lower()
                key_lower = doc['key'].lower()
                cat_lower = doc['category'].lower()
                score = 0

                for kw in keywords:
                    # Rarity bonus: keywords matching fewer docs are more distinctive
                    rarity_bonus = max(1.0, 5.0 / keyword_doc_count[kw])

                    # Exact word boundary match in filename (highest signal)
                    name_words = name_lower.replace('-', ' ').replace('_', ' ').replace('.', ' ').split()
                    if kw in name_words:
                        score += 4 * rarity_bonus
                    # Partial/substring match in filename
                    elif kw in name_lower:
                        score += 2 * rarity_bonus
                    # Match in full S3 key path (folder names)
                    elif kw in key_lower:
                        score += 1.5 * rarity_bonus
                    # Match in category
                    elif kw in cat_lower:
                        score += 1

                if score > 0:
                    scored.append((score, doc))

            # Sort by score descending
            scored.sort(key=lambda x: x[0], reverse=True)
            return [doc for _, doc in scored]

        return docs


# Singleton instance
_index = None


def get_metadata_index():
    """Get or create the singleton MetadataIndex instance."""
    global _index
    if _index is None:
        _index = MetadataIndex()
    return _index
