# Multimodal and voice

## V0.5.1 documents

Default admission limits are 50 pages per PDF, 25 MiB per file and 50 MiB total across up to three attachments. The worker reads pages individually and OCRs scanned pages within a time budget. It shows individual page failures or output caps when part of a long report needs review. Extracted text is bounded to 240,000 characters and the worker response to 8 MiB. Supported plain AcroForm widget values are read as text. PDFs with actions, XFA, embedded files or unsupported annotations must be exported as static documents first. The original bytes and manual corrections are retained by the existing workspace storage.

Chat reports upload and extraction progress by file and page, with cancel and retry controls. **Medical records** offers direct upload and cancellation with page statuses after extraction. Both stop controls signal the backend using the current session and upload identifier. The [refinement report](V051_REFINEMENT_REPORT.md) records the mixed-layout and cancellation checks and the bounds of the OCR evaluation.

## V0.5

For an uncertain scanned table, the worker can try a bounded high-contrast render and recover horizontal rows from word geometry. It selects an entire transcription with more complete literal fields, keeps the alternate for manual review and retains the original upload. Reports offer English, Hindi plus English, and Tamil plus English. The owner-authorized optional Tamil inference pack lives in ignored `data/ocr-tamil`, outside the approved evidence and OCR bundle.

**Dictate** first checks the browser for an installed local recognition pack. On Windows it can fall back to an installed SAPI recognizer for the selected language. The browser requests the microphone after that capability check, records up to 12 seconds for Windows and sends a bounded PCM WAV to the loopback API. The recording is processed in memory. Use **Finish dictation** to transcribe, **Cancel dictation** to discard the attempt, and correct the draft before sending. No recording is sent to an online provider. Playback uses a matching local browser voice or installed Windows voice.

The [final closeout](TRACK_B_FINAL_CLOSEOUT.md) records the actual printed, pen-stroke, voice and accessibility results. Additional operating-system languages depend on locally installed speech assets.

## V0.4.2 record

The app accepts up to three PDF, PNG or JPEG reports totaling 8 MiB. Text PDFs go through direct extraction. Printed scans use isolated Tesseract and optional PaddleOCR. Verified report records retain source lines, numerical fields, units and printed ranges, along with the original and any user-entered corrections.

For an authorized image report, **Compare printed text with the photo** performs a second transcription through the existing local Ollama adapter. It sends a bounded image, cropped around recorded OCR lines where available. The result counts exact matches of the displayed name, value and unit. The handler rechecks authorization and the report after inference. One synthetic phone image went from 0/2 whole-photo matches to 2/2 matches when using the crop. PDF interpretation uses the existing text and OCR paths.

The V0.4.1 frozen printed benchmark scored 29/30 exact rows, including 8/9 on the three-page scan. Four additional renderer scales still lost the same creatinine reference-range glyphs. The pipeline leaves uncertain text for review. Diagnostic images and handwriting require separate evaluation.

| Capability | Implementation | Workstation observation |
| --- | --- | --- |
| Dictation | The mic is available only when the browser exposes local recognition. EzCare checks for an installed pack before requesting the microphone, then inserts an editable transcript. Dictated turns go through local processing. | Headless Edge reported `en-IN` as downloadable and `hi-IN`/`ta-IN` as unavailable. No pack downloaded, and physical microphone accuracy was not measured. [Browser local recognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/available_static) |
| Playback | Prefer a matching browser voice marked local. Fall back to Windows SAPI with an installed matching-language voice. Supports play, pause, resume, stop and speed. | Browser probe reported no local voices. Windows had `en-US` and returned a 128,554-byte WAV for a fictional line. Hindi and Tamil voices were unavailable. [Browser local voices](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService) |
| User interface | Common chat, progress and voice controls are available in English, Hindi and Tamil. | Multilingual intent and emergency cases passed except for one implicit Hindi appointment phrasing in the held-out set. Full translation quality has not been independently evaluated. |
