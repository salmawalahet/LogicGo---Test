Create `PS1_HelmetGuard_Colab.ipynb` in Google Colab. Use the checklist in the assignment:
1. Install/import Ultralytics, OpenCV, NumPy, plotting and timing utilities.
2. Load `yolo11n.pt`; test compliant worker, unhelmeted worker, crowded scene, baseball-cap civilian.
3. Extract the top 22% of each class-0 person box.
4. Compare HSV saturation, brightness and edge-density features; record thresholds and examples.
5. Benchmark the named pretrained PPE checkpoint against the heuristic.
6. Record baseball-cap false positives and per-person latency.
7. Export only the selected code and measured parameters into `backend/app/services/detector.py`.

Keep image sources/licensing and observed limitations in the notebook. Do not fabricate benchmark results.
