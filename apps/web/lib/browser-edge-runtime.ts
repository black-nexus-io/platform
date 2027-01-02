"use client";

type ChatMessage = { role: "system" | "user" | "assistant"; content: string };
type GeneratedMessage = { role?: string; content?: string };
type Generation = { generated_text?: string | GeneratedMessage[] } | Array<{ generated_text?: string | GeneratedMessage[] }>;

let generatorPromise: Promise<(messages: ChatMessage[], options?: Record<string, unknown>) => Promise<Generation>> | null = null;

async function createGenerator(device: "webgpu" | "wasm") {
  const { env, pipeline } = await import("@huggingface/transformers");
  env.allowLocalModels = false;
  env.useBrowserCache = true;
  if (env.backends.onnx.wasm) env.backends.onnx.wasm.numThreads = 1;
  return pipeline("text-generation", "HuggingFaceTB/SmolLM2-360M-Instruct", {
    device,
    dtype: "q4",
  }) as unknown as (messages: ChatMessage[], options?: Record<string, unknown>) => Promise<Generation>;
}

async function getGenerator() {
  if (!generatorPromise) {
    generatorPromise = (async () => {
      if (typeof navigator !== "undefined" && "gpu" in navigator) {
        try {
          return await createGenerator("webgpu");
        } catch (error) {
          console.warn("[BLACK NEXUS] WebGPU unavailable; trying WASM fallback.", error);
        }
      }
      return createGenerator("wasm");
    })().catch((error) => {
      generatorPromise = null;
      throw error;
    });
  }
  return generatorPromise;
}

export async function generateOnDevice(
  messages: ChatMessage[],
  options: { maxNewTokens?: number; signal?: AbortSignal } = {},
): Promise<string> {
  if (options.signal?.aborted) throw new DOMException("Generation stopped", "AbortError");
  const generator = await getGenerator();
  if (options.signal?.aborted) throw new DOMException("Generation stopped", "AbortError");
  const result = await generator(messages, {
    max_new_tokens: options.maxNewTokens ?? 384,
    do_sample: false,
    repetition_penalty: 1.08,
    return_full_text: false,
  });
  if (options.signal?.aborted) throw new DOMException("Generation stopped", "AbortError");
  const item = Array.isArray(result) ? result[0] : result;
  const generated = item?.generated_text;
  const text = Array.isArray(generated)
    ? generated.filter((message) => message.role === "assistant").map((message) => message.content ?? "").join("\n").trim()
    : String(generated ?? "").trim();
  if (!text) throw new Error("The on-device model returned an empty response.");
  return text;
}

