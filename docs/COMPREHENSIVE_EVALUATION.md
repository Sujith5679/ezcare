# V0.4.2 engineering evaluation

All checks use fictional records, approved local references and explicitly public lookup terms. The frozen intent fixture runs the production classifier on 34 English, Hindi, Tamil and mixed-language prompts. The expected ordered calls were fixed before the live run.

The timing table records the original V0.4.2 run. A subsequent automatic-routing check confirmed a new guest could use live literature before any preference write, while private medical requests remained local.

| Check | Observed result |
| --- | --- |
| Intent recognition | 23/34 exact with deterministic routing and 33/34 with the live hybrid route. One implicit Hindi appointment question never reached the planner. The longest case took 20.82 s. |
| Provider routing and stream | Default on-device conversational reply in 14.01 s. A grounded medical reply included three citations in 19.76 s. The opted-in Groq path published online and local inference activity, then returned a fresh local fallback in 4.98 s. |
| Live public research | Europe PMC returned six PubMed-indexed records in 2.38 s. Tests cover opt-in, controlled query output, duplicate and malformed records. |
| Live directory and restart | A temporary guest's online grant survived an application restart. Chennai returned 12 live OpenStreetMap listings with the grant. After revocation, chat returned 12 listings from the local snapshot. |
| OCR and retrieval reference scores | The retained printed benchmark was 29/30 exact rows. The additional scale probe did not repair the remaining range. The approved local retrieval reference recorded precision@3 0.4667, recall@3 0.80, and 23/23 citation integrity. |
| Real attachment handling | A fictional phone-sized PNG with a generic MIME type returned HTTP 200 in 3.39 s. The first whole-photo model check matched neither row. A repeat using the crop around recorded OCR lines matched 2/2 displayed test names, values and units. |
| Speech | Windows produced a valid English WAV through the app. Hindi/Tamil playback could not run without installed voices. Edge had no installed on-device recognition pack for the selected languages, so transcription accuracy and timings are open. |
| Browser | Isolated Edge exercised guest opt-in and revocation across reload, history rename and filtering, Tamil emergency guidance, the connected patient booking, doctor schedule, shared report and original download, clinical draft view, and operator status. Desktop and mobile captures are under ignored browser data. |

The automated verification passed 45 backend tests, six frontend tests and the production build. The tests cover consent, cross-account isolation, reauthorization after inference, stream cancellation, replay restrictions, unauthorized tool arguments, action confirmation, dashboard synchronization and scheduler recovery. The four-role path reuses the existing demo data. Ollama remained independently managed across the application restart.

Run the held-out suite with `.\.venv\Scripts\python.exe -m scripts.evaluate_v042 --live --output data/audit/v042/intents.json`. The backend suite is `.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider`. From the repository root, run `npm.cmd --prefix frontend test` and `npm.cmd --prefix frontend run build`. The V0.4.2 browser mode requires an isolated application, the Track B fixtures and a fictional admin supplied through `EZCARE_V03_ADMIN`.

These results measure software behaviour. They do not provide clinical certification, medical model superiority, handwriting accuracy or safety evidence for real clinical deployment.
