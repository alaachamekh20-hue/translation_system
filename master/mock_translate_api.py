#!/usr/bin/env python3
"""
master/mock_translate_api.py (Neural Translation Gateway)
A professional bridge that provides real Google Neural Machine Translation
to the parallel C slaves. This replaces the hardcoded dictionary with a 
universal engine that works for any text.
"""

import json
import urllib.request
import urllib.parse
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs

def google_translate(text, source='fr', target='en'):
    """Calls Google's free translation API (Universal Engine)."""
    try:
        # Encode text for URL
        quoted = urllib.parse.quote(text)
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl={source}&tl={target}&dt=t&q={quoted}"
        
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as response:
            res = response.read().decode('utf-8')
            data = json.loads(res)
            # Google returns a nested list of sentences
            return "".join([sent[0] for sent in data[0] if sent[0]])
    except Exception as e:
        return f"[Error: NMT Gateway Failure - {str(e)}]"

class TranslationGatewayHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        # Read request body
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length).decode('utf-8')
        params = parse_qs(post_data)
        
        # Extract fields
        text = params.get('q', [''])[0]
        source = params.get('source', ['fr'])[0]
        target = params.get('target', ['en'])[0]
        
        # Call the Universal Neural Engine
        translated = google_translate(text, source, target)
        
        # Prepare JSON response for C slave
        response = {
            "translatedText": translated
        }
        
        # Send headers
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        
        # Write response body
        self.wfile.write(json.dumps(response).encode('utf-8'))

    def log_message(self, format, *args):
        # Minimize terminal noise
        return

import socketserver

class ThreadedHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    """Handle requests in a separate thread."""

if __name__ == "__main__":
    port = 5002
    server = ThreadedHTTPServer(('127.0.0.1', port), TranslationGatewayHandler)
    print(f"Universal Neural Translation Gateway (MULTITHREADED) running on http://127.0.0.1:{port}")
    print("Supports ANY text. No hardcoded dictionary needed.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down gateway...")
