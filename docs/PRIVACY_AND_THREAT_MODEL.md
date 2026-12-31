# Privacy and threat model

EzCare V0.5.1 is a loopback research PoC intended for fictional data. The threat model covers browser pages, local users, untrusted uploads, network providers and model-suggested actions. It assumes the workstation and its owner-controlled runtime are trusted. A hostile account on the same workstation or a compromised decoder remains outside the demonstrated containment boundary.

```mermaid
flowchart TD
    U[Browser on loopback] --> A[FastAPI session, role, profile and consent checks]
    A --> S[(SQLite originals, reviewed records and minimal chat state)]
    A --> D[Bounded local PDF and OCR worker]
    D --> S
    A --> O[LangGraph and authorized local tools]
    O --> Q{Request and history eligible for public egress?}
    O --> R[Read-only verified local evidence]
    Q -->|Private, uncertain or local only| P[Minimize identifiers for local inference]
    P --> M[Gateway private route]
    M --> L[Loopback Ollama and MedGemma]
    Q -->|Public and consent current| G[Gateway public route and outbound recheck]
    G --> C[Groq public conversation and tool proposals]
    Q -->|Explicit public lookup| F[Fixed city or normalized public literature topic]
    G --> V[Validated output and metadata-only telemetry]
    M --> V
    V --> O
```

## Data classes and handling

| Surface | Handling |
| --- | --- |
| Chat and historical context | Private or uncertain paragraphs stay local. Shareable history is checked again before use. A historical identifier can block the entire turn from leaving the device. Private prompts persist as neutral workspace acknowledgements where the application retains continuity. |
| Reports, OCR and reviewed findings | Original bytes and literal fields stay available to authorized users. Report explanations receive a bounded selection of fields, with identifiers masked before local inference. Source numbers, units, qualifiers and printed dates are kept when needed. Optical content remains private even when the detector cannot read it. |
| Patient memory and tool results | SQLite owns grants, timestamps and profile references. Read and write services recheck the active session, record permission and consent. Cloud tool results contain bounded public status information. Private chart cards stay in the workspace. |
| Model payloads | The Gateway rejects sensitive public text and checks current outbound authorization before each Groq attempt and after the response. Private requests use loopback Ollama. Caller-authorized tool execution, report access and clinical approvals remain backend operations. |
| Public discovery and literature | Search sends configured public city-centre coordinates and bounded filter enums, or a recognized public literature topic. Device coordinates, arbitrary locality text, report fields and patient identifiers remain in the app. The HTTP directory path checks authorization again immediately before dispatch. |
| Browser and logs | Browser preferences store language locally. Report pages, previews and replies are held in the open view. API responses use no-store, explicit download headers for originals and same-origin resource policy. Gateway diagnostics contain provider, outcome, timing and token counts. Application validation errors omit submitted values. Downloads, clipboard and screen captures are user-controlled copies. |
| Local temp files and backups | The worker receives an allowlisted environment and a private working directory. Its temp directory is cleaned on normal completion and cancellation. Manual backups include SQLite contents and should receive the same workstation and archive protection as the live database. |

Masking does not make a patient-specific record public. The recognizers cover labeled patient names, birth dates, addresses, patient, insurance and report identifiers, Aadhaar and other labeled identity fields, emails, phone numbers, precise coordinates, payment identifiers and common secret forms. They handle full-width digits, common zero-width formatting and selected English, Hindi and Tamil labels. Placeholders represent field categories. There is no separate mapping file. Authorized originals supply the unmasked source when a person needs it.

## Detection technology assessment

