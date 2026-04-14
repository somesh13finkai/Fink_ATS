# Zoho Recruit API Integration - Next Steps

This document outlines the systematic plan for integrating Zoho Recruit's API into the ATS platform.

## 1. Authentication Setup (OAuth 2.0)
Zoho Recruit uses OAuth 2.0. We need to implement the authorization flow to securely obtain and manage access tokens.
- [ ] **Register Application:** Go to the Zoho API Console to create a new client (Server-based application). Obtain the `client_id` and `client_secret`.
- [ ] **Scopes to Request:** Define the minimum required scopes (e.g., `ZohoRecruit.modules.candidates.ALL`, `ZohoRecruit.modules.jobopenings.READ`).
- [ ] **Token Management Module:** Create a module (`providers/zoho_auth.py`) to handle:
  - Generating initial grant tokens.
  - Exchanging grant tokens for access and refresh tokens.
  - Automatically refreshing access tokens before expiration.
- [ ] **Secure Storage:** Store the `client_id`, `client_secret`, and `refresh_token` in `.env`.

## 2. API Client Architecture
Establish a base client to handle communication with Zoho Recruit endpoints.
- [ ] **Base API Wrapper (`providers/zoho_client.py`):**
  - Implement a generic request handler.
  - Add built-in retry logic for rate limits (429 Too Many Requests).
  - Handle standard Zoho API error responses.
- [ ] **Data Mapping:** Define Pydantic models for Zoho Recruit objects (Candidates, Job Openings, Attachments) to ensure standard data structures.

## 3. Core Integration Workflows
### A. Fetching Candidates & Resumes
- [ ] **Get Candidates:** Implement endpoint to pull candidate details `GET /crm/v2/Candidates` (or the equivalent Recruit V2 API endpoint `GET /recruit/v2/Candidates`).
- [ ] **Fetch Attachments:** For each candidate, grab their associated resume attachments.
- [ ] **Download Files:** Add functionality to download the actual resume files to feed into the internal `resume_parser.py`.

### B. Enhancing Candidate Records
- [ ] **Update Candidate Data:** Push parser results or LLM assessment tags back to the Zoho Candidate record (e.g., adding a custom field for "AI Score" or "Skills Matched").
- [ ] **Notes / Attachments:** Push the extracted JSON or summary views back as a Note on the Zoho Candidate record.

## 4. Webhooks & Real-time Sync
- [ ] **Configure Webhooks:** In Zoho Recruit, set up workflow rules to trigger webhook calls to our `api/main.py` when new candidates are created.
- [ ] **Webhook Endpoint:** Build an endpoint in our FastAPI app (e.g., `POST /webhooks/zoho/candidate`) to receive the webhook payload.
- [ ] **Queue Processing:** Process the resume in a background task to prevent blocking the webhook response.

## 5. Security & Rate Limiting Details
- **Domain Configuration:** Ensure the API domain is dynamically set depending on the Zoho account's Data Center (`zohorecruit.com`, `zohorecruit.eu`, `zohorecruit.in`).
- **Rate Limit Tracking:** Zoho Recruit imposes concurrency and daily API limits. Implement a backoff mechanism accordingly.

## Immediate Next Steps:
1. Update `.env.example` with requisite Zoho variables (ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN).
2. Obtain API credentials from the Zoho Console.
3. Discuss exact data flow requirements (e.g., does the ATS pull from Zoho periodically, or does Zoho push via webhooks?).
