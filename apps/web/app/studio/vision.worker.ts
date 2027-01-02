import { env, pipeline } from "@huggingface/transformers";

type Detection = {
  label: string;
  score: number;
  box: { xmin: number; ymin: number; xmax: number; ymax: number };
};

type Detector = (
  image: string,
  options?: { threshold?: number },
) => Promise<Detection[]>;

let detector: Detector | null = null;
let activeEngine = "ONNX Runtime / WASM";

async function loadDetector() {
  env.allowLocalModels = true;
  env.allowRemoteModels = false;
  env.localModelPath = "/models/";
  env.useBrowserCache = true;
  if (env.backends.onnx.wasm) {
    env.backends.onnx.wasm.wasmPaths = "/vision/onnx/";
    env.backends.onnx.wasm.numThreads = 2;
  }

  if (detector) return detector;

  const canUseWebGPU = "gpu" in navigator;
  if (canUseWebGPU) {
    try {
      detector = (await pipeline("object-detection", "Xenova/yolos-tiny", {
        device: "webgpu",
      })) as unknown as Detector;
      activeEngine = "ONNX Runtime / WebGPU";
      return detector;
    } catch {
      // Fall back to browser WASM when WebGPU is unavailable or the driver rejects the model.
    }
  }

  detector = (await pipeline("object-detection", "Xenova/yolos-tiny", {
    device: "wasm",
  })) as unknown as Detector;
  activeEngine = "ONNX Runtime / WebAssembly";
  return detector;
}

self.onmessage = async (event: MessageEvent) => {
  if (event.data?.type !== "detect") return;
  const file = event.data.file as File;
  let imageUrl = "";

  try {
    if (!(file instanceof Blob))
      throw new Error("No valid image was supplied.");
    self.postMessage({
      type: "progress",
      message: "Loading the self-hosted ONNX model…",
    });
    const model = await loadDetector();
    imageUrl = URL.createObjectURL(file);
    self.postMessage({
      type: "progress",
      message: "Detecting objects on this device…",
    });
    const raw = await model(imageUrl, { threshold: 0.35 });
    const detections = (raw ?? []).map((item) => ({
      label: String(item.label),
      score: Number(item.score),
      box: {
        xmin: Number(item.box.xmin),
        ymin: Number(item.box.ymin),
        xmax: Number(item.box.xmax),
        ymax: Number(item.box.ymax),
      },
    }));
    self.postMessage({ type: "result", detections, engine: activeEngine });
  } catch (error) {
    self.postMessage({
      type: "error",
      message:
        error instanceof Error
          ? error.message
          : "Local object detection failed.",
    });
  } finally {
    if (imageUrl) URL.revokeObjectURL(imageUrl);
  }
};

export {};
