"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { createWorker } from "tesseract.js";

type Detection = {
  label: string;
  score: number;
  box: { xmin: number; ymin: number; xmax: number; ymax: number };
};

type VisionToolsProps = {
  onClose: () => void;
  onUseResult: (result: string) => void;
};

export default function VisionTools({
  onClose,
  onUseResult,
}: VisionToolsProps) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Choose an image to analyze locally.");
  const [ocrText, setOcrText] = useState("");
  const [detections, setDetections] = useState<Detection[]>([]);
  const [engine, setEngine] = useState("");

  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function prepareImageForBrowser(source: File): Promise<File> {
    try {
      const bitmap = await createImageBitmap(source);
      const maxEdge = 1600;
      const scale = Math.min(
        1,
        maxEdge / Math.max(bitmap.width, bitmap.height),
      );
      if (scale === 1) {
        bitmap.close();
        return source;
      }

      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const context = canvas.getContext("2d");
      if (!context) {
        bitmap.close();
        return source;
      }
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close();

      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob(
          (value) =>
            value
              ? resolve(value)
              : reject(new Error("Image optimization failed.")),
          "image/jpeg",
          0.88,
        );
      });
      return new File([blob], source.name.replace(/\.[^.]+$/, ".jpg"), {
        type: "image/jpeg",
      });
    } catch {
      return source;
    }
  }

  async function analyze() {
    if (!file || busy) return;
    setBusy(true);
    setOcrText("");
    setDetections([]);
    setEngine("");
    setStatus("Preparing image for on-device analysis…");

    const visionWorker = new Worker(
      new URL("./vision.worker.ts", import.meta.url),
      {
        type: "module",
      },
    );

    try {
      const analysisFile = await prepareImageForBrowser(file);
      setStatus("Loading the local object-detection model…");
      const detectionResult = await new Promise<{
        detections: Detection[];
        engine: string;
      }>((resolve, reject) => {
        const timeout = window.setTimeout(
          () =>
            reject(
              new Error("Object detection timed out. Try a smaller image."),
            ),
          180_000,
        );
        visionWorker.onmessage = (event: MessageEvent) => {
          const message = event.data;
          if (message.type === "progress") {
            setStatus(
              String(message.message ?? "Running object detection locally…"),
            );
          } else if (message.type === "result") {
            window.clearTimeout(timeout);
            resolve({
              detections: message.detections ?? [],
              engine: message.engine ?? "ONNX",
            });
          } else if (message.type === "error") {
            window.clearTimeout(timeout);
            reject(new Error(message.message ?? "Object detection failed."));
          }
        };
        visionWorker.onerror = () => {
          window.clearTimeout(timeout);
          reject(new Error("The local vision worker could not start."));
        };
        visionWorker.postMessage({ type: "detect", file: analysisFile });
      });
      setDetections(detectionResult.detections);
      setEngine(detectionResult.engine);
      setStatus("Running OCR locally in your browser…");

      const ocrWorker = await createWorker("eng+srp+srp_latn", 1, {
        workerPath: "/vision/tesseract/worker.min.js",
        corePath: "/vision/tesseract/",
        langPath: "/models/tesseract/",
        gzip: false,
      });
      try {
        const recognized = await ocrWorker.recognize(analysisFile);
        setOcrText(String(recognized.data.text ?? "").trim());
      } finally {
        await ocrWorker.terminate();
      }
      setStatus("Analysis complete. The image stayed in this browser.");
    } catch (error) {
      setStatus(
        error instanceof Error ? error.message : "Local image analysis failed.",
      );
    } finally {
      visionWorker.terminate();
      setBusy(false);
    }
  }

  function useResult() {
    const objectSummary = detections.length
      ? detections
          .map(
            (item) =>
              `- ${item.label} (${Math.round(item.score * 100)}% confidence; box ${Math.round(item.box.xmin)},${Math.round(item.box.ymin)}–${Math.round(item.box.xmax)},${Math.round(item.box.ymax)})`,
          )
          .join("\n")
      : "- No objects passed the confidence threshold.";
    const result = [
      "LOCAL BROWSER VISION RESULTS (the image was processed on this device):",
      "Detected objects:",
      objectSummary,
      "OCR text:",
      ocrText || "[No readable text detected.]",
    ].join("\n\n");
    onUseResult(result);
    onClose();
  }

  return (
    <section className="vision-tools" aria-label="Local browser vision">
      <div className="vision-tools-heading">
        <div>
          <span className="vision-tools-eyebrow">
            EDGE COMPUTING / ON-DEVICE
          </span>
          <h3>Local vision</h3>
          <p>
            Object detection and OCR run in this browser. Images are not
            uploaded for this analysis.
          </p>
        </div>
        <button
          type="button"
          className="vision-tools-close"
          onClick={onClose}
          aria-label="Close local vision"
        >
          ×
        </button>
      </div>
      <label className="vision-file-picker">
        <span>{file ? file.name : "Choose PNG, JPG or WEBP"}</span>
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          disabled={busy}
        />
      </label>
      {preview && (
        <div className="vision-preview">
          <Image
            src={preview}
            alt="Selected image for local analysis"
            width={800}
            height={600}
            unoptimized
          />
        </div>
      )}
      <div className="vision-tools-actions">
        <button
          type="button"
          className="vision-run-button"
          onClick={() => void analyze()}
          disabled={!file || busy}
        >
          {busy ? "ANALYZING ON DEVICE…" : "ANALYZE LOCALLY"}
        </button>
        <button
          type="button"
          className="vision-use-button"
          onClick={useResult}
          disabled={busy || (!detections.length && !ocrText)}
        >
          ADD RESULTS TO PROMPT
        </button>
      </div>
      <p className="vision-status" role="status">
        {status}
      </p>
      {engine && <p className="vision-engine">Detection engine: {engine}</p>}
      {detections.length > 0 && (
        <div className="vision-results">
          <strong>Detected elements</strong>
          <ul>
            {detections.map((item, index) => (
              <li key={item.label + index}>
                <span>{item.label}</span>
                <span>{Math.round(item.score * 100)}%</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {ocrText && (
        <div className="vision-results">
          <strong>Extracted text</strong>
          <pre>{ocrText}</pre>
        </div>
      )}
    </section>
  );
}
