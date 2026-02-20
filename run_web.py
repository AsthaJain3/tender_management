"""Run the web application"""

from src.web.app import app

if __name__ == '__main__':
    print("Starting GEM Tender Search Web Interface...")
    print("Open your browser at: http://localhost:5001")
    print("Press Ctrl+C to stop the server")
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5001)

