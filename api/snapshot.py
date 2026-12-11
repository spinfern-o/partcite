import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify
from flask_cors import CORS
from backend.audit.crawl import snapshot

app = Flask(__name__)
CORS(app)

@app.route('/submit', methods=['POST'])
def receive_website():
    data=request.get_json(silent=True) or {}
    website = data.get('website')
    if not website:
        return jsonify({"error": "no website given"}), 400
    return jsonify(snapshot([website]))