| Option | Assessment |
| --- | --- |
| Bounded local recognizers | Chosen for this release. They add no model, service or startup dependency, and support exact local spans and Indian report labels. Synthetic coverage includes multilingual, obfuscated and measurement look-alike cases. Unlabeled names, prose addresses and unfamiliar formats require broader evaluation. |
| Presidio | MIT-licensed and usable offline with installed NLP packages and models. Its default recognizers are English. Hindi and Tamil would need explicit language assets and recognizer tuning. Representative detection accuracy and installed footprint were not measured. [License](https://github.com/data-privacy-stack/presidio/blob/main/LICENSE) · [Supported-language configuration](https://github.com/data-privacy-stack/presidio/blob/main/docs/analyzer/languages.md) · [Installation](https://microsoft.github.io/presidio/installation/) |
| Local named-entity recognition | An offline model could improve unlabelled names and addresses. Funding, license, offline support and accuracy are model-specific. This release introduces no NER weights or inference dependency. |
| QR and barcode content | Recognizers handle labeled decoded text. Upload processing does not act on QR or barcode contents, visit links, or send image pixels to a cloud model. Encoded or visually obscured identifiers remain private and may need human review. |

## Security and residual risk

| Threat | Existing and hardened controls | Residual exposure |
| --- | --- | --- |
| Credential theft, guessing and session reuse | Scrypt password hashes, hashed opaque session tokens, expiration, rotation, login rate limits and revocation. HTTP-only SameSite cookies, loopback and trusted host checks, plus same-origin checks for mutations. Demo credentials use their own database and loopback authorization. | Local HTTP and the absence of role MFA limit the intended trust model. A trusted workstation or browser session can still be compromised. |
| Cross-patient access, stale consent or replay | Object-level checks use owner, caregiver grants or accepted consultation scopes. Profile switches clear incompatible context. Reports authorize original files and corrections separately. Deleted reports clear stored chat references and pending actions, and invalidate old attachment retries. | Browser views already displaying a report remain user-controlled until closed or refreshed. Exports and existing backups preserve their original snapshots. |
| SQL injection, XSS, CSRF and SSRF | Parameterized record SQL, fixed registry actions, React text rendering, and API origin and host restrictions. Public directory egress uses fixed approved HTTPS endpoints, no caller URL and no redirect following. Discovery keeps device coordinates local. | Config and approved public providers remain trusted administrative inputs. No live offensive testing or public exposure assessment was performed. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) |
| Malformed, oversized or interactive documents | Header and type validation, bounded workers, hard resource ceilings, action and attachment rejection, inert static form handling, and narrow cross-reference recovery followed by the same security checks. Originals download as attachments. | Decoder libraries and the OS still share the workstation trust boundary. A resource-limited subprocess provides no OS-level account or network sandbox. [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) |
| Prompt injection, unauthorized actions and fabricated clinical facts | Documents and web text are untrusted. The app checks scope and emergencies before inference, uses typed tool arguments, rejects unauthorized proposals, validates evidence sources and requires server-side clinical approval. Local report explanations use bounded literal data and selected reviewed references. | Heuristic filters miss unfamiliar phrasing. Model assertions, provider changes and representative clinical scenarios require independent review. |
| Compromised local reference files | Inference loads only approved local encoder assets. Configuration and tokenizer hashes are checked against the receipt. Weights use Safetensors, supported BERT architectures, disabled remote code and eager attention. | The owner must authenticate the reference bundle and keep its directory protected. Dependency advisories and trusted workstation exposure still matter. |

## Retention and at-rest protection

Guest files expire after one hour and guest sessions after 12 hours. Unreviewed patient uploads expire after 24 hours. The running scheduler and startup cleanup enforce those windows. Authorized users can delete a report, conversation or personal note. Deletion removes live rows, original attachments and report-derived chat references. It does not remove copies in earlier backups, exports, downloads, retained WAL pages or filesystem recovery media. SQLite secure delete reduces leftover record text in newly rewritten database pages. It provides no forensic-erasure guarantee.

Backups are manual, checksummed and validated before restore. Demo and ordinary backups cannot cross environments. A restore preserves a safety snapshot and invalidates sessions and recovery codes. Restoring an older archive can intentionally bring back data held by that archive. Review the backup date and contents before restoring.

The application uses ordinary SQLite. BitLocker can protect the system volume and separately managed backup media when enabled. Its deployment and recovery keys are owner-managed. SQLCipher adds database-level encryption but would require a reviewed driver, key custody and rotation, recovery testing, and migration of both live and backup data. SQLite SEE is a separately licensed option. This work did not migrate existing databases or verify device encryption. [Microsoft BitLocker guidance](https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker) · [SQLite encryption options](https://learn.microsoft.com/en-us/dotnet/standard/data/sqlite/encryption) · [SQLite SEE](https://www.sqlite.org/com/see.html)

No workflow automatically routes chats, documents or medical records into training or dataset preparation. Track A remains paused. The Gateway integration stays in process and has no record-store access.
