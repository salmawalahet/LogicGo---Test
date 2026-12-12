import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO


class HelmetDetector:
    """Two-stage person and helmet detection."""

    def __init__(self, model_path: str = "yolo11n.pt"):
        if not Path(model_path).exists():
            raise FileNotFoundError(f"Model not found: {model_path}")

        self.model = YOLO(model_path)
        self.ppe_model = None
        self.helmet_model = None

        print("HelmetGuard: YOLO11n loaded successfully.")

    def load_helmet_model(self, model_path: str) -> None:
        """Load the dedicated helmet classifier once."""

        if not Path(model_path).is_file():
            raise FileNotFoundError(f"Helmet model not found: {model_path}")

        if self.helmet_model is None:
            self.helmet_model = YOLO(model_path)
            print("HelmetGuard: Dedicated helmet model loaded.")
            print("Helmet classes:", self.helmet_model.names)

    def predict_helmet(
        self,
        head_crop: np.ndarray,
        conf_threshold: float = 0.50
    ) -> list[dict[str, Any]]:
        """Predict helmet status using the dedicated model."""

        if self.helmet_model is None:
            raise RuntimeError("Dedicated helmet model is not loaded.")

        if head_crop is None or head_crop.size == 0:
            return []

        results = self.helmet_model.predict(
            source=head_crop,
            conf=conf_threshold,
            verbose=False
        )

        predictions = []

        for box in results[0].boxes:
            class_id = int(box.cls[0])
            predictions.append({
                "class_id": class_id,
                "class_name": self.helmet_model.names[class_id],
                "confidence": round(float(box.conf[0]), 4),
                "bbox": [round(float(v), 2) for v in box.xyxy[0].tolist()]
            })

        return predictions

    def detect_people(
        self,
        image: np.ndarray,
        conf_threshold: float = 0.25
    ) -> list[dict[str, Any]]:
        """Detect people and extract exactly the top 22%."""

        if image is None or not isinstance(image, np.ndarray) or image.size == 0:
            raise ValueError("Invalid or empty image.")

        results = self.model.predict(
            source=image,
            classes=[0],
            conf=conf_threshold,
            verbose=False
        )

        detections = []
        image_height, image_width = image.shape[:2]

        for index, box in enumerate(results[0].boxes):
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())

            x1 = max(0, min(x1, image_width))
            x2 = max(0, min(x2, image_width))
            y1 = max(0, min(y1, image_height))
            y2 = max(0, min(y2, image_height))

            width = x2 - x1
            height = y2 - y1

            if width <= 0 or height <= 0:
                continue

            head_height = max(1, int(height * 0.22))
            head_crop = image[y1:y1 + head_height, x1:x2].copy()

            if head_crop.size == 0:
                continue

            detections.append({
                "person_id": index + 1,
                "bbox": [x1, y1, x2, y2],
                "confidence": float(box.conf[0]),
                "head_crop": head_crop,
                "head_width": head_crop.shape[1],
                "head_height": head_crop.shape[0],
                "status": "PENDING"
            })

        return detections

    def extract_head_features(self, head_crop: np.ndarray) -> dict[str, float]:
        """Extract HSV and edge-density features."""

        hsv = cv2.cvtColor(head_crop, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(head_crop, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 100, 200)

        return {
            "saturation": round(float(np.mean(hsv[:, :, 1])), 2),
            "brightness": round(float(np.mean(hsv[:, :, 2])), 2),
            "edge_density": round(float(np.count_nonzero(edges) / edges.size), 4)
        }

    def assess_crop_quality(self, head_crop: np.ndarray) -> dict[str, Any]:
        """Check head crop dimensions."""

        if head_crop is None or head_crop.size == 0:
            return {"quality": "UNCERTAIN", "reason": "Empty head crop"}

        height, width = head_crop.shape[:2]

        if width < 30 or height < 15:
            return {
                "quality": "UNCERTAIN",
                "reason": "Head crop is too small",
                "width": width,
                "height": height
            }

        return {
            "quality": "READY_FOR_CLASSIFICATION",
            "reason": "Crop dimensions are sufficient",
            "width": width,
            "height": height
        }

    def _match_box_to_head(
        self,
        helmet_bbox: list[float],
        person_bbox: list[int]
    ) -> float:
        """Score how well a helmet/head box matches a person's upper head region."""

        hx1, hy1, hx2, hy2 = helmet_bbox
        px1, py1, px2, py2 = person_bbox
        pw = px2 - px1
        ph = py2 - py1

        if pw <= 0 or ph <= 0:
            return 0.0

        # Head zone covers top 45% of the person box with slight margin above/beside
        # so hard hats protruding above the YOLO person box are still captured.
        zx1 = px1 - pw * 0.10
        zx2 = px2 + pw * 0.10
        zy1 = py1 - ph * 0.25
        zy2 = py1 + ph * 0.45

        ix1 = max(zx1, hx1)
        iy1 = max(zy1, hy1)
        ix2 = min(zx2, hx2)
        iy2 = min(zy2, hy2)

        inter_area = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
        helmet_area = max(1.0, (hx2 - hx1) * (hy2 - hy1))
        ioa = inter_area / helmet_area

        if ioa < 0.35:
            return 0.0

        hcx = (hx1 + hx2) / 2.0
        hcy = (hy1 + hy2) / 2.0
        expected_cx = (px1 + px2) / 2.0
        expected_cy = py1 + ph * 0.15

        norm_dist = math.hypot(
            (hcx - expected_cx) / max(1.0, pw),
            (hcy - expected_cy) / max(1.0, ph)
        )
        return ioa - 0.25 * norm_dist

    def predict_helmets_for_people(
        self,
        image: np.ndarray,
        people: list[dict[str, Any]],
        conf_threshold: float = 0.20,
        fallback_threshold: float = 0.70
    ) -> dict[int, list[dict[str, Any]]]:
        """
        Predict helmets using full-image inference matched to person head zones,
        with a context-padded upper-body fallback for unmatched valid people.
        """

        if self.helmet_model is None:
            raise RuntimeError("Dedicated helmet model is not loaded.")

        if image is None or image.size == 0 or not people:
            return {}

        image_height, image_width = image.shape[:2]
        per_person_preds: dict[int, list[dict[str, Any]]] = {
            p["person_id"]: [] for p in people
        }

        # Tier 1: Run helmet detector once on the full image at native resolution.
        full_results = self.helmet_model.predict(
            source=image,
            conf=conf_threshold,
            verbose=False
        )

        for box in full_results[0].boxes:
            class_id = int(box.cls[0])
            h_bbox = [float(v) for v in box.xyxy[0].tolist()]
            pred = {
                "class_id": class_id,
                "class_name": self.helmet_model.names[class_id],
                "confidence": round(float(box.conf[0]), 4),
                "bbox": [round(v, 2) for v in h_bbox],
                "source": "full_image"
            }

            best_person_id = None
            best_score = 0.0
            for person in people:
                score = self._match_box_to_head(h_bbox, person["bbox"])
                if score > best_score:
                    best_score = score
                    best_person_id = person["person_id"]

            if best_person_id is not None:
                per_person_preds[best_person_id].append(pred)

        # Tier 2: Context-padded upper-body fallback for people without a confident match.
        for person in people:
            pid = person["person_id"]
            quality = self.assess_crop_quality(person["head_crop"])
            if quality["quality"] == "UNCERTAIN":
                continue

            max_conf = max((p["confidence"] for p in per_person_preds[pid]), default=0.0)
            if max_conf >= fallback_threshold:
                continue

            px1, py1, px2, py2 = person["bbox"]
            pw = px2 - px1
            ph = py2 - py1

            cx1 = max(0, int(px1 - pw * 0.50))
            cx2 = min(image_width, int(px2 + pw * 0.50))
            cy1 = max(0, int(py1 - ph * 0.25))
            cy2 = min(image_height, int(py1 + ph * 0.65))

            context_crop = image[cy1:cy2, cx1:cx2]
            if context_crop.size == 0:
                continue

            crop_results = self.helmet_model.predict(
                source=context_crop,
                conf=conf_threshold,
                verbose=False
            )

            for box in crop_results[0].boxes:
                bx1, by1, bx2, by2 = [float(v) for v in box.xyxy[0].tolist()]
                full_bbox = [bx1 + cx1, by1 + cy1, bx2 + cx1, by2 + cy1]
                if self._match_box_to_head(full_bbox, person["bbox"]) > 0.0:
                    class_id = int(box.cls[0])
                    per_person_preds[pid].append({
                        "class_id": class_id,
                        "class_name": self.helmet_model.names[class_id],
                        "confidence": round(float(box.conf[0]), 4),
                        "bbox": [round(v, 2) for v in full_bbox],
                        "source": "context_crop"
                    })

        return per_person_preds

    def classify_helmet(
        self,
        head_crop: np.ndarray,
        predictions: list[dict[str, Any]],
        min_confidence: float = 0.45,
        min_margin: float = 0.05
    ) -> dict[str, Any]:
        """Classify using the dedicated model's class names."""

        quality = self.assess_crop_quality(head_crop)

        if quality["quality"] == "UNCERTAIN":
            return {
                "status": "UNCERTAIN",
                "reason": quality["reason"],
                "confidence": 0.0
            }

        helmet_scores = [
            p["confidence"] for p in predictions
            if p["class_name"] == "With Helmet"
        ]

        no_helmet_scores = [
            p["confidence"] for p in predictions
            if p["class_name"] == "Without Helmet"
        ]

        helmet_confidence = max(helmet_scores, default=0.0)
        no_helmet_confidence = max(no_helmet_scores, default=0.0)

        if (
            helmet_confidence >= min_confidence
            and helmet_confidence > no_helmet_confidence + min_margin
        ):
            return {
                "status": "COMPLIANT",
                "reason": "Dedicated model predicts With Helmet",
                "confidence": round(helmet_confidence, 4)
            }

        if (
            no_helmet_confidence >= min_confidence
            and no_helmet_confidence > helmet_confidence + min_margin
        ):
            return {
                "status": "NO_HELMET",
                "reason": "Dedicated model predicts Without Helmet",
                "confidence": round(no_helmet_confidence, 4)
            }

        return {
            "status": "UNCERTAIN",
            "reason": "No sufficiently confident helmet classification",
            "confidence": round(max(helmet_confidence, no_helmet_confidence), 4)
        }
