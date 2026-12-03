export interface RecordedAudio {
  blob: Blob;
  file: File;
  url: string;
  durationSec: number;
  sizeBytes: number;
}

export interface RecorderMetrics {
  elapsedSec: number;
  level: number;
}

const TARGET_SAMPLE_RATE = 24000;

function writeAscii(view: DataView, offset: number, text: string): void {
  for (let i = 0; i < text.length; i += 1) {
    view.setUint8(offset + i, text.charCodeAt(i));
  }
}

function concatFloat32(chunks: Float32Array[]): Float32Array {
  let totalLength = 0;
  for (const chunk of chunks) {
    totalLength += chunk.length;
  }
  const merged = new Float32Array(totalLength);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }
  return merged;
}

function resampleLinear(
  input: Float32Array,
  sourceSampleRate: number,
  targetSampleRate: number
): Float32Array {
  if (input.length === 0 || sourceSampleRate === targetSampleRate) {
    return input;
  }
  const ratio = sourceSampleRate / targetSampleRate;
  const outputLength = Math.max(1, Math.round(input.length / ratio));
  const output = new Float32Array(outputLength);

  for (let i = 0; i < outputLength; i += 1) {
    const srcIndex = i * ratio;
    const low = Math.floor(srcIndex);
    const high = Math.min(low + 1, input.length - 1);
    const frac = srcIndex - low;
    output[i] = input[low] * (1 - frac) + input[high] * frac;
  }
  return output;
}

/**
 * Encode captured mono PCM chunks into a 24kHz 16-bit signed PCM RIFF WAVE Blob.
 */
export function encodeWav24kMono(
  chunks: Float32Array[],
  sourceSampleRate: number
): Blob {
  const merged = concatFloat32(chunks);
  const resampled = resampleLinear(merged, sourceSampleRate, TARGET_SAMPLE_RATE);

  const numChannels = 1;
  const bitsPerSample = 16;
  const byteRate = (TARGET_SAMPLE_RATE * numChannels * bitsPerSample) / 8;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const dataByteLength = resampled.length * 2;
  const buffer = new ArrayBuffer(44 + dataByteLength);
  const view = new DataView(buffer);

  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + dataByteLength, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true); // PCM fmt chunk size
  view.setUint16(20, 1, true); // PCM format = 1
  view.setUint16(22, numChannels, true);
  view.setUint32(24, TARGET_SAMPLE_RATE, true);
  view.setUint32(28, byteRate, true);
  view.setUint16(32, blockAlign, true);
  view.setUint16(34, bitsPerSample, true);
  writeAscii(view, 36, "data");
  view.setUint32(40, dataByteLength, true);

  let offset = 44;
  for (let i = 0; i < resampled.length; i += 1) {
    const sample = Math.max(-1, Math.min(1, resampled[i]));
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    offset += 2;
  }

  return new Blob([buffer], { type: "audio/wav" });
}

function mapMicrophoneError(err: unknown): Error {
  if (err instanceof DOMException) {
    if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
      return new Error("กรุณาอนุญาตการใช้ไมโครโฟนในเบราว์เซอร์");
    }
    if (err.name === "NotFoundError" || err.name === "DevicesNotFoundError") {
      return new Error("ไม่พบไมโครโฟนที่เชื่อมต่ออยู่");
    }
    if (err.name === "NotReadableError") {
      return new Error("ไม่สามารถเข้าถึงไมโครโฟนได้ (อาจถูกใช้งานโดยโปรแกรมอื่นอยู่)");
    }
  }
  if (err instanceof Error) {
    return err;
  }
  return new Error("เกิดข้อผิดพลาดในการเปิดไมโครโฟน");
}

/**
 * In-browser microphone recorder producing 24kHz mono 16-bit PCM WAV files.
 */
