# V0.4.2 multimodal and voice

The app accepts up to three PDF, PNG or JPEG reports totaling 8 MiB. Text PDFs go through direct extraction. Printed scans use isolated Tesseract and optional PaddleOCR. Verified report records retain source lines, numerical fields, units and printed ranges, along with the original and any user-entered corrections.

For an authorized image report, **Compare printed text with the photo** performs a second transcription through the existing local Ollama adapter. It sends a bounded image, cropped around recorded OCR lines where available. The result counts exact matches of the displayed name, value and unit. The handler rechecks authorization and the report after inference. One synthetic phone image went from 0/2 whole-photo matches to 2/2 matches when using the crop. PDF interpretation uses the existing text and OCR paths.

The V0.4.1 frozen printed benchmark scored 29/30 exact rows, including 8/9 on the three-page scan. Four additional renderer scales still lost the same creatinine reference-range glyphs. The pipeline leaves uncertain text for review. Diagnostic images and handwriting require separate evaluation.

| Capability | Implementation | Workstation observation |
| --- | --- | --- |
| Dictation | The mic is available only when the browser exposes local recognition. EzCare checks for an installed pack before requesting the microphone, then inserts an editable transcript. Dictated turns go through local processing. | Headless Edge reported `en-IN` as downloadable and `hi-IN`/`ta-IN` as unavailable. No pack downloaded, and physical microphone accuracy was not measured. [Browser local recognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/available_static) |
| Playback | Prefer a matching browser voice marked local. Fall back to Windows SAPI with an installed matching-language voice. Supports play, pause, resume, stop and speed. | Browser probe reported no local voices. Windows had `en-US` and returned a 128,554-byte WAV for a fictional line. Hindi and Tamil voices were unavailable. [Browser local voices](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService) |
| User interface | Common chat, progress and voice controls are available in English, Hindi and Tamil. | Multilingual intent and emergency cases passed except for one implicit Hindi appointment phrasing in the held-out set. Full translation quality has not been independently evaluated. |
