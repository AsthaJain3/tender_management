"""Run the standalone PDF Tender Analyzer UI."""

from src.web.pdf_tester import pdf_tester_app


if __name__ == "__main__":
    print("🚀 Starting PDF Tender Analyzer UI...")
    print("📱 Open your browser at: http://localhost:5002")
    print("Press Ctrl+C to stop the server")
    # IMPORTANT: keep the server stable while running heavy PDF extraction.
    # Flask debug reloader restarts the process, which can look like the app "closed".
    pdf_tester_app.run(debug=False, use_reloader=False, host="0.0.0.0", port=5002)


