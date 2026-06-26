import logging
import os
import secrets
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash

# Import feature modules
from modules.knowledge_agent import knowledge_agent_route
from modules.document_comparison import document_comparison_route
from modules.clause_validation import clause_validation_route
from modules.contract_drafting import contract_drafting_route
from modules.document_export import document_export_route

# Initialize Flask app
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10MB max file size

# Configure session - FIXED secret key so sessions work across gunicorn workers
app.secret_key = 'legalai-bccl-2025-fixed-secret-key-do-not-change'
app.config['SESSION_TYPE'] = 'filesystem'
app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 hours

# Configure logging
logging.basicConfig(level=logging.DEBUG)

# In-memory user store
users = {
    'admin': 'admin123',
    'legaluser': 'securepass'
}

# Auth decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Auth routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        if username in users and users[username] == password:
            session['user'] = username
            session.permanent = True
            return redirect(url_for('index'))
        else:
            flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# Protected dashboard routes
@app.route('/')
@login_required
def index():
    return render_template('dashboard.html', user=session.get('user'))

@app.route('/agreement-categories')
@login_required
def agreement_categories():
    return render_template('agreement_categories.html', user=session.get('user'))

# Register feature module routes
knowledge_agent_route(app)
document_comparison_route(app)
clause_validation_route(app)
contract_drafting_route(app)
document_export_route(app)

# Start app
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