export class WavVoiceRecorder {
  private stream: MediaStream | null = null;
  private audioCtx: AudioContext | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private processor: ScriptProcessorNode | null = null;
  private sinkGain: GainNode | null = null;
  private chunks: Float32Array[] = [];
  private sampleRate = TARGET_SAMPLE_RATE;
  private startedAt = 0;
  private isRecording = false;

  async start(onMetrics: (metrics: RecorderMetrics) => void): Promise<void> {
    this.dispose();

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== "function"
    ) {
      throw new Error("เบราว์เซอร์นี้ไม่รองรับการอัดเสียงผ่านไมโครโฟน");
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      this.stream = stream;

      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext })
          .webkitAudioContext;
      const ctx = new AudioCtx();
      if (ctx.state === "suspended") {
        await ctx.resume();
      }
      this.audioCtx = ctx;
      this.sampleRate = ctx.sampleRate || 48000;
      this.chunks = [];
      this.startedAt = performance.now();
      this.isRecording = true;

      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      const sinkGain = ctx.createGain();
      sinkGain.gain.value = 0; // Mute loopback output while keeping ScriptProcessor active

      processor.onaudioprocess = (event: AudioProcessingEvent) => {
        if (!this.isRecording) return;
        const input = event.inputBuffer.getChannelData(0);
        const copy = new Float32Array(input.length);
        copy.set(input);
        this.chunks.push(copy);

        let sumSq = 0;
        for (let i = 0; i < input.length; i += 1) {
          sumSq += input[i] * input[i];
        }
        const rms = Math.sqrt(sumSq / Math.max(1, input.length));
        const level = Math.min(1, rms * 5.5);
        const elapsedSec = (performance.now() - this.startedAt) / 1000;
        onMetrics({ elapsedSec, level });
      };

      source.connect(processor);
      processor.connect(sinkGain);
      sinkGain.connect(ctx.destination);

      this.source = source;
      this.processor = processor;
      this.sinkGain = sinkGain;
    } catch (err) {
      this.dispose();
      throw mapMicrophoneError(err);
    }
  }

  async stop(): Promise<RecordedAudio | null> {
    if (!this.isRecording) {
      this.dispose();
      return null;
    }

    this.isRecording = false;
    const capturedChunks = this.chunks;
    const sourceSampleRate = this.sampleRate;
    const elapsedSec = Math.max(
      0,
      (performance.now() - this.startedAt) / 1000
    );

    this.releaseAudioResources();

    const totalSamples = capturedChunks.reduce((acc, c) => acc + c.length, 0);
    if (totalSamples === 0) {
      return null;
    }

    const blob = encodeWav24kMono(capturedChunks, sourceSampleRate);
    const file = new File([blob], "voice_ref.wav", { type: "audio/wav" });
    const url = URL.createObjectURL(blob);
    const computedDuration = totalSamples / Math.max(1, sourceSampleRate);

    return {
      blob,
      file,
      url,
      durationSec: computedDuration > 0 ? computedDuration : elapsedSec,
      sizeBytes: blob.size,
    };
  }

  dispose(): void {
    this.isRecording = false;
    this.chunks = [];
    this.releaseAudioResources();
  }

  private releaseAudioResources(): void {
    if (this.processor) {
      this.processor.onaudioprocess = null;
      try {
        this.processor.disconnect();
      } catch {
        // Ignore disconnect errors during cleanup
      }
      this.processor = null;
    }
    if (this.source) {
      try {
        this.source.disconnect();
      } catch {
        // Ignore disconnect errors during cleanup
      }
      this.source = null;
    }
    if (this.sinkGain) {
      try {
        this.sinkGain.disconnect();
      } catch {
        // Ignore disconnect errors during cleanup
      }
      this.sinkGain = null;
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        track.stop();
      }
      this.stream = null;
    }
    if (this.audioCtx) {
      const ctx = this.audioCtx;
      this.audioCtx = null;
      if (ctx.state !== "closed") {
        void ctx.close().catch(() => undefined);
      }
    }
  }
}
