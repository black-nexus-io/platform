# Browser Edge Vision

The Studio `LOCAL VISION` tool performs image analysis in the user's browser. It does not upload the selected image to the BLACK NEXUS API.

## Pipeline

- Object detection runs in a dedicated module worker using Transformers.js and ONNX Runtime Web.
- The YOLOS Tiny model is served locally from `apps/web/public/models/Xenova/yolos-tiny`.
- Remote model loading is disabled (`env.allowRemoteModels = false`); the worker resolves model files from `/models/`.
- WebGPU is selected when the browser exposes it. ONNX Runtime WebAssembly is the fallback, limited to two threads.
- OCR runs in a Tesseract.js worker. English, Serbian Cyrillic, and Serbian Latin traineddata are served locally from `/models/tesseract/`.
- The Tesseract worker, core binaries, and ONNX Runtime WebAssembly binaries are served from `/vision/`.
- Large input images are resized in the browser to a maximum edge of 1,600 pixels before inference.

## Data flow and privacy

1. The user opens `LOCAL VISION` and selects an image.
2. The browser creates a local preview and an optimized in-memory image.
3. Object detection and OCR execute in browser workers. The image is not sent to the API.
4. The user may append the detected objects and extracted text to the chat prompt. Only that text is sent if the user subsequently submits the prompt.

Transformers.js uses the browser cache for model assets after the first load. No Hugging Face model download is required at runtime.

## Resource limits

Edge processing removes image-analysis work from the BLACK NEXUS server, but it is not resource-free: the user's browser uses its own CPU, GPU, and memory. WebGPU is preferred where available; otherwise the bounded WASM fallback is used. The image resize and worker separation limit memory spikes and main-thread blocking.
