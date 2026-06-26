import re
from io import BytesIO
from flask import send_file, make_response, request
from docx import Document

def document_export_route(app):
    @app.route('/download-docx', methods=['POST'])
    def download_docx():
        """Generate and download contract as DOCX file"""
        try:
            # Get the HTML content from the form
            html_content = request.form.get('contract_html')
            contract_title = request.form.get('contract_title', 'Contract')
            
            # Create a new Document
            doc = Document()
            
            # Add title
            doc.add_heading(contract_title, 0)
            
            # Extract text from HTML and add to document with formatting
            # Remove HTML tags but preserve structure
            html_text = html_content.replace('<br>', '\n')
            html_text = re.sub(r'<h[1-6][^>]*>(.*?)</h[1-6]>', r'\n\1\n', html_text)
            html_text = re.sub(r'<p[^>]*>(.*?)</p>', r'\1\n', html_text)
            html_text = re.sub(r'<div[^>]*>(.*?)</div>', r'\1\n', html_text)
            html_text = re.sub(r'<li[^>]*>(.*?)</li>', r'• \1\n', html_text)
            html_text = re.sub(r'<ul[^>]*>(.*?)</ul>', r'\1\n', html_text)
            html_text = re.sub(r'<style[^>]*>.*?</style>', '', html_text, flags=re.DOTALL)
            html_text = re.sub(r'<[^>]*>', '', html_text)  # Remove any remaining HTML tags
            
            # Split by paragraphs and add to document
            paragraphs = html_text.split('\n')
            for para in paragraphs:
                if para.strip():
                    # Check if this is a heading (all caps or numbered section)
                    if re.match(r'^[0-9]+\.\s+[A-Z][A-Z\s]+', para.strip()) or para.strip().isupper():
                        doc.add_heading(para.strip(), level=1)
                    # Check if this is a subsection
                    elif re.match(r'^[0-9]+\.[0-9]+\s+', para.strip()):
                        doc.add_heading(para.strip(), level=2)
                    # Regular paragraph
                    else:
                        doc.add_paragraph(para.strip())
            
            # Save the document to a BytesIO object
            doc_io = BytesIO()
            doc.save(doc_io)
            doc_io.seek(0)
            
            # Create response with the document
            response = make_response(send_file(
                doc_io,
                mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                as_attachment=True,
                download_name=f"{contract_title.replace(' ', '_')}.docx"
            ))
            
            return response
            
        except Exception as e:
            app.logger.error(f"Error generating DOCX: {str(e)}")
            return {"error": str(e)}, 500