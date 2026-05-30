# Company Insight Analyzer

A modular FastAPI + Streamlit app for analyzing company websites and extracting a structured company profile.

## Features
- FastAPI REST API
- Streamlit frontend
- `.env` based configuration
- Static scraper with JS fallback
- Optional Groq LLM extraction
- Batch URL support
- JSON output matching the notebook schema

## Quick start

1. Create a virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your values.
4. Run the API:
   ```bash
   uvicorn app.main:app --reload
   ```
5. Run Streamlit:
   ```bash
   streamlit run streamlit_app.py
   ```

## API
### POST `/analyze`
Request:
```json
{
  "urls": ["https://example.com"]
}
```

### GET `/health`
Returns a simple health check.

## Notes
- If `GROQ_API_KEY` is not set, the app still works using heuristic extraction.
- Playwright support is optional. If installed and enabled, it is used for JavaScript-heavy websites.
