# EzCare Simple architecture

## Runtime boundaries

Vite binds to `127.0.0.1:5180` and proxies same-origin requests to FastAPI at `127.0.0.1:8780`. One PowerShell command supervises both services. The browser uses an HTTP-only, same-site session cookie. SQLite stores password hashes, opaque session token hashes, account roles, consents, conversations, reports and structured records. Authorization derives from the active session on each protected operation. Public doctor-role registration has no record grants. The demo doctor's patient access is an explicit grant and depends on the demo patient's active consent.

## Chat and evidence

Input goes through local emergency, identifier and clinical-scope checks. Ordinary questions and the recent eligible turns go into a single LangGraph model node. It can request schema-checked native tools. One bounded tool node dispatches approved operations and returns a compact result status to the model. Before storing the turn, the application validates the response and attaches actual citations or tool cards. It handles disconnection, provider errors and deadlines separately. Clinical-scope questions use local evidence or abstain, and personal treatment requests receive a scope response.

Groq receives general chat text after a user opts in. Stored profile values, medical records, report text and restricted evidence do not go into the provider payload. The browser displays those values from authorized local cards. Private tool outputs are omitted from conversation persistence. Browser history reloads the textual turn and persistent public cards. Pattern checks catch common identifiers and clinical prompts. They are a limited convenience layer. The application is designed for fictional information.

The activated acquired-reference and pharmacology generations open in read-only SQLite mode. For eligible questions the runtime combines FTS and BGE-small dense rankings and uses MiniLM on a bounded prefix. For every displayed excerpt it rechecks the activated index fingerprint, original normalized file and exact source span. Scores rank candidates for educational search. Clinical accuracy and applicability remain unassessed. External model results carry no authority to create citations or execute a care action.

## Discovery and documents

Only explicit public city centres reach the configured Overpass instance. Map queries are bounded, paced and cached. The Geofabrik India snapshot and reviewed regional official projections remain separate sources, with clear labels and attribution. Official entries without coordinates are shown outside the radius-matched map results. This project performs no booking or credential verification.

The report pathway stages a temporary copy inside Simple’s upload directory and runs the retained extraction worker as a separate bounded process. Native rendering and OCR use the local Tesseract installation. Windows OCR can handle images if Tesseract is missing. PDF text extraction, field locations, numeric values, original units and OCR confidences are preserved. Drafts expire. Reviewed reports and originals are stored in the consented account’s SQLite records. Corrections are separate fields and leave the original transcription available for review. A report reopened by the assistant is processed locally under the same account and consent.

## Configuration choices

SQLite retains the user's data on the local workstation and uses the OS filesystem permissions. This build has no production authentication, no booking or clinical release adapters, and no public listener. The simplified cookie authentication is scoped to this independent fictional-data application. The original Core, Gateway and Model project gates remain with those repositories.
